"""Unit tests for QR-DECODER security hardening, bounds checking, and in-memory processing."""

import base64
import io
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

import app as qr_app
from core.decoder import MAX_IMAGE_PIXELS, ImageValidationError, QRDecoder
from core.encoder import QREncoder


@pytest.fixture()
def client():
    qr_app.app.config['TESTING'] = True
    with qr_app.app.test_client() as test_client:
        yield test_client


def test_secret_key_never_uses_placeholder_and_defaults_to_random_hex():
    generated_a = qr_app.resolve_secret_key({})
    generated_b = qr_app.resolve_secret_key({'SECRET_KEY': 'change-this-in-production'})
    assert len(generated_a) == 64
    assert len(generated_b) == 64
    assert generated_a != generated_b
    assert qr_app.app.config['SECRET_KEY'] != 'change-this-in-production'

    explicit = qr_app.resolve_secret_key({'SECRET_KEY': 'custom-strong-secret'})
    assert explicit == 'custom-strong-secret'


def test_default_bind_config_is_loopback_56678():
    host, port = qr_app.resolve_bind_config({})
    assert host == '127.0.0.1'
    assert port == 56678

    custom_host, custom_port = qr_app.resolve_bind_config({'HOST': '127.0.0.1', 'PORT': '8080'})
    assert custom_host == '127.0.0.1'
    assert custom_port == 8080


def test_security_headers_and_static_version_on_index_and_api(client):
    resp = client.get('/')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert '?v=' in html
    assert 'onclick="onEncodeClick(event)"' in html

    csp = resp.headers.get('Content-Security-Policy', '')
    assert "default-src 'self'" in csp
    assert 'https://unpkg.com' in csp
    assert 'https://cdn.jsdelivr.net' in csp
    assert "frame-ancestors 'none'" in csp
    assert resp.headers.get('X-Content-Type-Options') == 'nosniff'
    assert resp.headers.get('X-Frame-Options') == 'DENY'
    assert resp.headers.get('Referrer-Policy') == 'no-referrer'

    health = client.get('/api/health')
    assert health.status_code == 200
    assert health.headers.get('X-Content-Type-Options') == 'nosniff'
    assert health.headers.get('X-Frame-Options') == 'DENY'


@pytest.mark.parametrize(
    'payload',
    [
        {},
        {'text': ''},
        {'text': 'x' * 4097},
        {'text': 'hello', 'box_size': 0},
        {'text': 'hello', 'box_size': 41},
        {'text': 'hello', 'box_size': 100000},
        {'text': 'hello', 'box_size': True},
        {'text': 'hello', 'box_size': 'abc'},
        {'text': 'hello', 'border': -1},
        {'text': 'hello', 'border': 21},
        {'text': 'hello', 'border': False},
        {'text': 'hello', 'fill_color': 'not-a-color'},
        {'text': 'hello', 'style': 'invalid-style'},
        {'text': 'hello', 'error_correction': 'Z'},
    ],
)
def test_encode_rejects_out_of_range_or_invalid_inputs_with_400(client, payload):
    resp = client.post('/api/encode', json=payload)
    assert resp.status_code == 400
    body = resp.get_json()
    assert isinstance(body, dict) and 'error' in body


@pytest.mark.parametrize('endpoint', ['/api/encode-esim', '/api/esim'])
@pytest.mark.parametrize(
    'payload',
    [
        {},
        {'sm_dp_address': '', 'activation_code': 'ACT123'},
        {'sm_dp_address': 'rsp.example.com', 'activation_code': ''},
        {'sm_dp_address': 'rsp.example.com', 'activation_code': 'A' * 4090},
        {'sm_dp_address': 'rsp.example.com', 'activation_code': 'ACT123', 'box_size': 0},
        {'sm_dp_address': 'rsp.example.com', 'activation_code': 'ACT123', 'box_size': 41},
        {'sm_dp_address': 'rsp.example.com', 'activation_code': 'ACT123', 'box_size': True},
        {'sm_dp_address': 'rsp.example.com', 'activation_code': 'ACT123', 'border': -1},
        {'sm_dp_address': 'rsp.example.com', 'activation_code': 'ACT123', 'border': 21},
    ],
)
def test_esim_endpoints_reject_out_of_range_inputs_with_400(client, endpoint, payload):
    resp = client.post(endpoint, json=payload)
    assert resp.status_code == 400
    body = resp.get_json()
    assert isinstance(body, dict) and 'error' in body


