import * as path from "path";
import * as cdk from "aws-cdk-lib";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as sfn from "aws-cdk-lib/aws-stepfunctions";
import * as tasks from "aws-cdk-lib/aws-stepfunctions-tasks";
import { Construct } from "constructs";

/**
 * The single stack for the harness (see CLAUDE.md: "One stack, clearly named
 * constructs").
 *
 * Phase 0 is intentionally an empty-but-deployable base. Resources land here in
 * later BUILD_SPEC phases:
 *   - Phase 1: input/output S3 buckets (keyed by run_id / shard_id).
 *   - Phase 2: container-image Lambda worker (ONNX Runtime + model baked in).
 *   - Phase 3: Step Functions Distributed Map; MaxConcurrency from exec input.
 *   - Phase 4: aggregation/reduce Lambda writing metrics/{run_id}.json.
 *   - Phase 5 / cost guardrails: CloudWatch billing alarm or AWS Budget.
 *
 * Keep the "near-zero at rest" cost property: no always-on resources
 * (NAT gateways, idle clusters, provisioned capacity).
 */
export class InferenceHarnessStack extends cdk.Stack {
  /** Single data bucket: input/ shards, results/ outputs, metrics/ run summaries. */
  public readonly dataBucket: s3.Bucket;

  /** Container-image worker: classifies one shard per invocation. */
  public readonly worker: lambda.DockerImageFunction;

  /** Distributed Map state machine that fans the shards across workers. */
  public readonly stateMachine: sfn.StateMachine;

  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // Tag everything so experiment runs are attributable in Cost Explorer.
    cdk.Tags.of(this).add("project", "inference-harness");

