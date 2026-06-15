/**
 * Main application logic for Hermies Voice Chat.
 */
class HermiesApp {
    constructor() {
        this.wsClient = null;
        this.recorder = null;
        this.player = null;
        this.selectedBot = 'hermes';
        this.audioChunks = [];
        this.isProcessing = false;

        // DOM elements
        this.statusIndicator = document.getElementById('status-indicator');
        this.statusText = document.getElementById('status-text');
        this.pttButton = document.getElementById('ptt-btn');
        this.botSelect = document.getElementById('bot-select');
        this.transcript = document.getElementById('transcript');
        this.visualizer = document.getElementById('audio-visualizer');
    }

    async initialize() {
        try {
            console.log('Step 1: Creating WebSocket client...');
            // Initialize WebSocket first (no permissions needed)
            this.wsClient = new WebSocketClient();
            this.setupWebSocketHandlers();

            this.updateStatus('connecting', 'Connecting to server...');
            console.log('Step 2: Connecting WebSocket...');
            await this.wsClient.connect();
            console.log('Step 3: WebSocket connected');

            // Initialize audio player (doesn't need permissions)
            console.log('Step 4: Initializing audio player...');
            this.player = new AudioPlayer();
            await this.player.initialize();
            console.log('Step 5: Audio player ready');

            // Set up player events
            this.player.onPlayStart = () => {
                this.updateStatus('playing', 'Playing response...');
            };

            this.player.onPlayEnd = () => {
                this.updateStatus('connected', 'Ready');
            };

            // Initialize audio recorder (requires mic permission)
            this.updateStatus('connecting', 'Requesting microphone access...');
            console.log('Step 6: Requesting microphone permission...');
            this.recorder = new AudioRecorder();
            await this.recorder.initialize();
            console.log('Step 7: Microphone access granted');

            // Set up recorder events
            this.recorder.onChunk = (chunk) => {
                this.handleAudioChunk(chunk);
            };

            this.recorder.onStart = () => {
                this.audioChunks = [];
                this.wsClient.sendAudioStart();
            };

            this.recorder.onStop = () => {
                this.wsClient.sendAudioEnd();
            };

            this.recorder.onLevel = (level, data) => {
                this.updateVisualizer(level, data);
            };

            // Set up UI event listeners
            this.setupUIListeners();

            // Create visualizer bars
            this.createVisualizerBars();

            // Load available bots
            await this.loadBots();

            // Now that recorder is ready, send config and enable button
            if (this.wsClient.isConnected) {
                this.wsClient.sendConfig(this.selectedBot, this.recorder.getAudioFormat());
                this.pttButton.disabled = false;
                this.updateStatus('connected', 'Ready');
            }

            console.log('Application initialized');

        } catch (error) {
            console.error('Failed to initialize application:', error);
            this.updateStatus('error', 'Initialization failed: ' + error.message);
            this.addMessage('error', 'Failed to initialize: ' + error.message);
        }
    }

    setupWebSocketHandlers() {
        this.wsClient.on('connected', () => {
            // Don't enable button yet - wait for mic permission
            this.updateStatus('connected', 'Connected - requesting mic...');
            // Send config after recorder is ready (handled in initialize)
        });

        this.wsClient.on('disconnected', () => {
            this.updateStatus('disconnected', 'Disconnected');
            this.pttButton.disabled = true;
        });

        this.wsClient.on('error', () => {
            this.updateStatus('error', 'Connection error');
        });

        this.wsClient.on('status', (data) => {
            this.handleStatusUpdate(data.status);
        });

        this.wsClient.on('transcription', (data) => {
            this.addMessage('user', data.text);
            this.isProcessing = true;
        });

        this.wsClient.on('bot_response', (data) => {
            this.addMessage('bot', data.text, data.bot_id);
        });

        this.wsClient.on('audio_response_start', () => {
            // Prepare for audio playback
            this.player.clearQueue();
        });

        this.wsClient.on('audio_response_chunk', () => {
            // Next binary message will be audio
        });

        this.wsClient.on('audio_response_end', () => {
            this.isProcessing = false;
        });

        this.wsClient.on('error', (data) => {
            if (data.error) {
                this.addMessage('error', data.error);
            }
            this.isProcessing = false;
            this.updateStatus('connected', 'Ready');
        });

        // Handle binary audio data
        this.wsClient.onBinary((data) => {
            this.player.queueAudio(data);
        });
    }

