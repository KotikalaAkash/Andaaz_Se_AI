"""Media validation, audio extraction, and video frame sampling."""

import base64
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Literal, Optional

import cv2
import numpy as np

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mp3", ".wav", ".m4a"}
VIDEO_EXTENSIONS = {".mp4", ".mov"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a"}


class MediaValidationError(Exception):
    """Raised when uploaded media is invalid, unsupported, or corrupted."""


class MediaProcessingError(Exception):
    """Raised when FFmpeg or OpenCV processing fails."""


@dataclass
class MediaInfo:
    """Validated media metadata."""

    media_type: Literal["audio", "video"]
    duration_seconds: float
    has_audio: bool
    has_video: bool


@dataclass
class ExtractedFrame:
    """A sampled and compressed video frame with its timestamp and diagnostics."""

    timestamp: float
    base64_jpeg: str
    frame_id: str = ""
    width: int = 0
    height: int = 0
    size_bytes: int = 0
    selection_reason: str = "uniform_timestamp_sample"


def validate_extension(filename: str) -> str:
    """Validate file extension against allowed media types."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise MediaValidationError(f"Unsupported file extension '{ext or 'none'}'. Allowed: {allowed}")
    return ext


def inspect_media(file_path: Path, max_duration_seconds: int) -> MediaInfo:
    """Inspect media file using ffprobe to verify format, streams, and duration."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(file_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
    except FileNotFoundError as exc:
        raise MediaProcessingError("ffprobe is not installed or not available on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaValidationError("Timed out while inspecting media file.") from exc

    if proc.returncode != 0:
        raise MediaValidationError("Corrupted or unreadable media file.")

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaValidationError("Unable to parse media metadata.") from exc

    streams = payload.get("streams", [])
    fmt = payload.get("format", {})
    if not streams:
        raise MediaValidationError("No valid audio or video streams found in file.")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    has_video = any(s.get("codec_type") == "video" for s in streams)

    if not has_audio and not has_video:
        raise MediaValidationError("File contains neither audio nor video streams.")

    duration_raw = fmt.get("duration")
    if duration_raw is None:
        for stream in streams:
            if stream.get("duration") is not None:
                duration_raw = stream.get("duration")
                break

    try:
        duration = float(duration_raw)
    except (TypeError, ValueError) as exc:
        raise MediaValidationError("Could not determine media duration.") from exc

    if duration <= 0:
        raise MediaValidationError("Media duration must be greater than zero.")
    if duration > max_duration_seconds:
        raise MediaValidationError(
            f"Recording duration ({duration:.1f}s) exceeds maximum allowed {max_duration_seconds}s."
        )

    media_type: Literal["audio", "video"] = "video" if has_video else "audio"
    return MediaInfo(
        media_type=media_type,
        duration_seconds=duration,
        has_audio=has_audio,
        has_video=has_video,
    )


def extract_audio_to_wav(input_path: Path, output_wav_path: Path) -> Path:
    """Extract or normalize audio to 16 kHz mono WAV using FFmpeg."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(output_wav_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
    except FileNotFoundError as exc:
        raise MediaProcessingError("ffmpeg is not installed or not available on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaProcessingError("Timed out while extracting audio.") from exc

    if proc.returncode != 0 or not output_wav_path.exists():
        raise MediaProcessingError("Failed to extract audio stream with FFmpeg.")

    return output_wav_path


def _is_black_or_low_info(gray: np.ndarray) -> Optional[str]:
    mean_val = float(np.mean(gray))
    std_val = float(np.std(gray))
    if mean_val < 12.0 and std_val < 8.0:
        return "black_frame"
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if std_val < 6.0 and lap_var < 5.0:
        return "low_information_or_blurred"
    return None


def _is_duplicate(gray_small: np.ndarray, prev_grays: List[np.ndarray], threshold: float = 3.0) -> bool:
    for prev in prev_grays:
        if float(np.mean(cv2.absdiff(gray_small, prev))) < threshold:
            return True
    return False


def extract_video_frames(
    video_path: Path,
    max_frames: int = 6,
    max_dimension: int = 768,
    jpeg_quality: int = 80,
) -> List[ExtractedFrame]:
    """Sample up to max_frames representative frames across the video duration."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise MediaProcessingError("Unable to open video file for frame extraction.")

    try:
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if frame_count <= 0 or fps <= 0:
            raise MediaProcessingError("Video stream has invalid frame count or FPS.")

        duration = frame_count / fps
        candidate_count = min(max_frames * 3, frame_count)
        if candidate_count == 1:
            timestamps = [0.0]
        else:
            timestamps = [
                (i * duration) / candidate_count for i in range(candidate_count)
            ]

        frames: List[ExtractedFrame] = []
        fallback_frames: List[ExtractedFrame] = []
        prev_grays: List[np.ndarray] = []

        for idx_num, ts in enumerate(timestamps):
            cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue

            height, width = frame.shape[:2]
            if max(height, width) > max_dimension:
                scale = max_dimension / float(max(height, width))
                new_w = max(1, int(width * scale))
                new_h = max(1, int(height * scale))
                frame = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
                height, width = frame.shape[:2]

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray_small = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)

            ok_enc, buf = cv2.imencode(
                ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
            )
            if not ok_enc:
                continue

            raw_bytes = buf.tobytes()
            b64 = base64.b64encode(raw_bytes).decode("ascii")
            ef = ExtractedFrame(
                timestamp=round(ts, 2),
                base64_jpeg=b64,
                frame_id=f"frame_{idx_num + 1}",
                width=width,
                height=height,
                size_bytes=len(raw_bytes),
                selection_reason="representative_timestamp_sample",
            )
            if len(fallback_frames) < max_frames:
                fallback_frames.append(ef)

            if _is_black_or_low_info(gray) is not None:
                continue
            if _is_duplicate(gray_small, prev_grays):
                continue

            prev_grays.append(gray_small)
            frames.append(ef)
            if len(frames) >= max_frames:
                break

        return frames if frames else fallback_frames[:max_frames]
    finally:
        cap.release()
