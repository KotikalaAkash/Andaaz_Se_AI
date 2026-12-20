"""Strands Agents SDK recipe synthesis agent using OpenRouter."""

import json
import logging
from typing import Any, List, Optional

from pydantic import ValidationError
from strands import Agent, tool
from strands.models.openai import OpenAIModel

from app.recipe_generator import RECIPE_SYSTEM_PROMPT, RecipeGenerationError
from app.schemas import EvidenceReference, Recipe, TranscriptSegment, VisualObservation

logger = logging.getLogger("andaaz_se_ai.strands_agent")


def synthesize_recipe_with_strands(
    transcript_segments: List[TranscriptSegment],
    visual_observations: List[VisualObservation],
    evidence_references: List[EvidenceReference],
    api_key: str,
    model_id: str,
    base_url: str = "https://openrouter.ai/api/v1",
    agent_instance: Optional[Any] = None,
) -> Recipe:
    """Synthesize a validated Recipe using a Strands Agent backed by OpenRouter."""
    if not api_key or not model_id:
        raise RecipeGenerationError("OpenRouter API key or recipe model is not configured for Strands.")

    transcript_json = json.dumps([s.model_dump() for s in transcript_segments], ensure_ascii=False)
    visual_json = json.dumps([v.model_dump() for v in visual_observations], ensure_ascii=False)
    evidence_json = json.dumps([e.model_dump() for e in evidence_references], ensure_ascii=False)

    @tool
    def retrieve_transcript_evidence() -> str:
        """Return timestamped speech transcript segments from the cooking recording."""
        return transcript_json

    @tool
    def retrieve_visual_evidence() -> str:
        """Return timestamped visual frame observations from the cooking video."""
        return visual_json

    @tool
    def validate_recipe_structure(recipe_json: str) -> str:
        """Validate candidate recipe JSON against the Andaaz Se AI Pydantic schema."""
        try:
            parsed = json.loads(recipe_json)
            Recipe.model_validate(parsed)
            return "VALID"
        except (json.JSONDecodeError, ValidationError) as exc:
            return f"INVALID: {exc}"

    try:
        if agent_instance is None:
            model = OpenAIModel(
                client_args={"api_key": api_key, "base_url": base_url},
                model_id=model_id,
                params={"temperature": 0.1},
            )
            agent = Agent(
                model=model,
                system_prompt=RECIPE_SYSTEM_PROMPT,
                tools=[
                    retrieve_transcript_evidence,
                    retrieve_visual_evidence,
                    validate_recipe_structure,
                ],
            )
        else:
            agent = agent_instance

        prompt = (
            "Synthesize the final structured JSON recipe. "
            "Use retrieve_transcript_evidence and retrieve_visual_evidence to inspect the evidence, "
            "then validate your JSON with validate_recipe_structure before returning ONLY the final JSON object.\n\n"
            f"Cross-modal evidence references:\n{evidence_json}"
        )
        result = agent(prompt)
        raw_text = str(result).strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`").removeprefix("json").strip()
        parsed = json.loads(raw_text)
        return Recipe.model_validate(parsed)
    except Exception as exc:
        logger.warning("Strands recipe synthesis failed: %s", type(exc).__name__)
        raise RecipeGenerationError(f"Strands recipe synthesis failed: {type(exc).__name__}") from exc
