FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 DATA_DIR=/data
RUN useradd --system --uid 10001 --user-group --no-create-home app && install -d -o app -g app /data
COPY requirements.lock ./
RUN python -m pip install --only-binary :all: --require-hashes -r requirements.lock && python -m pip check
# Create the folder first. ADD would give it the mode of the file.
RUN mkdir models
# Default detector, Apache-2.0. Keep the address and digest in step with app/vision/registry.py.
ADD --chmod=644 --checksum=sha256:427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7 \
  https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx models/yolox_tiny.onnx
COPY app ./app
COPY knowledge ./knowledge
USER app
RUN python -c "import av, cv2, onnxruntime, app.main"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/ready', timeout=3).close()"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
