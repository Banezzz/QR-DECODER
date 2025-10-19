"""
QR Code Decoder Module
Handles decoding of QR codes from various input formats
"""

import io
import base64
from typing import Optional, Union, Dict, Any
from PIL import Image
import cv2
import numpy as np
from pyzbar import pyzbar


class QRDecoder:
    """QR Code decoder with multiple detection methods"""

    def __init__(self):
        self.last_decoded_data = None
        self.last_decoded_type = None

    def decode_from_image(self, image: Image.Image) -> Optional[Dict[str, Any]]:
        """
        Decode QR code from PIL Image

        Args:
            image: PIL Image object

        Returns:
            Dictionary with decoded data or None if no QR code found
        """
        # Convert PIL Image to numpy array
        img_array = np.array(image)

        # Try pyzbar first (most reliable)
        decoded_objects = pyzbar.decode(img_array)

        if decoded_objects:
            obj = decoded_objects[0]
            data = obj.data.decode('utf-8')

            result = {
                'data': data,
                'type': obj.type,
                'rect': {
                    'left': obj.rect.left,
                    'top': obj.rect.top,
                    'width': obj.rect.width,
                    'height': obj.rect.height
                },
                'method': 'pyzbar'
            }

            # Check if it's an eSIM QR code
            if self._is_esim_data(data):
                result['esim_info'] = self._parse_esim_data(data)

            self.last_decoded_data = result
            return result

        # Fallback to OpenCV if pyzbar fails
        return self._decode_with_opencv(img_array)

    def decode_from_base64(self, base64_string: str) -> Optional[Dict[str, Any]]:
        """
        Decode QR code from base64 encoded image

        Args:
            base64_string: Base64 encoded image string

        Returns:
            Dictionary with decoded data or None
        """
        try:
            # Remove data URL prefix if present
            if ',' in base64_string:
                base64_string = base64_string.split(',')[1]

            image_data = base64.b64decode(base64_string)
            image = Image.open(io.BytesIO(image_data))

            return self.decode_from_image(image)
        except Exception as e:
            return {'error': f'Failed to decode base64 image: {str(e)}'}

    def decode_from_file(self, file_path: str) -> Optional[Dict[str, Any]]:
        """
        Decode QR code from image file

        Args:
            file_path: Path to image file

        Returns:
            Dictionary with decoded data or None
        """
        try:
            image = Image.open(file_path)
            return self.decode_from_image(image)
        except Exception as e:
            return {'error': f'Failed to read image file: {str(e)}'}

    def _decode_with_opencv(self, img_array: np.ndarray) -> Optional[Dict[str, Any]]:
        """
        Fallback QR decoder using OpenCV

        Args:
            img_array: Numpy array representation of image

        Returns:
            Dictionary with decoded data or None
        """
        try:
            # Convert to grayscale if needed
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array

            # Initialize QR code detector
            detector = cv2.QRCodeDetector()
            data, vertices, _ = detector.detectAndDecode(gray)

            if data:
                result = {
                    'data': data,
                    'type': 'QRCODE',
                    'method': 'opencv'
                }

                if vertices is not None and len(vertices) > 0:
                    vertices = vertices[0]
                    x_min = int(np.min(vertices[:, 0]))
                    y_min = int(np.min(vertices[:, 1]))
                    x_max = int(np.max(vertices[:, 0]))
                    y_max = int(np.max(vertices[:, 1]))

                    result['rect'] = {
                        'left': x_min,
                        'top': y_min,
                        'width': x_max - x_min,
                        'height': y_max - y_min
                    }

                # Check if it's an eSIM QR code
                if self._is_esim_data(data):
                    result['esim_info'] = self._parse_esim_data(data)

                self.last_decoded_data = result
                return result

        except Exception as e:
            return {'error': f'OpenCV decode failed: {str(e)}'}

        return None

    def _is_esim_data(self, data: str) -> bool:
        """Check if the decoded data is eSIM format"""
        return data.startswith('LPA:')

    def _parse_esim_data(self, data: str) -> Dict[str, str]:
        """
        Parse eSIM LPA string

        Format: LPA:1$<SM-DP+ Address>$<Activation Code>$<Optional Fields>
        """
        parts = data.split('$')
        info = {'raw': data}

        if len(parts) >= 1:
            info['version'] = parts[0].replace('LPA:', '')
        if len(parts) >= 2:
            info['sm_dp_address'] = parts[1]
        if len(parts) >= 3:
            info['activation_code'] = parts[2]
        if len(parts) >= 4:
            info['confirmation_code'] = parts[3]
        if len(parts) >= 5:
            info['oid'] = parts[4]

        return info