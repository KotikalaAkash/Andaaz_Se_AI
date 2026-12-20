# Functional Requirements

- **FR-001 (Media Upload & Validation)**: The system shall accept `.mp4`, `.mov`, `.mp3`, `.wav`, and `.m4a` files up to `MAX_UPLOAD_MB` (default 100 MB) and `MAX_AUDIO_DURATION_SECONDS` (default 1800s), validated via `ffprobe`.
- **FR-002 (Audio Extraction)**: The system shall extract/normalize audio streams to 16 kHz mono WAV using `ffmpeg`, and handle videos without an audio stream gracefully.
- **FR-003 (Multilingual Transcription)**: The system shall transcribe speech using Faster-Whisper with `language=None` (auto-detection), `task="transcribe"`, and `vad_filter=True`, preserving original-language transcripts and timestamps.
- **FR-004 (Video Frame Sampling)**: For video inputs, the system shall sample up to 6 representative frames across the full duration, filtering black/low-information and duplicate frames.
- **FR-005 (Vision Analysis & Fallback)**: The system shall analyze extracted frames using `VISION_PROVIDER_PRIORITY` (default `gemini,openrouter`) with bounded retry on transient 5xx/429 errors, and fall back to `audio_only` mode if all vision providers fail.
- **FR-006 (Cross-Modal Evidence Fusion)**: The system shall align transcript segments with nearby visual observations using timestamps.
- **FR-007 (Structured Recipe Generation)**: The system shall generate a Pydantic-validated `Recipe` in English using `RECIPE_PROVIDER_PRIORITY` (default `openrouter,gemini`), retrying once on JSON/schema validation failure.
- **FR-008 (PDF Export)**: The system shall automatically generate an A4 recipe PDF after pipeline completion and expose `GET /api/recipes/{job_id}/pdf`.
