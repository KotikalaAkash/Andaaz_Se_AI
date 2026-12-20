# Product Requirements Document (PRD): Andaaz Se AI

## 1. Problem Statement
Traditional home-cooked recipes—especially winter and festive dishes passed down orally by elders—are rarely written down with standardized measurements. Families often record cooking sessions on mobile phones in regional languages (Telugu, Hindi, Tamil, Kannada, Malayalam, or code-switched English), using approximate expressions like *"thoda sa"* or *"కొంచెం"*. Without a structured system, this culinary knowledge is easily lost.

## 2. Target Users
- **Home Cooks & Families**: Preserving grandmother/elder recipes from casual audio or video recordings.
- **Beginners**: Following traditional recipes with clear, chronological, beginner-friendly steps and visual cues.

## 3. Winter & Festive Cooking Use Case
During winter and festive gatherings, families prepare traditional dishes (e.g., spiced yogurt curries, slow-simmered gravies, seasonal sweets) while narrating instructions informally. Andaaz Se AI converts a single recording (up to 30 minutes) into a clean, structured recipe and downloadable A4 PDF.

## 4. Core Capabilities (Implemented)
- **Multimodal Upload**: Accepts `.mp4`, `.mov`, `.mp3`, `.wav`, `.m4a` (up to 100 MB, 1800s).
- **Audio Extraction & Transcription**: FFmpeg 16 kHz mono WAV normalization + Faster-Whisper multilingual transcription (`language=None`, VAD enabled).
- **Visual Frame Sampling & Analysis**: OpenCV timestamp-based sampling (max 6 frames, black/duplicate filtering) + Gemini/OpenRouter vision analysis with audio-only fallback.
- **Cross-Modal Evidence Fusion**: Aligns speech segments with nearby visual observations by timestamp.
- **Structured Recipe & PDF Export**: Pydantic-validated JSON recipe + automatic A4 PDF generation (`reportlab`).
