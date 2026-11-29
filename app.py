"""
Flask Web Server for QR Code Encoder/Decoder
Privacy-focused implementation with both client and server options
"""

import logging
import os
import secrets
from typing import Any, Dict, Optional

from flask import Flask, Response, jsonify, render_template, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from core.decoder import MAX_IMAGE_PIXELS, ImageValidationError, QRDecoder
from core.encoder import (
    MAX_BORDER,
    MAX_BOX_SIZE,
    MAX_TEXT_LENGTH,
    MIN_BORDER,
    MIN_BOX_SIZE,
    QREncoder,
)

INSECURE_SECRET_KEYS = {'', 'change-this-in-production'}
DEFAULT_HOST = '127.0.0.1'
DEFAULT_PORT = 56678

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "media-src 'self' blob: mediastream:; "
    "connect-src 'self' https://unpkg.com https://cdn.jsdelivr.net; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


def resolve_secret_key(env: Optional[Dict[str, str]] = None) -> str:
    """Return a strong configured SECRET_KEY or generate a random 256-bit hex key."""
    source = env if env is not None else os.environ
    configured = source.get('SECRET_KEY', '').strip()
    if configured not in INSECURE_SECRET_KEYS:
        return configured
    logging.getLogger(__name__).warning(
        'SECRET_KEY is unset or uses an insecure placeholder; using an ephemeral random key'
    )
    return secrets.token_hex(32)


def resolve_bind_config(env: Optional[Dict[str, str]] = None) -> tuple[str, int]:
    """Return safe bind (host, port), defaulting to loopback 127.0.0.1:56678."""
    source = env if env is not None else os.environ
    host = source.get('HOST', DEFAULT_HOST).strip() or DEFAULT_HOST
    raw_port = source.get('PORT', str(DEFAULT_PORT)).strip()
    port = int(raw_port)
    if port < 1 or port > 65535:
        raise ValueError('PORT must be between 1 and 65535')
    return host, port


app = Flask(__name__)
app.config['SECRET_KEY'] = resolve_secret_key()
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload payload

# Privacy mode - can be set via environment variable ('client', 'server', or 'hybrid')
PRIVACY_MODE = os.environ.get('PRIVACY_MODE', 'hybrid').lower()

# Static assets cache buster (increase this value to invalidate browser cache)
STATIC_VERSION = os.environ.get('STATIC_VERSION', '2')

# Initialize stateless encoder and decoder only if server mode is enabled
if PRIVACY_MODE in ['server', 'hybrid']:
    decoder = QRDecoder()
    encoder = QREncoder()

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}

if not app.debug:
    werkzeug_log = logging.getLogger('werkzeug')
    werkzeug_log.setLevel(logging.ERROR)


def allowed_file(filename: str) -> bool:
    """Check if filename carries an allowed image extension (preserving non-ASCII names)."""
    return (
        isinstance(filename, str)
        and '.' in filename
        and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def _parse_int_param(
    raw_value: Any,
    field_name: str,
    default: int,
    min_val: int,
    max_val: int,
) -> int:
    """Parse and bound an integer request parameter, rejecting booleans and floats."""
    if raw_value is None:
        return default
    if isinstance(raw_value, bool):
        raise ValueError(f'{field_name} must be an integer between {min_val} and {max_val}')
    if isinstance(raw_value, int):
        parsed = raw_value
    elif isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped or not stripped.lstrip('+-').isdigit():
            raise ValueError(f'{field_name} must be an integer between {min_val} and {max_val}')
        parsed = int(stripped, 10)
    else:
        raise ValueError(f'{field_name} must be an integer between {min_val} and {max_val}')

    if parsed < min_val or parsed > max_val:
        raise ValueError(f'{field_name} must be between {min_val} and {max_val}')
    return parsed


@app.after_request
def apply_security_headers(response: Response) -> Response:
    """Attach baseline security headers to all HTTP responses."""
    response.headers.setdefault('Content-Security-Policy', CONTENT_SECURITY_POLICY)
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'DENY')
    response.headers.setdefault('Referrer-Policy', 'no-referrer')
    return response


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(_exc: RequestEntityTooLarge):
    return jsonify({'error': 'Uploaded file exceeds maximum allowed size'}), 413


