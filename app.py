"""
Flask Web Server for QR Code Encoder/Decoder
Privacy-focused implementation with both client and server options
"""

import os
import json
from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename
from core.decoder import QRDecoder
from core.encoder import QREncoder

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'change-this-in-production')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Privacy mode - can be set via environment variable
PRIVACY_MODE = os.environ.get('PRIVACY_MODE', 'hybrid').lower()  # 'client', 'server', or 'hybrid'

# Static assets cache buster (increase this value to invalidate browser cache)
STATIC_VERSION = os.environ.get('STATIC_VERSION', '2')

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize encoder and decoder only if server mode is enabled
if PRIVACY_MODE in ['server', 'hybrid']:
    decoder = QRDecoder()
    encoder = QREncoder()

# Allowed file extensions
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}

# Disable detailed logging in production
if not app.debug:
    import logging
    log = logging.getLogger('werkzeug')
    log.setLevel(logging.ERROR)


def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/')
def index():
    """Main page with encode/decode interface"""
    return render_template('index.html', privacy_mode=PRIVACY_MODE, static_ver=STATIC_VERSION)


@app.route('/api/privacy-info')
def privacy_info():
    """Return privacy mode information"""
    return jsonify({
        'mode': PRIVACY_MODE,
        'client_only': PRIVACY_MODE == 'client',
        'server_available': PRIVACY_MODE in ['server', 'hybrid'],
        'description': {
            'client': 'All processing happens in your browser. No data is sent to the server.',
            'server': 'Processing happens on the server. Use only in trusted environments.',
            'hybrid': 'Choose between client-side (private) or server-side (faster) processing.'
        }.get(PRIVACY_MODE, 'Unknown mode')
    })


# Server-side API endpoints (only available in server or hybrid mode)
if PRIVACY_MODE in ['server', 'hybrid']:

    @app.route('/api/decode', methods=['POST'])
    def decode_qr():
        """API endpoint for decoding QR codes (server-side)"""
        try:
            data = request.get_json()

            # Check if base64 image data provided
            if data and 'image' in data:
                result = decoder.decode_from_base64(data['image'])
                if result:
                    return jsonify(result)
                else:
                    return jsonify({'error': 'No QR code found in image'}), 400

            # Check if file upload
            elif 'file' in request.files:
                file = request.files['file']
                if file and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(filepath)

                    result = decoder.decode_from_file(filepath)

                    # Clean up uploaded file immediately
                    try:
                        os.remove(filepath)
                    except:
                        pass  # Continue even if deletion fails

                    if result:
                        return jsonify(result)
                    else:
                        return jsonify({'error': 'No QR code found in image'}), 400
                else:
                    return jsonify({'error': 'Invalid file type'}), 400

            return jsonify({'error': 'No image data provided'}), 400

        except Exception as e:
            return jsonify({'error': str(e)}), 500


    @app.route('/api/encode', methods=['POST'])
    def encode_qr():
        """API endpoint for encoding QR codes (server-side)"""
        try:
            data = request.get_json()

            if not data or 'text' not in data:
                return jsonify({'error': 'No text provided'}), 400

            # Extract parameters
            text = data['text']
            error_correction = data.get('error_correction', 'M')
            box_size = int(data.get('box_size', 10))
            border = int(data.get('border', 4))
            fill_color = data.get('fill_color', 'black')
            back_color = data.get('back_color', 'white')
            style = data.get('style', 'square')

            # Generate QR code
            result = encoder.encode_text(
                text=text,
                error_correction=error_correction,
                box_size=box_size,
                border=border,
                fill_color=fill_color,
                back_color=back_color,
                style=style
            )

            return jsonify(result)

        except Exception as e:
            return jsonify({'error': str(e)}), 500


    @app.route('/api/encode-esim', methods=['POST'])
    def encode_esim():
        """API endpoint for encoding eSIM QR codes (server-side)"""
        try:
            data = request.get_json()

            if not data:
                return jsonify({'error': 'No data provided'}), 400

            # Extract eSIM parameters
            sm_dp_address = data.get('sm_dp_address')
            activation_code = data.get('activation_code')

            if not sm_dp_address or not activation_code:
                return jsonify({'error': 'Missing required eSIM parameters'}), 400

            confirmation_code = data.get('confirmation_code')
            oid = data.get('oid')

            # QR code styling parameters
            qr_params = {
                'error_correction': data.get('error_correction', 'M'),
                'box_size': int(data.get('box_size', 10)),
                'border': int(data.get('border', 4)),
                'fill_color': data.get('fill_color', 'black'),
                'back_color': data.get('back_color', 'white'),
                'style': data.get('style', 'square')
            }

            # Generate eSIM QR code
            result = encoder.encode_esim(
                sm_dp_address=sm_dp_address,
                activation_code=activation_code,
                confirmation_code=confirmation_code,
                oid=oid,
                **qr_params
            )

            return jsonify(result)

        except Exception as e:
            return jsonify({'error': str(e)}), 500


@app.route('/api/parse-lpa', methods=['POST'])
def parse_lpa():
    """Parse LPA string without generating QR code"""
    try:
        data = request.get_json()
        lpa_string = data.get('lpa_string', '')

        if not lpa_string.startswith('LPA:'):
            return jsonify({'error': 'Invalid LPA format'}), 400

        parts = lpa_string.split('$')
        result = {
            'raw': lpa_string,
            'version': parts[0].replace('LPA:', '') if len(parts) > 0 else '',
            'sm_dp_address': parts[1] if len(parts) > 1 else '',
            'activation_code': parts[2] if len(parts) > 2 else '',
            'confirmation_code': parts[3] if len(parts) > 3 else '',
            'oid': parts[4] if len(parts) > 4 else ''
        }

        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/health')
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'QR Code Encoder/Decoder',
        'privacy_mode': PRIVACY_MODE
    })


if __name__ == '__main__':
    # Check if we should run in production mode
    is_production = os.environ.get('FLASK_ENV') == 'production'

    if is_production:
        print("=" * 50)
        print("Running in PRODUCTION mode")
        print(f"Privacy mode: {PRIVACY_MODE}")
        print("=" * 50)
        app.run(
            debug=False,
            host='127.0.0.1',  # Only local access by default
            port=5000
        )
    else:
        print("=" * 50)
        print("Running in DEVELOPMENT mode")
        print(f"Privacy mode: {PRIVACY_MODE}")
        print("To force client-only mode: set PRIVACY_MODE=client")
        print("=" * 50)
        app.run(
            debug=True,
            host='0.0.0.0',  # Allow network access in dev
            port=5000
        )