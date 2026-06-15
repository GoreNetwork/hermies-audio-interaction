# Claude Context for Hermies Audio Interaction

This file provides context for future Claude sessions working on this project.

## Project Summary

This is a voice chat interface that lets users speak to the Hermes AI bot through a browser and hear responses in a cloned voice. The system runs on a remote AI server with GPU support.

## Architecture

```
User speaks into browser
    ↓ WebSocket (binary audio chunks)
FastAPI Backend (port 8001)
    ↓
Whisper STT (faster-whisper, CUDA)
    ↓ transcribed text
Discord Bot (hermes_audio_bot)
    ↓ @mentions Hermes in channel
Hermes Bot (test_bot_1)
    ↓ responds in Discord
Discord Bot captures response
    ↓
XTTS v2 TTS (voice cloning, CUDA)
    ↓ WAV audio chunks
Browser plays audio
```

## Key Locations

### Remote AI Server (primary)
- **Host**: `192.168.1.207`
- **SSH**: `ssh dhimes@192.168.1.207`
- **Project**: `/home/dhimes/hermies-audio-interaction/`
- **Venv**: `/home/dhimes/hermies-audio-interaction/venv/`
- **Logs**: `/tmp/hermies-audio.log`
- **Hermes Config**: `/home/dhimes/.hermes/.env`

### Local Mac (development copy)
- **Project**: `/Users/dhimes/hermies-audio-interaction/`
- Note: Local Mac doesn't have CUDA, code is synced from server

## Critical Configuration

### Server .env (`/home/dhimes/hermies-audio-interaction/.env`)
```
DISCORD_BOT_TOKEN=<token>
HERMES_BOT_USER_ID=1510463851974365294
DISCORD_CHANNEL_ID=1510466520281776381
WHISPER_MODEL=medium  # Changed from large-v3 to save GPU memory
WHISPER_DEVICE=cuda
XTTS_DEVICE=cuda
```

### Hermes .env (`/home/dhimes/.hermes/.env`)
Must include:
```
DISCORD_ALLOW_BOTS=mentions
```
Without this, Hermes ignores messages from other bots.

## Starting the Server

```bash
ssh dhimes@192.168.1.207
cd /home/dhimes/hermies-audio-interaction
export LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:$LD_LIBRARY_PATH
nohup ./venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001 > /tmp/hermies-audio.log 2>&1 &
```

**IMPORTANT**: The `LD_LIBRARY_PATH` is required because:
- Server has CUDA 13.2 (`libcublas.so.13`)
- ctranslate2/faster-whisper needs CUDA 12 (`libcublas.so.12`)
- CUDA 12 libs exist at `/usr/local/lib/ollama/cuda_v12/`

## Common Issues & Solutions

### 1. Hermes not responding to audio bot
- Check `DISCORD_ALLOW_BOTS=mentions` in `/home/dhimes/.hermes/.env`
- Restart Hermes gateway: `pkill -HUP -f 'hermes_cli.main gateway'`

### 2. CUDA out of memory
- The RTX 3080 has 10GB VRAM
- Whisper medium + XTTS + Ollama can exceed this
- Solutions:
  - Use smaller Whisper model (`WHISPER_MODEL=small`)
  - Stop Ollama when using audio bot
  - Server clears CUDA cache after each request (in `audio_stream.py`)

### 3. "libcublas.so.12 not found"
- Set `LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:$LD_LIBRARY_PATH`

### 4. Empty responses / timeouts
- Hermes sends empty acknowledgment messages before real response
- `discord_service.py` skips empty messages and system messages (📬, ⚙️, etc.)

### 5. Hermes responding with JSON/tool calls
- Messages include prefix: `[Voice chat - respond conversationally, not with tools]`
- This tells Hermes to respond naturally, not call tools

### 6. Poor TTS audio quality
- Use high-quality voice samples (44100 Hz or 48000 Hz)
- Current sample: `data/voice_samples/hermes_voice/sample2.wav`

## Key Files

| File | Purpose |
|------|---------|
| `backend/services/discord_service.py` | Discord bot, @mentions, message filtering |
| `backend/services/stt_service.py` | Whisper speech-to-text |
| `backend/services/tts_service.py` | XTTS voice cloning |
| `backend/api/websockets/audio_stream.py` | Main pipeline, CUDA cleanup |
| `frontend/index.html` | Web UI |
| `data/config/bots.json` | Bot and voice profile config |
| `.env` | Server configuration |

## Discord IDs

- **Audio Bot**: `hermes_audio_bot#5689`
- **Hermes Bot User ID**: `1510463851974365294`
- **Discord Channel ID**: `1510466520281776381`

## GPU Memory Usage (RTX 3080, 10GB)

| Component | Memory |
|-----------|--------|
| Whisper medium | ~2GB |
| XTTS v2 | ~2GB |
| Ollama (when running) | ~3-5GB |

Total with Ollama: ~7-9GB (tight, may OOM)
Total without Ollama: ~4GB (comfortable)

## Syncing Local ↔ Server

To sync changes from server to local:
```bash
scp dhimes@192.168.1.207:/home/dhimes/hermies-audio-interaction/backend/services/discord_service.py /Users/dhimes/hermies-audio-interaction/backend/services/
# Repeat for other files as needed
```

To sync changes from local to server:
```bash
scp /Users/dhimes/hermies-audio-interaction/backend/services/discord_service.py dhimes@192.168.1.207:/home/dhimes/hermies-audio-interaction/backend/services/
```

## Session History

### 2026-06-14/15 Session
- Fixed Discord @mention for bot communication
- Added `DISCORD_ALLOW_BOTS=mentions` to Hermes config
- Fixed CUDA library path issues
- Added filtering for empty/system messages from Hermes
- Installed torchcodec for TTS
- Added context prefix to prevent Hermes tool calls
- Reduced Whisper model from large-v3 to medium (GPU memory)
- Added CUDA cache cleanup after each request
- Updated voice sample to higher quality (48kHz)
- Created README.md and this CLAUDE.md
