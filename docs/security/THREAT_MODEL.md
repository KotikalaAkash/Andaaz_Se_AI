# Threat Model
- **Untrusted Media Uploads**: Mitigated by chunked streaming size cap (`413`), extension allowlist (`400`), `ffprobe` validation, and isolated `tempfile.TemporaryDirectory` cleanup.
- **Prompt Injection via Transcript**: Transcripts are passed as structured JSON data in the user message, separated from `RECIPE_SYSTEM_PROMPT`; output is strictly validated by Pydantic `Recipe`.
- **Secret Leakage**: Logs record only `job_id`, `provider`, `model`, `status`, and sanitized error class/prefix.
- **CORS**: Restricted to `CORS_ORIGINS` list.
