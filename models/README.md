# ONNX model weights

This directory holds model files at runtime. Model weights are **not source code** and are
excluded from the delivered ZIP. Download them from the upstream projects before starting the
API. Both upstream model repositories publish the weights under Apache-2.0; review the upstream
license files and your organization's policy before production use.

| File | Upstream source | SHA-256 | Approx. size |
| --- | --- | --- | --- |
| `face_detection_yunet_2023mar.onnx` | [OpenCV Zoo YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` | 256 KB |
| `arcfaceresnet100-11-int8.onnx` | [ONNX Model Zoo ArcFace](https://github.com/onnx/models/tree/main/validated/vision/body_analysis/arcface) | `c625ca68a422418c48aa84f73341337e0a92b111f327909005d1eec07c95f936` | 64 MB |

Docker Compose mounts this directory read-only into `/app/models`. You can populate it with:

```bash
docker compose --profile models run --rm model-downloader
```

or manually:

```bash
curl -fL -o models/face_detection_yunet_2023mar.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
curl -fL -o models/arcfaceresnet100-11-int8.onnx \
  https://github.com/onnx/models/raw/main/validated/vision/body_analysis/arcface/model/arcfaceresnet100-11-int8.onnx
shasum -a 256 models/*.onnx
```

Set `BIOMETRIC_REQUIRE_ONNX_MODELS=true` in production. When it is `false`, the detector falls
back to the local OpenCV Haar cascade if YuNet is missing; the recognizer still requires its ONNX
file and the API reports a degraded biometric health status when it is absent.
