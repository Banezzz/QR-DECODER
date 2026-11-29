"""
QR Code Decoder Module
Handles decoding of QR codes from in-memory bytes, base64 payloads, and files
without retaining sensitive payloads in singleton instance memory.
"""

import base64
import binascii
import io
import warnings
from typing import Any, Dict, Optional

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

try:
    from pyzbar import pyzbar
except Exception:  # pragma: no cover - optional native libzbar fallback
    pyzbar = None

MAX_IMAGE_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

ALLOWED_IMAGE_FORMATS = {'PNG', 'JPEG', 'GIF', 'BMP', 'WEBP'}


class ImageValidationError(ValueError):
    """Raised when an input image is malformed, unsupported, or exceeds safe pixel bounds."""


class QRDecoder:
    """Stateless QR code decoder with pyzbar primary and OpenCV fallback."""

    def __init__(self) -> None:
        pass

    def _validate_and_prepare_image(self, image: Image.Image) -> np.ndarray:
        """Validate image pixel bounds and convert to an RGB/grayscale uint8 numpy array."""
        width, height = image.size
        if width <= 0 or height <= 0 or (width * height) > MAX_IMAGE_PIXELS:
            raise ImageValidationError(
                f'Image dimensions exceed maximum allowed pixels ({MAX_IMAGE_PIXELS})'
            )

        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                if image.mode not in ('RGB', 'L'):
                    converted = image.convert('RGB')
                    try:
                        return np.array(converted)
                    finally:
                        converted.close()
                return np.array(image)
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise ImageValidationError(
                f'Image dimensions exceed maximum allowed pixels ({MAX_IMAGE_PIXELS})'
            ) from exc
        except (OSError, SyntaxError, ValueError) as exc:
            raise ImageValidationError('Invalid or corrupted image data') from exc

    def decode_from_image(self, image: Image.Image) -> Optional[Dict[str, Any]]:
        """
        Decode QR code from a PIL Image without retaining decoded content on self.
        """
        img_array = self._validate_and_prepare_image(image)

        if pyzbar is not None:
            decoded_objects = pyzbar.decode(img_array)
            if decoded_objects:
                obj = decoded_objects[0]
                data = obj.data.decode('utf-8', errors='replace')

                result: Dict[str, Any] = {
                    'data': data,
                    'type': obj.type,
                    'rect': {
                        'left': obj.rect.left,
                        'top': obj.rect.top,
                        'width': obj.rect.width,
                        'height': obj.rect.height,
                    },
                    'method': 'pyzbar',
                }

                if self._is_esim_data(data):
                    result['esim_info'] = self._parse_esim_data(data)

                return result

        return self._decode_with_opencv(img_array)

    def decode_from_bytes(
        self,
        image_bytes: bytes,
        validate_format: bool = True,
    ) -> Optional[Dict[str, Any]]:
        """
        Decode a QR code directly from raw image bytes in memory via io.BytesIO.
        """
        if not isinstance(image_bytes, (bytes, bytearray)) or len(image_bytes) == 0:
            raise ImageValidationError('No image data provided')

        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(image_bytes)) as image:
                    width, height = image.size
                    if width <= 0 or height <= 0 or (width * height) > MAX_IMAGE_PIXELS:
                        raise ImageValidationError(
                            f'Image dimensions exceed maximum allowed pixels ({MAX_IMAGE_PIXELS})'
                        )
                    if validate_format:
                        fmt = (image.format or '').upper()
                        if fmt not in ALLOWED_IMAGE_FORMATS:
                            raise ImageValidationError('Unsupported image format')
                    return self.decode_from_image(image)
        except ImageValidationError:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise ImageValidationError(
                f'Image dimensions exceed maximum allowed pixels ({MAX_IMAGE_PIXELS})'
            ) from exc
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
            raise ImageValidationError('Invalid or unsupported image file') from exc

    def decode_from_base64(self, base64_string: str) -> Optional[Dict[str, Any]]:
        """
        Decode QR code from a base64-encoded image string or data URL.
        """
        if not isinstance(base64_string, str) or not base64_string.strip():
            raise ImageValidationError('Invalid base64 image data')

        payload = base64_string.strip()
        if ',' in payload:
            payload = payload.split(',', 1)[1].strip()

        if not payload:
            raise ImageValidationError('Invalid base64 image data')

        try:
            image_bytes = base64.b64decode(payload, validate=True)
        except binascii.Error:
            try:
                padded = payload + ('=' * (-len(payload) % 4))
                image_bytes = base64.urlsafe_b64decode(padded)
            except (binascii.Error, ValueError) as exc:
                raise ImageValidationError('Invalid base64 image data') from exc

        return self.decode_from_bytes(image_bytes, validate_format=True)

    def decode_from_file(self, file_path: str) -> Optional[Dict[str, Any]]:
        """
        Decode QR code from an image file path by reading into memory.
        """
        try:
            with open(file_path, 'rb') as handle:
                raw_bytes = handle.read()
        except OSError as exc:
            raise ImageValidationError('Unable to read image file') from exc

        return self.decode_from_bytes(raw_bytes, validate_format=True)

    def _decode_with_opencv(self, img_array: np.ndarray) -> Optional[Dict[str, Any]]:
        """Fallback QR decoder using OpenCV."""
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array

        detector = cv2.QRCodeDetector()
        data, vertices, _ = detector.detectAndDecode(gray)

        if data:
            result: Dict[str, Any] = {
                'data': data,
                'type': 'QRCODE',
                'method': 'opencv',
            }

            if vertices is not None and len(vertices) > 0:
                pts = vertices[0]
                x_min = int(np.min(pts[:, 0]))
                y_min = int(np.min(pts[:, 1]))
                x_max = int(np.max(pts[:, 0]))
                y_max = int(np.max(pts[:, 1]))

                result['rect'] = {
                    'left': x_min,
                    'top': y_min,
                    'width': x_max - x_min,
                    'height': y_max - y_min,
                }

            if self._is_esim_data(data):
                result['esim_info'] = self._parse_esim_data(data)

            return result

        return None

    def _is_esim_data(self, data: str) -> bool:
        """Check if the decoded data is in eSIM LPA format."""
        return data.startswith('LPA:')

    def _parse_esim_data(self, data: str) -> Dict[str, str]:
        """
        Parse eSIM LPA string.

        Format: LPA:1$<SM-DP+ Address>$<Activation Code>$<Confirmation Code>$<OID>
        """
        parts = data.split('$')
        info: Dict[str, str] = {'raw': data}

        if len(parts) >= 1:
            info['version'] = parts[0].replace('LPA:', '', 1)
        if len(parts) >= 2:
            info['sm_dp_address'] = parts[1]
        if len(parts) >= 3:
            info['activation_code'] = parts[2]
        if len(parts) >= 4:
            info['confirmation_code'] = parts[3]
        if len(parts) >= 5:
            info['oid'] = parts[4]

        return info
