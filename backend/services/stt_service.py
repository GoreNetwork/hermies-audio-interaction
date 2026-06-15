"""Speech-to-Text service using Faster-Whisper."""

import io
import logging
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from pydub import AudioSegment

from backend.config import settings

logger = logging.getLogger(__name__)


class STTService:
    """Speech-to-Text service using Faster-Whisper with GPU acceleration."""

    def __init__(self):
        self._model = None
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the Faster-Whisper model."""
        if self._initialized:
            return

        try:
            from faster_whisper import WhisperModel

            logger.info(
                f"Loading Whisper model: {settings.whisper_model} "
                f"on {settings.whisper_device} with {settings.whisper_compute_type}"
            )

            self._model = WhisperModel(
                settings.whisper_model,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
            )

            self._initialized = True
            logger.info("Whisper model loaded successfully")

        except Exception as e:
            logger.error(f"Failed to initialize Whisper model: {e}")
            raise

    def _convert_audio_to_wav(self, audio_data: bytes, source_format: str = "webm") -> np.ndarray:
        """Convert audio data to 16kHz mono WAV format for Whisper.

        Args:
            audio_data: Raw audio bytes
            source_format: Source audio format (webm, opus, wav, etc.)

        Returns:
            numpy array of audio samples at 16kHz
        """
        try:
            # Use pydub to handle format conversion
            audio = AudioSegment.from_file(
                io.BytesIO(audio_data),
                format=source_format if source_format != "webm" else "webm",
            )

            # Convert to 16kHz mono
            audio = audio.set_frame_rate(16000).set_channels(1)

            # Export to WAV bytes
            wav_buffer = io.BytesIO()
            audio.export(wav_buffer, format="wav")
            wav_buffer.seek(0)

            # Read as numpy array
            audio_array, sample_rate = sf.read(wav_buffer)

            return audio_array.astype(np.float32)

        except Exception as e:
            logger.error(f"Audio conversion failed: {e}")
            raise

    async def transcribe(
        self,
        audio_data: bytes,
        source_format: str = "webm",
        language: str | None = None,
    ) -> dict:
        """Transcribe audio data to text.

        Args:
            audio_data: Raw audio bytes
            source_format: Audio format (webm, opus, wav)
            language: Optional language code (auto-detect if None)

        Returns:
            Dictionary with transcription results
        """
        if not self._initialized:
            raise RuntimeError("STT service not initialized")

        try:
            # Convert audio to proper format
            audio_array = self._convert_audio_to_wav(audio_data, source_format)

            # Transcribe
            segments, info = self._model.transcribe(
                audio_array,
                language=language,
                beam_size=5,
                vad_filter=True,
                vad_parameters=dict(
                    min_silence_duration_ms=500,
                ),
            )

            # Collect all segments
            text_segments = []
            full_text = ""

            for segment in segments:
                text_segments.append({
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text.strip(),
                })
                full_text += segment.text

            result = {
                "text": full_text.strip(),
                "segments": text_segments,
                "language": info.language,
                "language_probability": info.language_probability,
                "duration": info.duration,
            }

            logger.info(
                f"Transcribed {info.duration:.1f}s of audio: "
                f"'{result['text'][:50]}...' (lang: {info.language})"
            )

            return result

        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            raise

    async def transcribe_file(self, file_path: Path, language: str | None = None) -> dict:
        """Transcribe audio from a file path.

        Args:
            file_path: Path to audio file
            language: Optional language code

        Returns:
            Dictionary with transcription results
        """
        if not self._initialized:
            raise RuntimeError("STT service not initialized")

        try:
            segments, info = self._model.transcribe(
                str(file_path),
                language=language,
                beam_size=5,
                vad_filter=True,
            )

            text_segments = []
            full_text = ""

            for segment in segments:
                text_segments.append({
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text.strip(),
                })
                full_text += segment.text

            return {
                "text": full_text.strip(),
                "segments": text_segments,
                "language": info.language,
                "language_probability": info.language_probability,
                "duration": info.duration,
            }

        except Exception as e:
            logger.error(f"File transcription failed: {e}")
            raise


# Global service instance
stt_service = STTService()
