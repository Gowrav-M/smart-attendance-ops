"""Hardware and Provider Abstraction Interfaces."""

from app.core.interfaces.barcode import BarcodeReader
from app.core.interfaces.camera import CameraSource, FrameMetadata
from app.core.interfaces.face import FaceInferenceResult, FaceRecognitionProvider
from app.core.interfaces.gateway import ClassroomGateway
from app.core.interfaces.notification import NotificationProvider
from app.core.interfaces.rfid import RFIDReader

__all__ = [
    "BarcodeReader",
    "CameraSource",
    "ClassroomGateway",
    "FaceInferenceResult",
    "FaceRecognitionProvider",
    "FrameMetadata",
    "NotificationProvider",
    "RFIDReader",
]
