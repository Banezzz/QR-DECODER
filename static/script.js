// Global variables
let currentTab = 'decode';
let cameraStream = null;
let generatedQRData = null;
let currentLPAString = null;

// Tab switching
function showTab(tabName, evt) {
    const activeEvent = evt || (typeof window !== 'undefined' ? window.event : null);

    // Hide all tabs
    document.querySelectorAll('.tab-content').forEach(tab => {
        tab.classList.remove('active');
    });
    document.querySelectorAll('.tab-button').forEach(btn => {
        btn.classList.remove('active');
    });

    // Show selected tab
    document.getElementById(`${tabName}-tab`).classList.add('active');
    if (activeEvent && activeEvent.currentTarget) {
        activeEvent.currentTarget.classList.add('active');
    } else if (activeEvent && activeEvent.target) {
        activeEvent.target.classList.add('active');
    }
    currentTab = tabName;
}

// Upload method switching
function showUploadMethod(method, evt) {
    const activeEvent = evt || (typeof window !== 'undefined' ? window.event : null);

    document.querySelectorAll('.upload-method').forEach(m => {
        m.classList.remove('active');
    });
    document.querySelectorAll('.method-btn').forEach(btn => {
        btn.classList.remove('active');
    });

    document.getElementById(`${method}-upload`).classList.add('active');
    if (activeEvent && activeEvent.currentTarget) {
        activeEvent.currentTarget.classList.add('active');
    } else if (activeEvent && activeEvent.target) {
        activeEvent.target.classList.add('active');
    }

    if (method === 'camera') {
        startCamera();
    } else {
        stopCamera();
    }
}

// File handling
function handleFileSelect(event) {
    const file = event.target.files[0];
    if (file) {
        const reader = new FileReader();
        reader.onload = function(e) {
            displayPreview(e.target.result);
        };
        reader.readAsDataURL(file);
    }
}

// Paste handling
function handlePaste(event) {
    event.preventDefault();
    const items = event.clipboardData.items;

    for (let item of items) {
        if (item.type.indexOf('image') !== -1) {
            const blob = item.getAsFile();
            const reader = new FileReader();
            reader.onload = function(e) {
                displayPreview(e.target.result);
            };
            reader.readAsDataURL(blob);
            break;
        }
    }
}

// Camera functions
async function startCamera() {
    try {
        const video = document.getElementById('camera-stream');
        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: 'environment' }
        });
        video.srcObject = cameraStream;
    } catch (err) {
        alert('Camera access denied or not available');
        console.error('Camera error:', err);
    }
}

function stopCamera() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }
}

function captureFromCamera() {
    const video = document.getElementById('camera-stream');
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0);
    const dataUrl = canvas.toDataURL('image/png');
    displayPreview(dataUrl);
}

// Display preview
function displayPreview(dataUrl) {
    const preview = document.getElementById('preview-image');
    preview.src = dataUrl;
    preview.classList.add('show');
    document.getElementById('decode-preview').style.display = 'block';
}

// Decode QR Code (using unified client/server approach)
async function decodeQR() {
    const preview = document.getElementById('preview-image');
    if (!preview.src || preview.src === window.location.href) {
        alert('Please select an image first');
        return;
    }

    try {
        // Use the unified decode function from qr-client.js
        const result = await window.QRClient.decode(preview.src);

        if (result.error) {
            alert('Error: ' + result.error);
            return;
        }

        // Display decoded text
        document.getElementById('decoded-text').value = result.data;
        document.getElementById('decode-result').classList.add('show');

        // If it's an eSIM, show additional info
        if (result.esim_info) {
            displayEsimInfo(result.esim_info);
        } else {
            document.getElementById('esim-info').classList.remove('show');
        }

    } catch (err) {
        alert('Failed to decode QR code: ' + err.message || err);
    }
}