    setupUIListeners() {
        // Push-to-talk button - mouse events
        this.pttButton.addEventListener('mousedown', (e) => {
            e.preventDefault();
            this.startRecording();
        });

        this.pttButton.addEventListener('mouseup', (e) => {
            e.preventDefault();
            this.stopRecording();
        });

        this.pttButton.addEventListener('mouseleave', (e) => {
            if (this.recorder.isRecording) {
                this.stopRecording();
            }
        });

        // Touch events for mobile
        this.pttButton.addEventListener('touchstart', (e) => {
            e.preventDefault();
            this.startRecording();
        });

        this.pttButton.addEventListener('touchend', (e) => {
            e.preventDefault();
            this.stopRecording();
        });

        // Keyboard shortcut (spacebar)
        document.addEventListener('keydown', (e) => {
            if (e.code === 'Space' && !e.repeat && !this.isInputFocused()) {
                e.preventDefault();
                this.startRecording();
            }
        });

        document.addEventListener('keyup', (e) => {
            if (e.code === 'Space') {
                e.preventDefault();
                this.stopRecording();
            }
        });

        // Bot selection
        this.botSelect.addEventListener('change', (e) => {
            this.selectedBot = e.target.value;
            this.wsClient.sendConfig(this.selectedBot, this.recorder.getAudioFormat());
        });

        // Resume audio context on any user interaction
        document.addEventListener('click', () => {
            this.player.resume();
        }, { once: true });
    }

    isInputFocused() {
        const active = document.activeElement;
        return active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.tagName === 'SELECT');
    }

    startRecording() {
        if (this.pttButton.disabled || this.recorder.isRecording || this.isProcessing) {
            return;
        }

        this.pttButton.classList.add('active');
        this.pttButton.textContent = 'Recording...';
        this.visualizer.style.display = 'flex';

        this.recorder.start();
        this.updateStatus('recording', 'Recording...');
    }

    stopRecording() {
        if (!this.recorder.isRecording) {
            return;
        }

        this.pttButton.classList.remove('active');
        this.pttButton.textContent = 'Hold to Talk';
        this.visualizer.style.display = 'none';

        this.recorder.stop();
        this.updateStatus('processing', 'Processing...');
    }

    async handleAudioChunk(chunk) {
        // Convert Blob to ArrayBuffer and send
        const arrayBuffer = await chunk.arrayBuffer();
        this.wsClient.sendBinary(arrayBuffer);
    }

    handleStatusUpdate(status) {
        const statusMap = {
            'configured': { class: 'connected', text: 'Ready' },
            'recording': { class: 'recording', text: 'Recording...' },
            'transcribing': { class: 'processing', text: 'Transcribing...' },
            'waiting_for_response': { class: 'processing', text: 'Waiting for response...' },
            'synthesizing': { class: 'processing', text: 'Generating voice...' },
            'complete': { class: 'connected', text: 'Ready' },
        };

        const info = statusMap[status] || { class: 'connected', text: status };
        this.updateStatus(info.class, info.text);
    }

    updateStatus(state, text) {
        this.statusIndicator.className = 'status-indicator ' + state;
        this.statusText.textContent = text;
    }

    addMessage(type, text, botId = null) {
        // Remove placeholder if present
        const placeholder = this.transcript.querySelector('p[style]');
        if (placeholder) {
            placeholder.remove();
        }

        const message = document.createElement('div');
        message.className = 'message ' + type;

        const label = document.createElement('div');
        label.className = 'message-label';

        if (type === 'user') {
            label.textContent = 'You';
        } else if (type === 'bot') {
            label.textContent = botId || 'Bot';
        } else {
            label.textContent = 'Error';
        }

        const content = document.createElement('div');
        content.textContent = text;

        message.appendChild(label);
        message.appendChild(content);
        this.transcript.appendChild(message);

        // Scroll to bottom
        this.transcript.scrollTop = this.transcript.scrollHeight;
    }

    createVisualizerBars() {
        const barCount = 32;
        this.visualizer.innerHTML = '';

        for (let i = 0; i < barCount; i++) {
            const bar = document.createElement('div');
            bar.className = 'audio-bar';
            this.visualizer.appendChild(bar);
        }
    }

    updateVisualizer(level, data) {
        const bars = this.visualizer.querySelectorAll('.audio-bar');
        const step = Math.floor(data.length / bars.length);

        bars.forEach((bar, i) => {
            const value = data[i * step] || 0;
            const height = Math.max(4, (value / 255) * 50);
            bar.style.height = height + 'px';
        });
    }

    async loadBots() {
        try {
            const response = await fetch('/api/bots');
            const data = await response.json();

            if (data.bots && data.bots.length > 0) {
                this.botSelect.innerHTML = '';

                data.bots.forEach(bot => {
                    const option = document.createElement('option');
                    option.value = bot.bot_id;
                    option.textContent = bot.name;
                    if (!bot.has_voice_samples) {
                        option.textContent += ' (no voice)';
                    }
                    this.botSelect.appendChild(option);
                });

                this.selectedBot = data.bots[0].bot_id;
            }
        } catch (error) {
            console.warn('Failed to load bots:', error);
            // Keep default option
        }
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    const app = new HermiesApp();
    app.initialize();
});
