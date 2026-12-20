# Acceptance Criteria

- **AC-001**: Uploading a valid `.mp3` or `.mp4` within size/duration limits returns HTTP 200 with a schema-valid `ProcessRecipeResponse` and `metadata.pdf_url`.
- **AC-002**: Uploading an unsupported extension returns HTTP 400; exceeding `MAX_UPLOAD_MB` returns HTTP 413; exceeding `MAX_AUDIO_DURATION_SECONDS` returns HTTP 400.
- **AC-003**: `GET /api/recipes/{job_id}/pdf` returns HTTP 200 with `Content-Type: application/pdf` and valid `%PDF-` bytes.
- **AC-004**: If all vision providers fail, `POST /api/recipes/process` still returns HTTP 200 with `metadata.mode == "audio_only"` and a visible warning.
- **AC-005**: The frontend displays the recipe title, description, ingredients, chronological steps, timestamps, language/duration badges, and Download PDF button without displaying an Uncertainties/Missing Information block.
