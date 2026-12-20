# Recipe Output Specification

Defined by `Recipe` in `backend/app/schemas.py`:
- `title`: string
- `description`: string
- `cuisine_or_language`: optional string
- `ingredients`: list of `Ingredient` (`name`, `quantity`, `unit`, `original_expression`, `is_unspecified`, `notes`)
- `steps`: list of `RecipeStep` (`step_number`, `instruction`, `estimated_stage`, `visual_cue`, `timestamps`, `evidence_sources`, `confidence`, `ambiguity`)
- `uncertainties`: `UncertaintyReport` (retained internally for provenance/evaluation)
- `ai_suggestions`: list of optional chef tips
