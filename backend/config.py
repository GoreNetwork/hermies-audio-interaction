"""Application configuration using Pydantic Settings."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Discord Configuration
    discord_bot_token: str = ""
    hermes_bot_user_id: str = ""
    discord_channel_id: str = ""  # Channel for bot communication (bots can't DM each other)

    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # Whisper STT Configuration
    whisper_model: str = "large-v3"
    whisper_device: str = "cuda"
    whisper_compute_type: str = "float16"

    # XTTS TTS Configuration
    xtts_device: str = "cuda"

    # Paths
    voice_samples_dir: Path = Path("data/voice_samples")
    voice_embeddings_dir: Path = Path("data/voice_embeddings")
    bots_config_path: Path = Path("data/config/bots.json")

    # Timeouts
    discord_response_timeout: int = 60

    def ensure_directories(self) -> None:
        """Create necessary directories if they don't exist."""
        self.voice_samples_dir.mkdir(parents=True, exist_ok=True)
        self.voice_embeddings_dir.mkdir(parents=True, exist_ok=True)
        self.bots_config_path.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
