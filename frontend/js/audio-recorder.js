/**
 * Audio recorder for push-to-talk functionality.
 */
class AudioRecorder {
    constructor(options = {}) {
        this.options = {
            mimeType: 'audio/webm;codecs=opus',
            audioBitsPerSecond: 128000,
            timeslice: 100, // Send chunks every 100ms
            ...options
        };

        this.mediaRecorder = null;
        this.stream = null;
        this.isRecording = false;
        this.audioContext = null;
        this.analyser = null;
        this.onChunk = null;
        this.onStart = null;
        this.onStop = null;
        this.onLevel = null;
    }

    async initialize() {
        try {
            // Request microphone access
            this.stream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true,
                },
                video: false,
            });

            // Set up audio context for visualization
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
            const source = this.audioContext.createMediaStreamSource(this.stream);
            this.analyser = this.audioContext.createAnalyser();
            this.analyser.fftSize = 256;
            source.connect(this.analyser);

            console.log('Audio recorder initialized');
            return true;

        } catch (error) {
            console.error('Failed to initialize audio recorder:', error);
            throw error;
        }
    }

    start() {
        if (this.isRecording) {
            console.warn('Already recording');
            return;
        }

        if (!this.stream) {
            console.error('Audio recorder not initialized');
            return;
        }

        try {
            // Determine the best supported mime type
            let mimeType = this.options.mimeType;
            if (!MediaRecorder.isTypeSupported(mimeType)) {
                mimeType = 'audio/webm';
                if (!MediaRecorder.isTypeSupported(mimeType)) {
                    mimeType = 'audio/ogg';
                }
            }

            this.mediaRecorder = new MediaRecorder(this.stream, {
                mimeType: mimeType,
                audioBitsPerSecond: this.options.audioBitsPerSecond,
            });

            this.mediaRecorder.ondataavailable = (event) => {
                if (event.data.size > 0 && this.onChunk) {
                    this.onChunk(event.data);
                }
            };

            this.mediaRecorder.onstart = () => {
                this.isRecording = true;
                if (this.onStart) {
                    this.onStart();
                }
                this._startLevelMonitoring();
            };

            this.mediaRecorder.onstop = () => {
                this.isRecording = false;
                if (this.onStop) {
                    this.onStop();
                }
                this._stopLevelMonitoring();
            };

            // Start recording with timeslice for chunked data
            this.mediaRecorder.start(this.options.timeslice);
            console.log('Recording started');

        } catch (error) {
            console.error('Failed to start recording:', error);
            throw error;
        }
    }

    stop() {
        if (!this.isRecording || !this.mediaRecorder) {
            console.warn('Not recording');
            return;
        }

        try {
            this.mediaRecorder.stop();
            console.log('Recording stopped');
        } catch (error) {
            console.error('Failed to stop recording:', error);
        }
    }

    _levelMonitorInterval = null;

    _startLevelMonitoring() {
        if (!this.analyser || !this.onLevel) {
            return;
        }

        const dataArray = new Uint8Array(this.analyser.frequencyBinCount);

        this._levelMonitorInterval = setInterval(() => {
            this.analyser.getByteFrequencyData(dataArray);

            // Calculate average level
            let sum = 0;
            for (let i = 0; i < dataArray.length; i++) {
                sum += dataArray[i];
            }
            const average = sum / dataArray.length;
            const normalizedLevel = average / 255;

            this.onLevel(normalizedLevel, dataArray);
        }, 50);
    }

    _stopLevelMonitoring() {
        if (this._levelMonitorInterval) {
            clearInterval(this._levelMonitorInterval);
            this._levelMonitorInterval = null;
        }
    }

    getAudioFormat() {
        // Return the format being used
        if (this.mediaRecorder && this.mediaRecorder.mimeType) {
            if (this.mediaRecorder.mimeType.includes('webm')) {
                return 'webm';
            } else if (this.mediaRecorder.mimeType.includes('ogg')) {
                return 'ogg';
            }
        }
        return 'webm';
    }

    dispose() {
        this.stop();

        if (this.stream) {
            this.stream.getTracks().forEach(track => track.stop());
            this.stream = null;
        }

        if (this.audioContext) {
            this.audioContext.close();
            this.audioContext = null;
        }

        this.analyser = null;
        this.mediaRecorder = null;
    }
}

// Export for use in other modules
window.AudioRecorder = AudioRecorder;
