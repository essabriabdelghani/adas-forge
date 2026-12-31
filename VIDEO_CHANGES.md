# ADAS-Forge: Video replay (real footage)

> Historical note for an early zip delivery. See the [README](README.md) for current instructions.

Extract over your `adas-forge` project (steps 5-8 and the UI redesign must already be applied), accept replacing files.

1) Backend dependencies (new: opencv, onnxruntime, numpy, python-multipart):
   cd backend && pip install -r requirements.txt
   (Docker: docker compose up -d --build)
2) Restart the backend, open the app, go to "Video replay".
3) The first analysis downloads the detection model (20 MB) into data/models/yolox_tiny.onnx.
   Offline? Download it yourself and save it under that name:
   https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx

Free clips: https://mixkit.co/free-stock-video/highway/  (use the download button on a clip page)
