"""Comprehensive backend unit and API tests for Andaaz Se AI."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app, get_transcriber
from app.media import (
    ExtractedFrame,
    MediaInfo,
    MediaValidationError,
    extract_audio_to_wav,
    extract_video_frames,
    inspect_media,
)
from app.recipe_generator import RecipeGenerationError, generate_recipe
from app.schemas import TranscriptSegment, VisualObservation
from app.storage import S3StorageAdapter
from app.transcription import WhisperTranscriber
from app.vision import VisionAnalysisError, analyze_frames


def _valid_recipe_dict() -> dict:
    return {
        "title": "Grandmother's Jeera Aloo",
        "description": "Simple spiced potatoes with cumin.",
        "cuisine_or_language": "Hindi / North Indian",
        "ingredients": [
            {
                "name": "Potatoes",
                "quantity": "3",
                "unit": "medium",
                "original_expression": "3 medium",
                "is_unspecified": False,
                "notes": None,
            },
            {
                "name": "Salt",
                "quantity": None,
                "unit": None,
                "original_expression": "thoda sa",
                "is_unspecified": True,
                "notes": "Added by taste",
            },
        ],
        "steps": [
            {
                "step_number": 1,
                "instruction": "Heat oil and add cumin seeds until they crackle.",
                "estimated_stage": "Tempering",
                "visual_cue": "Cumin seeds sizzling in pan",
                "timestamps": [1.0, 4.0],
                "evidence_sources": ["audio", "visual"],
                "confidence": "high",
                "ambiguity": None,
            }
        ],
        "uncertainties": {
            "missing_quantities": ["Salt: 'thoda sa' (unspecified)"],
            "ambiguous_instructions": [],
            "unsupported_visual_claims": [],
            "clarification_questions": ["How much salt is 'thoda sa'?"],
        },
        "ai_suggestions": ["Use medium heat to avoid burning cumin."],
    }


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        openai_compatible_base_url="https://api.example.com/v1",
        openai_api_key="test-key",
        vision_model="test-vision",
        recipe_model="test-recipe",
        gemini_api_key="",
        gemini_vision_model="",
        gemini_recipe_model="",
        storage_backend="local",
        local_storage_dir=str(tmp_path / "uploads"),
        max_upload_mb=1,
        max_duration_seconds=180,
    )


@pytest.fixture
def mock_transcriber() -> WhisperTranscriber:
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (
        [SimpleNamespace(start=1.0, end=4.0, text="Add thoda sa salt and cumin.")],
        SimpleNamespace(language="en"),
    )
    return WhisperTranscriber(model=fake_model)


@pytest.fixture
def client(test_settings: Settings, mock_transcriber: WhisperTranscriber) -> TestClient:
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_transcriber] = lambda: mock_transcriber
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["vision_configured"] is True
    assert data["recipe_model_configured"] is True


def test_unsupported_file_rejection(client: TestClient) -> None:
    resp = client.post(
        "/api/recipes/process",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400
    assert "Unsupported file extension" in resp.json()["detail"]


def test_file_size_rejection(client: TestClient) -> None:
    oversized = b"x" * (1024 * 1024 + 10)
    resp = client.post(
        "/api/recipes/process",
        files={"file": ("big.mp3", oversized, "audio/mpeg")},
    )
    assert resp.status_code == 413


def test_corrupted_media_handling(tmp_path: Path) -> None:
    bad_file = tmp_path / "corrupt.mp4"
    bad_file.write_bytes(b"not a real mp4")
    with patch("app.media.subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(returncode=1, stdout="", stderr="Invalid data")
        with pytest.raises(MediaValidationError, match="Corrupted or unreadable"):
            inspect_media(bad_file, max_duration_seconds=180)


def test_ffmpeg_audio_extraction_mocked(tmp_path: Path) -> None:
    inp = tmp_path / "in.mp4"
    inp.write_bytes(b"fake")
    out = tmp_path / "out.wav"

    def fake_run(cmd, **kwargs):
        out.write_bytes(b"RIFF....WAVE")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with patch("app.media.subprocess.run", side_effect=fake_run):
        res = extract_audio_to_wav(inp, out)
        assert res.exists()


def test_video_frame_sampling(tmp_path: Path) -> None:
    video_path = tmp_path / "sample.avi"
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(video_path), fourcc, 10.0, (160, 120))
    for i in range(30):
        frame = np.full((120, 160, 3), i * 5, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    frames = extract_video_frames(video_path, max_frames=6)
    assert 1 <= len(frames) <= 6
    assert all(f.timestamp >= 0 for f in frames)
    assert all(len(f.base64_jpeg) > 0 for f in frames)


def test_audio_only_pipeline(client: TestClient) -> None:
    with (
        patch("app.main.inspect_media", return_value=MediaInfo("audio", 12.5, True, False)),
        patch("app.main.extract_audio_to_wav", side_effect=lambda i, o: o.write_bytes(b"wav") or o),
        patch("app.main.generate_recipe", return_value=_valid_recipe_dict()),
    ):
        resp = client.post(
            "/api/recipes/process",
            files={"file": ("grandma.mp3", b"fake-mp3-bytes", "audio/mpeg")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["mode"] == "audio_only"
    assert body["recipe"]["title"] == "Grandmother's Jeera Aloo"
    assert body["recipe"]["ingredients"][1]["is_unspecified"] is True
    assert body["recipe"]["ingredients"][1]["original_expression"] == "thoda sa"


def test_video_multimodal_pipeline(client: TestClient) -> None:
    fake_frames = [ExtractedFrame(timestamp=1.5, base64_jpeg="ZmFrZQ==")]
    fake_obs = [
        VisualObservation(
            timestamp=1.5,
            description="Cumin seeds sizzling in hot oil",
            visible_ingredients=["cumin seeds", "oil"],
            visible_actions=["tempering"],
            cooking_stage="Tempering",
        )
    ]
    with (
        patch("app.main.inspect_media", return_value=MediaInfo("video", 15.0, True, True)),
        patch("app.main.extract_audio_to_wav", side_effect=lambda i, o: o.write_bytes(b"wav") or o),
        patch("app.main.extract_video_frames", return_value=fake_frames),
        patch("app.main.analyze_frames", return_value=fake_obs),
        patch("app.main.generate_recipe", return_value=_valid_recipe_dict()),
    ):
        resp = client.post(
            "/api/recipes/process",
            files={"file": ("cooking.mp4", b"fake-mp4-bytes", "video/mp4")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["mode"] == "multimodal"
    assert body["metadata"]["frames_analyzed"] == 1
    assert len(body["visual_observations"]) == 1
    assert len(body["evidence_references"]) == 1


def test_vision_failure_audio_only_fallback(client: TestClient) -> None:
    fake_frames = [ExtractedFrame(timestamp=1.5, base64_jpeg="ZmFrZQ==")]
    with (
        patch("app.main.inspect_media", return_value=MediaInfo("video", 15.0, True, True)),
        patch("app.main.extract_audio_to_wav", side_effect=lambda i, o: o.write_bytes(b"wav") or o),
        patch("app.main.extract_video_frames", return_value=fake_frames),
        patch("app.main.analyze_frames", side_effect=VisionAnalysisError("Vision timeout")),
        patch("app.main.generate_recipe", return_value=_valid_recipe_dict()),
    ):
        resp = client.post(
            "/api/recipes/process",
            files={"file": ("cooking.mp4", b"fake-mp4-bytes", "video/mp4")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["mode"] == "audio_only"
    assert any("audio-only mode" in w for w in body["warnings"])


def test_vision_api_mock() -> None:
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {
                            "observations": [
                                {
                                    "timestamp": 2.0,
                                    "description": "Stirring onions",
                                    "visible_ingredients": ["onions"],
                                    "visible_actions": ["stirring"],
                                    "cooking_stage": "Sauteing",
                                    "uncertainty": None,
                                }
                            ]
                        }
                    )
                }
            }
        ]
    }
    mock_client.post.return_value = mock_resp

    obs = analyze_frames(
        frames=[ExtractedFrame(timestamp=2.0, base64_jpeg="abc")],
        base_url="https://api.example.com/v1",
        api_key="key",
        model="vision-model",
        client=mock_client,
    )
    assert len(obs) == 1
    assert obs[0].description == "Stirring onions"


def test_llm_json_validation_and_retry() -> None:
    mock_client = MagicMock()
    bad_resp = MagicMock()
    bad_resp.json.return_value = {"choices": [{"message": {"content": "{not valid json"}}]}
    good_resp = MagicMock()
    good_resp.json.return_value = {"choices": [{"message": {"content": json.dumps(_valid_recipe_dict())}}]}
    mock_client.post.side_effect = [bad_resp, good_resp]

    recipe = generate_recipe(
        transcript_segments=[TranscriptSegment(start=0.0, end=2.0, text="Add salt")],
        visual_observations=[],
        evidence_references=[],
        base_url="https://api.example.com/v1",
        api_key="key",
        model="recipe-model",
        client=mock_client,
    )
    assert recipe.title == "Grandmother's Jeera Aloo"
    assert mock_client.post.call_count == 2


def test_invalid_llm_output_after_retry() -> None:
    mock_client = MagicMock()
    bad_resp = MagicMock()
    bad_resp.json.return_value = {"choices": [{"message": {"content": "{}"}}]}
    mock_client.post.return_value = bad_resp

    with pytest.raises(RecipeGenerationError, match="after retry"):
        generate_recipe(
            transcript_segments=[],
            visual_observations=[],
            evidence_references=[],
            base_url="https://api.example.com/v1",
            api_key="key",
            model="recipe-model",
            client=mock_client,
        )


def test_s3_storage_mocked(tmp_path: Path) -> None:
    mock_s3 = MagicMock()
    adapter = S3StorageAdapter(bucket="my-private-bucket", region="us-east-1", client=mock_s3)

    rec_file = tmp_path / "rec.mp3"
    rec_file.write_bytes(b"audio")
    rec_key = adapter.save_recording("job123", "rec.mp3", rec_file)
    res_key = adapter.save_result("job123", {"title": "Test"})

    assert rec_key == "uploads/job123/rec.mp3"
    assert res_key == "results/job123/recipe.json"
    mock_s3.upload_file.assert_called_once()
    mock_s3.put_object.assert_called_once()


def test_temp_file_cleanup(client: TestClient, tmp_path: Path) -> None:
    created_dirs: list[Path] = []
    orig_tempdir = tempfile_cls = __import__("tempfile").TemporaryDirectory

    class TrackingTempDir(orig_tempdir):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created_dirs.append(Path(self.name))

    with (
        patch("app.main.tempfile.TemporaryDirectory", TrackingTempDir),
        patch("app.main.inspect_media", return_value=MediaInfo("audio", 5.0, True, False)),
        patch("app.main.extract_audio_to_wav", side_effect=lambda i, o: o.write_bytes(b"wav") or o),
        patch("app.main.generate_recipe", return_value=_valid_recipe_dict()),
    ):
        resp = client.post(
            "/api/recipes/process",
            files={"file": ("test.wav", b"RIFF", "audio/wav")},
        )
    assert resp.status_code == 200
    assert len(created_dirs) == 1
    assert not created_dirs[0].exists()


def test_health_reports_provider_status(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ai_provider_priority"] == ["openrouter", "gemini"]
    assert data["openrouter_configured"] is True
    assert data["gemini_configured"] is False


def test_openrouter_failure_fallback_to_gemini_recipe() -> None:
    mock_or_client = MagicMock()
    mock_or_client.post.side_effect = RuntimeError("OpenRouter timeout")

    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(_valid_recipe_dict())
    )

    recipe = generate_recipe(
        transcript_segments=[TranscriptSegment(start=0.0, end=2.0, text="Add salt")],
        visual_observations=[],
        evidence_references=[],
        base_url="https://openrouter.ai/api/v1",
        api_key="or-key",
        model="or-model",
        gemini_api_key="gem-key",
        gemini_model="gemini-2.0-flash",
        provider_priority=["openrouter", "gemini"],
        client=mock_or_client,
        gemini_client=mock_gemini_client,
    )
    assert recipe.title == "Grandmother's Jeera Aloo"
    mock_or_client.post.assert_called_once()
    mock_gemini_client.models.generate_content.assert_called_once()


def test_gemini_success_directly() -> None:
    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(_valid_recipe_dict())
    )

    recipe = generate_recipe(
        transcript_segments=[TranscriptSegment(start=0.0, end=2.0, text="Add salt")],
        visual_observations=[],
        evidence_references=[],
        gemini_api_key="gem-key",
        gemini_model="gemini-2.0-flash",
        provider_priority=["gemini"],
        gemini_client=mock_gemini_client,
    )
    assert recipe.title == "Grandmother's Jeera Aloo"


def test_both_providers_failing() -> None:
    mock_or_client = MagicMock()
    mock_or_client.post.side_effect = TimeoutError("OpenRouter timeout")

    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.side_effect = RuntimeError("Gemini rate limit")

    with pytest.raises(RecipeGenerationError, match="All configured recipe providers failed"):
        generate_recipe(
            transcript_segments=[],
            visual_observations=[],
            evidence_references=[],
            api_key="or-key",
            model="or-model",
            gemini_api_key="gem-key",
            gemini_model="gemini-2.0-flash",
            provider_priority=["openrouter", "gemini"],
            client=mock_or_client,
            gemini_client=mock_gemini_client,
        )


def test_missing_gemini_credentials() -> None:
    with pytest.raises(RecipeGenerationError, match="Gemini recipe model or API key is not configured"):
        generate_recipe(
            transcript_segments=[],
            visual_observations=[],
            evidence_references=[],
            gemini_api_key="",
            gemini_model="gemini-2.0-flash",
            provider_priority=["gemini"],
        )


def test_vision_frame_processing_through_gemini() -> None:
    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(
            {
                "observations": [
                    {
                        "timestamp": 3.5,
                        "description": "Boiling tea leaves in water",
                        "visible_ingredients": ["water", "tea leaves"],
                        "visible_actions": ["boiling"],
                        "cooking_stage": "Boiling",
                        "uncertainty": None,
                    }
                ]
            }
        )
    )

    obs = analyze_frames(
        frames=[ExtractedFrame(timestamp=3.5, base64_jpeg="ZmFrZQ==")],
        gemini_api_key="gem-key",
        gemini_model="gemini-2.0-flash",
        provider_priority=["gemini"],
        gemini_client=mock_gemini_client,
    )
    assert len(obs) == 1
    assert obs[0].timestamp == 3.5
    assert obs[0].description == "Boiling tea leaves in water"


def test_independent_provider_priorities(test_settings: Settings) -> None:
    assert test_settings.recipe_provider_priority_list == ["openrouter", "gemini"]
    assert test_settings.vision_provider_priority_list == ["gemini", "openrouter"]


def test_openrouter_402_non_retryable_falls_back_to_gemini_vision() -> None:
    import httpx

    req = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    resp_402 = httpx.Response(402, request=req)
    mock_or_client = MagicMock()
    mock_or_client.post.return_value = resp_402

    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(
            {
                "observations": [
                    {
                        "timestamp": 2.0,
                        "description": "Sauteing onions in pan",
                        "visible_ingredients": ["onions"],
                        "visible_actions": ["sauteing"],
                        "cooking_stage": "Sauteing",
                        "uncertainty": None,
                    }
                ]
            }
        )
    )

    obs = analyze_frames(
        frames=[ExtractedFrame(timestamp=2.0, base64_jpeg="ZmFrZQ==")],
        api_key="or-key",
        model="or-vision",
        gemini_api_key="gem-key",
        gemini_model="gemini-3.5-flash",
        provider_priority=["openrouter", "gemini"],
        client=mock_or_client,
        gemini_client=mock_gemini_client,
    )
    assert len(obs) == 1
    assert obs[0].description == "Sauteing onions in pan"
    mock_or_client.post.assert_called_once()
    mock_gemini_client.models.generate_content.assert_called_once()


def test_gemini_vision_transient_503_retry_succeeds() -> None:
    from app.vision import _analyze_frames_gemini

    class Fake503Error(Exception):
        code = 503

    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.side_effect = [
        Fake503Error("503 UNAVAILABLE"),
        SimpleNamespace(
            text=json.dumps(
                {
                    "observations": [
                        {
                            "timestamp": 1.0,
                            "description": "Boiling water",
                            "visible_ingredients": ["water"],
                            "visible_actions": ["boiling"],
                            "cooking_stage": "Boiling",
                            "uncertainty": None,
                        }
                    ]
                }
            )
        ),
    ]

    obs = _analyze_frames_gemini(
        frames=[ExtractedFrame(timestamp=1.0, base64_jpeg="ZmFrZQ==")],
        api_key="gem-key",
        models=["gemini-3.8-flash"],
        gemini_client=mock_gemini_client,
        sleep_fn=lambda _: None,
    )
    assert len(obs) == 1
    assert obs[0].description == "Boiling water"
    assert mock_gemini_client.models.generate_content.call_count == 2


def test_gemini_vision_model_switching_after_retries() -> None:
    from app.vision import _analyze_frames_gemini

    class Fake503Error(Exception):
        code = 503

    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.side_effect = [
        Fake503Error("503"),
        Fake503Error("503"),
        Fake503Error("503"),
        SimpleNamespace(
            text=json.dumps(
                {
                    "observations": [
                        {
                            "timestamp": 2.0,
                            "description": "Chopping onions",
                            "visible_ingredients": ["onions"],
                            "visible_actions": ["chopping"],
                            "cooking_stage": "Prep",
                            "uncertainty": None,
                        }
                    ]
                }
            )
        ),
    ]

    obs = _analyze_frames_gemini(
        frames=[ExtractedFrame(timestamp=2.0, base64_jpeg="ZmFrZQ==")],
        api_key="gem-key",
        models=["gemini-3.8-flash", "gemini-3.5-flash"],
        gemini_client=mock_gemini_client,
        sleep_fn=lambda _: None,
    )
    assert len(obs) == 1
    assert obs[0].description == "Chopping onions"
    assert mock_gemini_client.models.generate_content.call_count == 4


def test_gemini_vision_non_retryable_400_does_not_retry() -> None:
    from app.vision import _analyze_frames_gemini

    class Fake400Error(Exception):
        code = 400

    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.side_effect = Fake400Error("400 INVALID_ARGUMENT")

    with pytest.raises(VisionAnalysisError, match="HTTP 400"):
        _analyze_frames_gemini(
            frames=[ExtractedFrame(timestamp=1.0, base64_jpeg="ZmFrZQ==")],
            api_key="gem-key",
            models=["gemini-3.8-flash"],
            gemini_client=mock_gemini_client,
            sleep_fn=lambda _: None,
        )
    assert mock_gemini_client.models.generate_content.call_count == 1


def test_frame_extraction_rejects_black_and_duplicate_frames(tmp_path: Path) -> None:
    video_path = tmp_path / "mixed.avi"
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(video_path), fourcc, 10.0, (160, 120))

    # 10 black frames
    for _ in range(10):
        writer.write(np.zeros((120, 160, 3), dtype=np.uint8))

    # 10 identical cooking-like frames (distinct from black)
    scene1 = np.full((120, 160, 3), 120, dtype=np.uint8)
    cv2.circle(scene1, (80, 60), 30, (0, 200, 255), -1)
    for _ in range(10):
        writer.write(scene1)

    # 10 different frames
    scene2 = np.full((120, 160, 3), 200, dtype=np.uint8)
    cv2.rectangle(scene2, (20, 20), (100, 100), (50, 150, 50), -1)
    for _ in range(10):
        writer.write(scene2)

    writer.release()

    frames = extract_video_frames(video_path, max_frames=6)
    assert len(frames) == 2
    assert frames[0].timestamp < frames[1].timestamp
    assert frames[0].width == 160 and frames[0].height == 120
    assert frames[0].size_bytes > 0


def test_non_cooking_image_classification() -> None:
    from app.vision import _analyze_frames_gemini

    mock_gemini_client = MagicMock()
    mock_gemini_client.models.generate_content.return_value = SimpleNamespace(
        text=json.dumps(
            {
                "observations": [
                    {
                        "timestamp": 0.5,
                        "frame_id": "frame_1",
                        "description": "Intro title card with text.",
                        "visible_ingredients": [],
                        "cooking_equipment": [],
                        "visible_actions": [],
                        "food_appearance": None,
                        "cooking_stage": None,
                        "is_cooking_content": False,
                        "uncertainty": "Non-cooking title card.",
                    }
                ]
            }
        )
    )

    obs = _analyze_frames_gemini(
        frames=[ExtractedFrame(timestamp=0.5, base64_jpeg="ZmFrZQ==", frame_id="frame_1")],
        api_key="gem-key",
        models=["gemini-3.8-flash"],
        gemini_client=mock_gemini_client,
    )
    assert len(obs) == 1
    assert obs[0].is_cooking_content is False
    assert obs[0].visible_ingredients == []


def test_long_548_6s_recording_accepted(tmp_path: Path) -> None:
    long_file = tmp_path / "long.mp3"
    long_file.write_bytes(b"fake-mp3")
    payload = {
        "streams": [{"codec_type": "audio"}],
        "format": {"duration": "548.6"},
    }
    with patch("app.media.subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")
        info = inspect_media(long_file, max_duration_seconds=1800)
    assert info.media_type == "audio"
    assert info.duration_seconds == 548.6


def test_recording_exceeding_max_duration_rejected(tmp_path: Path) -> None:
    too_long = tmp_path / "too_long.mp3"
    too_long.write_bytes(b"fake-mp3")
    payload = {
        "streams": [{"codec_type": "audio"}],
        "format": {"duration": "1900.0"},
    }
    with patch("app.media.subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")
        with pytest.raises(MediaValidationError, match="exceeds maximum allowed 1800s"):
            inspect_media(too_long, max_duration_seconds=1800)


def test_telugu_language_detection_and_auto_language_none(tmp_path: Path) -> None:
    wav_file = tmp_path / "telugu.wav"
    wav_file.write_bytes(b"RIFF")
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (
        iter([SimpleNamespace(start=0.0, end=3.2, text="నూనె వేసి కొంచెం జీలకర్ర వేయండి.")]),
        SimpleNamespace(language="te", language_probability=0.96, duration=3.2),
    )
    transcriber = WhisperTranscriber(model=fake_model)
    result = transcriber.transcribe(wav_file)

    assert result.detected_language == "te"
    assert result.language_probability == 0.96
    assert "కొంచెం" in result.transcript_original
    assert result.transcription_duration_seconds == 3.2
    _, kwargs = fake_model.transcribe.call_args
    assert kwargs["language"] is None
    assert kwargs["task"] == "transcribe"


def test_mixed_language_hindi_english_transcript_preserved(tmp_path: Path) -> None:
    wav_file = tmp_path / "mixed.wav"
    wav_file.write_bytes(b"RIFF")
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (
        iter([SimpleNamespace(start=0.5, end=4.0, text="Pan mein थोड़ा सा oil garam karo.")]),
        SimpleNamespace(language="hi", language_probability=0.88, duration=4.0),
    )
    transcriber = WhisperTranscriber(model=fake_model)
    result = transcriber.transcribe(wav_file)

    assert result.detected_language == "hi"
    assert "थोड़ा सा" in result.transcript_original
    assert len(result.segments) == 1


def test_redundant_step_merging_preserves_timestamps() -> None:
    mock_client = MagicMock()
    merged_recipe = {
        "title": "Chicken Curry",
        "description": "Traditional chicken curry with merged continuous steps.",
        "cuisine_or_language": "Telugu",
        "ingredients": [
            {
                "name": "Chicken",
                "quantity": "1",
                "unit": "kg",
                "original_expression": "1 kg",
                "is_unspecified": False,
                "notes": None,
            },
            {
                "name": "Salt",
                "quantity": None,
                "unit": None,
                "original_expression": "కొంచెం",
                "is_unspecified": True,
                "notes": None,
            },
        ],
        "steps": [
            {
                "step_number": 1,
                "instruction": "Saute onions and spices continuously until golden.",
                "estimated_stage": "Sauteing",
                "visual_cue": None,
                "timestamps": [10.0, 18.5, 25.0],
                "evidence_sources": ["audio"],
                "confidence": "medium",
                "ambiguity": "Audio-only evidence.",
            }
        ],
        "uncertainties": {
            "missing_quantities": ["Salt: 'కొంచెం'"],
            "ambiguous_instructions": [],
            "unsupported_visual_claims": [],
            "clarification_questions": ["How much salt is needed for 1 kg chicken?"],
        },
        "ai_suggestions": ["Optional: garnish with coriander leaves."],
    }
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"choices": [{"message": {"content": json.dumps(merged_recipe)}}]}
    mock_client.post.return_value = mock_resp

    recipe = generate_recipe(
        transcript_segments=[
            TranscriptSegment(start=10.0, end=18.5, text="ఉల్లిపాయలు వేయించండి."),
            TranscriptSegment(start=18.5, end=25.0, text="బంగారు రంగు వచ్చేవరకు వేయించండి."),
        ],
        visual_observations=[],
        evidence_references=[],
        api_key="or-key",
        model="or-model",
        provider_priority=["openrouter"],
        client=mock_client,
    )
    assert len(recipe.steps) == 1
    assert recipe.steps[0].timestamps == [10.0, 18.5, 25.0]
    assert recipe.ingredients[1].is_unspecified is True


def test_automatic_pdf_generation_and_download(client: TestClient) -> None:
    with (
        patch("app.main.inspect_media", return_value=MediaInfo("audio", 12.5, True, False)),
        patch("app.main.extract_audio_to_wav", side_effect=lambda i, o: o.write_bytes(b"wav") or o),
        patch("app.main.generate_recipe", return_value=_valid_recipe_dict()),
    ):
        resp = client.post(
            "/api/recipes/process",
            files={"file": ("grandma.mp3", b"fake-mp3-bytes", "audio/mpeg")},
        )
    assert resp.status_code == 200
    pdf_url = resp.json()["metadata"]["pdf_url"]
    assert pdf_url is not None

    pdf_resp = client.get(pdf_url)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")


def test_vad_empty_output_retries_without_vad(tmp_path: Path) -> None:
    wav_file = tmp_path / "quiet.wav"
    wav_file.write_bytes(b"RIFF")
    fake_model = MagicMock()
    fake_model.transcribe.side_effect = [
        (iter([]), SimpleNamespace(language="en", language_probability=0.33, duration=9.7)),
        (
            iter([SimpleNamespace(start=0.5, end=4.0, text="Add salt and stir.")]),
            SimpleNamespace(language="en", language_probability=0.85, duration=9.7),
        ),
    ]
    transcriber = WhisperTranscriber(model=fake_model)
    result = transcriber.transcribe(wav_file)

    assert result.vad_fallback_used is True
    assert len(result.segments) == 1
    assert result.segments[0].text == "Add salt and stir."
    assert fake_model.transcribe.call_count == 2
    assert fake_model.transcribe.call_args_list[0].kwargs["vad_filter"] is True
    assert fake_model.transcribe.call_args_list[1].kwargs["vad_filter"] is False


def test_s3_storage_prefixes_and_transcript(tmp_path: Path) -> None:
    mock_s3 = MagicMock()
    adapter = S3StorageAdapter(
        bucket="andaaz-bucket",
        region="ap-southeast-2",
        input_prefix="uploads/",
        output_prefix="results/",
        client=mock_s3,
    )
    rec = tmp_path / "clip.mp3"
    rec.write_bytes(b"mp3")
    rec_key = adapter.save_recording("j1", "clip.mp3", rec)
    tr_key = adapter.save_transcript("j1", {"results": {}})

    assert rec_key == "uploads/j1/clip.mp3"
    assert tr_key == "results/j1/transcript.json"
    assert adapter.get_s3_uri(rec_key) == "s3://andaaz-bucket/uploads/j1/clip.mp3"


def test_amazon_transcribe_success_and_failure() -> None:
    from app.aws_transcribe import AmazonTranscribeService, TranscribeServiceError

    mock_client = MagicMock()
    mock_client.get_transcription_job.side_effect = [
        {"TranscriptionJob": {"TranscriptionJobStatus": "IN_PROGRESS"}},
        {
            "TranscriptionJob": {
                "TranscriptionJobStatus": "COMPLETED",
                "LanguageCode": "te-IN",
                "IdentifiedLanguageScore": 0.94,
                "Transcript": {"TranscriptFileUri": "https://s3.example.com/tr.json"},
            }
        },
    ]
    mock_http = MagicMock()
    mock_http.get.return_value = MagicMock(
        json=lambda: {
            "results": {
                "items": [
                    {"type": "pronunciation", "start_time": "0.5", "end_time": "1.2", "alternatives": [{"content": "Add"}]},
                    {"type": "pronunciation", "start_time": "1.3", "end_time": "1.8", "alternatives": [{"content": "salt"}]},
                    {"type": "punctuation", "alternatives": [{"content": "."}]},
                ]
            }
        }
    )

    svc = AmazonTranscribeService(
        region="ap-southeast-2",
        transcribe_client=mock_client,
        http_client=mock_http,
        sleep_fn=lambda _: None,
    )
    res, raw = svc.transcribe_s3_media("job1", "s3://b/u/clip.mp3", ".mp3")
    assert res.detected_language == "te-IN"
    assert res.segments[0].text == "Add salt."

    mock_fail = MagicMock()
    mock_fail.get_transcription_job.return_value = {
        "TranscriptionJob": {"TranscriptionJobStatus": "FAILED", "FailureReason": "Bad audio"}
    }
    svc_fail = AmazonTranscribeService(transcribe_client=mock_fail, sleep_fn=lambda _: None)
    with pytest.raises(TranscribeServiceError, match="Bad audio"):
        svc_fail.transcribe_s3_media("job2", "s3://b/u/clip.mp3", ".mp3")


def test_strands_agent_structured_recipe_output() -> None:
    from app.strands_agent import synthesize_recipe_with_strands

    fake_agent = MagicMock(return_value=json.dumps(_valid_recipe_dict()))
    recipe = synthesize_recipe_with_strands(
        transcript_segments=[TranscriptSegment(start=1.0, end=3.0, text="Add salt")],
        visual_observations=[],
        evidence_references=[],
        api_key="or-key",
        model_id="or-model",
        agent_instance=fake_agent,
    )
    assert recipe.title == "Grandmother's Jeera Aloo"
    fake_agent.assert_called_once()


def test_amazon_transcribe_s3_output_and_pause_segmentation() -> None:
    from botocore.exceptions import ClientError
    from app.aws_transcribe import AmazonTranscribeService, TranscribeServiceError

    mock_transcribe = MagicMock()
    mock_transcribe.start_transcription_job.side_effect = ClientError(
        {"Error": {"Code": "ConflictException", "Message": "Already exists"}},
        "StartTranscriptionJob",
    )
    mock_transcribe.get_transcription_job.return_value = {
        "TranscriptionJob": {
            "TranscriptionJobStatus": "COMPLETED",
            "LanguageCode": "hi-IN",
            "IdentifiedLanguageScore": 0.91,
        }
    }
    transcript_payload = {
        "results": {
            "items": [
                {"type": "pronunciation", "start_time": "0.5", "end_time": "1.0", "alternatives": [{"content": "Heat"}]},
                {"type": "pronunciation", "start_time": "1.1", "end_time": "1.5", "alternatives": [{"content": "oil"}]},
                {"type": "pronunciation", "start_time": "4.0", "end_time": "4.5", "alternatives": [{"content": "Add"}]},
                {"type": "pronunciation", "start_time": "4.6", "end_time": "5.0", "alternatives": [{"content": "cumin"}]},
            ]
        }
    }
    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {
        "Body": MagicMock(read=lambda: json.dumps(transcript_payload).encode("utf-8"))
    }

    svc = AmazonTranscribeService(
        region="ap-southeast-2",
        transcribe_client=mock_transcribe,
        s3_client=mock_s3,
        sleep_fn=lambda _: None,
    )
    res, _ = svc.transcribe_s3_media(
        "job_dup",
        "s3://b/uploads/job_dup/a.mp3",
        ".mp3",
        output_bucket="b",
        output_key="results/transcripts/",
    )
    assert res.detected_language == "hi-IN"
    assert len(res.segments) == 2
    assert res.segments[0].text == "Heat oil"
    assert res.segments[1].text == "Add cumin"
    mock_transcribe.start_transcription_job.assert_called_once()
    _, start_kw = mock_transcribe.start_transcription_job.call_args
    assert start_kw["OutputBucketName"] == "b"
    assert start_kw["OutputKey"] == "results/transcripts/"
    mock_s3.get_object.assert_called_once_with(
        Bucket="b", Key="results/transcripts/andaaz-job_dup.json"
    )

    with pytest.raises(TranscribeServiceError, match="Unsupported media format"):
        svc.transcribe_s3_media("job_bad", "s3://b/u/a.xyz", ".xyz")

