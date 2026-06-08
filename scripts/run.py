#!/usr/bin/env python3
"""Start one Distributed Map execution and wait for it (BUILD_SPEC Phase 3).

Runs the full staged dataset at a given MaxConcurrency, polls to completion, and
prints the execution ARN + wall-clock duration. Wall-clock here is the basis for
the throughput metric in later phases.

Usage:
    python scripts/run.py --concurrency 50 [--run-id ID] [--no-wait]
                          [--stack-name InferenceHarnessStack] [--region ...]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import boto3

DEFAULT_STACK = "InferenceHarnessStack"
SM_OUTPUT_KEY = "StateMachineArn"
TERMINAL = {"SUCCEEDED", "FAILED", "TIMED_OUT", "ABORTED"}


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def resolve_state_machine(stack_name: str, region: str | None, explicit: str | None) -> str:
    if explicit:
        return explicit
    cfn = boto3.client("cloudformation", region_name=region)
    try:
        outputs = cfn.describe_stacks(StackName=stack_name)["Stacks"][0].get("Outputs", [])
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: could not read stack '{stack_name}'. Deploy it first.\n  {e}")
        sys.exit(2)
    for out in outputs:
        if out["OutputKey"] == SM_OUTPUT_KEY:
            return out["OutputValue"]
    log(f"ERROR: stack '{stack_name}' has no output '{SM_OUTPUT_KEY}'.")
    sys.exit(2)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the harness at a given concurrency.")
    ap.add_argument("--concurrency", type=int, default=50)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--state-machine-arn", default=None)
    ap.add_argument("--stack-name", default=DEFAULT_STACK)
    ap.add_argument("--region", default=os.environ.get("AWS_REGION") or None)
    ap.add_argument("--no-wait", action="store_true", help="start and exit without polling")
    ap.add_argument("--poll-interval", type=float, default=3.0)
    args = ap.parse_args()

    run_id = args.run_id or f"run-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-c{args.concurrency}"
    sm_arn = resolve_state_machine(args.stack_name, args.region, args.state_machine_arn)

    sfn = boto3.client("stepfunctions", region_name=args.region)
    execution_input = {"run_id": run_id, "concurrency": args.concurrency}
    log(f"Starting execution: run_id={run_id} concurrency={args.concurrency}")
    start_resp = sfn.start_execution(
        stateMachineArn=sm_arn,
        name=run_id,
        input=json.dumps(execution_input),
    )
    exec_arn = start_resp["executionArn"]
    log(f"Execution ARN: {exec_arn}")

    if args.no_wait:
        print(json.dumps({"run_id": run_id, "execution_arn": exec_arn, "status": "RUNNING"}))
        return

    # Poll to completion.
    t0 = time.time()
    status = "RUNNING"
    while status not in TERMINAL:
        time.sleep(args.poll_interval)
        desc = sfn.describe_execution(executionArn=exec_arn)
        status = desc["status"]
        log(f"  [{time.time() - t0:6.1f}s] {status}")

    # Wall-clock from the service's own start/stop timestamps (authoritative).
    start_date = desc.get("startDate")
    stop_date = desc.get("stopDate")
    wall_clock_s = (stop_date - start_date).total_seconds() if start_date and stop_date else None

    summary = {
        "run_id": run_id,
        "execution_arn": exec_arn,
        "concurrency": args.concurrency,
        "status": status,
        "wall_clock_s": round(wall_clock_s, 2) if wall_clock_s is not None else None,
    }
    log(f"Done: status={status} wall_clock={summary['wall_clock_s']}s")

    # Aggregate into a metrics record (Definition of Done: `run` writes metrics).
    if status == "SUCCEEDED":
        try:
            import aggregate  # same scripts/ dir

            metrics = aggregate.compute_metrics(run_id, args.stack_name, args.region)
            metrics["concurrency"] = args.concurrency
            aggregate.write_metrics(metrics, args.stack_name, args.region)
            summary["metrics"] = metrics
        except Exception as e:  # noqa: BLE001 — don't fail the run over aggregation
            log(f"WARNING: metrics aggregation failed: {e}")

    print(json.dumps(summary))
    if status != "SUCCEEDED":
        sys.exit(1)


if __name__ == "__main__":
    main()
