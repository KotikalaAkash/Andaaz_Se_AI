# Security Requirements
- **SEC-001**: All API keys (`OPENROUTER_API_KEY`, `GEMINI_API_KEY`) must be loaded from environment variables and never logged or returned in `/health` or error responses.
- **SEC-002**: Uploaded files must be validated by extension (`.mp4`, `.mov`, `.mp3`, `.wav`, `.m4a`), size (`MAX_UPLOAD_MB`), and actual media stream inspection (`ffprobe`).
- **SEC-003**: Filenames must be sanitized via `os.path.basename` before storage key construction to prevent path traversal.
- **SEC-004**: S3 objects must be private with `ServerSideEncryption: AES256` and IAM role credentials.
