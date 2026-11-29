# QR Code Encoder/Decoder with eSIM Support

A privacy-focused QR code encoder and decoder with special support for eSIM LPA strings. Features both client-side (browser-only) and server-side processing modes for maximum flexibility and privacy protection.

## Features

### Core Functionality
- **QR Code Decoder**: Upload images, paste from clipboard, or use camera capture
- **QR Code Encoder**: Generate QR codes with customizable styles and colors
- **eSIM Helper**: Convert between eSIM QR codes and LPA format strings
- **Privacy Modes**: Choose between client-side (maximum privacy) or server-side (faster) processing

### Privacy Protection
- **Client-Side Mode**: All processing happens in your browser, no data sent to server
- **Server-Side Mode**: For trusted environments with faster processing
- **Hybrid Mode**: Choose processing mode based on your needs
- **No Data Storage**: Uploaded images are decoded strictly in memory via `io.BytesIO` without touching disk or retaining payloads in server RAM
- **No Logging**: User data is not logged or stored

## Quick Start

### Option 1: Clone and Run

```bash
# Clone the repository
git clone https://github.com/Banezzz/QR-DECODER.git
cd QR-DECODER

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py
```

Open your browser and navigate to: `http://127.0.0.1:56678`

### Option 2: Docker Deployment (Optional)

```bash
# Build Docker image
docker build -t qr-decoder .

# Run container bound to loopback
docker run -p 127.0.0.1:56678:56678 qr-decoder
```

## Installation Details

### System Requirements
- Python 3.8 or higher
- Modern web browser with JavaScript enabled

### Dependencies Installation

#### Windows
```bash
# Create and activate virtual environment
python -m venv venv
venv\Scripts\activate

# Install packages
pip install -r requirements.txt
```

Note: On Windows, the pyzbar library is included with pre-built binaries.

#### Linux
```bash
# Install system dependencies for pyzbar
sudo apt-get update
sudo apt-get install libzbar0

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install Python packages
pip install -r requirements.txt
```

#### macOS
```bash
# Install system dependencies
brew install zbar

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install Python packages
pip install -r requirements.txt
```

## Configuration

### Privacy Modes

Set the privacy mode using environment variables:

```bash
# Client-only mode (maximum privacy)
export PRIVACY_MODE=client
python app.py

# Server-only mode (faster processing)
export PRIVACY_MODE=server
python app.py

# Hybrid mode (default, user can choose)
export PRIVACY_MODE=hybrid
python app.py
```

### Production Deployment

For production deployment, run under a dedicated non-root user (`qrdecoder`) behind a reverse proxy or tunnel bound to `127.0.0.1:56678` using the included `qr-decoder.service`:

```bash
# Create non-root service account and install directory
sudo useradd --system --no-create-home --shell /usr/sbin/nologin qrdecoder
sudo mkdir -p /etc/qr-decoder
printf 'SECRET_KEY=%s\n' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')" | sudo tee /etc/qr-decoder/qr-decoder.env >/dev/null
sudo chmod 600 /etc/qr-decoder/qr-decoder.env
sudo chown root:qrdecoder /etc/qr-decoder/qr-decoder.env

# Install and enable systemd unit
sudo cp qr-decoder.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now qr-decoder
```

Environment variables:

```bash
export FLASK_ENV=production
export SECRET_KEY=your-64-char-random-hex-secret
export PRIVACY_MODE=hybrid  # Options: client, server, hybrid
export HOST=127.0.0.1
export PORT=56678
```

## Usage Guide

### Decoding QR Codes

1. Navigate to the **Decode QR** tab
2. Choose input method:
   - **Upload File**: Select or drag-drop an image file
   - **Paste Image**: Copy an image and paste with Ctrl+V
   - **Camera**: Use device camera for live scanning
3. Click **Decode QR Code**
4. View the decoded text and any eSIM information

### Encoding QR Codes

1. Navigate to the **Encode QR** tab
2. Enter text or paste LPA string
3. Customize appearance (optional):
   - Error correction level
   - Module style (square, rounded, circle, gapped)
   - Colors and size
4. Click **Generate QR Code**
5. Download or copy the generated image

### eSIM Processing

#### Generate eSIM QR Code:
1. Go to **eSIM Helper** tab
2. Enter:
   - SM-DP+ Address (e.g., `rsp.provider.com`)
   - Activation Code
   - Confirmation Code (optional)
3. Click **Generate eSIM QR**
4. View LPA string preview and QR code

#### Parse LPA String:
1. Go to **eSIM Helper** tab
2. Click **Parse LPA String**
3. Paste your LPA string (format: `LPA:1$...`)
4. View extracted components

## Privacy & Security

### Privacy Modes Explained

| Mode | Data Processing | Use Case | Privacy Level |
|------|----------------|----------|---------------|
| **Client** | Browser only | Public/untrusted networks | Maximum |
| **Server** | Server-side | Local/trusted environment | Standard |
| **Hybrid** | User choice | Flexible deployment | Configurable |

