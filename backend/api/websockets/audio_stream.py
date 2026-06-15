"""WebSocket handler for audio streaming and voice chat pipeline."""

import asyncio
import torch
import json
import logging
from enum import Enum

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.config import settings
from backend.services.stt_service import stt_service
from backend.services.tts_service import tts_service
from backend.services.discord_service import discord_service
from backend.services.voice_manager import voice_manager

logger = logging.getLogger(__name__)

router = APIRouter()


class MessageType(str, Enum):
    """WebSocket message types."""

    # Client -> Server
    AUDIO_START = "audio_start"
    AUDIO_CHUNK = "audio_chunk"
    AUDIO_END = "audio_end"
    CONFIG = "config"

    # Server -> Client
    TRANSCRIPTION = "transcription"
    BOT_RESPONSE = "bot_response"
    AUDIO_RESPONSE_START = "audio_response_start"
    AUDIO_RESPONSE_CHUNK = "audio_response_chunk"
    AUDIO_RESPONSE_END = "audio_response_end"
    ERROR = "error"
    STATUS = "status"


class AudioSession:
    """Manages a single audio interaction session."""

    def __init__(self, websocket: WebSocket):
        self.websocket = websocket
        self.audio_chunks: list[bytes] = []
        self.is_recording = False
        self.bot_id: str = "hermes"  # Default bot
        self.audio_format: str = "webm"

    async def send_json(self, message_type: MessageType, data: dict | None = None) -> None:
        """Send a JSON message to the client."""
        payload = {"type": message_type.value}
        if data:
            payload.update(data)
        await self.websocket.send_json(payload)

    async def send_binary(self, data: bytes) -> None:
        """Send binary data to the client."""
        await self.websocket.send_bytes(data)

    async def send_error(self, error: str) -> None:
        """Send an error message to the client."""
        await self.send_json(MessageType.ERROR, {"error": error})

    async def send_status(self, status: str) -> None:
        """Send a status update to the client."""
        await self.send_json(MessageType.STATUS, {"status": status})


@router.websocket("/ws/audio")
async def audio_websocket(websocket: WebSocket):
    """Main WebSocket endpoint for audio streaming.

    Protocol:
    1. Client sends CONFIG with bot_id and audio format
    2. Client sends AUDIO_START when user starts speaking
    3. Client sends AUDIO_CHUNK (binary) with audio data
    4. Client sends AUDIO_END when user stops speaking
    5. Server processes: STT -> Discord -> TTS
    6. Server sends TRANSCRIPTION with user's text
    7. Server sends BOT_RESPONSE with bot's text
    8. Server sends AUDIO_RESPONSE_START
    9. Server sends AUDIO_RESPONSE_CHUNK (binary) with audio
    10. Server sends AUDIO_RESPONSE_END
    """
    await websocket.accept()
    session = AudioSession(websocket)

    logger.info("WebSocket connection established")

    try:
        while True:
            # Receive message (can be text or binary)
            message = await websocket.receive()

            if "text" in message:
                # JSON message
                data = json.loads(message["text"])
                await handle_json_message(session, data)

            elif "bytes" in message:
                # Binary audio chunk
                if session.is_recording:
                    session.audio_chunks.append(message["bytes"])
                else:
                    logger.warning("Received audio chunk but not recording")

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        try:
            await session.send_error(str(e))
        except Exception:
            pass


async def handle_json_message(session: AudioSession, data: dict) -> None:
    """Handle incoming JSON messages.

    Args:
        session: The audio session
        data: Parsed JSON message data
    """
    message_type = data.get("type")

    if message_type == MessageType.CONFIG.value:
        # Configure session
        session.bot_id = data.get("bot_id", "hermes")
        session.audio_format = data.get("audio_format", "webm")
        logger.info(f"Session configured: bot={session.bot_id}, format={session.audio_format}")
        await session.send_status("configured")

    elif message_type == MessageType.AUDIO_START.value:
        # Start recording
        session.audio_chunks = []
        session.is_recording = True
        logger.info("Started recording audio")
        await session.send_status("recording")

    elif message_type == MessageType.AUDIO_END.value:
        # Stop recording and process
        session.is_recording = False
        logger.info(f"Stopped recording, received {len(session.audio_chunks)} chunks")

        if session.audio_chunks:
            await process_audio_pipeline(session)
        else:
            await session.send_error("No audio data received")

    else:
        logger.warning(f"Unknown message type: {message_type}")


