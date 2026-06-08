"""Lambda worker: classify one shard of text records (BUILD_SPEC Phase 2).

Contract:
  event  = {"run_id": str, "shard_key": str}   # shard_key e.g. "input/sst2/shard-00000.jsonl"
  output = results/{run_id}/{shard_id}.jsonl in the data bucket, one JSON per line:
           {"id", "prediction", "score", "label"}

Idempotent: the output key is deterministic, so a redelivery overwrites rather
than duplicates (CLAUDE.md constraint #1).

Instrumentation: emits one structured timing log line per invocation — the
scaling curve is computed from these (constraint #2). Do not weaken this.

Model-agnostic: the model dir, batch size, and max sequence length are read from
env, and class labels come from the model's config.json id2label. Swapping the
baked-in model requires no code change here.
"""
from __future__ import annotations

import json
import os
import time

import boto3
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL_DIR = os.environ.get("MODEL_DIR", "/opt/model")
BUCKET = os.environ["BUCKET_NAME"]
BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "32"))
MAX_LEN = int(os.environ.get("MAX_SEQ_LEN", "128"))

# --- Load once at module scope so warm invocations reuse it (key for throughput).
# Force-initialize the default logger before building the session. On Lambda/ARM,
# onnxruntime emits a cpuinfo warning during session construction and throws
# "Attempt to use DefaultLogger but none has been registered" if the logging
# manager hasn't been created yet. This call registers it. (3 = ERROR severity,
# which also silences the harmless cpuinfo noise.)
ort.set_default_logger_severity(3)
_session = ort.InferenceSession(
    os.path.join(MODEL_DIR, "model.onnx"),
    providers=["CPUExecutionProvider"],
)
_input_names = {i.name for i in _session.get_inputs()}

_tokenizer = Tokenizer.from_file(os.path.join(MODEL_DIR, "tokenizer.json"))
_tokenizer.enable_truncation(max_length=MAX_LEN)
_tokenizer.enable_padding()  # pad to longest in each batch

with open(os.path.join(MODEL_DIR, "config.json")) as f:
    _config = json.load(f)
# id2label keys are strings in JSON; normalize to int -> label.
_id2label = {int(k): v for k, v in _config.get("id2label", {}).items()}

_s3 = boto3.client("s3")


def _softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - logits.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _infer_batch(texts: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Return (predicted_class_ids, max_probabilities) for a batch of texts."""
    encodings = _tokenizer.encode_batch(texts)
    input_ids = np.array([e.ids for e in encodings], dtype=np.int64)
    attention_mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)

    feeds = {"input_ids": input_ids, "attention_mask": attention_mask}
    # DistilBERT has no token_type_ids; only feed inputs the model declares.
    feeds = {k: v for k, v in feeds.items() if k in _input_names}

    logits = _session.run(None, feeds)[0]
    probs = _softmax(np.asarray(logits, dtype=np.float32))
    preds = probs.argmax(axis=1)
    scores = probs.max(axis=1)
    return preds, scores


def _shard_id_from_key(shard_key: str) -> str:
    base = shard_key.rsplit("/", 1)[-1]
    return base[:-6] if base.endswith(".jsonl") else base


def handler(event, context):
    start = time.time()
    run_id = event["run_id"]
    shard_key = event["shard_key"]
    shard_id = _shard_id_from_key(shard_key)

    # Read the shard.
    obj = _s3.get_object(Bucket=BUCKET, Key=shard_key)
    lines = obj["Body"].read().decode("utf-8").splitlines()
    records = [json.loads(ln) for ln in lines if ln.strip()]
    texts = [r["text"] for r in records]

    # Batched inference.
    results = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        preds, scores = _infer_batch(batch)
        for r, pred, score in zip(records[i : i + BATCH_SIZE], preds, scores):
            results.append(
                {
                    "id": r["id"],
                    "prediction": int(pred),
                    "score": round(float(score), 6),
                    "label": r.get("label"),  # ground truth, kept for accuracy
                }
            )

    # Idempotent write to deterministic key.
    out_key = f"results/{run_id}/{shard_id}.jsonl"
    body = "".join(json.dumps(r) + "\n" for r in results).encode("utf-8")
    _s3.put_object(
        Bucket=BUCKET, Key=out_key, Body=body, ContentType="application/x-ndjson"
    )

    end = time.time()
    # Structured timing log — the scaling curve is computed from these lines.
    print(
        json.dumps(
            {
                "run_id": run_id,
                "shard_id": shard_id,
                "record_count": len(records),
                "start_ts": round(start, 3),
                "end_ts": round(end, 3),
                "duration_ms": round((end - start) * 1000, 1),
            }
        )
    )

    return {
        "run_id": run_id,
        "shard_id": shard_id,
        "record_count": len(records),
        "out_key": out_key,
        "duration_ms": round((end - start) * 1000, 1),
    }