@app.errorhandler(500)
def handle_internal_error(_exc: Exception):
    return jsonify({'error': 'Internal server error'}), 500


@app.route('/')
def index():
    """Main page with encode/decode interface."""
    return render_template('index.html', privacy_mode=PRIVACY_MODE, static_ver=STATIC_VERSION)


@app.route('/api/privacy-info')
def privacy_info():
    """Return privacy mode information."""
    return jsonify({
        'mode': PRIVACY_MODE,
        'client_only': PRIVACY_MODE == 'client',
        'server_available': PRIVACY_MODE in ['server', 'hybrid'],
        'max_image_pixels': MAX_IMAGE_PIXELS,
        'description': {
            'client': 'All processing happens in your browser. No data is sent to the server.',
            'server': 'Processing happens on the server. Use only in trusted environments.',
            'hybrid': 'Choose between client-side (private) or server-side (faster) processing.',
        }.get(PRIVACY_MODE, 'Unknown mode'),
    })


if PRIVACY_MODE in ['server', 'hybrid']:

    @app.route('/api/decode', methods=['POST'])
    def decode_qr():
        """API endpoint for decoding QR codes directly in memory."""
        try:
            if 'file' in request.files:
                uploaded = request.files['file']
                if not uploaded or not uploaded.filename or not allowed_file(uploaded.filename):
                    return jsonify({'error': 'Invalid file type'}), 400

                raw_bytes = uploaded.stream.read()
                result = decoder.decode_from_bytes(raw_bytes, validate_format=True)
                if result:
                    return jsonify(result)
                return jsonify({'error': 'No QR code found in image'}), 400

            data = request.get_json(silent=True) if request.is_json else None
            if isinstance(data, dict) and 'image' in data:
                result = decoder.decode_from_base64(data['image'])
                if result:
                    return jsonify(result)
                return jsonify({'error': 'No QR code found in image'}), 400

            return jsonify({'error': 'No image data provided'}), 400

        except RequestEntityTooLarge:
            return jsonify({'error': 'Uploaded file exceeds maximum allowed size'}), 413
        except (ImageValidationError, ValueError) as exc:
            return jsonify({'error': str(exc)}), 400
        except HTTPException:
            raise
        except Exception:
            app.logger.exception('Unhandled exception in /api/decode')
            return jsonify({'error': 'Internal server error'}), 500

    @app.route('/api/encode', methods=['POST'])
    def encode_qr():
        """API endpoint for encoding QR codes with strict size and length limits."""
        try:
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or 'text' not in data:
                return jsonify({'error': 'No text provided'}), 400

            text = data.get('text')
            if not isinstance(text, str) or not text:
                return jsonify({'error': 'No text provided'}), 400
            if len(text) > MAX_TEXT_LENGTH:
                return jsonify({'error': f'Text length must not exceed {MAX_TEXT_LENGTH} characters'}), 400

            box_size = _parse_int_param(
                data.get('box_size'), 'box_size', 10, MIN_BOX_SIZE, MAX_BOX_SIZE
            )
            border = _parse_int_param(
                data.get('border'), 'border', 4, MIN_BORDER, MAX_BORDER
            )

            result = encoder.encode_text(
                text=text,
                error_correction=data.get('error_correction', 'M'),
                box_size=box_size,
                border=border,
                fill_color=data.get('fill_color', 'black'),
                back_color=data.get('back_color', 'white'),
                style=data.get('style', 'square'),
            )
            return jsonify(result)

        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
        except HTTPException:
            raise
        except Exception:
            app.logger.exception('Unhandled exception in /api/encode')
            return jsonify({'error': 'Internal server error'}), 500

    @app.route('/api/encode-esim', methods=['POST'])
    @app.route('/api/esim', methods=['POST'])
    def encode_esim():
        """API endpoint for encoding eSIM QR codes with strict size and length limits."""
        try:
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or not data:
                return jsonify({'error': 'No data provided'}), 400

            sm_dp_address = data.get('sm_dp_address')
            activation_code = data.get('activation_code')
            if (
                not isinstance(sm_dp_address, str)
                or not isinstance(activation_code, str)
                or not sm_dp_address.strip()
                or not activation_code.strip()
            ):
                return jsonify({'error': 'Missing required eSIM parameters'}), 400

            confirmation_code = data.get('confirmation_code')
            oid = data.get('oid')
            if confirmation_code is not None and not isinstance(confirmation_code, str):
                return jsonify({'error': 'confirmation_code must be a string'}), 400
            if oid is not None and not isinstance(oid, str):
                return jsonify({'error': 'oid must be a string'}), 400

            box_size = _parse_int_param(
                data.get('box_size'), 'box_size', 10, MIN_BOX_SIZE, MAX_BOX_SIZE
            )
            border = _parse_int_param(
                data.get('border'), 'border', 4, MIN_BORDER, MAX_BORDER
            )

            result = encoder.encode_esim(
                sm_dp_address=sm_dp_address,
                activation_code=activation_code,
                confirmation_code=confirmation_code,
                oid=oid,
                error_correction=data.get('error_correction', 'M'),
                box_size=box_size,
                border=border,
                fill_color=data.get('fill_color', 'black'),
                back_color=data.get('back_color', 'white'),
                style=data.get('style', 'square'),
            )
            return jsonify(result)

        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
        except HTTPException:
            raise
        except Exception:
            app.logger.exception('Unhandled exception in /api/encode-esim')
            return jsonify({'error': 'Internal server error'}), 500


