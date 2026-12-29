from abc import ABC, abstractmethod
from typing import Any

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore


class BarcodeReader(ABC):
    """Abstract interface for decoding 1D college ID barcodes (Code-128 / Code-39)."""

    @abstractmethod
    def decode(self, image: Any) -> tuple[str, str] | None:
        """
        Scans an image array for 1D barcodes.
        Returns: (raw_payload_string, barcode_format_string) or None if no barcode found.
        """
