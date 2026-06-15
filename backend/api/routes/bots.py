"""Bot configuration endpoints."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.services.voice_manager import voice_manager

router = APIRouter()


class BotCreate(BaseModel):
    """Request model for creating/updating a bot."""

    bot_id: str
    name: str
    discord_user_id: str
    voice_profile: str
    description: str = ""


class BotResponse(BaseModel):
    """Response model for bot configuration."""

    bot_id: str
    name: str
    discord_user_id: str
    voice_profile: str
    description: str
    has_voice_samples: bool


@router.get("")
async def list_bots():
    """List all configured bots."""
    bots = voice_manager.list_bots()
    result = []

    for bot_id, bot in bots.items():
        voice_samples = voice_manager.get_bot_voice_samples(bot_id)
        result.append({
            "bot_id": bot_id,
            "name": bot.get("name", bot_id),
            "discord_user_id": bot.get("discord_user_id", ""),
            "voice_profile": bot.get("voice_profile", ""),
            "description": bot.get("description", ""),
            "has_voice_samples": len(voice_samples) > 0,
        })

    return {"bots": result}


@router.post("")
async def create_or_update_bot(bot: BotCreate):
    """Create or update a bot configuration."""
    # Validate voice profile exists
    profile = voice_manager.get_voice_profile(bot.voice_profile)
    if not profile:
        raise HTTPException(
            status_code=400,
            detail=f"Voice profile not found: {bot.voice_profile}",
        )

    result = await voice_manager.add_bot(
        bot_id=bot.bot_id,
        name=bot.name,
        discord_user_id=bot.discord_user_id,
        voice_profile=bot.voice_profile,
        description=bot.description,
    )

    voice_samples = voice_manager.get_bot_voice_samples(bot.bot_id)

    return {
        "bot_id": bot.bot_id,
        **result,
        "has_voice_samples": len(voice_samples) > 0,
    }


@router.get("/{bot_id}")
async def get_bot(bot_id: str):
    """Get a specific bot configuration."""
    bot = voice_manager.get_bot(bot_id)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")

    voice_samples = voice_manager.get_bot_voice_samples(bot_id)

    return {
        "bot_id": bot_id,
        "name": bot.get("name", bot_id),
        "discord_user_id": bot.get("discord_user_id", ""),
        "voice_profile": bot.get("voice_profile", ""),
        "description": bot.get("description", ""),
        "has_voice_samples": len(voice_samples) > 0,
    }


@router.delete("/{bot_id}")
async def delete_bot(bot_id: str):
    """Delete a bot configuration."""
    removed = await voice_manager.remove_bot(bot_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Bot not found")

    return {"status": "deleted", "bot_id": bot_id}


@router.get("/{bot_id}/voice-info")
async def get_bot_voice_info(bot_id: str):
    """Get detailed voice information for a bot."""
    bot = voice_manager.get_bot(bot_id)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")

    voice_profile_id = bot.get("voice_profile")
    voice_profile = None
    if voice_profile_id:
        voice_profile = voice_manager.get_voice_profile(voice_profile_id)

    voice_samples = voice_manager.get_bot_voice_samples(bot_id)
    language = voice_manager.get_bot_language(bot_id)

    return {
        "bot_id": bot_id,
        "voice_profile_id": voice_profile_id,
        "voice_profile": voice_profile,
        "language": language,
        "sample_count": len(voice_samples),
        "sample_paths": voice_samples,
        "ready": len(voice_samples) > 0,
    }
