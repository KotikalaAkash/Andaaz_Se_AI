# AWS Architecture: Andaaz Se AI

## Current vs. Proposed Deployment Status
- **Implemented in Code**: `S3StorageAdapter` in `backend/app/storage.py` (private S3 bucket, SSE-AES256, IAM role credentials) and CloudWatch-compatible structured logging.
- **Proposed Target Infrastructure** (not yet provisioned):
  - **AWS Amplify**: Hosts the React/Vite frontend (`frontend/dist`).
  - **Amazon ECS (Fargate)**: Hosts the containerized FastAPI + FFmpeg + Faster-Whisper backend (`backend/Dockerfile`).
  - **Amazon S3**: Private bucket for uploaded recordings, JSON results, and generated PDFs.
  - **Amazon CloudWatch**: Collects container logs and latency/error metrics.

## Security Boundaries
- ECS Task Role grants `s3:PutObject` and `s3:GetObject` scoped to `arn:aws:s3:::<S3_BUCKET>/*`.
- S3 Block Public Access is enabled; no presigned URLs or credentials are logged.
