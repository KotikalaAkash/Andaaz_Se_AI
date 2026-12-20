# Andaaz Se AI

A multimodal AI system that preserves traditional cooking knowledge by converting audio/video cooking recordings into structured, beginner-friendly recipes with traceable cross-modal evidence.

## Architecture

- **Backend (`backend/`)**: FastAPI, Pydantic v2, Faster-Whisper (CPU/INT8), FFmpeg/FFprobe, OpenCV, HTTPX, Boto3.
- **Frontend (`frontend/`)**: React, TypeScript, Vite, Tailwind CSS, Lucide icons.
- **Storage**: Local filesystem adapter for development; private Amazon S3 bucket via IAM role for AWS deployment.

## Setup

### 1. Environment Variables

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
```

Required for AI inference:
- `OPENAI_COMPATIBLE_BASE_URL` (e.g. `https://openrouter.ai/api/v1`)
- `OPENAI_API_KEY`
- `VISION_MODEL`
- `RECIPE_MODEL`

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

## API Endpoints

- `GET /health`: Application and dependency readiness.
- `POST /api/recipes/process`: Multipart upload (`file`) for `.mp4`, `.mov`, `.mp3`, `.wav`, `.m4a` (max 100 MB, max 180s).

## Testing

Backend:
```bash
cd backend
pytest -v
```

Frontend:
```bash
cd frontend
npm test
npm run build
```

## AWS Integration

Set `STORAGE_BACKEND=s3`, `AWS_REGION`, and `S3_BUCKET` (private bucket). Attach an IAM role with `s3:PutObject` and `s3:GetObject` permissions on the bucket.
