"""Voice profile and sample management endpoints."""

import io
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import settings
from backend.services.voice_manager import voice_manager
from backend.services.tts_service import tts_service

router = APIRouter()


class VoiceProfileCreate(BaseModel):
    """Request model for creating a voice profile."""

    profile_id: str
    name: str
    language: str = "en"
    description: str = ""


class VoiceProfileResponse(BaseModel):
    """Response model for voice profile."""

    profile_id: str
    name: str
    language: str
    description: str
    sample_count: int
    sample_files: list[str]


@router.get("")
async def list_voice_profiles():
    """List all voice profiles."""
    profiles = voice_manager.list_voice_profiles()
    result = []

    for profile_id, profile in profiles.items():
        sample_paths = voice_manager.get_sample_paths(profile_id)
        result.append({
            "profile_id": profile_id,
            "name": profile.get("name", profile_id),
            "language": profile.get("language", "en"),
            "description": profile.get("description", ""),
            "sample_count": len(sample_paths),
            "sample_files": profile.get("sample_files", []),
        })

    return {"profiles": result}


@router.post("")
async def create_voice_profile(profile: VoiceProfileCreate):
    """Create a new voice profile."""
    existing = voice_manager.get_voice_profile(profile.profile_id)
    if existing:
        raise HTTPException(status_code=409, detail="Profile already exists")

    result = await voice_manager.add_voice_profile(
        profile_id=profile.profile_id,
        name=profile.name,
        language=profile.language,
        description=profile.description,
    )

    return {
        "profile_id": profile.profile_id,
        **result,
        "sample_count": 0,
    }


@router.get("/{profile_id}")
async def get_voice_profile(profile_id: str):
    """Get a specific voice profile."""
    profile = voice_manager.get_voice_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    sample_paths = voice_manager.get_sample_paths(profile_id)

    return {
        "profile_id": profile_id,
        "name": profile.get("name", profile_id),
        "language": profile.get("language", "en"),
        "description": profile.get("description", ""),
        "sample_count": len(sample_paths),
        "sample_files": profile.get("sample_files", []),
    }


@router.delete("/{profile_id}")
async def delete_voice_profile(profile_id: str):
    """Delete a voice profile and all its samples."""
    removed = await voice_manager.remove_voice_profile(profile_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Profile not found")

    return {"status": "deleted", "profile_id": profile_id}


@router.post("/{profile_id}/samples")
async def upload_voice_sample(
    profile_id: str,
    file: UploadFile = File(...),
):
    """Upload a voice sample WAV file."""
    profile = voice_manager.get_voice_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    # Validate file type
    if not file.filename.lower().endswith(".wav"):
        raise HTTPException(
            status_code=400,
            detail="Only WAV files are supported",
        )

    # Read file content
    content = await file.read()

    # Validate minimum size (should be at least a few KB for meaningful audio)
    if len(content) < 1000:
        raise HTTPException(
            status_code=400,
            detail="Audio file too small",
        )

    # Save the sample
    sample_path = await voice_manager.add_voice_sample(
        profile_id=profile_id,
        filename=file.filename,
        audio_data=content,
    )

    return {
        "status": "uploaded",
        "profile_id": profile_id,
        "filename": file.filename,
        "size": len(content),
    }


@router.get("/{profile_id}/samples")
async def list_voice_samples(profile_id: str):
    """List all voice samples for a profile."""
    profile = voice_manager.get_voice_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    sample_paths = voice_manager.get_sample_paths(profile_id)
    samples = []

    for path in sample_paths:
        p = Path(path)
        samples.append({
            "filename": p.name,
            "size": p.stat().st_size if p.exists() else 0,
        })

    return {"profile_id": profile_id, "samples": samples}


@router.get("/{profile_id}/samples/{filename}")
async def get_voice_sample(profile_id: str, filename: str):
    """Download a voice sample file."""
    profile = voice_manager.get_voice_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    sample_path = settings.voice_samples_dir / profile_id / filename
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="Sample not found")

    return FileResponse(
        path=sample_path,
        media_type="audio/wav",
        filename=filename,
    )


@router.delete("/{profile_id}/samples/{filename}")
async def delete_voice_sample(profile_id: str, filename: str):
    """Delete a voice sample."""
    removed = await voice_manager.remove_voice_sample(profile_id, filename)
    if not removed:
        raise HTTPException(status_code=404, detail="Sample not found")

    return {"status": "deleted", "profile_id": profile_id, "filename": filename}


class PreviewRequest(BaseModel):
    """Request model for voice preview."""

    text: str = "Hello, this is a test of the voice synthesis."


@router.post("/{profile_id}/preview")
async def preview_voice(profile_id: str, request: PreviewRequest):
    """Generate a preview audio with the voice profile."""
    profile = voice_manager.get_voice_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    sample_paths = voice_manager.get_sample_paths(profile_id)
    if not sample_paths:
        raise HTTPException(
            status_code=400,
            detail="No voice samples uploaded for this profile",
        )

    language = profile.get("language", "en")

    try:
        audio_data = await tts_service.synthesize(
            text=request.text,
            speaker_wav=sample_paths,
            language=language,
        )

        # Return as streaming response
        from fastapi.responses import StreamingResponse

        return StreamingResponse(
            io.BytesIO(audio_data),
            media_type="audio/wav",
            headers={
                "Content-Disposition": f'attachment; filename="{profile_id}_preview.wav"',
            },
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Synthesis failed: {e}")
