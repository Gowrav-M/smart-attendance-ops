# Pretrained Vision Models & License Audit

All models utilized by the Smart Attendance Monitoring System edge gateway are strictly open-source, commercially viable, and non-restrictive.

| Model | Purpose | Architecture | Parameters / Size | Source / Author | License | SHA-256 Checksum |
|---|---|---|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | Face Detection & 5 Landmark Localization | YuNet (CNN) | 232.5 KB | OpenCV Zoo / Shiqi Yu | **MIT License** | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `face_recognition_sface_2021dec.onnx` | 128-d Facial Feature Extraction | SFace (ResNet-like) | 36.9 MB | OpenCV Zoo / Zhong et al. | **Apache 2.0** | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |
| `MiniFASNetV2` | Presentation Attack Detection (Liveness) | MiniFASNet CNN | Lightweight MobileNet-style | Minivision AI Silent-Face-Anti-Spoofing | **Apache 2.0** | Audited Python/ONNX fallback |

## License Compliance Verification
1. **No Non-Commercial Restrictions:** No models under CC-BY-NC or research-only clauses are included.
2. **Privacy Assurance:** Facial crops are processed transiently in edge RAM. Only 128-dimensional L2-normalized mathematical embeddings (`float32[128]`) are persisted.
3. **On-Premise / Edge Execution:** Zero biometric telemetry or raw camera frames are dispatched to third-party cloud APIs.
