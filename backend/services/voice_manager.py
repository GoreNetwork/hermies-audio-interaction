"""Voice manager for bot/voice profile mapping and sample management."""

import json
import logging
import shutil
from pathlib import Path
from typing import Any

import aiofiles

from backend.config import settings

logger = logging.getLogger(__name__)


class VoiceManager:
    """Manages voice profiles, samples, and bot-to-voice mappings."""

    def __init__(self):
        self._config: dict[str, Any] = {"bots": {}, "voice_profiles": {}}
        self._initialized = False

    async def initialize(self) -> None:
        """Load configuration from file."""
        if self._initialized:
            return

        try:
            if settings.bots_config_path.exists():
                async with aiofiles.open(settings.bots_config_path, "r") as f:
                    content = await f.read()
                    self._config = json.loads(content)
                logger.info(
                    f"Loaded {len(self._config.get('bots', {}))} bots and "
                    f"{len(self._config.get('voice_profiles', {}))} voice profiles"
                )
            else:
                logger.warning("Bot config file not found, using defaults")
                await self._save_config()

            self._initialized = True

        except Exception as e:
            logger.error(f"Failed to load voice manager config: {e}")
            raise

    async def _save_config(self) -> None:
        """Save configuration to file."""
        settings.bots_config_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(settings.bots_config_path, "w") as f:
            await f.write(json.dumps(self._config, indent=2))

    # Bot management

    def get_bot(self, bot_id: str) -> dict | None:
        """Get bot configuration by ID."""
        return self._config.get("bots", {}).get(bot_id)

    def list_bots(self) -> dict[str, dict]:
        """List all configured bots."""
        return self._config.get("bots", {})

    async def add_bot(
        self,
        bot_id: str,
        name: str,
        discord_user_id: str,
        voice_profile: str,
        description: str = "",
    ) -> dict:
        """Add or update a bot configuration.

        Args:
            bot_id: Unique bot identifier
            name: Display name for the bot
            discord_user_id: Discord user ID for the bot
            voice_profile: ID of the voice profile to use
            description: Optional description

        Returns:
            The bot configuration
        """
        bot_config = {
            "name": name,
            "discord_user_id": discord_user_id,
            "voice_profile": voice_profile,
            "description": description,
        }

        if "bots" not in self._config:
            self._config["bots"] = {}

        self._config["bots"][bot_id] = bot_config
        await self._save_config()

        logger.info(f"Added/updated bot: {bot_id}")
        return bot_config

    async def remove_bot(self, bot_id: str) -> bool:
        """Remove a bot configuration.

        Args:
            bot_id: Bot identifier to remove

        Returns:
            True if removed, False if not found
        """
        if bot_id in self._config.get("bots", {}):
            del self._config["bots"][bot_id]
            await self._save_config()
            logger.info(f"Removed bot: {bot_id}")
            return True
        return False

    # Voice profile management

    def get_voice_profile(self, profile_id: str) -> dict | None:
        """Get voice profile by ID."""
        return self._config.get("voice_profiles", {}).get(profile_id)

    def list_voice_profiles(self) -> dict[str, dict]:
        """List all voice profiles."""
        return self._config.get("voice_profiles", {})

    async def add_voice_profile(
        self,
        profile_id: str,
        name: str,
        language: str = "en",
        description: str = "",
    ) -> dict:
        """Add or update a voice profile.

        Args:
            profile_id: Unique profile identifier
            name: Display name for the profile
            language: Language code
            description: Optional description

        Returns:
            The voice profile configuration
        """
        # Create sample directory
        sample_dir = settings.voice_samples_dir / profile_id
        sample_dir.mkdir(parents=True, exist_ok=True)

        profile_config = {
            "name": name,
            "sample_files": [],
            "language": language,
            "description": description,
        }

        if "voice_profiles" not in self._config:
            self._config["voice_profiles"] = {}

        self._config["voice_profiles"][profile_id] = profile_config
        await self._save_config()

        logger.info(f"Added/updated voice profile: {profile_id}")
        return profile_config

    async def remove_voice_profile(self, profile_id: str) -> bool:
        """Remove a voice profile and its samples.

        Args:
            profile_id: Profile identifier to remove

        Returns:
            True if removed, False if not found
        """
        if profile_id in self._config.get("voice_profiles", {}):
            # Remove sample directory
            sample_dir = settings.voice_samples_dir / profile_id
            if sample_dir.exists():
                shutil.rmtree(sample_dir)

            # Remove embedding cache
            embedding_file = settings.voice_embeddings_dir / f"{profile_id}.json"
            if embedding_file.exists():
                embedding_file.unlink()

            del self._config["voice_profiles"][profile_id]
            await self._save_config()

            logger.info(f"Removed voice profile: {profile_id}")
            return True
        return False

    # Voice sample management

    def get_sample_paths(self, profile_id: str) -> list[str]:
        """Get full paths to voice sample files for a profile.

        Args:
            profile_id: Voice profile identifier

        Returns:
            List of absolute paths to sample WAV files
        """
        profile = self.get_voice_profile(profile_id)
        if not profile:
            return []

        sample_dir = settings.voice_samples_dir / profile_id
        if not sample_dir.exists():
            return []

        # Get all WAV files in the sample directory
        sample_files = list(sample_dir.glob("*.wav"))
        return [str(f.absolute()) for f in sample_files]

    async def add_voice_sample(
        self,
        profile_id: str,
        filename: str,
        audio_data: bytes,
    ) -> str:
        """Add a voice sample to a profile.

        Args:
            profile_id: Voice profile identifier
            filename: Original filename
            audio_data: WAV audio bytes

        Returns:
            Path to saved sample file
        """
        profile = self.get_voice_profile(profile_id)
        if not profile:
            raise ValueError(f"Voice profile not found: {profile_id}")

        # Ensure sample directory exists
        sample_dir = settings.voice_samples_dir / profile_id
        sample_dir.mkdir(parents=True, exist_ok=True)

        # Save the file
        # Sanitize filename
        safe_filename = "".join(c for c in filename if c.isalnum() or c in "._-")
        if not safe_filename.endswith(".wav"):
            safe_filename += ".wav"

        sample_path = sample_dir / safe_filename

        async with aiofiles.open(sample_path, "wb") as f:
            await f.write(audio_data)

        # Update profile's sample list
        sample_files = profile.get("sample_files", [])
        if safe_filename not in sample_files:
            sample_files.append(safe_filename)
            self._config["voice_profiles"][profile_id]["sample_files"] = sample_files
            await self._save_config()

        # Invalidate embedding cache
        await self._invalidate_embedding_cache(profile_id)

        logger.info(f"Added voice sample to {profile_id}: {safe_filename}")
        return str(sample_path)

    async def remove_voice_sample(self, profile_id: str, filename: str) -> bool:
        """Remove a voice sample from a profile.

        Args:
            profile_id: Voice profile identifier
            filename: Sample filename to remove

        Returns:
            True if removed, False if not found
        """
        profile = self.get_voice_profile(profile_id)
        if not profile:
            return False

        sample_path = settings.voice_samples_dir / profile_id / filename
        if sample_path.exists():
            sample_path.unlink()

            # Update profile's sample list
            sample_files = profile.get("sample_files", [])
            if filename in sample_files:
                sample_files.remove(filename)
                self._config["voice_profiles"][profile_id]["sample_files"] = sample_files
                await self._save_config()

            # Invalidate embedding cache
            await self._invalidate_embedding_cache(profile_id)

            logger.info(f"Removed voice sample from {profile_id}: {filename}")
            return True

        return False

    async def _invalidate_embedding_cache(self, profile_id: str) -> None:
        """Invalidate cached embedding for a voice profile.

        Args:
            profile_id: Voice profile identifier
        """
        embedding_file = settings.voice_embeddings_dir / f"{profile_id}.json"
        if embedding_file.exists():
            embedding_file.unlink()
            logger.info(f"Invalidated embedding cache for: {profile_id}")

    # Bot voice resolution

    def get_bot_voice_samples(self, bot_id: str) -> list[str]:
        """Get voice sample paths for a bot.

        Args:
            bot_id: Bot identifier

        Returns:
            List of paths to voice sample files
        """
        bot = self.get_bot(bot_id)
        if not bot:
            logger.warning(f"Bot not found: {bot_id}")
            return []

        voice_profile_id = bot.get("voice_profile")
        if not voice_profile_id:
            logger.warning(f"No voice profile configured for bot: {bot_id}")
            return []

        return self.get_sample_paths(voice_profile_id)

    def get_bot_language(self, bot_id: str) -> str:
        """Get the language code for a bot's voice.

        Args:
            bot_id: Bot identifier

        Returns:
            Language code (defaults to 'en')
        """
        bot = self.get_bot(bot_id)
        if not bot:
            return "en"

        voice_profile_id = bot.get("voice_profile")
        if not voice_profile_id:
            return "en"

        profile = self.get_voice_profile(voice_profile_id)
        if not profile:
            return "en"

        return profile.get("language", "en")


# Global service instance
voice_manager = VoiceManager()
