# Model & Provider Context
- **Transcription**: `faster-whisper` (`WHISPER_MODEL_SIZE=small`, `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE_TYPE=int8`).
- **Vision**: `VISION_PROVIDER_PRIORITY=gemini,openrouter`; Gemini models: `gemini-3.8-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`.
- **Recipe Generation**: `RECIPE_PROVIDER_PRIORITY=openrouter,gemini`.
- **Environment Variables**: Configured in `backend/.env` (never committed). See `.env.example`.
