"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.api.routes import health, voices, bots
from backend.api.websockets import audio_stream
from backend.services.stt_service import stt_service
from backend.services.tts_service import tts_service
from backend.services.discord_service import discord_service
from backend.services.voice_manager import voice_manager

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown."""
    logger.info("Starting up Hermies Audio Interaction server...")

    # Ensure directories exist
    settings.ensure_directories()

    # Initialize services
    logger.info("Initializing STT service (Faster-Whisper)...")
    await stt_service.initialize()

    logger.info("Initializing TTS service (XTTS)...")
    await tts_service.initialize()

    logger.info("Loading voice manager configuration...")
    await voice_manager.initialize()

    logger.info("Starting Discord service...")
    discord_task = asyncio.create_task(discord_service.start())

    logger.info("Server startup complete!")

    yield

    # Shutdown
    logger.info("Shutting down server...")
    await discord_service.stop()
    discord_task.cancel()
    try:
        await discord_task
    except asyncio.CancelledError:
        pass
    logger.info("Server shutdown complete.")


app = FastAPI(
    title="Hermies Audio Interaction",
    description="Voice chat interface for Hermes Discord bot",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health.router, prefix="/api", tags=["Health"])
app.include_router(voices.router, prefix="/api/voices", tags=["Voices"])
app.include_router(bots.router, prefix="/api/bots", tags=["Bots"])

# WebSocket endpoint
app.include_router(audio_stream.router, tags=["WebSocket"])

# Mount static files for frontend
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
