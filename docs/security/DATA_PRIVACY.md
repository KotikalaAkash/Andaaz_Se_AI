# Data Privacy
- Personal cooking recordings are processed in ephemeral temporary directories that are deleted immediately after completion or failure.
- Local development stores artifacts in `./uploads` (git-ignored).
- AWS deployment stores recordings, JSON, and PDFs in a private S3 bucket with Block Public Access enabled.
