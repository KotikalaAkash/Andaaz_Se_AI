"""Structured recipe generation using OpenRouter and Google Gemini."""

import json
import logging
from typing import Any, List, Optional
import httpx
from pydantic import ValidationError

from app.schemas import EvidenceReference, Recipe, TranscriptSegment, VisualObservation

logger = logging.getLogger("andaaz_se_ai.recipe_generator")


class RecipeGenerationError(Exception):
    """Raised when recipe generation or schema validation fails."""


class RecipeProviderConfigError(RecipeGenerationError):
    """Raised when provider credentials or model configuration are missing."""


class RecipeProviderBillingError(RecipeGenerationError):
    """Raised when a provider returns HTTP 402 Payment Required (non-retryable)."""


RECIPE_SYSTEM_PROMPT = """You are a multilingual culinary knowledge preservation assistant.
Convert the provided timestamped speech transcript (which may be in Telugu, Hindi, Tamil, Kannada, Malayalam, English, or code-switched/mixed-language), visual observations, and cross-modal evidence into a structured JSON recipe in English.

STRICT FACTUALITY & MULTILINGUAL RULES:
1. Understand colloquial cooking expressions across Telugu, Hindi, Tamil, Kannada, Malayalam, English, and code-switched speech, and generate the final recipe title, description, and instructions in clear English while preserving the original transcript and detected language.
2. MERGE redundant cooking steps when they describe the same continuous action, while preserving distinct actions and ALL their original timestamps.
3. Keep all quantities grounded in speech. Preserve vague expressions such as "కొంచెం", "थोड़ा सा", "thoda sa", "andaaz se", or "to taste" in original_expression with is_unspecified: true and quantity: null (never invent numeric values).
4. Preserve alternative cooking methods (such as roast vs. gravy) when mentioned.
5. Separate explicit recipe instructions from chef recommendations and general advice (put optional tips in ai_suggestions; never convert optional ingredients or chef advice into mandatory requirements).
6. Every ingredient and cooking step MUST be grounded in available evidence_sources ("audio" and/or "visual") and timestamps. Set confidence ("high", "medium", "low") to reflect actual evidence quality, not merely generation success.
7. List missing/vague quantities in uncertainties.missing_quantities. In uncertainties.clarification_questions, ask ONLY questions that materially improve recipe reproducibility—never ask about details already supplied.
8. DO NOT invent cooking temperatures or timings not stated in the evidence, and NEVER claim that a visually unobservable event was verified.

Return ONLY valid JSON matching this exact structure:
{
  "title": "string",
  "description": "string",
  "cuisine_or_language": "string or null",
  "ingredients": [
    {
      "name": "string",
      "quantity": "string or null",
      "unit": "string or null",
      "original_expression": "string or null",
      "is_unspecified": boolean,
      "notes": "string or null"
    }
  ],
  "steps": [
    {
      "step_number": integer,
      "instruction": "string",
      "estimated_stage": "string or null",
      "visual_cue": "string or null",
      "timestamps": [number],
      "evidence_sources": ["audio", "visual"],
      "confidence": "high" | "medium" | "low",
      "ambiguity": "string or null"
    }
  ],
  "uncertainties": {
    "missing_quantities": ["string"],
    "ambiguous_instructions": ["string"],
    "unsupported_visual_claims": ["string"],
    "clarification_questions": ["string"]
  },
  "ai_suggestions": ["string"]
}"""


def _call_openrouter(
    messages: list[dict],
    base_url: str,
    api_key: str,
    model: str,
    timeout_seconds: float,
    client: Optional[httpx.Client] = None,
) -> str:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    url = f"{base_url.rstrip('/')}/chat/completions"

    if client is not None:
        resp = client.post(url, json=payload, headers=headers, timeout=timeout_seconds)
    else:
        with httpx.Client(timeout=timeout_seconds) as http_client:
            resp = http_client.post(url, json=payload, headers=headers)

    resp.raise_for_status()
    data = resp.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("OpenRouter returned empty or non-string recipe content.")
    return content


