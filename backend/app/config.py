"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_env: str = "development"
    ai_provider_priority: str = "openrouter,gemini"
    recipe_provider_priority: str = "openrouter,gemini"
    vision_provider_priority: str = "gemini,openrouter"

    openai_compatible_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_api_key: str = ""
    openrouter_vision_model: str = ""
    openrouter_recipe_model: str = ""

    gemini_api_key: str = ""
    gemini_vision_model: str = "gemini-3.8-flash"
    gemini_vision_models: str = "gemini-3.8-flash,gemini-3.5-flash,gemini-3.5-flash-lite"
    gemini_recipe_model: str = ""

    # Legacy fallbacks if older env vars are used
    openai_api_key: str = ""
    vision_model: str = ""
    recipe_model: str = ""

    whisper_model_size: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"

    max_upload_mb: int = 100
    max_audio_duration_seconds: int = 1800

    storage_backend: str = "local"
    local_storage_dir: str = "./uploads"
    aws_region: str = "ap-southeast-2"
    s3_bucket_name: str = ""
    s3_bucket: str = ""
    s3_input_prefix: str = "uploads/"
    s3_output_prefix: str = "results/"
    enable_aws_transcribe: bool = False

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        """Maximum upload size in bytes."""
        return self.max_upload_mb * 1024 * 1024

    @property
    def effective_max_duration_seconds(self) -> int:
        """Effective maximum recording duration in seconds."""
        return self.max_audio_duration_seconds

    @property
    def provider_priority_list(self) -> List[str]:
        """Parse comma-separated AI provider priority list."""
        return [p.strip().lower() for p in self.ai_provider_priority.split(",") if p.strip()]

    @property
    def recipe_provider_priority_list(self) -> List[str]:
        """Parse comma-separated recipe provider priority list."""
        return [p.strip().lower() for p in self.recipe_provider_priority.split(",") if p.strip()]

    @property
    def vision_provider_priority_list(self) -> List[str]:
        """Parse comma-separated vision provider priority list."""
        return [p.strip().lower() for p in self.vision_provider_priority.split(",") if p.strip()]

    @property
    def gemini_vision_models_list(self) -> List[str]:
        """Parse comma-separated Gemini vision fallback models."""
        models = [m.strip() for m in self.gemini_vision_models.split(",") if m.strip()]
        if self.gemini_vision_model and self.gemini_vision_model not in models:
            models.insert(0, self.gemini_vision_model)
        return models

    @property
    def effective_s3_bucket(self) -> str:
        return self.s3_bucket_name or self.s3_bucket

    @property
    def effective_openrouter_api_key(self) -> str:
        return self.openrouter_api_key or self.openai_api_key

    @property
    def effective_openrouter_vision_model(self) -> str:
        return self.openrouter_vision_model or self.vision_model

    @property
    def effective_openrouter_recipe_model(self) -> str:
        return self.openrouter_recipe_model or self.recipe_model

    @property
    def openrouter_configured(self) -> bool:
        return bool(
            self.effective_openrouter_api_key
            and (self.effective_openrouter_vision_model or self.effective_openrouter_recipe_model)
        )

    @property
    def gemini_configured(self) -> bool:
        return bool(
            self.gemini_api_key and (self.gemini_vision_model or self.gemini_recipe_model)
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
