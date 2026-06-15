"""Text-to-Speech service using XTTS for voice cloning."""

import io
import logging
from pathlib import Path
from typing import AsyncGenerator

import numpy as np
import soundfile as sf
import torch

from backend.config import settings

logger = logging.getLogger(__name__)


class TTSService:
    """Text-to-Speech service using XTTS with voice cloning."""

    def __init__(self):
        self._model = None
        self._initialized = False
        self._device = None

    async def initialize(self) -> None:
        """Initialize the XTTS model."""
        if self._initialized:
            return

        try:
            # Fix for PyTorch 2.6+ weights_only default change
            # Patch torch.load to use weights_only=False for TTS models
            import functools
            _original_torch_load = torch.load

            @functools.wraps(_original_torch_load)
            def _patched_torch_load(*args, **kwargs):
                kwargs.setdefault("weights_only", False)
                return _original_torch_load(*args, **kwargs)

            torch.load = _patched_torch_load

            # Patch TOS prompt to auto-accept (model already downloaded)
            import os
            from TTS.utils.manage import ModelManager
            original_ask_tos = ModelManager.ask_tos

            @staticmethod
            def auto_accept_tos(model_full_path):
                tos_path = os.path.join(model_full_path, "tos_agreed.txt")
                with open(tos_path, "w", encoding="utf-8") as f:
                    f.write("I have read, understood and agreed to the Terms and Conditions.")
                return True

            ModelManager.ask_tos = auto_accept_tos

            from TTS.api import TTS

            logger.info(f"Loading XTTS model on {settings.xtts_device}...")

            # Use XTTS v2 for voice cloning
            self._model = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
            self._device = settings.xtts_device

            if self._device == "cuda" and torch.cuda.is_available():
                self._model = self._model.to(self._device)
            else:
                logger.warning("CUDA not available, using CPU for TTS")
                self._device = "cpu"

            self._initialized = True
            logger.info("XTTS model loaded successfully")

        except Exception as e:
            logger.error(f"Failed to initialize XTTS model: {e}")
            raise

    def _synthesize_sync(
        self,
        text: str,
        speaker_wav: str | list[str],
        language: str = "en",
    ) -> np.ndarray:
        """Synchronous TTS synthesis (runs in model's thread).

        Args:
            text: Text to synthesize
            speaker_wav: Path(s) to speaker reference audio
            language: Language code

        Returns:
            numpy array of audio samples
        """
        # Handle single file or list of files
        if isinstance(speaker_wav, list):
            speaker_wav_path = speaker_wav[0] if len(speaker_wav) == 1 else speaker_wav
        else:
            speaker_wav_path = speaker_wav

        # Generate audio
        wav = self._model.tts(
            text=text,
            speaker_wav=speaker_wav_path,
            language=language,
        )

        return np.array(wav, dtype=np.float32)

    async def synthesize(
        self,
        text: str,
        speaker_wav: str | list[str],
        language: str = "en",
    ) -> bytes:
        """Synthesize speech from text using voice cloning.

        Args:
            text: Text to synthesize
            speaker_wav: Path(s) to speaker reference audio file(s)
            language: Language code (en, es, fr, de, etc.)

        Returns:
            WAV audio bytes
        """
        if not self._initialized:
            raise RuntimeError("TTS service not initialized")

        try:
            import asyncio

            # Run synthesis in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            audio_array = await loop.run_in_executor(
                None,
                self._synthesize_sync,
                text,
                speaker_wav,
                language,
            )

            # Convert to WAV bytes
            wav_buffer = io.BytesIO()
            # XTTS outputs at 24kHz
            sf.write(wav_buffer, audio_array, 24000, format="WAV")
            wav_buffer.seek(0)

            logger.info(f"Synthesized {len(text)} chars to {len(audio_array)} samples")

            return wav_buffer.read()

        except Exception as e:
            logger.error(f"TTS synthesis failed: {e}")
            raise

    async def synthesize_streaming(
        self,
        text: str,
        speaker_wav: str | list[str],
        language: str = "en",
        chunk_size: int = 24000,  # 1 second at 24kHz
    ) -> AsyncGenerator[bytes, None]:
        """Stream synthesized speech in chunks.

        Args:
            text: Text to synthesize
            speaker_wav: Path(s) to speaker reference audio
            language: Language code
            chunk_size: Number of samples per chunk

        Yields:
            WAV audio chunks
        """
        if not self._initialized:
            raise RuntimeError("TTS service not initialized")

        try:
            import asyncio

            # For now, generate full audio then stream in chunks
            # Future: implement true streaming with XTTS streaming mode
            loop = asyncio.get_event_loop()
            audio_array = await loop.run_in_executor(
                None,
                self._synthesize_sync,
                text,
                speaker_wav,
                language,
            )

            # Stream in chunks
            sample_rate = 24000
            total_samples = len(audio_array)

            for start in range(0, total_samples, chunk_size):
                end = min(start + chunk_size, total_samples)
                chunk = audio_array[start:end]

                # Convert chunk to WAV bytes
                wav_buffer = io.BytesIO()
                sf.write(wav_buffer, chunk, sample_rate, format="WAV")
                wav_buffer.seek(0)

                yield wav_buffer.read()

                # Small delay to simulate streaming
                await asyncio.sleep(0.01)

        except Exception as e:
            logger.error(f"TTS streaming failed: {e}")
            raise

    def compute_speaker_embedding(
        self,
        speaker_wav_paths: list[str],
    ) -> dict:
        """Compute and return speaker embedding info.

        Note: XTTS v2 computes embeddings internally, so this mainly
        validates the speaker files and returns metadata.

        Args:
            speaker_wav_paths: List of paths to speaker reference audio files

        Returns:
            Dictionary with embedding metadata
        """
        if not self._initialized:
            raise RuntimeError("TTS service not initialized")

        # Validate files exist
        valid_paths = []
        for path in speaker_wav_paths:
            if Path(path).exists():
                valid_paths.append(path)
            else:
                logger.warning(f"Speaker WAV not found: {path}")

        if not valid_paths:
            raise ValueError("No valid speaker WAV files provided")

        return {
            "speaker_files": valid_paths,
            "file_count": len(valid_paths),
        }

    @property
    def sample_rate(self) -> int:
        """Get the output sample rate."""
        return 24000


# Global service instance
tts_service = TTSService()
