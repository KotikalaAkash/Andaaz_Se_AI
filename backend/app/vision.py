"""Vision-capable LLM analysis for sampled cooking video frames."""

import base64
import json
import logging
import random
import time
from typing import Any, Callable, List, Optional
import httpx

from app.media import ExtractedFrame
from app.schemas import VisualObservation

logger = logging.getLogger("andaaz_se_ai.vision")


class VisionAnalysisError(Exception):
    """Raised when vision analysis fails or is unconfigured."""


class ProviderConfigError(VisionAnalysisError):
    """Raised when provider credentials or model configuration are missing."""


RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
NON_RETRYABLE_STATUS_CODES = {400, 401, 402, 403}


class ProviderBillingError(VisionAnalysisError):
    """Raised when a provider returns HTTP 402 Payment Required (non-retryable)."""


VISION_SYSTEM_PROMPT = """You are a careful culinary visual observer.
Analyze the provided video frames from a home cooking recording.
Rules:
1. Identify ONLY observable cooking ingredients, cooking equipment, observable cooking actions, food appearance/texture, and cooking stage.
2. Preserve each frame's exact timestamp and frame_id.
3. Distinguish actual visual evidence from guesses. NEVER guess or invent ingredient quantities.
4. If an image contains a graphic, title card, or animation, explicitly set is_cooking_content to false and classify it as non-cooking content instead of inventing ingredients.
5. Never infer that a yellow circle represents an egg yolk without supporting culinary evidence.
6. Explicitly report uncertainty when an image is blurry, occluded, or ambiguous.

Return ONLY a JSON object with a single key "observations", which is a list of objects:
{
  "observations": [
    {
      "timestamp": 0.0,
      "frame_id": "frame_1",
      "description": "...",
      "visible_ingredients": ["..."],
      "cooking_equipment": ["..."],
      "visible_actions": ["..."],
      "food_appearance": "..." or null,
      "cooking_stage": "..." or null,
      "is_cooking_content": true,
      "uncertainty": "..." or null
    }
  ]
}"""


def _analyze_frames_openrouter(
    frames: List[ExtractedFrame],
    base_url: str,
    api_key: str,
    model: str,
    timeout_seconds: float,
    client: Optional[httpx.Client] = None,
) -> List[VisualObservation]:
    if not api_key or not model:
        raise ProviderConfigError("OpenRouter vision model or API key is not configured.")

    content: list[dict] = [
        {
            "type": "text",
            "text": (
                "Analyze these cooking frames in chronological order. "
                "Timestamps (in seconds): "
                + ", ".join(f"{f.timestamp}s" for f in frames)
            ),
        }
    ]
    for frame in frames:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{frame.base64_jpeg}"},
            }
        )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": VISION_SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    url = f"{base_url.rstrip('/')}/chat/completions"
    try:
        if client is not None:
            resp = client.post(url, json=payload, headers=headers, timeout=timeout_seconds)
        else:
            with httpx.Client(timeout=timeout_seconds) as http_client:
                resp = http_client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        raw_content = data.get("choices", [{}])[0].get("message", {}).get("content")
        if not isinstance(raw_content, str) or not raw_content.strip():
            raise VisionAnalysisError("OpenRouter returned empty or non-string vision content.")
        parsed = json.loads(raw_content)
        raw_obs = parsed.get("observations", [])
        return [VisualObservation.model_validate(item) for item in raw_obs]
    except (ProviderConfigError, VisionAnalysisError):
        raise
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        logger.warning(
            "provider=openrouter task=vision model=%s exc=%s status=%s",
            model,
            type(exc).__name__,
            status,
        )
        if status in (401, 403):
            raise ProviderConfigError(f"OpenRouter authentication failed (HTTP {status}).") from exc
        if status == 402:
            raise ProviderBillingError("OpenRouter billing/credits exhausted (HTTP 402).") from exc
        raise VisionAnalysisError(f"OpenRouter vision request failed (HTTP {status}).") from exc
    except Exception as exc:
        logger.warning(
            "provider=openrouter task=vision model=%s exc=%s msg=%s",
            model,
            type(exc).__name__,
            str(exc)[:200],
        )
        raise VisionAnalysisError(f"OpenRouter vision analysis failed: {type(exc).__name__}") from exc


def _extract_status_code(exc: Exception) -> Optional[int]:
    return getattr(exc, "code", None) or getattr(exc, "status_code", None)


