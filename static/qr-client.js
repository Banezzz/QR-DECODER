/**
 * Client-side QR code processing library
 * Uses browser-native APIs for privacy-focused processing
 */

// Privacy mode detection
let PRIVACY_MODE = 'hybrid';
let USE_CLIENT_PROCESSING = true;

// Check privacy mode from server
async function checkPrivacyMode() {
    try {
        const response = await fetch('/api/privacy-info');
        const data = await response.json();
        PRIVACY_MODE = data.mode;

        // Show privacy indicator
        updatePrivacyIndicator(data);

        return data;
    } catch (err) {
        console.log('Privacy info unavailable, defaulting to client mode');
        PRIVACY_MODE = 'client';
        USE_CLIENT_PROCESSING = true;
    }
}

// Update UI to show privacy status
function updatePrivacyIndicator(privacyData) {
    const indicator = document.getElementById('privacy-indicator');
    if (!indicator) return;

    if (privacyData.mode === 'client' || USE_CLIENT_PROCESSING) {
        indicator.innerHTML = `
            <span style="color: #10b981;">🔒 Client-Side Processing - Your data stays in browser</span>
        `;
    } else if (privacyData.mode === 'server') {
        indicator.innerHTML = `
            <span style="color: #f59e0b;">⚡ Server-Side Processing - Faster but less private</span>
        `;
    } else {
        indicator.innerHTML = `
            <span style="color: #3b82f6;">🔄 Hybrid Mode -
            <a href="#" onclick="toggleProcessingMode(); return false;">
                Switch to ${USE_CLIENT_PROCESSING ? 'Server' : 'Client'} Mode
            </a></span>
        `;
    }
}

// Toggle between client and server processing
function toggleProcessingMode() {
    USE_CLIENT_PROCESSING = !USE_CLIENT_PROCESSING;
    checkPrivacyMode().then(updatePrivacyIndicator);

    // Save preference
    localStorage.setItem('prefer_client_processing', USE_CLIENT_PROCESSING);

    alert(`Switched to ${USE_CLIENT_PROCESSING ? 'Client-Side' : 'Server-Side'} processing`);
}

// Initialize QR code libraries
let zxingLoaded = false;
let qrcodeLoaded = false;

// Load ZXing library for decoding
function loadZXing() {
    return new Promise((resolve, reject) => {
        if (zxingLoaded || typeof ZXing !== 'undefined') {
            zxingLoaded = true;
            resolve();
            return;
        }

        const script = document.createElement('script');
        script.src = 'https://unpkg.com/@zxing/library@latest';
        script.onload = () => {
            zxingLoaded = true;
            if (typeof ZXing === 'undefined') {
                reject(new Error('ZXing library failed to initialize'));
            } else {
                resolve();
            }
        };
        script.onerror = () => {
            reject(new Error('Failed to load ZXing library from CDN'));
        };
        document.head.appendChild(script);
    });
}

// Load QRCode library for encoding
function loadQRCode() {
    return new Promise((resolve, reject) => {
        if (qrcodeLoaded) {
            resolve();
            return;
        }

        // Check if already exists in the DOM
        if (typeof QRCode !== 'undefined') {
            qrcodeLoaded = true;
            resolve();
            return;
        }

        const script = document.createElement('script');
        script.src = 'https://cdn.jsdelivr.net/npm/qrcode@1.5.3/build/qrcode.min.js';
        script.onload = () => {
            qrcodeLoaded = true;
            if (typeof QRCode === 'undefined') {
                reject(new Error('QRCode library failed to initialize'));
            } else {
                resolve();
            }
        };
        script.onerror = () => {
            reject(new Error('Failed to load QRCode library from CDN'));
        };
        document.head.appendChild(script);
    });
}

// Client-side QR decoding
async function decodeQRClient(imageData) {
    await loadZXing();

    const codeReader = new ZXing.BrowserQRCodeReader();
    const img = new Image();

    return new Promise((resolve, reject) => {
        img.onload = async () => {
            try {
                const result = await codeReader.decodeFromImageElement(img);

                // Parse eSIM data if applicable
                let response = {
                    data: result.text,
                    type: 'QRCODE',
                    method: 'client-zxing'
                };

                if (result.text.startsWith('LPA:')) {
                    response.esim_info = parseEsimData(result.text);
                }

                resolve(response);
            } catch (err) {
                reject(new Error('No QR code found in image'));
            }
        };

        img.onerror = () => reject(new Error('Failed to load image'));
        img.src = imageData;
    });
}

