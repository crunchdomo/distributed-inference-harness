#!/usr/bin/env python3
"""The scaling experiment (BUILD_SPEC Phase 5).

Sweeps MaxConcurrency over a list of values, running the SAME staged dataset
each time (total work held constant), collects per-run metrics into a CSV, and
plots throughput vs concurrency. Artifacts are written locally under
experiment/ and uploaded to s3://<bucket>/experiment/<timestamp>/.

    python scripts/experiment.py [--concurrencies 1,10,50,100,500]

Each level runs to completion before the next starts, so they never contend for
the concurrency pool (which would confound the measurement).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone

import boto3

# Reuse the metrics logic.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aggregate  # noqa: E402

TERMINAL = {"SUCCEEDED", "FAILED", "TIMED_OUT", "ABORTED"}
CSV_COLUMNS = [
    "concurrency",
    "status",
    "shards_processed",
    "total_records",
    "accuracy",
    "wall_clock_s",
    "throughput_rps",
    "p95_ms",
    "estimated_cost_usd",
]


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def run_one(sfn, sm_arn: str, run_id: str, concurrency: int, poll_interval: float) -> str:
    sfn.start_execution(
        stateMachineArn=sm_arn,
        name=run_id,
        input=json.dumps({"run_id": run_id, "concurrency": concurrency}),
    )
    exec_arn = sm_arn.replace(":stateMachine:", ":execution:") + ":" + run_id
    t0 = time.time()
    status = "RUNNING"
    while status not in TERMINAL:
        time.sleep(poll_interval)
        status = sfn.describe_execution(executionArn=exec_arn)["status"]
        log(f"    c={concurrency} [{time.time() - t0:6.0f}s] {status}")
    return status


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the concurrency-scaling sweep.")
    ap.add_argument("--concurrencies", default="1,10,50,100,500")
    ap.add_argument("--stack-name", default=aggregate.DEFAULT_STACK)
    ap.add_argument("--region", default=os.environ.get("AWS_REGION") or None)
    ap.add_argument("--poll-interval", type=float, default=10.0)
    args = ap.parse_args()

    concurrencies = [int(x) for x in args.concurrencies.split(",") if x.strip()]
    outs = aggregate._stack_outputs(args.stack_name, args.region)
    sm_arn = outs["StateMachineArn"]
    bucket = outs["BucketName"]

    sfn = boto3.client("stepfunctions", region_name=args.region)
    s3 = boto3.client("s3", region_name=args.region)

    batch_ts = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    rows: list[dict] = []
    log(f"Experiment {batch_ts}: sweeping concurrency {concurrencies}")

    for c in concurrencies:
        run_id = f"exp-{batch_ts}-c{c:04d}"
        log(f"== concurrency {c} (run_id={run_id}) ==")
        status = run_one(sfn, sm_arn, run_id, c, args.poll_interval)

        metrics = aggregate.compute_metrics(run_id, args.stack_name, args.region)
        metrics["concurrency"] = c
        aggregate.write_metrics(metrics, args.stack_name, args.region)

        row = {
            "concurrency": c,
            "status": metrics["status"],
            "shards_processed": metrics["shards_processed"],
            "total_records": metrics["total_records"],
            "accuracy": metrics["accuracy"],
            "wall_clock_s": metrics["wall_clock_s"],
            "throughput_rps": metrics["throughput_rps"],
            "p95_ms": metrics["per_record_latency_ms"]["p95"],
            "estimated_cost_usd": metrics["estimated_cost_usd"],
        }
        rows.append(row)
        log(
            f"   -> {status}: {row['throughput_rps']} rps, "
            f"wall {row['wall_clock_s']}s, ${row['estimated_cost_usd']}"
        )

    # --- Write CSV ---
    os.makedirs("experiment", exist_ok=True)
    csv_path = os.path.join("experiment", f"results-{batch_ts}.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    log(f"Wrote {csv_path}")

    # --- Plot throughput vs concurrency (+ cost on a second axis) ---
    png_path = os.path.join("experiment", f"throughput-{batch_ts}.png")
    _plot(rows, png_path)
    log(f"Wrote {png_path}")

    # --- Upload artifacts to S3 ---
    for p in (csv_path, png_path):
        key = f"experiment/{batch_ts}/{os.path.basename(p)}"
        ctype = "text/csv" if p.endswith(".csv") else "image/png"
        s3.upload_file(p, bucket, key, ExtraArgs={"ContentType": ctype})
        log(f"Uploaded s3://{bucket}/{key}")

    print(json.dumps({"batch": batch_ts, "csv": csv_path, "png": png_path, "rows": rows}))


def _plot(rows: list[dict], png_path: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker

    xs = [r["concurrency"] for r in rows]
    tput = [r["throughput_rps"] for r in rows]
    cost = [r["estimated_cost_usd"] for r in rows]

    fig, ax1 = plt.subplots(figsize=(8, 5))
    ax1.plot(xs, tput, "o-", color="tab:blue", linewidth=2, markersize=7, label="throughput")
    ax1.set_xlabel("MaxConcurrency (requested)")
    ax1.set_ylabel("Throughput (records/sec)", color="tab:blue")
    ax1.tick_params(axis="y", labelcolor="tab:blue")
    ax1.set_xscale("log")
    ax1.set_xticks(xs)
    ax1.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax1.grid(True, which="both", linestyle="--", alpha=0.4)

    # Ideal-linear reference anchored at the first point (shows where it breaks).
    if tput and tput[0]:
        ideal = [tput[0] * (x / xs[0]) for x in xs]
        ax1.plot(xs, ideal, ":", color="gray", alpha=0.7, label="ideal linear")

    ax2 = ax1.twinx()
    ax2.plot(xs, cost, "s--", color="tab:red", alpha=0.6, markersize=5, label="cost")
    ax2.set_ylabel("Estimated cost (USD)", color="tab:red")
    ax2.tick_params(axis="y", labelcolor="tab:red")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")
    plt.title("Throughput vs concurrency (50k SST-2 records, 100 shards)")
    fig.tight_layout()
    fig.savefig(png_path, dpi=120)


if __name__ == "__main__":
    main()
