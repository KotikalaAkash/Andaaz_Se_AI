# Data Flow

1. User uploads audio/video via React UI -> `POST /api/recipes/process`.
2. Backend streams upload to a `tempfile.TemporaryDirectory` (enforcing `MAX_UPLOAD_MB`).
3. `inspect_media` runs `ffprobe` to validate streams and `MAX_AUDIO_DURATION_SECONDS`.
4. `extract_audio_to_wav` normalizes audio to 16 kHz mono WAV; `WhisperTranscriber` produces timestamped segments + `detected_language`.
5. If video: `extract_video_frames` samples up to 6 non-black, non-duplicate frames; `analyze_frames` queries Gemini/OpenRouter (falling back to `audio_only` on failure).
6. `fuse_evidence` aligns transcript segments with visual observations.
7. `generate_recipe` produces a Pydantic-validated `Recipe`.
8. `generate_recipe_pdf` renders the A4 PDF; `StorageAdapter` persists recording, PDF, and JSON result.
9. Temporary directory is deleted automatically on exit.