def _analyze_frames_gemini(
    frames: List[ExtractedFrame],
    api_key: str,
    model: str = "",
    models: Optional[List[str]] = None,
    gemini_client: Optional[Any] = None,
    verify_models: bool = False,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> List[VisualObservation]:
    candidate_models = models or ([model] if model else [])
    if not api_key or not candidate_models:
        raise ProviderConfigError("Gemini vision model or API key is not configured.")

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise ProviderConfigError("google-genai SDK is not installed.") from exc

    client = gemini_client or genai.Client(api_key=api_key)
    parts: list[Any] = [
        (
            "Analyze these cooking frames in chronological order. "
            "Timestamps (in seconds): "
            + ", ".join(f"{f.timestamp}s" for f in frames)
        )
    ]
    for frame in frames:
        parts.append(
            types.Part.from_bytes(
                data=base64.b64decode(frame.base64_jpeg),
                mime_type="image/jpeg",
            )
        )

    errors: list[str] = []
    for current_model in candidate_models:
        if verify_models:
            try:
                client.models.get(model=current_model)
            except Exception as exc:
                status = _extract_status_code(exc)
                logger.warning(
                    "provider=gemini task=vision_verify model=%s exc=%s status=%s",
                    current_model,
                    type(exc).__name__,
                    status,
                )
                errors.append(f"{current_model}: unavailable ({type(exc).__name__})")
                continue

        for attempt in range(3):  # 1 initial + up to 2 retries
            t0 = time.perf_counter()
            try:
                response = client.models.generate_content(
                    model=current_model,
                    contents=parts,
                    config=types.GenerateContentConfig(
                        system_instruction=VISION_SYSTEM_PROMPT,
                        temperature=0.1,
                        response_mime_type="application/json",
                    ),
                )
                latency = round(time.perf_counter() - t0, 2)
                raw_content = response.text or "{}"
                parsed = json.loads(raw_content)
                raw_obs = parsed.get("observations", [])
                observations = [VisualObservation.model_validate(item) for item in raw_obs]
                for idx, f in enumerate(frames):
                    detected = (
                        observations[idx].is_cooking_content
                        if idx < len(observations)
                        else False
                    )
                    logger.info(
                        "frame_diag frame_id=%s ts=%.2f size=%dx%d bytes=%d reason=%s provider=gemini model=%s latency=%.2fs cooking=%s",
                        f.frame_id or f"frame_{idx+1}",
                        f.timestamp,
                        f.width,
                        f.height,
                        f.size_bytes,
                        f.selection_reason,
                        current_model,
                        latency,
                        detected,
                    )
                return observations
            except Exception as exc:
                status = _extract_status_code(exc)
                logger.warning(
                    "provider=gemini task=vision model=%s attempt=%d exc=%s status=%s msg=%s",
                    current_model,
                    attempt + 1,
                    type(exc).__name__,
                    status,
                    str(exc)[:200],
                )
                if status in NON_RETRYABLE_STATUS_CODES:
                    errors.append(f"{current_model}: HTTP {status}")
                    break
                if status in RETRYABLE_STATUS_CODES and attempt < 2:
                    delay = min(4.0, (0.5 * (2**attempt)) + random.uniform(0.0, 0.25))
                    sleep_fn(delay)
                    continue
                errors.append(
                    f"{current_model}: {type(exc).__name__}"
                    + (f" (HTTP {status})" if status else "")
                )
                break

    raise VisionAnalysisError(
        "Gemini vision analysis failed across models (" + "; ".join(errors) + ")"
    )


def analyze_frames(
    frames: List[ExtractedFrame],
    base_url: str = "https://openrouter.ai/api/v1",
    api_key: str = "",
    model: str = "",
    gemini_api_key: str = "",
    gemini_model: str = "",
    gemini_models: Optional[List[str]] = None,
    provider_priority: Optional[List[str]] = None,
    timeout_seconds: float = 45.0,
    client: Optional[httpx.Client] = None,
    gemini_client: Optional[Any] = None,
    verify_models: bool = False,
) -> List[VisualObservation]:
    """Analyze sampled frames using configured AI providers with automatic fallback."""
    if not frames:
        return []

    providers = provider_priority or ["openrouter", "gemini"]
    errors: list[str] = []
    t_total_start = time.perf_counter()

    for provider in providers:
        try:
            if provider == "openrouter":
                res = _analyze_frames_openrouter(
                    frames=frames,
                    base_url=base_url,
                    api_key=api_key,
                    model=model,
                    timeout_seconds=timeout_seconds,
                    client=client,
                )
                logger.info("vision_total_latency=%.2fs provider=openrouter frames=%d", time.perf_counter() - t_total_start, len(frames))
                return res
            if provider == "gemini":
                res = _analyze_frames_gemini(
                    frames=frames,
                    api_key=gemini_api_key,
                    model=gemini_model,
                    models=gemini_models,
                    gemini_client=gemini_client,
                    verify_models=verify_models,
                )
                logger.info("vision_total_latency=%.2fs provider=gemini frames=%d", time.perf_counter() - t_total_start, len(frames))
                return res
        except VisionAnalysisError as exc:
            logger.warning("Vision provider '%s' failed: %s", provider, exc)
            errors.append(f"{provider}: {exc}")

    logger.warning("vision_total_latency=%.2fs status=all_failed", time.perf_counter() - t_total_start)
    raise VisionAnalysisError("All configured vision providers failed (" + "; ".join(errors) + ")")
