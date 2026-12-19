# Andaaz Se

Andaaz Se transforms traditional cooking videos into structured, easy-to-follow recipes.

## Current Status: Phase 5 — Gemini Vision Analysis Integration

- Modular FastAPI backend (`backend/`) with separate `development` and `production` configuration
- `GET /api/health`, `POST /api/videos/upload`, `GET /api/videos/{video_id}`
- `POST /api/videos/{video_id}/process`, `GET /api/videos/{video_id}/processing` (FFmpeg & FFprobe)
- `POST /api/videos/{video_id}/transcribe`, `GET /api/videos/{video_id}/transcription` (Amazon Transcribe adapter)
- `POST /api/videos/{video_id}/analyze-visuals`, `GET /api/videos/{video_id}/visual-analysis` (Gemini vision frame analysis)
- React + Vite + Tailwind CSS frontend (`frontend/`) with upload progress, media processing, speech-to-text, and Gemini visual analysis cards

## Prerequisites

- **FFmpeg & FFprobe** on `PATH` (or configured via `FFMPEG_PATH` / `FFPROBE_PATH`):
  ```powershell
  winget install Gyan.FFmpeg
  ```
- **Gemini API Configuration**:
  - Set `GEMINI_API_KEY` and `GEMINI_MODEL` (e.g. `gemini-2.5-flash`) in `.env` (gitignored). Never expose API keys in `frontend/`.
- **AWS Configuration (for Amazon Transcribe)**:
  - Set `AWS_REGION`, `AWS_TRANSCRIBE_S3_BUCKET`, and standard AWS credentials (`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` or `AWS_PROFILE`) in the backend environment.

## Running Locally

### 1. Backend (FastAPI)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend (React + Vite)

```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.