def _generate_recipe_openrouter(
    user_context_json: str,
    base_url: str,
    api_key: str,
    model: str,
    timeout_seconds: float,
    client: Optional[httpx.Client] = None,
) -> Recipe:
    if not api_key or not model:
        raise RecipeProviderConfigError("OpenRouter recipe model or API key is not configured.")

    messages = [
        {"role": "system", "content": RECIPE_SYSTEM_PROMPT},
        {"role": "user", "content": user_context_json},
    ]

    last_error: Optional[str] = None
    for attempt in range(2):
        try:
            raw_content = _call_openrouter(
                messages=messages,
                base_url=base_url,
                api_key=api_key,
                model=model,
                timeout_seconds=timeout_seconds,
                client=client,
            )
            parsed = json.loads(raw_content)
            return Recipe.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError, KeyError, IndexError, TypeError, ValueError) as exc:
            last_error = str(exc)
            logger.warning(
                "provider=openrouter task=recipe model=%s attempt=%d exc=%s msg=%s",
                model,
                attempt + 1,
                type(exc).__name__,
                last_error[:200],
            )
            if attempt == 0:
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous JSON output failed validation: {last_error}. "
                            "Fix the JSON structure and return ONLY valid JSON."
                        ),
                    }
                )
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            logger.warning(
                "provider=openrouter task=recipe model=%s exc=%s status=%s",
                model,
                type(exc).__name__,
                status,
            )
            if status in (401, 403):
                raise RecipeProviderConfigError(
                    f"OpenRouter authentication failed (HTTP {status})."
                ) from exc
            if status == 402:
                raise RecipeProviderBillingError(
                    "OpenRouter billing/credits exhausted (HTTP 402)."
                ) from exc
            raise RecipeGenerationError(
                f"OpenRouter recipe request failed (HTTP {status})."
            ) from exc
        except Exception as exc:
            logger.warning(
                "provider=openrouter task=recipe model=%s exc=%s msg=%s",
                model,
                type(exc).__name__,
                str(exc)[:200],
            )
            raise RecipeGenerationError(
                f"OpenRouter recipe request failed: {type(exc).__name__}"
            ) from exc

    raise RecipeGenerationError(f"OpenRouter returned invalid recipe JSON after retry: {last_error}")


def _generate_recipe_gemini(
    user_context_json: str,
    api_key: str,
    model: str,
    gemini_client: Optional[Any] = None,
) -> Recipe:
    if not api_key or not model:
        raise RecipeProviderConfigError("Gemini recipe model or API key is not configured.")

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RecipeProviderConfigError("google-genai SDK is not installed.") from exc

    client = gemini_client or genai.Client(api_key=api_key)
    prompt = user_context_json
    last_error: Optional[str] = None

    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=RECIPE_SYSTEM_PROMPT,
                    temperature=0.1,
                    response_mime_type="application/json",
                ),
            )
            raw_content = response.text or "{}"
            parsed = json.loads(raw_content)
            return Recipe.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = str(exc)
            if attempt == 0:
                prompt = (
                    f"{user_context_json}\n\n"
                    f"Previous JSON output failed validation: {last_error}. "
                    "Fix the JSON structure and return ONLY valid JSON."
                )
        except Exception as exc:
            status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            logger.warning(
                "provider=gemini task=recipe model=%s exc=%s status=%s msg=%s",
                model,
                type(exc).__name__,
                status,
                str(exc)[:200],
            )
            raise RecipeGenerationError(
                f"Gemini recipe request failed: {type(exc).__name__}"
                + (f" (HTTP {status})" if status else "")
            ) from exc

    raise RecipeGenerationError(f"Gemini returned invalid recipe JSON after retry: {last_error}")


def generate_recipe(
    transcript_segments: List[TranscriptSegment],
    visual_observations: List[VisualObservation],
    evidence_references: List[EvidenceReference],
    base_url: str = "https://openrouter.ai/api/v1",
    api_key: str = "",
    model: str = "",
    gemini_api_key: str = "",
    gemini_model: str = "",
    provider_priority: Optional[List[str]] = None,
    timeout_seconds: float = 60.0,
    client: Optional[httpx.Client] = None,
    gemini_client: Optional[Any] = None,
) -> Recipe:
    """Generate and validate a structured Recipe with automatic provider fallback."""
    user_context = {
        "transcript_segments": [s.model_dump() for s in transcript_segments],
        "visual_observations": [v.model_dump() for v in visual_observations],
        "evidence_references": [e.model_dump() for e in evidence_references],
    }
    user_context_json = json.dumps(user_context, ensure_ascii=False)

    providers = provider_priority or ["openrouter", "gemini"]
    errors: list[str] = []

    for provider in providers:
        try:
            if provider == "openrouter":
                return _generate_recipe_openrouter(
                    user_context_json=user_context_json,
                    base_url=base_url,
                    api_key=api_key,
                    model=model,
                    timeout_seconds=timeout_seconds,
                    client=client,
                )
            if provider == "gemini":
                return _generate_recipe_gemini(
                    user_context_json=user_context_json,
                    api_key=gemini_api_key,
                    model=gemini_model,
                    gemini_client=gemini_client,
                )
        except RecipeGenerationError as exc:
            logger.warning("Recipe provider '%s' failed: %s", provider, exc)
            errors.append(f"{provider}: {exc}")

    raise RecipeGenerationError(
        "All configured recipe providers failed (" + "; ".join(errors) + ")"
    )