// Display eSIM information safely without HTML string interpolation
function displayEsimInfo(esimInfo) {
    const container = document.getElementById('esim-info');
    container.replaceChildren();

    const heading = document.createElement('h4');
    heading.textContent = 'eSIM Information Detected';
    container.appendChild(heading);

    const fields = [
        ['SM-DP+ Address:', esimInfo.sm_dp_address || 'N/A'],
        ['Activation Code:', esimInfo.activation_code || 'N/A'],
        ['Confirmation Code:', esimInfo.confirmation_code || 'N/A'],
        ['OID:', esimInfo.oid || 'N/A']
    ];

    fields.forEach(([label, value]) => {
        const p = document.createElement('p');
        const strong = document.createElement('strong');
        strong.textContent = label;
        p.appendChild(strong);
        p.appendChild(document.createTextNode(' ' + value));
        container.appendChild(p);
    });

    container.classList.add('show');
}

// Encode QR Code (using unified client/server approach)
async function onEncodeClick(evt) {
    if (evt && evt.preventDefault) {
        evt.preventDefault();
    }

    const text = document.getElementById('encode-text').value.trim();
    if (!text) {
        alert('Please enter text to encode');
        return;
    }

    const options = {
        error_correction: document.getElementById('error-correction').value,
        box_size: parseInt(document.getElementById('box-size').value, 10),
        border: parseInt(document.getElementById('border').value, 10),
        fill_color: document.getElementById('fill-color').value,
        back_color: document.getElementById('back-color').value,
        style: document.getElementById('qr-style').value
    };

    try {
        // Use the unified encode function from qr-client.js
        const result = await window.QRClient.encode(text, options);

        if (result.success || result.image_data_url) {
            generatedQRData = result;
            document.getElementById('generated-qr').src = result.image_data_url;
            document.getElementById('generated-qr').classList.add('show');
            document.getElementById('encode-result').classList.add('show');
        } else {
            // If no success, try server mode
            console.log('Client mode failed, trying server mode...');
            const serverResult = await window.QRClient.encode(text, { ...options, _force_server: true });

            if (serverResult.success || serverResult.image_data_url) {
                generatedQRData = serverResult;
                document.getElementById('generated-qr').src = serverResult.image_data_url;
                document.getElementById('generated-qr').classList.add('show');
                document.getElementById('encode-result').classList.add('show');
            } else {
                alert('Failed to generate QR code. Please try again.');
            }
        }
    } catch (err) {
        console.error('Error generating QR code:', err);

        let errorMsg = 'Failed to generate QR code';
        if (err && err.message) {
            errorMsg = err.message;
        } else if (err && typeof err === 'string') {
            errorMsg = err;
        } else if (err && err.toString && err.toString() !== '[object Object]' && err.toString() !== '[object Event]') {
            errorMsg = err.toString();
        }

        alert(errorMsg);
    }
}

// Advanced options toggle
function toggleAdvanced(evt) {
    const activeEvent = evt || (typeof window !== 'undefined' ? window.event : null);
    const panel = document.getElementById('advanced-panel');
    const button = (activeEvent && (activeEvent.currentTarget || activeEvent.target)) || document.querySelector('.toggle-btn');

    if (panel.classList.contains('show')) {
        panel.classList.remove('show');
        if (button) button.textContent = 'Advanced Options ▼';
    } else {
        panel.classList.add('show');
        if (button) button.textContent = 'Advanced Options ▲';
    }
}

// eSIM functions
function showEsimMode(mode, evt) {
    const activeEvent = evt || (typeof window !== 'undefined' ? window.event : null);

    document.querySelectorAll('.esim-content').forEach(content => {
        content.classList.remove('active');
    });
    document.querySelectorAll('.mode-btn').forEach(btn => {
        btn.classList.remove('active');
    });

    document.getElementById(`esim-${mode}`).classList.add('active');
    if (activeEvent && activeEvent.currentTarget) {
        activeEvent.currentTarget.classList.add('active');
    } else if (activeEvent && activeEvent.target) {
        activeEvent.target.classList.add('active');
    }
}

// Update LPA preview
function updateLPAPreview() {
    const smDp = document.getElementById('sm-dp-address').value;
    const activation = document.getElementById('activation-code').value;
    const confirmation = document.getElementById('confirmation-code').value;
    const oid = document.getElementById('oid').value;

    if (smDp && activation) {
        let lpa = `LPA:1$${smDp}$${activation}`;
        if (confirmation) lpa += `$${confirmation}`;
        else if (oid) lpa += '$';
        if (oid) lpa += `$${oid}`;

        document.getElementById('lpa-preview').value = lpa;
        currentLPAString = lpa;
    }
}

