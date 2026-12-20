"""FastAPI application for Andaaz Se AI."""

import logging
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app.config import Settings, get_settings
from app.fusion import fuse_evidence
from app.media import (
    MediaProcessingError,
    MediaValidationError,
    extract_audio_to_wav,
    extract_video_frames,
    inspect_media,
    validate_extension,
)
from app.recipe_generator import RecipeGenerationError, generate_recipe
from app.pdf_generator import generate_recipe_pdf
from app.aws_transcribe import AmazonTranscribeService, TranscribeServiceError
from app.strands_agent import synthesize_recipe_with_strands
from app.schemas import (
    ErrorResponse,
    HealthResponse,
    ProcessingMetadata,
    ProcessRecipeResponse,
)
from app.storage import StorageError, get_storage_adapter
from app.transcription import TranscriptionError, WhisperTranscriber
from app.vision import VisionAnalysisError, analyze_frames

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("andaaz_se_ai")

app = FastAPI(title="Andaaz Se AI", version="1.0.0")

_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_transcriber(settings: Settings = Depends(get_settings)) -> WhisperTranscriber:
    """Dependency provider for WhisperTranscriber."""
    return WhisperTranscriber(
        model_size=settings.whisper_model_size,
        device=settings.whisper_device,
        compute_type=settings.whisper_compute_type,
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(error="request_error", detail=str(exc.detail)).model_dump(),
    )


