# AGENTS.md — Andaaz Se AI

## Project Purpose
Andaaz Se AI converts traditional cooking audio/video recordings (including Indian regional languages) into structured recipes and downloadable A4 PDFs using cross-modal evidence fusion.

## Protected Production Modules
Do not rewrite or break these working modules without explicit approval:
- `backend/app/media.py` (FFprobe validation, FFmpeg 16 kHz mono extraction, OpenCV frame sampling)
- `backend/app/transcription.py` (Faster-Whisper multilingual transcription)
- `backend/app/vision.py` (Gemini + OpenRouter vision with bounded retry & 402/503 handling)
- `backend/app/recipe_generator.py` (OpenRouter + Gemini structured JSON generation)
- `backend/app/fusion.py` (Cross-modal timestamp alignment)
- `backend/app/pdf_generator.py` (ReportLab A4 PDF export)

## Rules for AI Coding Agents
1. Always inspect existing files before editing.
2. Never hardcode API keys, AWS credentials, or `.env` values.
3. Run `cd backend; python -m pytest -v` and `cd frontend; npm test; npm run build` after changes.
4. Provide a concise summary of exact files changed and observed test results.