### Security Features

1. **No Data Persistence**: Files are deleted immediately after processing
2. **No User Tracking**: No analytics or user data collection
3. **Open Source**: All code is transparent and auditable
4. **HTTPS Ready**: Supports secure HTTPS deployment
5. **Local Processing Option**: Can run entirely offline

### Best Practices

- Use **client mode** when processing sensitive data (eSIM, passwords, etc.)
- Deploy with **HTTPS** in production environments
- Set strong **SECRET_KEY** for production
- Regularly update dependencies for security patches
- Consider firewall rules for server deployments

## API Reference

### REST Endpoints

| Endpoint | Method | Description | Privacy Mode Required |
|----------|--------|-------------|----------------------|
| `/` | GET | Web interface | All |
| `/api/privacy-info` | GET | Get privacy mode info | All |
| `/api/decode` | POST | Decode QR from image | Server/Hybrid |
| `/api/encode` | POST | Generate QR code | Server/Hybrid |
| `/api/encode-esim` | POST | Generate eSIM QR | Server/Hybrid |
| `/api/parse-lpa` | POST | Parse LPA string | All |
| `/api/health` | GET | Health check | All |

### Example API Usage

```python
import requests
import base64

# Encode QR Code
response = requests.post('http://127.0.0.1:56678/api/encode', json={
    'text': 'Hello World',
    'style': 'circle',
    'fill_color': '#000000',
    'back_color': '#FFFFFF'
})
qr_data = response.json()

# Decode QR Code
with open('qrcode.png', 'rb') as f:
    image_base64 = base64.b64encode(f.read()).decode()

response = requests.post('http://127.0.0.1:56678/api/decode', json={
    'image': image_base64
})
decoded = response.json()
print(decoded['data'])
```

## Project Structure

```
QR-DECODER/
├── app.py                 # Flask application (default 127.0.0.1:56678)
├── qr-decoder.service     # Hardened non-root systemd service unit
├── requirements.txt       # Python dependencies
├── pyproject.toml         # Pytest configuration
├── .gitignore             # Git ignore rules
├── README.md              # Documentation
│
├── core/                  # Core processing modules
│   ├── __init__.py
│   ├── decoder.py         # Stateless in-memory QR decoding
│   └── encoder.py         # Bounded stateless QR encoding
│
├── static/                # Frontend assets
│   ├── style.css          # Styling
│   ├── script.js          # Main JavaScript
│   └── qr-client.js       # Client-side QR processing
│
├── templates/             # HTML templates
│   └── index.html         # Main interface
│
└── tests/                 # Unit tests
    └── test_qr_decoder.py
```

## Troubleshooting

### Common Issues

**"No QR code found in image"**
- Ensure QR code is clear and well-lit
- Try different decoding mode (client/server)
- Check image format is supported

**Camera not working**
- Check browser permissions for camera access
- Ensure using HTTPS (required for camera except localhost)
- Try different browser

**Server won't start**
- Check port 56678 is not in use
- Verify all dependencies installed correctly
- Check Python version (3.10+ recommended)

**eSIM QR not working on device**
- Verify LPA string format is correct
- Check all required fields are filled
- Some devices need specific confirmation codes

### Debug Mode

To enable detailed error messages:

```bash
# Development mode with debug
python app.py

# Or explicitly set debug
export FLASK_DEBUG=1
python app.py
```

## Development

### Setting Up Development Environment

```bash
# Clone repository
git clone https://github.com/Banezzz/QR-DECODER.git
cd QR-DECODER

# Create virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
# or
source venv/bin/activate  # Linux/Mac

# Install in development mode
pip install -r requirements.txt

# Run with auto-reload
python app.py
```

### Running Tests

```bash
# Run unit tests
python -m pytest tests/

# Run with coverage
python -m pytest --cov=core tests/
```

### Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Acknowledgments

- QR code generation: [qrcode](https://pypi.org/project/qrcode/)
- QR code decoding: [pyzbar](https://pypi.org/project/pyzbar/), [OpenCV](https://opencv.org/)
- Web framework: [Flask](https://flask.palletsprojects.com/)
- Client-side QR: [qrcode.js](https://github.com/soldair/node-qrcode), [ZXing](https://github.com/zxing-js/library)

## Support

For issues, questions, or suggestions:
- Open an issue on [GitHub](https://github.com/Banezzz/QR-DECODER/issues)
- Check existing issues before creating new ones
- Provide clear reproduction steps for bugs

## Changelog

### Version 1.0.0 (2024-10)
- Initial release with QR encode/decode
- eSIM LPA format support
- Privacy-focused architecture
- Client-side processing option
- Multi-platform support

---

**Privacy Notice**: This application can be configured to process all data locally in your browser. When using client mode, no data is sent to any server. Choose the processing mode that best fits your privacy requirements.