@app.get("/health", response_model=HealthResponse)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return application and dependency readiness without exposing secrets."""
    vision_configured = bool(
        (settings.effective_openrouter_api_key and settings.effective_openrouter_vision_model)
        or (settings.gemini_api_key and settings.gemini_vision_model)
    )
    recipe_configured = bool(
        (settings.effective_openrouter_api_key and settings.effective_openrouter_recipe_model)
        or (settings.gemini_api_key and settings.gemini_recipe_model)
    )
    return HealthResponse(
        status="ok",
        app_env=settings.app_env,
        storage_backend=settings.storage_backend,
        ffmpeg_available=shutil.which("ffmpeg") is not None,
        ffprobe_available=shutil.which("ffprobe") is not None,
        ai_provider_priority=settings.provider_priority_list,
        max_audio_duration_seconds=settings.effective_max_duration_seconds,
        openrouter_configured=settings.openrouter_configured,
        gemini_configured=settings.gemini_configured,
        vision_configured=vision_configured,
        recipe_model_configured=recipe_configured,
    )


@app.post("/api/recipes/process", response_model=ProcessRecipeResponse)
async def process_recipe(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    transcriber: WhisperTranscriber = Depends(get_transcriber),
) -> ProcessRecipeResponse:
    """Process an uploaded cooking audio or video recording into a structured recipe."""
    job_id = uuid.uuid4().hex
    filename = file.filename or "recording"
    logger.info("Starting job_id=%s filename=%s", job_id, Path(filename).name)

    try:
        ext = validate_extension(filename)
    except MediaValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with tempfile.TemporaryDirectory(prefix=f"andaaz_{job_id}_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        input_path = tmp_path / f"input{ext}"

        total_bytes = 0
        max_bytes = settings.max_upload_bytes
        try:
            with input_path.open("wb") as out_file:
                while chunk := await file.read(1024 * 1024):
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"File exceeds maximum allowed size of {settings.max_upload_mb} MB.",
                        )
                    out_file.write(chunk)
        finally:
            await file.close()

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        try:
            media_info = inspect_media(input_path, settings.effective_max_duration_seconds)
        except MediaValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except MediaProcessingError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        warnings: list[str] = []
        transcript_segments = []
        detected_language: Optional[str] = None
        language_probability: Optional[float] = None
        transcript_original = ""
        transcription_duration_seconds: Optional[float] = None

        storage = get_storage_adapter(settings)
        recording_key: Optional[str] = None
        try:
            recording_key = storage.save_recording(job_id, filename, input_path)
        except StorageError as exc:
            logger.warning("Job %s pre-upload storage warning: %s", job_id, exc)
            warnings.append(f"Storage upload failed: {exc}")

        if media_info.has_audio:
            transcribed = False
            if (
                settings.enable_aws_transcribe
                and settings.storage_backend.lower() == "s3"
                and recording_key
            ):
                s3_uri = storage.get_s3_uri(recording_key)
                if s3_uri:
                    try:
                        transcribe_svc = AmazonTranscribeService(region=settings.aws_region)
                        output_key = f"{settings.s3_output_prefix.strip('/')}/transcripts/"
                        transcription, raw_transcribe = transcribe_svc.transcribe_s3_media(
                            job_id=job_id,
                            s3_uri=s3_uri,
                            media_format=ext,
                            output_bucket=settings.effective_s3_bucket,
                            output_key=output_key,
                        )
                        storage.save_transcript(job_id, raw_transcribe)
                        transcript_segments = transcription.segments
                        detected_language = transcription.detected_language
                        language_probability = transcription.language_probability
                        transcript_original = transcription.transcript_original
                        transcription_duration_seconds = transcription.transcription_duration_seconds
                        transcribed = True
                    except (TranscribeServiceError, StorageError) as exc:
                        logger.warning("Job %s Amazon Transcribe fallback to Whisper: %s", job_id, exc)
                        warnings.append("Amazon Transcribe unavailable; used Faster-Whisper fallback.")

            if not transcribed:
                wav_path = tmp_path / "audio_16k_mono.wav"
                try:
                    extract_audio_to_wav(input_path, wav_path)
                    transcription = transcriber.transcribe(wav_path)
                    transcript_segments = transcription.segments
                    detected_language = transcription.detected_language
                    language_probability = transcription.language_probability
                    transcript_original = transcription.transcript_original
                    transcription_duration_seconds = transcription.transcription_duration_seconds
                except (MediaProcessingError, TranscriptionError) as exc:
                    raise HTTPException(status_code=500, detail=str(exc)) from exc
        else:
            warnings.append("Video has no audio stream; proceeding with visual analysis only.")

        visual_observations = []
        frames = []
        frames_analyzed = 0
        mode = "audio_only"

        if media_info.media_type == "video" and media_info.has_video:
            try:
                frames = extract_video_frames(input_path, max_frames=6)
                if frames:
                    visual_observations = analyze_frames(
                        frames=frames,
                        base_url=settings.openai_compatible_base_url,
                        api_key=settings.effective_openrouter_api_key,
                        model=settings.effective_openrouter_vision_model,
                        gemini_api_key=settings.gemini_api_key,
                        gemini_model=settings.gemini_vision_model,
                        gemini_models=settings.gemini_vision_models_list,
                        provider_priority=settings.vision_provider_priority_list,
                    )
                    frames_analyzed = len(frames)
                    mode = "multimodal"
            except (MediaProcessingError, VisionAnalysisError) as exc:
                logger.warning("Job %s vision fallback to audio_only: %s", job_id, exc)
                warnings.append(
                    f"Visual analysis unavailable ({exc}); continued in audio-only mode."
                )

        evidence_references = fuse_evidence(
            transcript_segments=transcript_segments,
            visual_observations=visual_observations,
        )

        recipe = None
        if settings.effective_openrouter_api_key and settings.effective_openrouter_recipe_model:
            try:
                recipe = synthesize_recipe_with_strands(
                    transcript_segments=transcript_segments,
                    visual_observations=visual_observations,
                    evidence_references=evidence_references,
                    api_key=settings.effective_openrouter_api_key,
                    model_id=settings.effective_openrouter_recipe_model,
                    base_url=settings.openai_compatible_base_url,
                )
            except RecipeGenerationError as exc:
                logger.warning("Job %s Strands fallback to direct recipe generator: %s", job_id, exc)

        if recipe is None:
            try:
                recipe = generate_recipe(
                    transcript_segments=transcript_segments,
                    visual_observations=visual_observations,
                    evidence_references=evidence_references,
                    base_url=settings.openai_compatible_base_url,
                    api_key=settings.effective_openrouter_api_key,
                    model=settings.effective_openrouter_recipe_model,
                    gemini_api_key=settings.gemini_api_key,
                    gemini_model=settings.gemini_recipe_model,
                    provider_priority=settings.recipe_provider_priority_list,
                )
            except RecipeGenerationError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc

        metadata = ProcessingMetadata(
            job_id=job_id,
            media_type=media_info.media_type,
            duration_seconds=round(media_info.duration_seconds, 2),
            detected_language=detected_language,
            language_probability=language_probability,
            transcription_duration_seconds=transcription_duration_seconds,
            frames_analyzed=frames_analyzed,
            mode=mode,
            storage_backend=settings.storage_backend,
        )

        response = ProcessRecipeResponse(
            recipe=recipe,
            transcript_segments=transcript_segments,
            transcription_segments=transcript_segments,
            transcript_original=transcript_original,
            detected_language=detected_language,
            language_probability=language_probability,
            transcription_duration_seconds=transcription_duration_seconds,
            visual_observations=visual_observations,
            evidence_references=evidence_references,
            warnings=warnings,
            metadata=metadata,
        )

        try:
            if not recording_key:
                recording_key = storage.save_recording(job_id, filename, input_path)
            response.metadata.recording_key = recording_key
            pdf_path = tmp_path / f"recipe_{job_id}.pdf"
            generate_recipe_pdf(response=response, frames=frames, output_path=pdf_path)
            storage.save_pdf(job_id, pdf_path)
            response.metadata.pdf_url = f"/api/recipes/{job_id}/pdf"
            result_key = storage.save_result(job_id, response.model_dump())
            response.metadata.result_key = result_key
        except StorageError as exc:
            logger.warning("Job %s storage warning: %s", job_id, exc)
            warnings.append(f"Storage persistence failed: {exc}")

        logger.info("Completed job_id=%s mode=%s", job_id, mode)
        return response


@app.get("/api/recipes/{job_id}/pdf")
def download_recipe_pdf(
    job_id: str,
    settings: Settings = Depends(get_settings),
) -> Response:
    """Download the generated recipe PDF for a completed job."""
    try:
        storage = get_storage_adapter(settings)
        pdf_bytes = storage.get_pdf_bytes(job_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="recipe_{job_id}.pdf"'},
    )
