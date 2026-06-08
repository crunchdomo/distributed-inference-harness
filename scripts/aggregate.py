#!/usr/bin/env python3
"""Aggregate one run's results + timing logs into a metrics record (Phase 4).

Reads, for a given run_id:
  - results/{run_id}/*.jsonl   -> total records, accuracy (prediction vs label)
  - the worker's CloudWatch timing logs -> per-record latency p50/p95/p99 and
    Lambda GB-second cost estimate
  - the Step Functions execution duration -> end-to-end throughput (records/sec)

Writes metrics/{run_id}.json (in the bucket and locally). Importable as a
function (used by run.py) or runnable standalone:

    python scripts/aggregate.py --run-id RUN_ID
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import boto3

DEFAULT_STACK = "InferenceHarnessStack"
# us-east-1/eu-west-1 x86 Lambda pricing (per GB-second) and per-request price.
LAMBDA_GB_SECOND_USD = 0.0000166667
LAMBDA_REQUEST_USD = 0.20 / 1_000_000


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _stack_outputs(stack_name: str, region: str | None) -> dict:
    cfn = boto3.client("cloudformation", region_name=region)
    outs = cfn.describe_stacks(StackName=stack_name)["Stacks"][0].get("Outputs", [])
    return {o["OutputKey"]: o["OutputValue"] for o in outs}


def _percentile(sorted_vals: list[float], p: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return sorted_vals[int(k)]
    return sorted_vals[lo] * (hi - k) + sorted_vals[hi] * (k - lo)


def _read_results(s3, bucket: str, run_id: str) -> tuple[int, int, int]:
    """Return (total_records, correct, labeled) across results/{run_id}/*.jsonl."""
    prefix = f"results/{run_id}/"
    total = correct = labeled = 0
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            body = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read().decode("utf-8")
            for line in body.splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                total += 1
                if r.get("label") is not None:
                    labeled += 1
                    if r["prediction"] == r["label"]:
                        correct += 1
    return total, correct, labeled


def _read_timing_logs(
    logs, log_group: str, run_id: str, start_ms: int, end_ms: int
) -> dict[str, dict]:
    """Return {shard_id: {duration_ms, record_count}} from worker timing logs.

    Filters the worker log group for the structured JSON timing lines emitted for
    this run. Dedupes by shard_id (retried shards log more than once)."""
    by_shard: dict[str, dict] = {}
    kwargs = dict(
        logGroupName=log_group,
        startTime=start_ms,
        endTime=end_ms,
        filterPattern=f'{{ $.run_id = "{run_id}" }}',
    )
    while True:
        resp = logs.filter_log_events(**kwargs)
        for ev in resp.get("events", []):
            try:
                rec = json.loads(ev["message"])
            except json.JSONDecodeError:
                continue
            if "duration_ms" not in rec or "shard_id" not in rec:
                continue
            # Keep the latest record per shard.
            prev = by_shard.get(rec["shard_id"])
            if prev is None or rec.get("end_ts", 0) >= prev.get("end_ts", 0):
                by_shard[rec["shard_id"]] = rec
        token = resp.get("nextToken")
        if not token:
            break
        kwargs["nextToken"] = token
    return by_shard


def compute_metrics(run_id: str, stack_name: str = DEFAULT_STACK, region: str | None = None) -> dict:
    region = region or os.environ.get("AWS_REGION") or None
    outs = _stack_outputs(stack_name, region)
    bucket = outs["BucketName"]
    worker_fn = outs["WorkerFunctionName"]
    sm_arn = outs["StateMachineArn"]

    s3 = boto3.client("s3", region_name=region)
    sfn = boto3.client("stepfunctions", region_name=region)
    logs = boto3.client("logs", region_name=region)
    lam = boto3.client("lambda", region_name=region)

    # Execution wall-clock (authoritative end-to-end duration).
    exec_arn = sm_arn.replace(":stateMachine:", ":execution:") + ":" + run_id
    desc = sfn.describe_execution(executionArn=exec_arn)
    start_date, stop_date = desc.get("startDate"), desc.get("stopDate")
    wall_clock_s = (stop_date - start_date).total_seconds() if start_date and stop_date else None
    status = desc["status"]

    # Worker memory (for the cost estimate).
    memory_mb = lam.get_function_configuration(FunctionName=worker_fn)["MemorySize"]
    memory_gb = memory_mb / 1024.0

    # Results -> records + accuracy.
    total_records, correct, labeled = _read_results(s3, bucket, run_id)

    # Timing logs -> latency + compute cost. Retry briefly in case logs lag.
    log_group = f"/aws/lambda/{worker_fn}"
    start_ms = int(start_date.timestamp() * 1000) - 60_000
    end_ms = int((stop_date.timestamp() if stop_date else time.time()) * 1000) + 60_000
    by_shard: dict[str, dict] = {}
    for attempt in range(6):
        by_shard = _read_timing_logs(logs, log_group, run_id, start_ms, end_ms)
        if by_shard:
            break
        log(f"  timing logs not yet available, retrying ({attempt + 1}/6)...")
        time.sleep(5)

    per_record_latencies = sorted(
        s["duration_ms"] / s["record_count"]
        for s in by_shard.values()
        if s.get("record_count")
    )
    total_compute_ms = sum(s["duration_ms"] for s in by_shard.values())
    n_invocations = len(by_shard)
    gb_seconds = (total_compute_ms / 1000.0) * memory_gb
    est_cost = gb_seconds * LAMBDA_GB_SECOND_USD + n_invocations * LAMBDA_REQUEST_USD

    metrics = {
        "run_id": run_id,
        "status": status,
        "concurrency": None,  # filled by caller if known
        "total_records": total_records,
        "shards_processed": n_invocations,
        "accuracy": round(correct / labeled, 4) if labeled else None,
        "wall_clock_s": round(wall_clock_s, 2) if wall_clock_s is not None else None,
        "throughput_rps": round(total_records / wall_clock_s, 1)
        if wall_clock_s
        else None,
        "per_record_latency_ms": {
            "p50": round(_percentile(per_record_latencies, 50), 2)
            if per_record_latencies
            else None,
            "p95": round(_percentile(per_record_latencies, 95), 2)
            if per_record_latencies
            else None,
            "p99": round(_percentile(per_record_latencies, 99), 2)
            if per_record_latencies
            else None,
        },
        "lambda_memory_mb": memory_mb,
        "lambda_gb_seconds": round(gb_seconds, 2),
        "estimated_cost_usd": round(est_cost, 4),
    }
    return metrics


def write_metrics(metrics: dict, stack_name: str = DEFAULT_STACK, region: str | None = None) -> str:
    region = region or os.environ.get("AWS_REGION") or None
    bucket = _stack_outputs(stack_name, region)["BucketName"]
    s3 = boto3.client("s3", region_name=region)
    key = f"metrics/{metrics['run_id']}.json"
    body = json.dumps(metrics, indent=2).encode("utf-8")
    s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/json")
    # Also drop a local copy for convenience.
    os.makedirs("metrics", exist_ok=True)
    with open(os.path.join("metrics", f"{metrics['run_id']}.json"), "w") as f:
        f.write(json.dumps(metrics, indent=2))
    log(f"Wrote metrics: s3://{bucket}/{key} (and metrics/{metrics['run_id']}.json)")
    return key


def main() -> None:
    ap = argparse.ArgumentParser(description="Aggregate a run into a metrics record.")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--concurrency", type=int, default=None)
    ap.add_argument("--stack-name", default=DEFAULT_STACK)
    ap.add_argument("--region", default=os.environ.get("AWS_REGION") or None)
    args = ap.parse_args()

    metrics = compute_metrics(args.run_id, args.stack_name, args.region)
    if args.concurrency is not None:
        metrics["concurrency"] = args.concurrency
    write_metrics(metrics, args.stack_name, args.region)
    print(json.dumps(metrics))


if __name__ == "__main__":
    main()
