"""
QR Code Encoder Module
Handles encoding of text data into QR codes
"""

import io
import base64
from typing import Optional, Dict, Any, Tuple
import qrcode
from qrcode.image.styledpil import StyledPilImage
from qrcode.image.styles.moduledrawers import (
    SquareModuleDrawer,
    RoundedModuleDrawer,
    CircleModuleDrawer,
    GappedSquareModuleDrawer
)
from qrcode.image.styles.colormasks import SolidFillColorMask
from PIL import Image


class QREncoder:
    """QR Code encoder with customization options"""

    def __init__(self):
        self.last_encoded_text = None
        self.last_qr_image = None

    def _normalize_color(self, color: Any) -> Tuple[int, int, int]:
        """Normalize named, #hex, bare-hex, or RGB tuple colors into an RGB 3-tuple."""
        if isinstance(color, (tuple, list)) and len(color) == 3:
            if all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in color):
                return (color[0], color[1], color[2])
            raise ValueError('RGB color channels must be integers between 0 and 255')

        if isinstance(color, str):
            cleaned = color.strip()
            lower = cleaned.lower()
            if lower == 'black':
                return (0, 0, 0)
            if lower == 'white':
                return (255, 255, 255)
            hex_part = cleaned[1:] if cleaned.startswith('#') else cleaned
            if len(hex_part) == 6 and all(ch in '0123456789abcdefABCDEF' for ch in hex_part):
                return tuple(int(hex_part[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]

        raise ValueError('Invalid color format; expected #RRGGBB, RRGGBB, black, or white')

    def encode_text(
        self,
        text: str,
        error_correction: str = 'M',
        box_size: int = 10,
        border: int = 4,
        fill_color: str = 'black',
        back_color: str = 'white',
        style: str = 'square'
    ) -> Dict[str, Any]:
        """
        Encode text into QR code

        Args:
            text: Text to encode
            error_correction: Error correction level (L, M, Q, H)
            box_size: Size of each box in pixels
            border: Border size in boxes
            fill_color: QR code color
            back_color: Background color
            style: Module style (square, rounded, circle, gapped)

        Returns:
            Dictionary with QR code image data
        """
        try:
            fill_rgb = self._normalize_color(fill_color)
            back_rgb = self._normalize_color(back_color)

            # Map error correction levels
            error_levels = {
                'L': qrcode.constants.ERROR_CORRECT_L,
                'M': qrcode.constants.ERROR_CORRECT_M,
                'Q': qrcode.constants.ERROR_CORRECT_Q,
                'H': qrcode.constants.ERROR_CORRECT_H
            }

            # Create QR code instance
            qr = qrcode.QRCode(
                version=None,  # Auto-determine version
                error_correction=error_levels.get(error_correction, qrcode.constants.ERROR_CORRECT_M),
                box_size=box_size,
                border=border
            )

            # Add data and optimize
            qr.add_data(text)
            qr.make(fit=True)

            # Select module drawer style
            module_drawer = self._get_module_drawer(style)

            # Create styled image
            if module_drawer:
                img = qr.make_image(
                    image_factory=StyledPilImage,
                    module_drawer=module_drawer,
                    color_mask=SolidFillColorMask(
                        front_color=fill_rgb,
                        back_color=back_rgb
                    )
                )
            else:
                # Fallback to simple image
                img = qr.make_image(fill_color=fill_rgb, back_color=back_rgb)

            # Convert to base64
            buffered = io.BytesIO()
            img.save(buffered, format="PNG")
            img_base64 = base64.b64encode(buffered.getvalue()).decode()

            # Store for reference
            self.last_encoded_text = text
            self.last_qr_image = img

            result = {
                'success': True,
                'text': text,
                'image_base64': img_base64,
                'image_data_url': f'data:image/png;base64,{img_base64}',
                'qr_version': qr.version,
                'modules_count': len(qr.modules),
                'settings': {
                    'error_correction': error_correction,
                    'box_size': box_size,
                    'border': border,
                    'style': style
                }
            }

            # Add eSIM info if applicable
            if self._is_esim_format(text):
                result['esim_detected'] = True

            return result

        except Exception as e:
            return {
                'success': False,
                'error': f'Failed to encode QR code: {str(e)}'
            }

    def encode_esim(
        self,
        sm_dp_address: str,
        activation_code: str,
        confirmation_code: Optional[str] = None,
        oid: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Encode eSIM data into QR code

        Args:
            sm_dp_address: SM-DP+ server address
            activation_code: Activation code for the eSIM
            confirmation_code: Optional confirmation code
            oid: Optional OID
            **kwargs: Additional QR code generation parameters

        Returns:
            Dictionary with QR code image data
        """
        # Construct LPA string
        lpa_parts = ['LPA:1', sm_dp_address, activation_code]

        if confirmation_code:
            lpa_parts.append(confirmation_code)
        elif oid:  # Need empty confirmation code if OID is present
            lpa_parts.append('')

        if oid:
            lpa_parts.append(oid)

        lpa_string = '$'.join(lpa_parts)

        # Generate QR code with eSIM data
        result = self.encode_text(lpa_string, **kwargs)
        if result.get('success'):
            result['esim_format'] = True
            result['esim_components'] = {
                'sm_dp_address': sm_dp_address,
                'activation_code': activation_code,
                'confirmation_code': confirmation_code,
                'oid': oid
            }

        return result

    def encode_with_logo(
        self,
        text: str,
        logo_path: str,
        logo_size_ratio: float = 0.3,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Encode text into QR code with embedded logo

        Args:
            text: Text to encode
            logo_path: Path to logo image
            logo_size_ratio: Logo size relative to QR code (0-1)
            **kwargs: Additional QR code parameters

        Returns:
            Dictionary with QR code image data
        """
        try:
            # Generate base QR code with high error correction
            kwargs['error_correction'] = 'H'  # Need high correction for logo
            result = self.encode_text(text, **kwargs)

            if not result.get('success'):
                return result

            # Open QR code and logo images
            qr_img = self.last_qr_image
            logo = Image.open(logo_path)

            # Calculate logo size
            qr_width, qr_height = qr_img.size
            logo_size = int(min(qr_width, qr_height) * logo_size_ratio)

            # Resize logo
            logo = logo.resize((logo_size, logo_size), Image.Resampling.LANCZOS)

            # Paste logo in center
            logo_pos = ((qr_width - logo_size) // 2, (qr_height - logo_size) // 2)
            qr_img.paste(logo, logo_pos)

            # Convert to base64
            buffered = io.BytesIO()
            qr_img.save(buffered, format="PNG")
            img_base64 = base64.b64encode(buffered.getvalue()).decode()

            result['image_base64'] = img_base64
            result['image_data_url'] = f'data:image/png;base64,{img_base64}'
            result['has_logo'] = True

            return result

        except Exception as e:
            return {
                'success': False,
                'error': f'Failed to add logo: {str(e)}'
            }

    def _get_module_drawer(self, style: str):
        """Get module drawer based on style name"""
        styles = {
            'square': SquareModuleDrawer(),
            'rounded': RoundedModuleDrawer(),
            'circle': CircleModuleDrawer(),
            'gapped': GappedSquareModuleDrawer()
        }
        return styles.get(style)

    def _is_esim_format(self, text: str) -> bool:
        """Check if text is in eSIM LPA format"""
        return text.startswith('LPA:')