// Client-side QR encoding
async function encodeQRClient(text, options = {}) {
    try {
        await loadQRCode();
    } catch (loadErr) {
        console.error('Failed to load QRCode library:', loadErr);
        throw new Error('Failed to load QR code library. Please check your internet connection.');
    }

    return new Promise((resolve, reject) => {
        if (typeof QRCode === 'undefined') {
            reject(new Error('QRCode library not available'));
            return;
        }

        const opts = {
            width: options.size || 256,
            margin: options.border || 2,
            color: {
                dark: options.fill_color || '#000000',
                light: options.back_color || '#FFFFFF'
            }
        };

        try {
            QRCode.toDataURL(text, opts, (err, url) => {
                if (err) {
                    console.error('QRCode generation error:', err);
                    reject(err);
                } else {
                    resolve({
                        success: true,
                        text: text,
                        image_data_url: url,
                        image_base64: url.split(',')[1],
                        method: 'client-qrcode'
                    });
                }
            });
        } catch (e) {
            console.error('QRCode generation failed:', e);
            reject(e);
        }
    });
}

// Parse eSIM LPA string
function parseEsimData(lpaString) {
    const parts = lpaString.split('$');
    return {
        raw: lpaString,
        version: parts[0]?.replace('LPA:', '') || '',
        sm_dp_address: parts[1] || '',
        activation_code: parts[2] || '',
        confirmation_code: parts[3] || '',
        oid: parts[4] || ''
    };
}

// Build eSIM LPA string
function buildEsimString(smDp, activation, confirmation, oid) {
    let lpa = `LPA:1$${smDp}$${activation}`;
    if (confirmation || oid) {
        lpa += `$${confirmation || ''}`;
    }
    if (oid) {
        lpa += `$${oid}`;
    }
    return lpa;
}

// Unified decode function
async function decodeQR(imageData) {
    if (USE_CLIENT_PROCESSING || PRIVACY_MODE === 'client') {
        // Use client-side processing
        return await decodeQRClient(imageData);
    } else {
        // Use server-side processing
        const base64 = imageData.split(',')[1] || imageData;
        const response = await fetch('/api/decode', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ image: base64 })
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || 'Decode failed');
        }

        return await response.json();
    }
}

// Unified encode function
async function encodeQR(text, options = {}) {
    // Allow callers to force server usage regardless of current mode
    const forceServer = options && options._force_server === true;

    if (!forceServer && (USE_CLIENT_PROCESSING || PRIVACY_MODE === 'client')) {
        // Try client-side processing first
        try {
            return await encodeQRClient(text, options);
        } catch (clientErr) {
            console.warn('Client-side encoding failed, falling back to server:', clientErr);

            // If we're in strict client mode, throw the error
            if (PRIVACY_MODE === 'client') {
                throw clientErr;
            }

            // Otherwise fall back to server processing
            console.log('Switching to server-side encoding...');
        }
    }

    // Use server-side processing (either as primary or fallback)
    let response;
    try {
        response = await fetch('/api/encode', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                text: text,
                error_correction: options.error_correction || 'M',
                box_size: options.box_size ?? 10,
                border: options.border ?? 4,
                fill_color: options.fill_color || '#000000',
                back_color: options.back_color || '#FFFFFF',
                style: options.style || 'square'
            })
        });
    } catch (networkErr) {
        const err = networkErr instanceof Error ? networkErr : new Error('Network error during server encode');
        throw err;
    }

    if (!response.ok) {
        let message = 'Encode failed';
        try {
            const error = await response.json();
            message = error.error || message;
        } catch (_) {
            // ignore JSON parse errors
        }
        throw new Error(message);
    }

    return await response.json();
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', async () => {
    // Check saved preference
    const savedPreference = localStorage.getItem('prefer_client_processing');
    if (savedPreference !== null) {
        USE_CLIENT_PROCESSING = savedPreference === 'true';
    }

    // Check privacy mode
    await checkPrivacyMode();

    // Preload libraries if in client mode
    if (USE_CLIENT_PROCESSING || PRIVACY_MODE === 'client') {
        loadZXing().catch(console.error);
        loadQRCode().catch(console.error);
    }
});

// Export functions for use in main script
window.QRClient = {
    decode: decodeQR,
    encode: encodeQR,
    parseEsim: parseEsimData,
    buildEsim: buildEsimString,
    toggleMode: toggleProcessingMode,
    isClientMode: () => USE_CLIENT_PROCESSING || PRIVACY_MODE === 'client'
};