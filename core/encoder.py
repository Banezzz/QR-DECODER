"""
QR Code Encoder Module
Handles encoding of text and eSIM LPA data into QR codes with bounded inputs
and zero singleton retention of sensitive payloads.
"""

import base64
import io
from typing import Any, Dict, Optional, Tuple

import qrcode
from PIL import Image
from qrcode.exceptions import DataOverflowError
from qrcode.image.styledpil import StyledPilImage
from qrcode.image.styles.colormasks import SolidFillColorMask
from qrcode.image.styles.moduledrawers import (
    CircleModuleDrawer,
    GappedSquareModuleDrawer,
    RoundedModuleDrawer,
    SquareModuleDrawer,
)

MAX_TEXT_LENGTH = 4096
MIN_BOX_SIZE = 1
MAX_BOX_SIZE = 40
MIN_BORDER = 0
MAX_BORDER = 20
MAX_IMAGE_PIXELS = 25_000_000

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

ALLOWED_ERROR_LEVELS = {
    'L': qrcode.constants.ERROR_CORRECT_L,
    'M': qrcode.constants.ERROR_CORRECT_M,
    'Q': qrcode.constants.ERROR_CORRECT_Q,
    'H': qrcode.constants.ERROR_CORRECT_H,
}

ALLOWED_STYLES = {'square', 'rounded', 'circle', 'gapped'}


