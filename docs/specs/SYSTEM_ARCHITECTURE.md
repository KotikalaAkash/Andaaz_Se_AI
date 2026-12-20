# System Architecture: Andaaz Se AI

## Components
1. **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS single-page application. Communicates with `/api/recipes/process` and `/api/recipes/{job_id}/pdf`.
2. **API Layer (`backend/app/main.py`)**: FastAPI application with CORS, structured error handling, `/health`, `/api/recipes/process`, and `/api/recipes/{job_id}/pdf`.
3. **Media Pipeline (`backend/app/media.py`)**: `ffprobe` validation, `ffmpeg` 16 kHz mono WAV extraction, and OpenCV representative frame sampling (max 6 frames).
4. **Transcription (`backend/app/transcription.py`)**: CPU-compatible `faster-whisper` (`int8`) with `language=None` and `vad_filter=True`.
5. **Vision (`backend/app/vision.py`)**: `VISION_PROVIDER_PRIORITY` (`gemini,openrouter`) with bounded retry and model switching (`gemini-3.8-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`).
6. **Evidence Fusion (`backend/app/fusion.py`)**: Timestamp-window alignment between speech segments and visual observations.
7. **Recipe Generator (`backend/app/recipe_generator.py`)**: `RECIPE_PROVIDER_PRIORITY` (`openrouter,gemini`) with Pydantic validation and 1-retry feedback loop.
8. **PDF Generator (`backend/app/pdf_generator.py`)**: ReportLab A4 editorial PDF generator.
9. **Storage (`backend/app/storage.py`)**: `LocalStorageAdapter` for local dev; `S3StorageAdapter` (private SSE-AES256) for AWS.
