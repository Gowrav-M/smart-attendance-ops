"""
ZXing-C++ Barcode Reader Service.
High-performance decoding of 1D College ID Barcodes (Code-128, Code-39, etc.).
"""

from typing import Any

import cv2
import numpy as np
import zxingcpp

from app.core.interfaces.barcode import BarcodeReader
from app.core.logging import logger


class ZXingBarcodeReader(BarcodeReader):
    """
    Production-grade 1D Barcode decoder wrapping ZXing-C++.
    Applies adaptive contrast enhancement fallback for poor camera lighting.
    """

    def __init__(self, try_rotate: bool = True, try_downscale: bool = True):
        self.try_rotate = try_rotate
        self.try_downscale = try_downscale
        self.formats = [
            zxingcpp.BarcodeFormat.Code128,
            zxingcpp.BarcodeFormat.Code39,
            zxingcpp.BarcodeFormat.QRCode,
            zxingcpp.BarcodeFormat.ITF,
            zxingcpp.BarcodeFormat.EAN13,
        ]

    def decode(self, image: Any) -> tuple[str, str] | None:
        """
        Scans a frame for 1D ID barcodes.
        Returns: (payload_string, format_name) or None.
        """
        if image is None:
            return None

        # Ensure ndarray format
        if not isinstance(image, np.ndarray):
            try:
                image = np.array(image)
            except (ValueError, TypeError) as e:
                logger.error("Failed to convert image to numpy array: %s", e)
                return None

        # 1. First attempt: Direct scan
        try:
            result = zxingcpp.read_barcode(
                image,
                formats=self.formats,
                try_rotate=self.try_rotate,
                try_downscale=self.try_downscale,
                try_invert=True,
            )
            if result and result.valid and result.text:
                return result.text.strip(), result.format.name
        except (RuntimeError, ValueError, TypeError) as e:
            logger.debug("First-pass barcode decode exception: %s", e)

        # 2. Second attempt: Grayscale + CLAHE contrast enhancement for low light
        try:
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image

            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
            enhanced = clahe.apply(gray)

            result = zxingcpp.read_barcode(
                enhanced,
                formats=self.formats,
                try_rotate=self.try_rotate,
                try_downscale=self.try_downscale,
                try_invert=True,
            )
            if result and result.valid and result.text:
                return result.text.strip(), result.format.name
        except (RuntimeError, ValueError, TypeError, cv2.error) as e:
            logger.debug("Second-pass barcode decode exception: %s", e)

        return None
