/**
 * WebSocket client for communicating with the backend.
 */
class WebSocketClient {
    constructor(url) {
        this.url = url || this._getDefaultUrl();
        this.ws = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.reconnectDelay = 1000;
        this.handlers = {};
        this.binaryHandler = null;
    }

    _getDefaultUrl() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const host = window.location.host;
        return `${protocol}//${host}/ws/audio`;
    }

    connect() {
        return new Promise((resolve, reject) => {
            try {
                this.ws = new WebSocket(this.url);
                this.ws.binaryType = 'arraybuffer';

                this.ws.onopen = () => {
                    console.log('WebSocket connected');
                    this.reconnectAttempts = 0;
                    this._emit('connected');
                    resolve();
                };

                this.ws.onclose = (event) => {
                    console.log('WebSocket closed', event.code, event.reason);
                    this._emit('disconnected');
                    this._attemptReconnect();
                };

                this.ws.onerror = (error) => {
                    console.error('WebSocket error', error);
                    this._emit('error', error);
                    reject(error);
                };

                this.ws.onmessage = (event) => {
                    this._handleMessage(event);
                };

            } catch (error) {
                reject(error);
            }
        });
    }

    _handleMessage(event) {
        if (event.data instanceof ArrayBuffer) {
            // Binary message (audio data)
            if (this.binaryHandler) {
                this.binaryHandler(event.data);
            }
        } else {
            // JSON message
            try {
                const data = JSON.parse(event.data);
                const type = data.type;

                if (type && this.handlers[type]) {
                    this.handlers[type].forEach(handler => handler(data));
                }

                // Also emit to 'message' for general handling
                this._emit('message', data);
            } catch (error) {
                console.error('Failed to parse message', error);
            }
        }
    }

    _attemptReconnect() {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.error('Max reconnect attempts reached');
            this._emit('reconnect_failed');
            return;
        }

        this.reconnectAttempts++;
        const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);

        console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})`);

        setTimeout(() => {
            this.connect().catch(() => {
                // Will trigger another reconnect via onclose
            });
        }, delay);
    }

    on(event, handler) {
        if (!this.handlers[event]) {
            this.handlers[event] = [];
        }
        this.handlers[event].push(handler);
    }

    off(event, handler) {
        if (this.handlers[event]) {
            this.handlers[event] = this.handlers[event].filter(h => h !== handler);
        }
    }

    onBinary(handler) {
        this.binaryHandler = handler;
    }

    _emit(event, data) {
        if (this.handlers[event]) {
            this.handlers[event].forEach(handler => handler(data));
        }
    }

    send(type, data = {}) {
        if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
            console.error('WebSocket not connected');
            return false;
        }

        const message = { type, ...data };
        this.ws.send(JSON.stringify(message));
        return true;
    }

    sendBinary(data) {
        if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
            console.error('WebSocket not connected');
            return false;
        }

        this.ws.send(data);
        return true;
    }

    sendConfig(botId, audioFormat = 'webm') {
        return this.send('config', { bot_id: botId, audio_format: audioFormat });
    }

    sendAudioStart() {
        return this.send('audio_start');
    }

    sendAudioEnd() {
        return this.send('audio_end');
    }

    sendAudioChunk(chunk) {
        return this.sendBinary(chunk);
    }

    disconnect() {
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
    }

    get isConnected() {
        return this.ws && this.ws.readyState === WebSocket.OPEN;
    }
}

// Export for use in other modules
window.WebSocketClient = WebSocketClient;
