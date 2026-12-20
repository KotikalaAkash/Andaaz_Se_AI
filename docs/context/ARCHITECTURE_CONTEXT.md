# Architecture Context
- **Backend**: FastAPI (`backend/app/main.py`), Pydantic v2 (`backend/app/schemas.py`), Storage (`backend/app/storage.py` with `LocalStorageAdapter` and `S3StorageAdapter`).
- **Frontend**: React + TypeScript + Vite + Tailwind CSS (`frontend/src/App.tsx`).
- **Containerization**: `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`.
