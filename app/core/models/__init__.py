"""Domain and Event Models."""

from app.core.models.device import DeviceRecord, DeviceStatus, DeviceType
from app.core.models.events import (
    AttendanceFinalStatus,
    BarcodeScanPayload,
    BaseEdgeTelemetryEvent,
    FaceInferencePayload,
    LivenessOutcome,
    RFIDRawScanPayload,
    ServerIngestionResult,
    VerificationChannel,
)

__all__ = [
    "AttendanceFinalStatus",
    "BarcodeScanPayload",
    "BaseEdgeTelemetryEvent",
    "DeviceRecord",
    "DeviceStatus",
    "DeviceType",
    "FaceInferencePayload",
    "LivenessOutcome",
    "RFIDRawScanPayload",
    "ServerIngestionResult",
    "VerificationChannel",
]
