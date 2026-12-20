export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

export interface VisualObservation {
  timestamp: number;
  description: string;
  visible_ingredients: string[];
  visible_actions: string[];
  cooking_stage?: string | null;
  uncertainty?: string | null;
}

export interface EvidenceReference {
  step_index: number;
  audio_evidence?: string | null;
  visual_evidence?: string | null;
  timestamps: number[];
  confidence: "high" | "medium" | "low";
  unresolved_ambiguity?: string | null;
}

export interface Ingredient {
  name: string;
  quantity?: string | null;
  unit?: string | null;
  original_expression?: string | null;
  is_unspecified: boolean;
  notes?: string | null;
}

export interface RecipeStep {
  step_number: number;
  instruction: string;
  estimated_stage?: string | null;
  visual_cue?: string | null;
  timestamps: number[];
  evidence_sources: ("audio" | "visual")[];
  confidence: "high" | "medium" | "low";
  ambiguity?: string | null;
}

export interface UncertaintyReport {
  missing_quantities: string[];
  ambiguous_instructions: string[];
  unsupported_visual_claims: string[];
  clarification_questions: string[];
}

export interface Recipe {
  title: string;
  description: string;
  cuisine_or_language?: string | null;
  ingredients: Ingredient[];
  steps: RecipeStep[];
  uncertainties: UncertaintyReport;
  ai_suggestions: string[];
}

export interface ProcessingMetadata {
  job_id: string;
  media_type: "audio" | "video";
  duration_seconds: number;
  detected_language?: string | null;
  language_probability?: number | null;
  transcription_duration_seconds?: number | null;
  frames_analyzed: number;
  mode: "multimodal" | "audio_only";
  storage_backend: string;
  recording_key?: string | null;
  result_key?: string | null;
  pdf_url?: string | null;
}

export interface ProcessRecipeResponse {
  recipe: Recipe;
  transcript_segments: TranscriptSegment[];
  visual_observations: VisualObservation[];
  evidence_references: EvidenceReference[];
  warnings: string[];
  metadata: ProcessingMetadata;
}
