"""Amazon Transcribe batch transcription service."""

import json
import logging
import time
from typing import Any, Callable, List, Optional
import boto3
import httpx
from botocore.exceptions import BotoCoreError, ClientError

from app.schemas import TranscriptSegment
from app.transcription import TranscriptionResult

logger = logging.getLogger("andaaz_se_ai.aws_transcribe")

SUPPORTED_LANGUAGE_OPTIONS = ["en-US", "hi-IN", "te-IN", "ta-IN", "kn-IN", "ml-IN"]
SUPPORTED_TRANSCRIBE_FORMATS = {"mp3", "mp4", "wav", "flac", "ogg", "amr", "webm", "m4a"}


class TranscribeServiceError(Exception):
    """Raised when Amazon Transcribe fails or times out."""


class AmazonTranscribeService:
    """Batch transcription using Amazon Transcribe with bounded polling."""

    def __init__(
        self,
        region: str = "ap-southeast-2",
        transcribe_client: Optional[Any] = None,
        s3_client: Optional[Any] = None,
        http_client: Optional[httpx.Client] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.region = region
        self.client = transcribe_client or boto3.client("transcribe", region_name=region)
        self.s3_client = s3_client or boto3.client("s3", region_name=region)
        self.http_client = http_client
        self.sleep_fn = sleep_fn

    def transcribe_s3_media(
        self,
        job_id: str,
        s3_uri: str,
        media_format: str,
        output_bucket: Optional[str] = None,
        output_key: Optional[str] = None,
        max_wait_seconds: float = 180.0,
        poll_interval_seconds: float = 3.0,
    ) -> tuple[TranscriptionResult, dict]:
        """Start an Amazon Transcribe job, poll until completion, and parse segments."""
        job_name = f"andaaz-{job_id}"
        fmt = media_format.lstrip(".").lower()
        if fmt == "mov":
            fmt = "mp4"
        if fmt not in SUPPORTED_TRANSCRIBE_FORMATS:
            raise TranscribeServiceError(f"Unsupported media format for Transcribe: {fmt}")

        start_kwargs: dict[str, Any] = {
            "TranscriptionJobName": job_name,
            "Media": {"MediaFileUri": s3_uri},
            "MediaFormat": fmt,
            "IdentifyLanguage": True,
            "LanguageOptions": SUPPORTED_LANGUAGE_OPTIONS,
        }
        resolved_output_prefix = (output_key or "results/transcripts/").rstrip("/") + "/"
        if output_bucket:
            start_kwargs["OutputBucketName"] = output_bucket
            start_kwargs["OutputKey"] = resolved_output_prefix

        try:
            self.client.start_transcription_job(**start_kwargs)
        except ClientError as exc:
            err_code = exc.response.get("Error", {}).get("Code", "")
            if err_code == "ConflictException":
                logger.info("Transcribe job %s already exists; polling existing job.", job_name)
            else:
                raise TranscribeServiceError(f"Failed to start Transcribe job: {exc}") from exc
        except BotoCoreError as exc:
            raise TranscribeServiceError(f"Failed to start Transcribe job: {exc}") from exc

        deadline = time.monotonic() + max_wait_seconds
        while True:
            try:
                resp = self.client.get_transcription_job(TranscriptionJobName=job_name)
            except (BotoCoreError, ClientError) as exc:
                raise TranscribeServiceError(f"Failed to poll Transcribe job: {exc}") from exc

            job = resp.get("TranscriptionJob", {})
            status = job.get("TranscriptionJobStatus")

            if status == "COMPLETED":
                transcript_uri = job.get("Transcript", {}).get("TranscriptFileUri")
                if output_bucket:
                    s3_key = self._extract_s3_key(transcript_uri, output_bucket) or f"{resolved_output_prefix}{job_name}.json"
                    raw_json = self._fetch_s3_json(output_bucket, s3_key)
                else:
                    if not transcript_uri:
                        raise TranscribeServiceError("Transcribe completed without TranscriptFileUri.")
                    raw_json = self._fetch_transcript_json(transcript_uri)
                result = self._parse_transcribe_json(raw_json, job)
                return result, raw_json

            if status == "FAILED":
                reason = job.get("FailureReason", "Unknown failure")
                raise TranscribeServiceError(f"Transcribe job failed: {reason}")

            if time.monotonic() >= deadline:
                raise TranscribeServiceError(
                    f"Transcribe job {job_name} timed out after {max_wait_seconds}s."
                )

            self.sleep_fn(poll_interval_seconds)

    def _extract_s3_key(self, transcript_uri: Optional[str], bucket: str) -> Optional[str]:
        if not transcript_uri:
            return None
        from urllib.parse import urlparse

        parsed = urlparse(transcript_uri)
        path = parsed.path.lstrip("/")
        if path.startswith(f"{bucket}/"):
            return path[len(bucket) + 1 :]
        if parsed.netloc.startswith(f"{bucket}.") and path:
            return path
        return None

    def _fetch_s3_json(self, bucket: str, key: str) -> dict:
        try:
            obj = self.s3_client.get_object(Bucket=bucket, Key=key)
            return json.loads(obj["Body"].read().decode("utf-8"))
        except (BotoCoreError, ClientError, json.JSONDecodeError) as exc:
            raise TranscribeServiceError(
                f"Failed to read Transcribe output from S3 ({bucket}/{key}): {exc}"
            ) from exc

    def _fetch_transcript_json(self, uri: str) -> dict:
        try:
            if self.http_client is not None:
                resp = self.http_client.get(uri, timeout=30.0)
            else:
                with httpx.Client(timeout=30.0) as client:
                    resp = client.get(uri)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            raise TranscribeServiceError(f"Failed to download Transcribe JSON: {exc}") from exc

    def _parse_transcribe_json(
        self,
        raw_json: dict,
        job: dict,
        pause_threshold_seconds: float = 1.5,
        max_segment_words: int = 25,
    ) -> TranscriptionResult:
        results = raw_json.get("results", {})
        items = results.get("items", [])

        segments: List[TranscriptSegment] = []
        current_words: List[str] = []
        seg_start: Optional[float] = None
        seg_end: float = 0.0
        last_word_end: Optional[float] = None

        def _flush() -> None:
            nonlocal current_words, seg_start
            if current_words:
                segments.append(
                    TranscriptSegment(
                        start=round(seg_start or 0.0, 2),
                        end=round(seg_end, 2),
                        text=" ".join(current_words).strip(),
                    )
                )
                current_words = []
                seg_start = None

        for item in items:
            item_type = item.get("type")
            alts = item.get("alternatives", [])
            content = alts[0].get("content", "") if alts else ""

            if item_type == "pronunciation":
                start_t = float(item.get("start_time", 0.0))
                end_t = float(item.get("end_time", start_t))
                if (
                    last_word_end is not None
                    and (start_t - last_word_end) >= pause_threshold_seconds
                    and current_words
                ):
                    _flush()
                if seg_start is None:
                    seg_start = start_t
                seg_end = end_t
                last_word_end = end_t
                current_words.append(content)
                if len(current_words) >= max_segment_words:
                    _flush()
            elif item_type == "punctuation" and current_words:
                current_words[-1] = f"{current_words[-1]}{content}"
                if content in {".", "!", "?"}:
                    _flush()

        _flush()

        lang_code = job.get("LanguageCode")
        lang_score = job.get("IdentifiedLanguageScore")
        transcript_original = " ".join(s.text for s in segments)

        return TranscriptionResult(
            segments=segments,
            detected_language=lang_code,
            language_probability=round(float(lang_score), 4) if lang_score is not None else None,
            transcript_original=transcript_original,
            transcription_duration_seconds=round(seg_end, 2) if seg_end else None,
        )
