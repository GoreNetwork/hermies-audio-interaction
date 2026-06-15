"""Health check endpoints."""

from fastapi import APIRouter

from backend.services.stt_service import stt_service
from backend.services.tts_service import tts_service
from backend.services.discord_service import discord_service

router = APIRouter()


@router.get("/health")
async def health_check():
    """Basic health check endpoint."""
    return {"status": "ok"}


@router.get("/health/detailed")
async def detailed_health_check():
    """Detailed health check with service status."""
    return {
        "status": "ok",
        "services": {
            "stt": {
                "initialized": stt_service._initialized,
                "model": "faster-whisper",
            },
            "tts": {
                "initialized": tts_service._initialized,
                "model": "xtts_v2",
            },
            "discord": {
                "ready": discord_service.is_ready,
            },
        },
    }
