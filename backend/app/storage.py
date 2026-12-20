"""Storage abstraction for local development and Amazon S3."""

import json
import os
from pathlib import Path
from typing import Optional, Protocol
import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import Settings


class StorageError(Exception):
    """Raised when storage operations fail."""


class StorageAdapter(Protocol):
    """Protocol for storing recordings and generated recipe results."""

    def save_recording(self, job_id: str, filename: str, file_path: Path) -> str:
        """Persist the uploaded recording and return its storage key."""
        ...

    def save_result(self, job_id: str, result_data: dict) -> str:
        """Persist the generated recipe JSON and return its storage key."""
        ...

    def save_pdf(self, job_id: str, pdf_path: Path) -> str:
        """Persist the generated recipe PDF and return its storage key."""
        ...

    def get_pdf_bytes(self, job_id: str) -> bytes:
        """Retrieve the generated recipe PDF bytes."""
        ...


class LocalStorageAdapter:
    """Local filesystem storage adapter for development."""

    def __init__(self, base_dir: str) -> None:
        self.base_dir = Path(base_dir)
        self.recordings_dir = self.base_dir / "recordings"
        self.results_dir = self.base_dir / "results"
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)

    def save_recording(self, job_id: str, filename: str, file_path: Path) -> str:
        safe_name = os.path.basename(filename)
        key = f"recordings/{job_id}_{safe_name}"
        dest = self.base_dir / key
        dest.write_bytes(file_path.read_bytes())
        return key

    def save_pdf(self, job_id: str, pdf_path: Path) -> str:
        key = f"results/{job_id}/recipe.pdf"
        try:
            self.client.upload_file(
                str(pdf_path),
                self.bucket,
                key,
                ExtraArgs={"ContentType": "application/pdf", "ServerSideEncryption": "AES256"},
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to upload PDF to S3: {exc}") from exc
        return key

    def get_pdf_bytes(self, job_id: str) -> bytes:
        key = f"results/{job_id}/recipe.pdf"
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
            return obj["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to download PDF from S3: {exc}") from exc

    def save_result(self, job_id: str, result_data: dict) -> str:
        key = f"results/{job_id}/recipe.json"
        dest = self.base_dir / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(result_data, indent=2, ensure_ascii=False), encoding="utf-8")
        return key

    def save_pdf(self, job_id: str, pdf_path: Path) -> str:
        key = f"results/{job_id}/recipe.pdf"
        try:
            self.client.upload_file(
                str(pdf_path),
                self.bucket,
                key,
                ExtraArgs={"ContentType": "application/pdf", "ServerSideEncryption": "AES256"},
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to upload PDF to S3: {exc}") from exc
        return key

    def save_pdf(self, job_id: str, pdf_path: Path) -> str:
        key = f"results/{job_id}/recipe.pdf"
        dest = self.base_dir / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(pdf_path.read_bytes())
        return key

    def get_pdf_bytes(self, job_id: str) -> bytes:
        dest = self.base_dir / f"results/{job_id}/recipe.pdf"
        if not dest.exists():
            raise StorageError(f"PDF not found for job_id={job_id}")
        return dest.read_bytes()


class S3StorageAdapter:
    """Private Amazon S3 storage adapter using IAM role credentials."""

    def __init__(self, bucket: str, region: str, client: Optional[object] = None) -> None:
        if not bucket:
            raise StorageError("S3_BUCKET must be configured when STORAGE_BACKEND=s3.")
        self.bucket = bucket
        self.client = client or boto3.client("s3", region_name=region)

    def save_recording(self, job_id: str, filename: str, file_path: Path) -> str:
        safe_name = os.path.basename(filename)
        key = f"recordings/{job_id}/{safe_name}"
        try:
            self.client.upload_file(
                str(file_path),
                self.bucket,
                key,
                ExtraArgs={"ServerSideEncryption": "AES256"},
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to upload recording to S3: {exc}") from exc
        return key

    def save_pdf(self, job_id: str, pdf_path: Path) -> str:
        key = f"results/{job_id}/recipe.pdf"
        try:
            self.client.upload_file(
                str(pdf_path),
                self.bucket,
                key,
                ExtraArgs={"ContentType": "application/pdf", "ServerSideEncryption": "AES256"},
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to upload PDF to S3: {exc}") from exc
        return key

    def get_pdf_bytes(self, job_id: str) -> bytes:
        key = f"results/{job_id}/recipe.pdf"
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
            return obj["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to download PDF from S3: {exc}") from exc

    def save_result(self, job_id: str, result_data: dict) -> str:
        key = f"results/{job_id}/recipe.json"
        body = json.dumps(result_data, indent=2, ensure_ascii=False).encode("utf-8")
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=body,
                ContentType="application/json",
                ServerSideEncryption="AES256",
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to upload result to S3: {exc}") from exc
        return key

    def save_pdf(self, job_id: str, pdf_path: Path) -> str:
        key = f"results/{job_id}/recipe.pdf"
        try:
            self.client.upload_file(
                str(pdf_path),
                self.bucket,
                key,
                ExtraArgs={"ContentType": "application/pdf", "ServerSideEncryption": "AES256"},
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to upload PDF to S3: {exc}") from exc
        return key

    def get_pdf_bytes(self, job_id: str) -> bytes:
        key = f"results/{job_id}/recipe.pdf"
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
            return obj["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to download PDF from S3: {exc}") from exc


def get_storage_adapter(settings: Settings) -> StorageAdapter:
    """Create the configured storage adapter."""
    if settings.storage_backend.lower() == "s3":
        return S3StorageAdapter(bucket=settings.s3_bucket, region=settings.aws_region)
    return LocalStorageAdapter(base_dir=settings.local_storage_dir)