class QREncoder:
    """Stateless QR code encoder with strict input bounds."""

    def __init__(self) -> None:
        pass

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

    @staticmethod
    def _validate_int_range(value: Any, field_name: str, min_val: int, max_val: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f'{field_name} must be an integer between {min_val} and {max_val}')
        if value < min_val or value > max_val:
            raise ValueError(f'{field_name} must be between {min_val} and {max_val}')
        return value

    def encode_text(
        self,
        text: str,
        error_correction: str = 'M',
        box_size: int = 10,
        border: int = 4,
        fill_color: Any = 'black',
        back_color: Any = 'white',
        style: str = 'square',
    ) -> Dict[str, Any]:
        """
        Encode text into a QR code PNG (returned as base64 and data URL).

        Raises ValueError when parameters are invalid or exceed safe bounds.
        """
        if not isinstance(text, str) or not text:
            raise ValueError('No text provided')
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError(f'Text length must not exceed {MAX_TEXT_LENGTH} characters')

        validated_box_size = self._validate_int_range(
            box_size, 'box_size', MIN_BOX_SIZE, MAX_BOX_SIZE
        )
        validated_border = self._validate_int_range(
            border, 'border', MIN_BORDER, MAX_BORDER
        )

        if not isinstance(error_correction, str):
            raise ValueError('error_correction must be one of L, M, Q, or H')
        ec_key = error_correction.strip().upper()
        if ec_key not in ALLOWED_ERROR_LEVELS:
            raise ValueError('error_correction must be one of L, M, Q, or H')

        if not isinstance(style, str):
            raise ValueError('style must be one of square, rounded, circle, or gapped')
        style_key = style.strip().lower()
        if style_key not in ALLOWED_STYLES:
            raise ValueError('style must be one of square, rounded, circle, or gapped')

        fill_rgb = self._normalize_color(fill_color)
        back_rgb = self._normalize_color(back_color)

        qr = qrcode.QRCode(
            version=None,
            error_correction=ALLOWED_ERROR_LEVELS[ec_key],
            box_size=validated_box_size,
            border=validated_border,
        )
        qr.add_data(text)
        try:
            qr.make(fit=True)
        except (DataOverflowError, ValueError) as exc:
            raise ValueError(
                'Text exceeds maximum QR code capacity for the selected error correction level'
            ) from exc

        module_drawer = self._get_module_drawer(style_key)
        if module_drawer:
            img = qr.make_image(
                image_factory=StyledPilImage,
                module_drawer=module_drawer,
                color_mask=SolidFillColorMask(
                    front_color=fill_rgb,
                    back_color=back_rgb,
                ),
            )
        else:
            img = qr.make_image(fill_color=fill_rgb, back_color=back_rgb)

        buffered = io.BytesIO()
        try:
            img.save(buffered, format='PNG')
            img_base64 = base64.b64encode(buffered.getvalue()).decode('ascii')
        finally:
            buffered.close()
            if hasattr(img, 'close'):
                img.close()

        result: Dict[str, Any] = {
            'success': True,
            'text': text,
            'image_base64': img_base64,
            'image_data_url': f'data:image/png;base64,{img_base64}',
            'qr_version': qr.version,
            'modules_count': len(qr.modules),
            'settings': {
                'error_correction': ec_key,
                'box_size': validated_box_size,
                'border': validated_border,
                'style': style_key,
            },
        }

        if self._is_esim_format(text):
            result['esim_detected'] = True

        return result

    @staticmethod
    def build_lpa_string(
        sm_dp_address: str,
        activation_code: str,
        confirmation_code: Optional[str] = None,
        oid: Optional[str] = None,
    ) -> str:
        """Validate eSIM fields and construct an LPA:1$... string."""
        if not isinstance(sm_dp_address, str) or not isinstance(activation_code, str):
            raise ValueError('SM-DP+ address and activation code must be strings')

        sm_dp_clean = sm_dp_address.strip()
        activation_clean = activation_code.strip()
        if not sm_dp_clean or not activation_clean:
            raise ValueError('Missing required eSIM parameters')

        if confirmation_code is not None and not isinstance(confirmation_code, str):
            raise ValueError('confirmation_code must be a string')
        if oid is not None and not isinstance(oid, str):
            raise ValueError('oid must be a string')

        conf_clean = confirmation_code.strip() if confirmation_code else ''
        oid_clean = oid.strip() if oid else ''

        lpa_parts = ['LPA:1', sm_dp_clean, activation_clean]
        if conf_clean:
            lpa_parts.append(conf_clean)
        elif oid_clean:
            lpa_parts.append('')

        if oid_clean:
            lpa_parts.append(oid_clean)

        lpa_string = '$'.join(lpa_parts)
        if len(lpa_string) > MAX_TEXT_LENGTH:
            raise ValueError(f'Text length must not exceed {MAX_TEXT_LENGTH} characters')

        return lpa_string

    def encode_esim(
        self,
        sm_dp_address: str,
        activation_code: str,
        confirmation_code: Optional[str] = None,
        oid: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Encode eSIM LPA parameters into a QR code."""
        lpa_string = self.build_lpa_string(
            sm_dp_address=sm_dp_address,
            activation_code=activation_code,
            confirmation_code=confirmation_code,
            oid=oid,
        )

        result = self.encode_text(lpa_string, **kwargs)
        result['esim_format'] = True
        result['esim_components'] = {
            'sm_dp_address': sm_dp_address.strip(),
            'activation_code': activation_code.strip(),
            'confirmation_code': confirmation_code.strip() if confirmation_code else None,
            'oid': oid.strip() if oid else None,
        }
        return result

    def encode_with_logo(
        self,
        text: str,
        logo_path: str,
        logo_size_ratio: float = 0.3,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Encode text into a QR code with an embedded center logo without singleton state."""
        if isinstance(logo_size_ratio, bool) or not isinstance(logo_size_ratio, (int, float)):
            raise ValueError('logo_size_ratio must be a number between 0.05 and 0.5')
        if logo_size_ratio <= 0 or logo_size_ratio > 0.5:
            raise ValueError('logo_size_ratio must be between 0.05 and 0.5')

        kwargs['error_correction'] = 'H'
        result = self.encode_text(text, **kwargs)

        qr_bytes = base64.b64decode(result['image_base64'])
        with Image.open(io.BytesIO(qr_bytes)) as raw_qr_img, Image.open(logo_path) as raw_logo:
            qr_img = raw_qr_img.convert('RGBA')
            qr_width, qr_height = qr_img.size
            logo_size = max(1, int(min(qr_width, qr_height) * logo_size_ratio))
            logo = raw_logo.convert('RGBA').resize((logo_size, logo_size), Image.Resampling.LANCZOS)
            logo_pos = ((qr_width - logo_size) // 2, (qr_height - logo_size) // 2)
            qr_img.paste(logo, logo_pos, logo)

            buffered = io.BytesIO()
            qr_img.convert('RGB').save(buffered, format='PNG')
            img_base64 = base64.b64encode(buffered.getvalue()).decode('ascii')

        result['image_base64'] = img_base64
        result['image_data_url'] = f'data:image/png;base64,{img_base64}'
        result['has_logo'] = True
        return result

    def _get_module_drawer(self, style: str):
        """Get module drawer based on style name."""
        styles = {
            'square': SquareModuleDrawer(),
            'rounded': RoundedModuleDrawer(),
            'circle': CircleModuleDrawer(),
            'gapped': GappedSquareModuleDrawer(),
        }
        return styles.get(style)

    def _is_esim_format(self, text: str) -> bool:
        """Check if text is in eSIM LPA format."""
        return text.startswith('LPA:')
