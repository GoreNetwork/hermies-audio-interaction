# Hermies Audio Interaction

A voice chat interface for the Hermes AI bot. Speak to Hermes through your browser and hear responses in a cloned voice.

## Architecture

```
Browser (Push-to-Talk)
    ↓ WebSocket
FastAPI Backend
    ↓
Whisper STT (Speech-to-Text)
    ↓
Discord Bot → Hermes Bot
    ↓
XTTS TTS (Text-to-Speech with Voice Cloning)
    ↓
Browser (Audio Playback)
```

## Requirements

- Python 3.11 (required for TTS compatibility)
- NVIDIA GPU with CUDA (recommended, 8GB+ VRAM)
- FFmpeg
- Discord Bot Token
- Hermes Bot running on Discord

## Quick Start

### 1. Clone and Setup Environment

```bash
cd hermies-audio-interaction

# Create virtual environment with Python 3.11
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

Copy the example env file and edit it:

```bash
cp .env.example .env
```

Edit `.env` with your settings:

```env
# Discord Configuration
DISCORD_BOT_TOKEN=your_bot_token_here
HERMES_BOT_USER_ID=123456789012345678
DISCORD_CHANNEL_ID=123456789012345678

# Server Configuration
HOST=0.0.0.0
PORT=8001

# Model Configuration
WHISPER_MODEL=medium          # Options: tiny, base, small, medium, large-v3
WHISPER_DEVICE=cuda           # Options: cuda, cpu
WHISPER_COMPUTE_TYPE=float16  # Options: float16, float32

XTTS_DEVICE=cuda              # Options: cuda, cpu

# Paths
VOICE_SAMPLES_DIR=data/voice_samples
VOICE_EMBEDDINGS_DIR=data/voice_embeddings
BOTS_CONFIG_PATH=data/config/bots.json

# Timeouts (seconds)
DISCORD_RESPONSE_TIMEOUT=60
```

### 3. Create Discord Bot

1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Click "New Application" and name it (e.g., "Hermes Audio Bot")
3. Go to "Bot" section and click "Add Bot"
4. Enable these Privileged Gateway Intents:
   - Message Content Intent
   - Server Members Intent (optional)
5. Copy the bot token and add it to `.env` as `DISCORD_BOT_TOKEN`
6. Go to OAuth2 → URL Generator:
   - Select scopes: `bot`
   - Select permissions: `Send Messages`, `Read Message History`
7. Use the generated URL to invite the bot to your server

### 4. Configure Hermes Bot

Hermes needs to be configured to respond to bot messages:

Edit `/home/your_user/.hermes/.env` and add:

```env
DISCORD_ALLOW_BOTS=mentions
```

This allows Hermes to respond when another bot @mentions it.

Restart the Hermes gateway:
```bash
pkill -HUP -f 'hermes_cli.main gateway'
```

### 5. Add Voice Samples

For voice cloning, you need reference audio samples:

1. Record 10-20 seconds of clear speech
2. Save as WAV format (44100 Hz or 48000 Hz recommended)
3. Place in `data/voice_samples/hermes_voice/`
4. Update `data/config/bots.json`:

```json
{
  "bots": {
    "hermes": {
      "name": "Hermes",
      "discord_user_id": "YOUR_HERMES_BOT_USER_ID",
      "voice_profile": "hermes_voice",
      "description": "The main Hermes bot"
    }
  },
  "voice_profiles": {
    "hermes_voice": {
      "name": "Hermes Voice",
      "sample_files": ["your_sample.wav"],
      "language": "en",
      "description": "Voice for Hermes"
    }
  }
}
```

### 6. Run the Server

```bash
# If using CUDA 12 libraries in a non-standard location:
export LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:$LD_LIBRARY_PATH

# Start the server
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001
```

### 7. Use the Interface

Open `http://your-server-ip:8001` in your browser.

- Hold the "Hold to Talk" button (or press SPACE) to speak
- Release to send your message to Hermes
- Wait for the response to be spoken back

## Server Management

### Start Server (Background)

```bash
cd /path/to/hermies-audio-interaction
export LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:$LD_LIBRARY_PATH
nohup ./venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001 > /tmp/hermies-audio.log 2>&1 &
```

### View Logs

```bash
tail -f /tmp/hermies-audio.log
```

### Stop Server

```bash
pkill -f 'uvicorn backend.main'
```

### Check Status

```bash
ps aux | grep 'uvicorn backend' | grep -v grep
```

## GPU Memory Management

The system uses significant GPU memory:
- Whisper medium: ~2GB
- XTTS v2: ~2GB
- Total: ~4GB minimum

If you run out of GPU memory:

1. **Use a smaller Whisper model**: Change `WHISPER_MODEL=small` in `.env`
2. **Clear CUDA cache**: The server automatically clears cache after each request
3. **Check other GPU processes**: `nvidia-smi`

## Troubleshooting

### "CUDA failed with error out of memory"

- Reduce Whisper model size in `.env`
- Stop other GPU processes (like Ollama)
- Restart the server to clear memory

### "Transcription failed: Library libcublas.so.12 is not found"

Set the library path before starting:
```bash
export LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:$LD_LIBRARY_PATH
```

### Hermes not responding to audio bot

1. Check `DISCORD_ALLOW_BOTS=mentions` is set in Hermes `.env`
2. Restart the Hermes gateway
3. Make sure the audio bot and Hermes are in the same Discord channel

### Audio quality is poor

- Use higher quality voice samples (44100 Hz or 48000 Hz)
- Record 10-20 seconds of clear speech with minimal background noise
- Use WAV format (not MP3 or compressed formats)

### "No response from bot (timeout)"

- Check Discord channel ID is correct
- Verify Hermes bot is online
- Increase `DISCORD_RESPONSE_TIMEOUT` in `.env`

## API Endpoints

- `GET /` - Web interface
- `GET /api/health` - Basic health check
- `GET /api/health/detailed` - Detailed service status
- `GET /api/bots` - List configured bots
- `GET /api/voices` - List voice profiles
- `WS /ws/audio` - WebSocket for audio streaming

## Project Structure

```
hermies-audio-interaction/
├── backend/
│   ├── main.py                 # FastAPI application
│   ├── config.py               # Configuration settings
│   ├── api/
│   │   ├── routes/             # REST API routes
│   │   └── websockets/
│   │       └── audio_stream.py # WebSocket handler
│   └── services/
│       ├── discord_service.py  # Discord bot integration
│       ├── stt_service.py      # Whisper speech-to-text
│       ├── tts_service.py      # XTTS text-to-speech
│       └── voice_manager.py    # Voice profile management
├── frontend/
│   ├── index.html              # Web UI
│   └── js/
│       ├── app.js              # Main application logic
│       ├── websocket-client.js # WebSocket communication
│       ├── audio-recorder.js   # Microphone recording
│       └── audio-player.js     # Audio playback
├── data/
│   ├── config/
│   │   └── bots.json           # Bot and voice configuration
│   └── voice_samples/          # Voice reference audio files
├── .env                        # Environment configuration
├── .env.example                # Example configuration
└── requirements.txt            # Python dependencies
```

## Claude AI Context

This project includes context files for Claude AI sessions in `.claude/`:

- `CLAUDE.md` - Comprehensive project context, key configurations, common issues
- `session-notes.md` - Latest session status and changes

Future Claude sessions will automatically have context about:
- Server location and SSH access
- Critical configuration (Discord IDs, Hermes settings)
- Common issues and their solutions
- GPU memory management
- File locations and purposes

## License

MIT License
