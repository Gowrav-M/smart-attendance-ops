import uuid
from enum import Enum

from pydantic import BaseModel, Field


class DeviceType(str, Enum):
    EDGE_LAPTOP_GATEWAY = "EDGE_LAPTOP_GATEWAY"
    ESP32_RFID_NODE = "ESP32_RFID_NODE"
    SYNTHETIC_SIMULATOR = "SYNTHETIC_SIMULATOR"


class DeviceStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DECOMMISSIONED = "DECOMMISSIONED"


class DeviceRecord(BaseModel):
    """Authoritative server-side device registration record."""

    device_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    hardware_uuid: str
    device_type: DeviceType
    status: DeviceStatus = DeviceStatus.ACTIVE
    is_simulated: bool = False
    registered_classroom_id: str | None = None
    description: str | None = None
