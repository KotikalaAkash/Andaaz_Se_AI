# API Specification

## `GET /health`
Returns `HealthResponse` (HTTP 200):
- `status`, `app_env`, `storage_backend`, `ffmpeg_available`, `ffprobe_available`, `ai_provider_priority`, `max_audio_duration_seconds`, `openrouter_configured`, `gemini_configured`, `vision_configured`, `recipe_model_configured`.

## `POST /api/recipes/process`
- **Request**: `multipart/form-data` with `file` (`.mp4`, `.mov`, `.mp3`, `.wav`, `.m4a`).
- **Responses**:
  - `200 OK`: `ProcessRecipeResponse` (`recipe`, `transcript_segments`, `transcription_segments`, `transcript_original`, `detected_language`, `language_probability`, `transcription_duration_seconds`, `visual_observations`, `evidence_references`, `warnings`, `metadata`).
  - `400 Bad Request`: Unsupported extension, empty file, corrupted media, or duration > `MAX_AUDIO_DURATION_SECONDS`.
  - `413 Payload Too Large`: File size > `MAX_UPLOAD_MB`.
  - `500 Internal Server Error` / `502 Bad Gateway`: FFmpeg/Whisper/Recipe provider failure.

## `GET /api/recipes/{job_id}/pdf`
- **Responses**:
  - `200 OK`: `application/pdf` attachment (`recipe_{job_id}.pdf`).
  - `404 Not Found`: PDF not found for `job_id`.
