/**
 * Audio player for streaming playback of synthesized speech.
 */
class AudioPlayer {
    constructor() {
        this.audioContext = null;
        this.audioQueue = [];
        this.isPlaying = false;
        this.currentSource = null;
        this.onPlayStart = null;
        this.onPlayEnd = null;
        this.onError = null;
    }

    async initialize() {
        try {
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)();

            // Resume audio context on user interaction (required by browsers)
            if (this.audioContext.state === 'suspended') {
                await this.audioContext.resume();
            }

            console.log('Audio player initialized');
            return true;

        } catch (error) {
            console.error('Failed to initialize audio player:', error);
            throw error;
        }
    }

    /**
     * Queue audio data for playback.
     * @param {ArrayBuffer} audioData - WAV audio data
     */
    async queueAudio(audioData) {
        try {
            // Decode the audio data
            const audioBuffer = await this.audioContext.decodeAudioData(audioData.slice(0));
            this.audioQueue.push(audioBuffer);

            // Start playing if not already
            if (!this.isPlaying) {
                this._playNext();
            }

        } catch (error) {
            console.error('Failed to queue audio:', error);
            if (this.onError) {
                this.onError(error);
            }
        }
    }

    /**
     * Play a complete audio buffer.
     * @param {ArrayBuffer} audioData - WAV audio data
     */
    async playAudio(audioData) {
        try {
            // Make sure audio context is running
            if (this.audioContext.state === 'suspended') {
                await this.audioContext.resume();
            }

            const audioBuffer = await this.audioContext.decodeAudioData(audioData.slice(0));

            // Stop any current playback
            this.stop();

            // Create and play source
            const source = this.audioContext.createBufferSource();
            source.buffer = audioBuffer;
            source.connect(this.audioContext.destination);

            source.onended = () => {
                this.isPlaying = false;
                this.currentSource = null;
                if (this.onPlayEnd) {
                    this.onPlayEnd();
                }
            };

            this.currentSource = source;
            this.isPlaying = true;

            if (this.onPlayStart) {
                this.onPlayStart();
            }

            source.start(0);

        } catch (error) {
            console.error('Failed to play audio:', error);
            if (this.onError) {
                this.onError(error);
            }
        }
    }

    _playNext() {
        if (this.audioQueue.length === 0) {
            this.isPlaying = false;
            if (this.onPlayEnd) {
                this.onPlayEnd();
            }
            return;
        }

        const audioBuffer = this.audioQueue.shift();
        const source = this.audioContext.createBufferSource();
        source.buffer = audioBuffer;
        source.connect(this.audioContext.destination);

        source.onended = () => {
            this.currentSource = null;
            this._playNext();
        };

        this.currentSource = source;
        this.isPlaying = true;

        if (this.audioQueue.length === this.audioQueue.length && this.onPlayStart) {
            this.onPlayStart();
        }

        source.start(0);
    }

    /**
     * Stop current playback and clear queue.
     */
    stop() {
        if (this.currentSource) {
            try {
                this.currentSource.stop();
            } catch (e) {
                // Ignore if already stopped
            }
            this.currentSource = null;
        }

        this.audioQueue = [];
        this.isPlaying = false;
    }

    /**
     * Clear the audio queue without stopping current playback.
     */
    clearQueue() {
        this.audioQueue = [];
    }

    /**
     * Resume audio context (needed after user interaction).
     */
    async resume() {
        if (this.audioContext && this.audioContext.state === 'suspended') {
            await this.audioContext.resume();
        }
    }

    dispose() {
        this.stop();

        if (this.audioContext) {
            this.audioContext.close();
            this.audioContext = null;
        }
    }
}

// Export for use in other modules
window.AudioPlayer = AudioPlayer;
