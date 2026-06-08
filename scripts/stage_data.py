#!/usr/bin/env python3
"""Stage a sentiment dataset into S3 as sharded JSONL (BUILD_SPEC Phase 1).

Downloads SST-2 (the set distilbert-base-uncased-finetuned-sst-2-english was
trained on), takes a seeded sample, shards it into JSONL files of N records, and
uploads them to s3://<bucket>/input/<dataset>/ alongside a manifest.json.

Each record is {"id", "text", "label"} where label is 0 (negative) / 1
(positive). The sample is deterministic (fixed seed) so total work is held
constant across concurrency levels (a CLAUDE.md constraint).

Usage:
    python scripts/stage_data.py [--sample 50000] [--shard-size 500]
                                 [--dataset sst2] [--bucket NAME]
                                 [--stack-name InferenceHarnessStack]
                                 [--seed 42] [--region eu-west-1]
"""
from __future__ import annotations

import argparse
import io
import json
import os
import random
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import boto3

SST2_URL = "https://dl.fbaipublicfiles.com/glue/data/SST-2.zip"
CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", ".data")
DEFAULT_STACK = "InferenceHarnessStack"
BUCKET_OUTPUT_KEY = "BucketName"


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def resolve_bucket(stack_name: str, region: str | None, explicit: str | None) -> str:
    """Use --bucket if given, else read the CfnOutput from the deployed stack."""
    if explicit:
        return explicit
    cfn = boto3.client("cloudformation", region_name=region)
    try:
        stacks = cfn.describe_stacks(StackName=stack_name)["Stacks"]
    except Exception as e:  # noqa: BLE001
        log(
            f"ERROR: could not read stack '{stack_name}'. Deploy it first "
            f"(`npm run deploy`) or pass --bucket.\n  {e}"
        )
        sys.exit(2)
    for out in stacks[0].get("Outputs", []):
        if out["OutputKey"] == BUCKET_OUTPUT_KEY:
            return out["OutputValue"]
    log(f"ERROR: stack '{stack_name}' has no output '{BUCKET_OUTPUT_KEY}'.")
    sys.exit(2)


def download_sst2() -> bytes:
    """Return the raw bytes of SST-2 train.tsv, caching the zip locally."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    zip_path = os.path.join(CACHE_DIR, "SST-2.zip")
    if not os.path.exists(zip_path):
        log(f"Downloading SST-2 from {SST2_URL} ...")
        try:
            urllib.request.urlretrieve(SST2_URL, zip_path)
        except Exception as e:  # noqa: BLE001
            log(
                "ERROR: download failed. Check connectivity, or place SST-2.zip "
                f"manually at {zip_path}.\n  {e}"
            )
            sys.exit(1)
    else:
        log(f"Using cached {zip_path}")
    with zipfile.ZipFile(zip_path) as zf:
        with zf.open("SST-2/train.tsv") as f:
            return f.read()


def parse_records(tsv_bytes: bytes) -> list[dict]:
    """Parse SST-2 train.tsv ('sentence\\tlabel' with a header) into records."""
    records: list[dict] = []
    lines = io.StringIO(tsv_bytes.decode("utf-8")).read().splitlines()
    header = lines[0].split("\t")
    assert header[:2] == ["sentence", "label"], f"unexpected header: {header}"
    for line in lines[1:]:
        if not line.strip():
            continue
        sentence, label = line.rsplit("\t", 1)
        records.append({"text": sentence.strip(), "label": int(label)})
    return records


def shard(records: list[dict], shard_size: int) -> list[list[dict]]:
    return [records[i : i + shard_size] for i in range(0, len(records), shard_size)]


def main() -> None:
    ap = argparse.ArgumentParser(description="Stage sharded JSONL into S3.")
    ap.add_argument("--sample", type=int, default=50_000)
    ap.add_argument("--shard-size", type=int, default=500)
    ap.add_argument("--dataset", default="sst2")
    ap.add_argument("--bucket", default=None)
    ap.add_argument("--stack-name", default=DEFAULT_STACK)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--region", default=os.environ.get("AWS_REGION") or None)
    args = ap.parse_args()

    bucket = resolve_bucket(args.stack_name, args.region, args.bucket)
    log(f"Target bucket: {bucket}")

    records = parse_records(download_sst2())
    log(f"Loaded {len(records)} SST-2 records")

    rng = random.Random(args.seed)
    rng.shuffle(records)
    n = min(args.sample, len(records))
    sampled = records[:n]
    # Assign stable ids after sampling so re-runs with the same seed match.
    for i, r in enumerate(sampled):
        r["id"] = f"{args.dataset}-{i:06d}"
    # Reorder keys -> {id, text, label}
    sampled = [{"id": r["id"], "text": r["text"], "label": r["label"]} for r in sampled]

    shards = shard(sampled, args.shard_size)
    prefix = f"input/{args.dataset}"
    log(f"Sharding {n} records into {len(shards)} shards of <= {args.shard_size}")

    s3 = boto3.client("s3", region_name=args.region)

    def put_shard(idx: int, recs: list[dict]) -> str:
        key = f"{prefix}/shard-{idx:05d}.jsonl"
        body = "\n".join(json.dumps(r) for r in recs).encode("utf-8")
        s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/x-ndjson")
        return key

    shard_keys: list[str] = [""] * len(shards)
    with ThreadPoolExecutor(max_workers=16) as pool:
        futs = {pool.submit(put_shard, i, recs): i for i, recs in enumerate(shards)}
        done = 0
        for fut in as_completed(futs):
            i = futs[fut]
            shard_keys[i] = fut.result()
            done += 1
            if done % 20 == 0 or done == len(shards):
                log(f"  uploaded {done}/{len(shards)} shards")

    manifest = {
        "dataset": args.dataset,
        "source": "SST-2",
        "seed": args.seed,
        "total_records": n,
        "shard_size": args.shard_size,
        "num_shards": len(shards),
        "prefix": prefix,
        "shards": shard_keys,
    }
    manifest_key = f"{prefix}/manifest.json"
    s3.put_object(
        Bucket=bucket,
        Key=manifest_key,
        Body=json.dumps(manifest, indent=2).encode("utf-8"),
        ContentType="application/json",
    )

    # Top-level JSON array of shard keys — the Step Functions Distributed Map
    # ItemReader (S3JsonItemReader) requires an array at the document root.
    shards_key = f"manifests/{args.dataset}.json"
    s3.put_object(
        Bucket=bucket,
        Key=shards_key,
        Body=json.dumps(shard_keys).encode("utf-8"),
        ContentType="application/json",
    )

    manifest["shards_array_key"] = shards_key
    log(f"Wrote manifest: s3://{bucket}/{manifest_key}")
    log(f"Wrote shards array: s3://{bucket}/{shards_key}")
    # stdout = machine-readable summary (one JSON line)
    print(json.dumps({"bucket": bucket, "manifest": manifest_key, **manifest}))


if __name__ == "__main__":
    main()
