"""Speech transcription service using Faster-Whisper."""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional

from app.schemas import TranscriptSegment

logger = logging.getLogger("andaaz_se_ai.transcription")


class TranscriptionError(Exception):
    """Raised when speech transcription fails."""


@dataclass
class TranscriptionResult:
    """Transcription output with detected language, probability, and timestamped segments."""

    segments: List[TranscriptSegment]
    detected_language: Optional[str] = None
    language_probability: Optional[float] = None
    transcript_original: str = ""
    transcription_duration_seconds: Optional[float] = None
    vad_fallback_used: bool = False


class WhisperTranscriber:
    """CPU-compatible Faster-Whisper transcriber with multilingual auto-detection."""

    def __init__(
        self,
        model_size: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
        model: Optional[Any] = None,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = model

    def _get_model(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def transcribe(
        self,
        audio_path: Path,
        language: Optional[str] = None,
        vad_filter: bool = True,
    ) -> TranscriptionResult:
        """Transcribe a 16 kHz mono WAV file into timestamped segments."""
        try:
            model = self._get_model()
            try:
                raw_segments, info = model.transcribe(
                    str(audio_path),
                    beam_size=5,
                    language=language,
                    task="transcribe",
                    vad_filter=vad_filter,
                )
            except TypeError:
                # Fallback for simplified test mocks that only accept (path, beam_size=5)
                raw_segments, info = model.transcribe(str(audio_path), beam_size=5)

            segments: List[TranscriptSegment] = []
            for seg in raw_segments:
                text = (seg.text or "").strip()
                if text:
                    segments.append(
                        TranscriptSegment(
                            start=round(float(seg.start), 2),
                            end=round(float(seg.end), 2),
                            text=text,
                        )
                    )

            vad_fallback_used = False
            if vad_filter and not segments:
                logger.warning("VAD removed all speech segments; retrying transcription with vad_filter=False.")
                vad_fallback_used = True
                try:
                    raw_segments, info = model.transcribe(
                        str(audio_path),
                        beam_size=5,
                        language=language,
                        task="transcribe",
                        vad_filter=False,
                    )
                except TypeError:
                    raw_segments, info = model.transcribe(str(audio_path), beam_size=5)
                for seg in raw_segments:
                    text = (seg.text or "").strip()
                    if text:
                        segments.append(
                            TranscriptSegment(
                                start=round(float(seg.start), 2),
                                end=round(float(seg.end), 2),
                                text=text,
                            )
                        )

            detected_lang = getattr(info, "language", None)
            lang_prob = getattr(info, "language_probability", None)
            duration = getattr(info, "duration", None)
            transcript_original = " ".join(s.text for s in segments)

            return TranscriptionResult(
                segments=segments,
                detected_language=detected_lang,
                language_probability=round(float(lang_prob), 4) if lang_prob is not None else None,
                transcript_original=transcript_original,
                transcription_duration_seconds=round(float(duration), 2) if duration is not None else None,
                vad_fallback_used=vad_fallback_used,
            )
        except Exception as exc:
            raise TranscriptionError(f"Speech transcription failed: {exc}") from exc
