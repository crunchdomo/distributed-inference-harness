# inference-harness

A distributed batch-inference / evaluation harness on AWS. A large dataset is
fanned out across many parallel workers (one model inference per shard), results
are aggregated, and — the actual point — we **measure how throughput scales** as
concurrency increases, then find and explain where linearity breaks.

This is a learning + portfolio project. The deliverable is a **scaling
experiment**: a throughput-vs-concurrency curve plus a written explanation of the
bottleneck. See `CLAUDE.md` for the architecture decisions and constraints, and
`BUILD_SPEC.md` for the phased build plan.

## Architecture (at a glance)

```
stage-data ──► S3 input/ (sharded JSONL)
                   │
                   ▼
        Step Functions Distributed Map   ◄── MaxConcurrency = the tuning knob
                   │  (per shard)
                   ▼
        Lambda worker (container image: ONNX Runtime + model)
                   │  writes results/{run_id}/{shard_id}.jsonl  (idempotent)
                   ▼
        Aggregation Lambda ──► metrics/{run_id}.json
```

- **Orchestration:** AWS Step Functions Distributed Map. `MaxConcurrency` is the
  single tuning knob and is passed in per execution.
- **Workers:** AWS Lambda as container images (sub-second launch → clean scaling
  curves). Deliberately not Fargate for the scale tests.
- **Storage:** S3, results keyed by shard id (re-processing a shard is a no-op
  overwrite).
- **IaC:** AWS CDK (TypeScript). The whole stack comes up with `cdk deploy` and
  tears down with `cdk destroy`.

## Prerequisites

- **Node.js** ≥ 18 (developed on 24) and **npm**.
- **AWS CDK** — used via the local devDependency (`npx cdk …`); no global install
  needed. Bootstrap the account/region once: `npx cdk bootstrap`.
- **Docker** — required to build the container-image Lambda worker (Phase 2+).
- **AWS credentials** — a configured profile/region with permission to deploy the
  stack. Account and region are read from your environment (`CDK_DEFAULT_*`),
  not hardcoded; override with `-c account=… -c region=…`.

## Setup

```bash
npm install
npx cdk bootstrap   # once per account/region
```

## Commands

| Command                          | What it does                                              | Status            |
| -------------------------------- | -------------------------------------------------------- | ----------------- |
| `npm run synth`                  | Synthesize the CloudFormation template                   | ✅ ready          |
| `npm run deploy`                 | `cdk deploy` the stack                                    | ✅ ready          |
| `npm run destroy`                | `cdk destroy` the stack (run after every work session)   | ✅ ready          |
| `npm run stage-data`             | Shard a dataset into S3 `input/`                          | ⛏ Phase 1        |
| `npm run run -- --concurrency N` | Run the full dataset at `MaxConcurrency = N`              | ⛏ Phase 3        |
| `npm run experiment`             | Sweep concurrency ∈ {1,10,50,100,500} → CSV + plot       | ⛏ Phase 5        |

> **Cost note:** assume `npm run destroy` after every work session. The stack is
> designed to be near-zero cost at rest (no always-on resources). A billing alarm
> is added in a later phase.

## Status

All phases (0–5) complete. The stack deploys the bucket, container worker, and
Distributed Map; `stage-data` / `run` / `experiment` are wired; and the scaling
experiment has produced its CSV, plot, and `FINDINGS.md`.

**Headline result:** throughput scaled ~80× (23.8 → 1,880 rec/s) from concurrency
1 → 100, then flattened — the run is bounded by the number of shards (100) and the
~26 s per-shard cold-start + CPU-inference floor. See `FINDINGS.md`.
