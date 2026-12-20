"""Pydantic v2 schemas for Andaaz Se AI."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class TranscriptSegment(BaseModel):
    """A timestamped speech segment from transcription."""

    start: float = Field(..., ge=0)
    end: float = Field(..., ge=0)
    text: str


class VisualObservation(BaseModel):
    """A timestamped visual observation from a video frame."""

    timestamp: float = Field(..., ge=0)
    frame_id: Optional[str] = None
    description: str
    visible_ingredients: List[str] = Field(default_factory=list)
    cooking_equipment: List[str] = Field(default_factory=list)
    visible_actions: List[str] = Field(default_factory=list)
    food_appearance: Optional[str] = None
    cooking_stage: Optional[str] = None
    is_cooking_content: bool = True
    uncertainty: Optional[str] = None


class EvidenceReference(BaseModel):
    """Cross-modal evidence linking audio and visual observations."""

    step_index: int = Field(..., ge=1)
    audio_evidence: Optional[str] = None
    visual_evidence: Optional[str] = None
    timestamps: List[float] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    unresolved_ambiguity: Optional[str] = None


class Ingredient(BaseModel):
    """Structured ingredient with explicit quantity or unspecified marker."""

    name: str
    quantity: Optional[str] = None
    unit: Optional[str] = None
    original_expression: Optional[str] = None
    is_unspecified: bool = False
    notes: Optional[str] = None


class RecipeStep(BaseModel):
    """A single cooking instruction with traceable evidence."""

    step_number: int = Field(..., ge=1)
    instruction: str
    estimated_stage: Optional[str] = None
    visual_cue: Optional[str] = None
    timestamps: List[float] = Field(default_factory=list)
    evidence_sources: List[Literal["audio", "visual"]] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    ambiguity: Optional[str] = None


class UncertaintyReport(BaseModel):
    """Explicitly surfaced gaps, ambiguities, and clarification questions."""

    missing_quantities: List[str] = Field(default_factory=list)
    ambiguous_instructions: List[str] = Field(default_factory=list)
    unsupported_visual_claims: List[str] = Field(default_factory=list)
    clarification_questions: List[str] = Field(default_factory=list)


class Recipe(BaseModel):
    """Structured recipe generated from multimodal cooking evidence."""

    title: str
    description: str
    cuisine_or_language: Optional[str] = None
    ingredients: List[Ingredient] = Field(default_factory=list)
    steps: List[RecipeStep] = Field(default_factory=list)
    uncertainties: UncertaintyReport = Field(default_factory=UncertaintyReport)
    ai_suggestions: List[str] = Field(default_factory=list)


class ProcessingMetadata(BaseModel):
    """Metadata about the processing run."""

    job_id: str
    media_type: Literal["audio", "video"]
    duration_seconds: float
    detected_language: Optional[str] = None
    language_probability: Optional[float] = None
    transcription_duration_seconds: Optional[float] = None
    frames_analyzed: int = 0
    mode: Literal["multimodal", "audio_only"]
    storage_backend: str
    recording_key: Optional[str] = None
    result_key: Optional[str] = None
    pdf_url: Optional[str] = None


class ProcessRecipeResponse(BaseModel):
    """Full API response for POST /api/recipes/process."""

    recipe: Recipe
    transcript_segments: List[TranscriptSegment] = Field(default_factory=list)
    transcription_segments: List[TranscriptSegment] = Field(default_factory=list)
    transcript_original: str = ""
    transcript_english: Optional[str] = None
    detected_language: Optional[str] = None
    language_probability: Optional[float] = None
    transcription_duration_seconds: Optional[float] = None
    visual_observations: List[VisualObservation] = Field(default_factory=list)
    evidence_references: List[EvidenceReference] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    metadata: ProcessingMetadata


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    app_env: str
    storage_backend: str
    ffmpeg_available: bool
    ffprobe_available: bool
    ai_provider_priority: List[str]
    max_audio_duration_seconds: int
    openrouter_configured: bool
    gemini_configured: bool
    vision_configured: bool
    recipe_model_configured: bool


class ErrorResponse(BaseModel):
    """Structured error response."""

    error: str
    detail: str
