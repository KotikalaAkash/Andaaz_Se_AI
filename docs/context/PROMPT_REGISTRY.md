# Prompt Registry
- **Vision Prompt (`VISION_SYSTEM_PROMPT` in `backend/app/vision.py`)**: Extracts `visible_ingredients`, `cooking_equipment`, `visible_actions`, `food_appearance`, `cooking_stage`, `is_cooking_content`, and `uncertainty`. Rejects synthetic/title-card false positives.
- **Recipe Prompt (`RECIPE_SYSTEM_PROMPT` in `backend/app/recipe_generator.py`)**: Generates English structured JSON from multilingual transcripts + visual observations, merges redundant continuous steps while preserving timestamps, and grounds quantities in evidence.
