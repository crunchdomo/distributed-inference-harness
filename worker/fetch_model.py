"""Build-time: download the ONNX model + tokenizer into the image.

Pulls a pre-exported ONNX copy of
distilbert-base-uncased-finetuned-sst-2-english (same weights, ONNX format) so
the runtime image needs neither PyTorch nor Optimum. Files land in MODEL_DIR and
are baked into the container.
"""
import os
import urllib.request

REPO = os.environ.get(
    "MODEL_REPO",
    "https://huggingface.co/Xenova/distilbert-base-uncased-finetuned-sst-2-english/resolve/main",
)
MODEL_DIR = os.environ.get("MODEL_DIR", "/opt/model")

FILES = {
    "model.onnx": "/onnx/model.onnx",
    "tokenizer.json": "/tokenizer.json",
    "config.json": "/config.json",
}

os.makedirs(MODEL_DIR, exist_ok=True)
for local_name, remote_path in FILES.items():
    url = REPO + remote_path
    dest = os.path.join(MODEL_DIR, local_name)
    print(f"fetching {url} -> {dest}", flush=True)
    urllib.request.urlretrieve(url, dest)
    size = os.path.getsize(dest)
    if size == 0:
        raise SystemExit(f"downloaded {local_name} is empty")
    print(f"  ok ({size} bytes)", flush=True)
