# Andaaz Se AI

**Preserving Traditional Cooking Knowledge Through Multimodal Evidence Fusion**

> *"Record your dadi making gajar ka halwa and turn her running commentary into a recipe a first-timer can follow—keeping the cues that matter, like how the carrots should look before the milk goes in."*

---

## Why Andaaz Se AI?

Traditional family recipes are passed down orally in regional languages using intuitive expressions like *"thoda sa"* or *"కొంచెం"*. Written recipes lose the visual cues, timing, and spoken wisdom of the cook.

**Andaaz Se AI** converts real-world cooking audio and video recordings (up to 30 minutes) into structured, beginner-friendly recipes and downloadable **A4 editorial PDFs** by fusing:
1. **What the cook says** (Amazon Transcribe + Faster-Whisper multilingual speech-to-text)
2. **What the food looks like** (OpenCV representative frame sampling + Gemini Vision)
3. **Cross-modal evidence fusion** (Strands Agents SDK + Pydantic-validated structured JSON)

---

## Key Features

- **Multilingual Indian-Language Support**: Automatic language detection for Telugu, Hindi, Tamil, Kannada, Malayalam, English, and code-switched speech—preserving original transcripts without forcing English transcription.
- **Cross-Modal Evidence Fusion**: Aligns timestamped speech segments with nearby visual observations so every step is grounded in audio, visual, or combined evidence.
- **Factuality First**: Never invents cooking temperatures, timings, or measurements; preserves vague expressions like *"thoda sa"* safely.
- **Resilient Provider Routing**:
  - **Transcription**: Amazon Transcribe batch (S3) with automatic fallback to CPU-compatible `Faster-Whisper` (`int8`) and no-VAD retry.
  - **Vision**: `VISION_PROVIDER_PRIORITY=gemini,openrouter` with bounded exponential backoff + jitter and automatic model switching (`gemini-3.8-flash` → `gemini-3.5-flash` → `gemini-3.5-flash-lite`).
  - **Recipe Synthesis**: Strands Agents SDK (`strands-agents[openai]`) with custom evidence tools and fallback to OpenRouter/Gemini structured JSON generation.
- **Automatic A4 Recipe PDF**: Generates an editorial PDF with cover frame, ingredients table, and chronological steps paired with matched video frames.

---

## Architecture & AWS Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons (AWS Amplify Hosting) |
| **Backend** | FastAPI, Pydantic v2, FFmpeg/FFprobe, OpenCV, ReportLab (Amazon ECS Fargate / ECR) |
| **Storage** | Amazon S3 (private bucket, SSE-AES256, IAM task role) + Local dev adapter |
| **Transcription** | Amazon Transcribe (`IdentifyLanguage=True`) + Faster-Whisper fallback |
| **Agent & LLMs** | Strands Agents SDK + OpenRouter + Google Gemini (`google-genai`) |

---

## Quick Start

### 1. Environment Configuration
Copy `.env.example` to `backend/.env` and configure your keys:
```env
AI_PROVIDER_PRIORITY=openrouter,gemini
RECIPE_PROVIDER_PRIORITY=openrouter,gemini
VISION_PROVIDER_PRIORITY=gemini,openrouter

OPENROUTER_API_KEY=your_openrouter_key
OPENROUTER_RECIPE_MODEL=deepseek/deepseek-v4-flash-0731
GEMINI_API_KEY=your_gemini_key
GEMINI_VISION_MODEL=gemini-3.8-flash
GEMINI_RECIPE_MODEL=gemini-3.5-flash

STORAGE_BACKEND=local
MAX_AUDIO_DURATION_SECONDS=1800
```

### 2. Run with Docker Compose
```powershell
docker compose up --build
```
- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000` (`GET /health`)

### 3. Run Locally (Without Docker)
**Backend:**
```powershell
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
**Frontend:**
```powershell
cd frontend
npm install
npm run dev
```

---

## Testing & AI Evaluation

- **Backend Tests** (`38 passed`):
  ```powershell
  cd backend; python -m pytest -v
  ```
- **Frontend Tests & Build** (`5 passed`):
  ```powershell
  cd frontend; npm test; npm run build
  ```
- **Offline AI Evaluation Harness**:
  ```powershell
  python evals/run_eval.py
  ```

---

## Documentation
- [Requirements & User Stories](docs/requirements/PRD.md)
- [System Architecture & API Spec](docs/specs/SYSTEM_ARCHITECTURE.md)
- [AWS Deployment Guide (`ap-southeast-2`)](docs/AWS_DEPLOYMENT.md)
- [Security & Threat Model](docs/security/SECURITY_REQUIREMENTS.md)