def test_encode_and_in_memory_decode_with_non_ascii_filename_and_zero_disk_writes(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    encode_resp = client.post(
        '/api/encode',
        json={
            'text': 'https://qr.banez.de/hello',
            'box_size': 10,
            'border': 4,
            'fill_color': '112233',
            'back_color': '#ffffff',
            'style': 'square',
        },
    )
    assert encode_resp.status_code == 200
    encoded = encode_resp.get_json()
    assert encoded['success'] is True

    png_bytes = base64.b64decode(encoded['image_base64'])

    # Upload with non-ASCII filename (previously stripped to bare 'png' by secure_filename)
    upload_resp = client.post(
        '/api/decode',
        data={'file': (io.BytesIO(png_bytes), '微信图片.png')},
        content_type='multipart/form-data',
    )
    assert upload_resp.status_code == 200
    decoded = upload_resp.get_json()
    assert decoded['data'] == 'https://qr.banez.de/hello'

    # Ensure no uploads directory or temporary files were written to disk
    assert not (tmp_path / 'uploads').exists()
    assert list(tmp_path.iterdir()) == []


def test_esim_roundtrip_and_zero_singleton_ram_retention(client):
    secret_activation = 'ACT-SECRET-99887766'
    esim_resp = client.post(
        '/api/encode-esim',
        json={
            'sm_dp_address': 'rsp.truphone.com',
            'activation_code': secret_activation,
            'confirmation_code': '1234',
            'box_size': 8,
            'border': 4,
        },
    )
    assert esim_resp.status_code == 200
    esim_json = esim_resp.get_json()
    assert esim_json['esim_format'] is True

    decode_resp = client.post('/api/decode', json={'image': esim_json['image_data_url']})
    assert decode_resp.status_code == 200
    decoded_json = decode_resp.get_json()
    assert decoded_json['esim_info']['activation_code'] == secret_activation

    # Verify singletons do not retain decoded or encoded payloads in RAM
    assert not hasattr(qr_app.decoder, 'last_decoded_data')
    assert not hasattr(qr_app.decoder, 'last_decoded_type')
    assert not hasattr(qr_app.encoder, 'last_encoded_text')
    assert not hasattr(qr_app.encoder, 'last_qr_image')
    assert qr_app.decoder.__dict__ == {}
    assert qr_app.encoder.__dict__ == {}


def test_decompression_bomb_is_rejected_with_400(client):
    assert Image.MAX_IMAGE_PIXELS == 25_000_000
    assert MAX_IMAGE_PIXELS == 25_000_000

    # 5100 x 5100 = 26,010,000 pixels (> 25,000,000 limit), tiny compressed 1-bit PNG
    oversized = Image.new('1', (5100, 5100), color=1)
    buf = io.BytesIO()
    oversized.save(buf, format='PNG')
    oversized.close()
    bomb_bytes = buf.getvalue()

    resp = client.post(
        '/api/decode',
        data={'file': (io.BytesIO(bomb_bytes), 'oversized.png')},
        content_type='multipart/form-data',
    )
    assert resp.status_code == 400
    assert 'maximum allowed pixels' in resp.get_json()['error']

    decoder = QRDecoder()
    with pytest.raises(ImageValidationError):
        decoder.decode_from_bytes(bomb_bytes)


def test_encode_with_logo_works_without_singleton_state(tmp_path):
    encoder = QREncoder()
    logo_path = tmp_path / 'logo_fixture.bmp'
    logo_img = Image.new('RGB', (32, 32), color=(255, 0, 0))
    logo_img.save(logo_path, format='BMP')
    logo_img.close()

    res = encoder.encode_with_logo('https://qr.banez.de/logo', str(logo_path), box_size=10, border=4)
    assert res['success'] is True
    assert res['has_logo'] is True
    assert encoder.__dict__ == {}


def test_http_500_responses_do_not_leak_internal_exception_details(client):
    secret_detail = 'sensitive-internal-stack-token-42'

    with patch.object(qr_app.encoder, 'encode_text', side_effect=RuntimeError(secret_detail)):
        resp = client.post('/api/encode', json={'text': 'hello'})
        assert resp.status_code == 500
        body = resp.get_json()
        assert body == {'error': 'Internal server error'}
        assert secret_detail not in resp.get_data(as_text=True)

    with patch.object(qr_app.decoder, 'decode_from_base64', side_effect=RuntimeError(secret_detail)):
        resp = client.post('/api/decode', json={'image': 'Zm9v'})
        assert resp.status_code == 500
        body = resp.get_json()
        assert body == {'error': 'Internal server error'}
        assert secret_detail not in resp.get_data(as_text=True)


def test_parse_lpa_validates_format_and_length(client):
    ok = client.post(
        '/api/parse-lpa',
        json={'lpa_string': 'LPA:1$rsp.example.com$ACT-01$CONF-02$1.2.3'},
    )
    assert ok.status_code == 200
    parsed = ok.get_json()
    assert parsed['sm_dp_address'] == 'rsp.example.com'
    assert parsed['activation_code'] == 'ACT-01'
    assert parsed['confirmation_code'] == 'CONF-02'
    assert parsed['oid'] == '1.2.3'

    too_long = client.post('/api/parse-lpa', json={'lpa_string': 'LPA:1$' + ('A' * 4096)})
    assert too_long.status_code == 400

    bad_prefix = client.post('/api/parse-lpa', json={'lpa_string': 'NOTLPA:1$foo$bar'})
    assert bad_prefix.status_code == 400


def test_systemd_unit_and_requirements_hardening():
    repo_root = Path(__file__).resolve().parent.parent
    unit_text = (repo_root / 'qr-decoder.service').read_text(encoding='utf-8')
    assert 'User=qrdecoder' in unit_text
    assert 'User=root' not in unit_text
    assert '--bind 127.0.0.1:56678' in unit_text
    assert '0.0.0.0' not in unit_text
    assert 'NoNewPrivileges=true' in unit_text

    reqs = (repo_root / 'requirements.txt').read_text(encoding='utf-8')
    assert 'Flask==3.1.1' in reqs
    assert 'Werkzeug==3.1.3' in reqs
    assert 'Pillow==11.3.0' in reqs

