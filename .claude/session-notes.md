# Hermies Audio Interaction - Session Notes

## Date: 2026-06-14 / 2026-06-15

## Quick Reference

See `CLAUDE.md` in this directory for comprehensive Claude context.

## Current Status (End of Session)

- ✅ Server running at `http://192.168.1.207:8001/`
- ✅ Discord bot connected as `hermes_audio_bot#5689`
- ✅ Full pipeline working: Voice → STT → Discord → Hermes → TTS → Voice
- ✅ Using medium Whisper model (saves GPU memory)
- ✅ Using 48kHz voice sample (`sample2.wav`)
- ✅ CUDA cache cleanup after each request
- ✅ README.md created
- ✅ Local and server code synced

## Fixes Applied This Session

1. **Discord @mention** - Audio bot now @mentions Hermes
2. **Hermes bot filtering** - Added `DISCORD_ALLOW_BOTS=mentions` to Hermes
3. **CUDA library path** - Set `LD_LIBRARY_PATH` for CUDA 12 libs
4. **Empty message filtering** - Skip Hermes acknowledgment messages
5. **torchcodec** - Installed for TTS
6. **Tool call prevention** - Added context prefix to messages
7. **Transcript scrolling** - Increased UI height
8. **GPU memory** - Changed to medium Whisper model + CUDA cache cleanup
9. **Voice quality** - Updated to 48kHz voice sample

## Server Commands

```bash
# Start
ssh dhimes@192.168.1.207
cd /home/dhimes/hermies-audio-interaction
export LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:$LD_LIBRARY_PATH
nohup ./venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001 > /tmp/hermies-audio.log 2>&1 &

# Check status
ssh dhimes@192.168.1.207 "ps aux | grep 'uvicorn backend' | grep -v grep"

# View logs
ssh dhimes@192.168.1.207 "tail -f /tmp/hermies-audio.log"

# Stop
ssh dhimes@192.168.1.207 "pkill -f 'uvicorn backend.main'"

# Check GPU memory
ssh dhimes@192.168.1.207 "nvidia-smi"
```

## Key IDs

- **Hermes Bot User ID**: `1510463851974365294`
- **Discord Channel ID**: `1510466520281776381`

## Files Changed

- `backend/services/discord_service.py` - @mention, message filtering
- `backend/api/websockets/audio_stream.py` - CUDA cleanup
- `frontend/index.html` - UI improvements
- `.env` - Whisper model changed to medium
- `data/config/bots.json` - Voice sample config
- `data/voice_samples/hermes_voice/sample2.wav` - New voice sample
- `README.md` - Documentation
- `.claude/CLAUDE.md` - Claude context
