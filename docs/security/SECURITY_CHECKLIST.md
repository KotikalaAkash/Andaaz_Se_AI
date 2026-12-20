# Security Checklist
- [x] `.env` and `backend/.env` excluded in `.gitignore`
- [x] No hardcoded API keys or AWS credentials in source code
- [x] `ffprobe` media content validation enabled
- [x] `MAX_UPLOAD_MB` and `MAX_AUDIO_DURATION_SECONDS` enforced
- [x] Temporary directory cleanup verified by `test_temp_file_cleanup`
- [x] Sanitized provider error logging