    // Phase 1 — storage. One bucket, prefixes input/ results/ metrics/.
    // DESTROY + autoDeleteObjects so `cdk destroy` fully tears down (the
    // "near-zero at rest" cost property in CLAUDE.md). Physical name is
    // CDK-generated to avoid the global-uniqueness collision; consumers resolve
    // it from the CfnOutput below.
    this.dataBucket = new s3.Bucket(this, "DataBucket", {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    new cdk.CfnOutput(this, "BucketName", {
      value: this.dataBucket.bucketName,
      description: "S3 bucket holding input shards, results, and metrics.",
      exportName: "InferenceHarnessBucketName",
    });

    // Phase 2 — container-image worker. x86_64 (see Dockerfile: avoids the
    // onnxruntime /sys CPU-detection crash on Lambda arm64). Memory is held
    // CONSTANT across the scale experiment (it sets the per-worker vCPU share);
    // 3008 MB ≈ 1.7 vCPU.
    this.worker = new lambda.DockerImageFunction(this, "Worker", {
      code: lambda.DockerImageCode.fromImageAsset(
        path.join(__dirname, "..", "worker")
      ),
      architecture: lambda.Architecture.X86_64,
      memorySize: 3008,
      timeout: cdk.Duration.minutes(5),
      environment: {
        BUCKET_NAME: this.dataBucket.bucketName,
        BATCH_SIZE: "32",
        MAX_SEQ_LEN: "128",
      },
    });

    // Worker reads input shards and writes results — both live in the one bucket.
    this.dataBucket.grantReadWrite(this.worker);

    new cdk.CfnOutput(this, "WorkerFunctionName", {
      value: this.worker.functionName,
      description: "Name of the container-image worker Lambda (for manual invoke).",
    });

    // Phase 3 — parallel orchestration via Step Functions Distributed Map.
    //
    // The Map iterates the shard-key array (manifests/<dataset>.json) and runs
    // one worker invocation per shard. MaxConcurrency — the single knob for the
    // scale experiment — is read from the EXECUTION INPUT ($.concurrency) so it
    // can be varied per run without redeploying (CLAUDE.md).

    // Per-item processor: invoke the worker, with retry/backoff for transient
    // Lambda errors and a catch that routes poison shards to an error record so
    // one bad shard never aborts the whole run (error isolation).
    const classify = new tasks.LambdaInvoke(this, "Classify", {
      lambdaFunction: this.worker,
      payload: sfn.TaskInput.fromObject({
        run_id: sfn.JsonPath.stringAt("$.run_id"),
        shard_key: sfn.JsonPath.stringAt("$.shard_key"),
      }),
      resultPath: sfn.JsonPath.DISCARD, // results live in S3, not in state
    });

    // Throttling gets its own generous, jittered retry. The AWS account's
    // Lambda concurrency ceiling means that at high requested MaxConcurrency the
    // excess invocations get 429s; we keep retrying (with backoff + full jitter
    // to de-correlate the herd) until a concurrency slot frees, so every shard
    // eventually completes instead of leaking to the error path. This is what
    // lets the scale experiment request concurrency above the account limit and
    // still process the whole dataset — the throttling shows up as longer
    // wall-clock (a flattening curve), not lost work.
    classify.addRetry({
      errors: ["Lambda.TooManyRequestsException"],
      interval: cdk.Duration.seconds(1),
      backoffRate: 2,
      maxAttempts: 15,
      maxDelay: cdk.Duration.seconds(20),
      jitterStrategy: sfn.JitterType.FULL,
    });

    // Other transient infrastructure errors — a poison shard fails
    // deterministically, so it falls straight through to the catch rather than
    // burning retries.
    classify.addRetry({
      errors: [
        "Lambda.ServiceException",
        "Lambda.SdkClientException",
        "Lambda.Unknown",
      ],
      interval: cdk.Duration.seconds(2),
      backoffRate: 2,
      maxAttempts: 4,
    });

    // Error path: write a record under errors/{run_id}/ and let the item
    // succeed, so the Map run completes despite poison shards.
    const recordError = new tasks.CallAwsService(this, "RecordError", {
      service: "s3",
      action: "putObject",
      parameters: {
        Bucket: this.dataBucket.bucketName,
        Key: sfn.JsonPath.format(
          "errors/{}/error-{}.json",
          sfn.JsonPath.stringAt("$.run_id"),
          sfn.JsonPath.uuid()
        ),
        Body: sfn.JsonPath.jsonToString(sfn.JsonPath.objectAt("$")),
        ContentType: "application/json",
      },
      iamResources: [this.dataBucket.arnForObjects("errors/*")],
    });

    classify.addCatch(recordError, {
      errors: ["States.ALL"],
      resultPath: "$.errorInfo",
    });

    const map = new sfn.DistributedMap(this, "FanOut", {
      maxConcurrencyPath: "$.concurrency",
      // EXPRESS child workflows — short, idempotent items; cheaper and faster
      // than STANDARD for high fan-out.
      mapExecutionType: sfn.StateMachineType.EXPRESS,
      itemReader: new sfn.S3JsonItemReader({
        bucket: this.dataBucket,
        key: "manifests/sst2.json",
      }),
      itemSelector: {
        run_id: sfn.JsonPath.stringAt("$.run_id"),
        shard_key: sfn.JsonPath.stringAt("$$.Map.Item.Value"),
      },
      // Backstop only: the catch above already records poison shards, so in
      // normal operation no item fails. This keeps a stray failure from
      // aborting an entire experiment run.
      toleratedFailurePercentage: 10,
    });

    // No ProcessorConfig: DistributedMap sets DISTRIBUTED mode internally, and
    // the execution type comes from `mapExecutionType` above. (Passing `mode`
    // here would trip a validation that demands a now-ignored `executionType`.)
    map.itemProcessor(classify);

    this.stateMachine = new sfn.StateMachine(this, "StateMachine", {
      definitionBody: sfn.DefinitionBody.fromChainable(map),
      stateMachineType: sfn.StateMachineType.STANDARD,
      timeout: cdk.Duration.hours(1),
    });

    // The state machine reads the item source and writes error records; the
    // worker-invoke permission is added by the LambdaInvoke task.
    this.dataBucket.grantReadWrite(this.stateMachine);

    new cdk.CfnOutput(this, "StateMachineArn", {
      value: this.stateMachine.stateMachineArn,
      description: "ARN of the Distributed Map state machine (used by `npm run run`).",
    });

    // --- Phase 4+ constructs (aggregation / metrics) go here ---
  }
}