async def process_audio_pipeline(session: AudioSession) -> None:
    """Process the full audio pipeline: STT -> Discord -> TTS.

    Args:
        session: The audio session with recorded audio
    """
    try:
        # Combine audio chunks
        audio_data = b"".join(session.audio_chunks)
        logger.info(f"Processing {len(audio_data)} bytes of audio")

        # Step 1: Speech-to-Text
        await session.send_status("transcribing")

        try:
            transcription = await stt_service.transcribe(
                audio_data,
                source_format=session.audio_format,
            )
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            await session.send_error(f"Transcription failed: {e}")
            return

        user_text = transcription.get("text", "").strip()

        if not user_text:
            await session.send_error("No speech detected")
            return

        await session.send_json(MessageType.TRANSCRIPTION, {
            "text": user_text,
            "language": transcription.get("language"),
        })

        logger.info(f"Transcription: {user_text}")

        # Step 2: Send to Discord and wait for response
        await session.send_status("waiting_for_response")

        bot_config = voice_manager.get_bot(session.bot_id)
        if not bot_config:
            await session.send_error(f"Bot not configured: {session.bot_id}")
            return

        discord_user_id = bot_config.get("discord_user_id") or settings.hermes_bot_user_id

        if not discord_user_id:
            await session.send_error("Discord user ID not configured")
            return

        if not discord_service.is_ready:
            await session.send_error("Discord service not ready")
            return

        try:
            # Use channel-based communication if channel ID is configured (bots can't DM each other)
            if settings.discord_channel_id:
                bot_response = await discord_service.send_to_channel_and_wait(
                    channel_id=settings.discord_channel_id,
                    target_user_id=discord_user_id,
                    message=user_text,
                    timeout=settings.discord_response_timeout,
                )
            else:
                bot_response = await discord_service.send_dm_and_wait(
                    user_id=discord_user_id,
                    message=user_text,
                    timeout=settings.discord_response_timeout,
                )
        except Exception as e:
            logger.error(f"Discord communication failed: {e}")
            await session.send_error(f"Discord error: {e}")
            return

        if not bot_response:
            await session.send_error("No response from bot (timeout)")
            return

        await session.send_json(MessageType.BOT_RESPONSE, {
            "text": bot_response,
            "bot_id": session.bot_id,
        })

        logger.info(f"Bot response: {bot_response[:100]}...")

        # Step 3: Text-to-Speech with voice cloning
        await session.send_status("synthesizing")

        voice_samples = voice_manager.get_bot_voice_samples(session.bot_id)

        if not voice_samples:
            await session.send_error(f"No voice samples for bot: {session.bot_id}")
            return

        language = voice_manager.get_bot_language(session.bot_id)

        try:
            # Send audio start
            await session.send_json(MessageType.AUDIO_RESPONSE_START, {
                "sample_rate": tts_service.sample_rate,
                "format": "wav",
            })

            # Stream audio chunks
            async for audio_chunk in tts_service.synthesize_streaming(
                text=bot_response,
                speaker_wav=voice_samples,
                language=language,
            ):
                await session.send_json(MessageType.AUDIO_RESPONSE_CHUNK, {})
                await session.send_binary(audio_chunk)

            # Send audio end
            await session.send_json(MessageType.AUDIO_RESPONSE_END, {})

            logger.info("Audio response sent")

        except Exception as e:
            logger.error(f"TTS failed: {e}")
            await session.send_error(f"TTS failed: {e}")
            return

        await session.send_status("complete")
        
        # Clear CUDA cache to free GPU memory
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            logger.debug("Cleared CUDA cache")

    except Exception as e:
        logger.error(f"Pipeline error: {e}")
        await session.send_error(f"Pipeline error: {e}")
    finally:
        # Always try to clear CUDA cache
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
