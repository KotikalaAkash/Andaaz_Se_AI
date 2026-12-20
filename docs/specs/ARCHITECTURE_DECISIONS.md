# Architecture Decisions (ADRs)

- **ADR-001 (Monolith FastAPI + React)**: Chosen over microservices/Celery/Redis to keep deployment simple for a hackathon while supporting 30-minute recordings.
- **ADR-002 (Independent Provider Priorities)**: `RECIPE_PROVIDER_PRIORITY=openrouter,gemini` and `VISION_PROVIDER_PRIORITY=gemini,openrouter` allow routing around OpenRouter vision billing limits (HTTP 402) without sacrificing OpenRouter recipe generation.
- **ADR-003 (CPU INT8 Faster-Whisper)**: Enables local and container execution without requiring a GPU.
- **ADR-004 (ReportLab for PDF)**: Pure-Python A4 PDF generation with `KeepTogether` and aspect-ratio image scaling, avoiding headless browser dependencies.