// Add event listeners for eSIM fields
document.addEventListener('DOMContentLoaded', function() {
    ['sm-dp-address', 'activation-code', 'confirmation-code', 'oid'].forEach(id => {
        const elem = document.getElementById(id);
        if (elem) {
            elem.addEventListener('input', updateLPAPreview);
        }
    });
});

// Generate eSIM QR
async function generateEsimQR() {
    const smDp = document.getElementById('sm-dp-address').value.trim();
    const activation = document.getElementById('activation-code').value.trim();

    if (!smDp || !activation) {
        alert('Please fill in required fields (SM-DP+ Address and Activation Code)');
        return;
    }

    const params = {
        sm_dp_address: smDp,
        activation_code: activation,
        confirmation_code: document.getElementById('confirmation-code').value.trim(),
        oid: document.getElementById('oid').value.trim(),
        error_correction: 'M',
        box_size: 10,
        border: 4,
        style: 'square'
    };

    try {
        const response = await fetch('/api/encode-esim', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(params)
        });

        const result = await response.json();

        if (result.success) {
            document.getElementById('esim-qr-image').src = result.image_data_url;
            document.getElementById('esim-qr-image').classList.add('show');
            document.getElementById('esim-qr-result').classList.add('show');
            generatedQRData = result;
        } else {
            alert('Failed to generate eSIM QR: ' + result.error);
        }
    } catch (err) {
        alert('Error generating eSIM QR: ' + err);
    }
}

// Parse LPA string
async function parseLPA() {
    const lpaString = document.getElementById('lpa-input').value.trim();

    if (!lpaString) {
        alert('Please enter an LPA string');
        return;
    }

    try {
        const response = await fetch('/api/parse-lpa', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ lpa_string: lpaString })
        });

        const result = await response.json();

        if (result.error) {
            alert('Error: ' + result.error);
            return;
        }

        // Display parsed data
        document.getElementById('parse-version').textContent = result.version || 'N/A';
        document.getElementById('parse-sm-dp').textContent = result.sm_dp_address || 'N/A';
        document.getElementById('parse-activation').textContent = result.activation_code || 'N/A';
        document.getElementById('parse-confirmation').textContent = result.confirmation_code || 'N/A';
        document.getElementById('parse-oid').textContent = result.oid || 'N/A';

        document.getElementById('lpa-parse-result').style.display = 'block';

    } catch (err) {
        alert('Failed to parse LPA: ' + err);
    }
}

// Utility functions
function copyToClipboard(elementId) {
    const element = document.getElementById(elementId);
    element.select();
    document.execCommand('copy');
    alert('Copied to clipboard!');
}

function copyLPA() {
    if (currentLPAString) {
        navigator.clipboard.writeText(currentLPAString).then(() => {
            alert('LPA string copied to clipboard!');
        });
    }
}

function downloadQR() {
    if (generatedQRData) {
        downloadImage(generatedQRData.image_data_url, 'qrcode.png');
    }
}

function downloadEsimQR() {
    if (generatedQRData) {
        downloadImage(generatedQRData.image_data_url, 'esim-qr.png');
    }
}

function downloadImage(dataUrl, filename) {
    const link = document.createElement('a');
    link.href = dataUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

async function copyQRImage() {
    if (generatedQRData) {
        try {
            const img = document.getElementById('generated-qr');
            const canvas = document.createElement('canvas');
            canvas.width = img.naturalWidth;
            canvas.height = img.naturalHeight;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0);

            canvas.toBlob(async (blob) => {
                const item = new ClipboardItem({ 'image/png': blob });
                await navigator.clipboard.write([item]);
                alert('QR code image copied to clipboard!');
            });
        } catch (err) {
            alert('Failed to copy image: ' + err);
        }
    }
}

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
    stopCamera();
});

// Backwards-compatibility: keep old global name if referenced by cached HTML
window.encodeQR = onEncodeClick;