# Container-image Lambda worker. x86_64: on Lambda, onnxruntime's CPU detection
# reads /sys on arm64 (which Lambda doesn't expose), throwing during session
# construction; the x86_64 build uses the CPUID instruction instead and is the
# battle-tested Lambda+ONNX path. Model weights + ONNX Runtime are baked in
# (CLAUDE.md: "model weights + ONNX Runtime baked in").
FROM public.ecr.aws/lambda/python:3.12

# Python deps (cached layer — only re-runs when requirements.txt changes).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Bake in the ONNX model (a pre-exported copy of
# distilbert-base-uncased-finetuned-sst-2-english). Cached unless the fetch
# script changes.
ENV MODEL_DIR=/opt/model
COPY fetch_model.py .
RUN python fetch_model.py

COPY app.py ${LAMBDA_TASK_ROOT}/

CMD ["app.handler"]
