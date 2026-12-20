# Non-Functional Requirements

- **NFR-001 (Reliability)**: Transient provider errors (HTTP 408, 429, 500, 502, 503, 504) shall be retried with bounded exponential backoff + jitter (max 2 retries per model). Non-retryable errors (400, 401, 402, 403) shall fail fast to the next provider.
- **NFR-002 (Performance)**: Video payloads to vision APIs shall be bounded to at most 6 frames resized to max 768px and JPEG-compressed.
- **NFR-003 (Multilingual Support)**: Supports Telugu, Hindi, Tamil, Kannada, Malayalam, English, and code-switched speech without forcing English transcription.
- **NFR-004 (Accessibility & UX)**: The React UI shall provide clear stage-based progress, accessible form controls, responsive layout, and clean error reporting.
- **NFR-005 (Data Privacy & Cleanup)**: Temporary media directories shall be cleaned up immediately after processing; S3 uploads shall use private SSE-AES256 encryption.
- **NFR-006 (Security)**: Secrets and API keys shall never be hardcoded or logged.