@app.route('/api/parse-lpa', methods=['POST'])
def parse_lpa():
    """Parse LPA string without generating a QR code."""
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Invalid request payload'}), 400

        lpa_string = data.get('lpa_string', '')
        if not isinstance(lpa_string, str) or not lpa_string:
            return jsonify({'error': 'Invalid LPA format'}), 400
        if len(lpa_string) > MAX_TEXT_LENGTH:
            return jsonify({'error': f'LPA string length must not exceed {MAX_TEXT_LENGTH} characters'}), 400
        if not lpa_string.startswith('LPA:'):
            return jsonify({'error': 'Invalid LPA format'}), 400

        parts = lpa_string.split('$')
        result = {
            'raw': lpa_string,
            'version': parts[0].replace('LPA:', '', 1) if len(parts) > 0 else '',
            'sm_dp_address': parts[1] if len(parts) > 1 else '',
            'activation_code': parts[2] if len(parts) > 2 else '',
            'confirmation_code': parts[3] if len(parts) > 3 else '',
            'oid': parts[4] if len(parts) > 4 else '',
        }
        return jsonify(result)

    except HTTPException:
        raise
    except Exception:
        app.logger.exception('Unhandled exception in /api/parse-lpa')
        return jsonify({'error': 'Internal server error'}), 500


@app.route('/api/health')
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'service': 'QR Code Encoder/Decoder',
        'privacy_mode': PRIVACY_MODE,
    })


if __name__ == '__main__':
    is_production = os.environ.get('FLASK_ENV') == 'production'
    debug_enabled = (
        not is_production
        and os.environ.get('FLASK_DEBUG', '').strip().lower() in {'1', 'true', 'yes'}
    )
    bind_host, bind_port = resolve_bind_config()

    if hasattr(os, 'geteuid') and os.geteuid() == 0:
        logging.getLogger(__name__).warning(
            'Running as root is discouraged; run QR-DECODER under a dedicated non-root user'
        )

    print('=' * 50)
    print(f"Running in {'PRODUCTION' if is_production else 'DEVELOPMENT'} mode on {bind_host}:{bind_port}")
    print(f'Privacy mode: {PRIVACY_MODE}')
    print('=' * 50)
    app.run(
        debug=debug_enabled,
        host=bind_host,
        port=bind_port,
    )
