"""Tests for Kokoro-82M offline female TTS integration, config/env mapping, SAPI fallback, and API routes."""
from __future__ import annotations

import io
from pathlib import Path
import sys
from unittest.mock import MagicMock, patch
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from eunice.core.voice.engine import (
    OfflineVoiceEngine,
    _kokoro_lang_for_voice,
    _rate_to_kokoro_speed,
)
from eunice.foundation.api.server import app
from eunice.foundation.config.manager import load_settings

EUNICE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_KOKORO_MODEL = EUNICE_DIR / "storage" / "models" / "kokoro" / "kokoro-v1.0.onnx"
DEFAULT_KOKORO_VOICES = EUNICE_DIR / "storage" / "models" / "kokoro" / "voices-v1.0.bin"


def test_kokoro_language_and_speed_helpers():
    assert _kokoro_lang_for_voice("af_heart") == "en-us"
    assert _kokoro_lang_for_voice("af_bella") == "en-us"
    assert _kokoro_lang_for_voice("bf_emma") == "en-gb"
    assert _kokoro_lang_for_voice("unknown_voice") == "en-us"

    assert _rate_to_kokoro_speed(1, base_speed=1.0) == pytest.approx(1.0)
    assert _rate_to_kokoro_speed(2, base_speed=1.0) == pytest.approx(1.05)
    assert _rate_to_kokoro_speed(0, base_speed=1.0) == pytest.approx(0.95)
    assert _rate_to_kokoro_speed(100, base_speed=1.0) == pytest.approx(1.35)
    assert _rate_to_kokoro_speed(-100, base_speed=1.0) == pytest.approx(0.75)


def test_voice_settings_load_defaults_and_env_overrides(monkeypatch):
    monkeypatch.delenv("EUNICE_TTS_VOICE", raising=False)
    monkeypatch.delenv("EUNICE_TTS_SPEED", raising=False)
    cfg = load_settings()
    assert cfg.voice.tts_voice == "af_heart"
    assert cfg.voice.tts_speed == pytest.approx(1.0)

    monkeypatch.setenv("EUNICE_TTS_VOICE", "bf_emma")
    monkeypatch.setenv("EUNICE_TTS_SPEED", "1.1")
    cfg_override = load_settings()
    assert cfg_override.voice.tts_voice == "bf_emma"
    assert cfg_override.voice.tts_speed == pytest.approx(1.1)


@pytest.mark.asyncio
async def test_kokoro_mocked_synthesis_writes_in_memory_wav(tmp_path: Path):
    model_file = tmp_path / "kokoro-v1.0.onnx"
    voices_file = tmp_path / "voices-v1.0.bin"
    model_file.write_bytes(b"onnx-stub")
    voices_file.write_bytes(b"voices-stub")

    fake_kokoro = MagicMock()
    fake_kokoro.create.return_value = (np.sin(np.linspace(0, 10, 2400)).astype(np.float32) * 0.25, 24000)

    engine = OfflineVoiceEngine(
        model_name="tiny.en",
        tts_voice="af_heart",
        tts_speed=1.0,
        kokoro_model_path=str(model_file),
        kokoro_voices_path=str(voices_file),
    )
    assert engine.is_kokoro_available() is True

    with patch.object(engine, "_load_kokoro_engine", return_value=fake_kokoro):
        wav_bytes = await engine.synthesize_wav("Hello there! **Eunice** is ready.", rate=1)
        caps = engine.get_capabilities()

    assert wav_bytes[:4] == b"RIFF"
    assert wav_bytes[8:12] == b"WAVE"
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 2400

    fake_kokoro.create.assert_called_once()
    call_args, call_kwargs = fake_kokoro.create.call_args
    assert "Eunice is ready" in call_args[0]
    assert call_kwargs["voice"] == "af_heart"
    assert call_kwargs["lang"] == "en-us"
    assert caps["tts_engine"] == "kokoro_onnx"
    assert caps["tts_voice"] == "af_heart"
    assert isinstance(caps["tts_voices"], list) and "af_heart" in caps["tts_voices"]


@pytest.mark.asyncio
async def test_missing_kokoro_models_fall_back_to_sapi_on_windows():
    engine = OfflineVoiceEngine(
        model_name="tiny.en",
        kokoro_model_path="",
        kokoro_voices_path="",
    )
    assert engine.is_kokoro_available() is False

    stub_wav = b"RIFF\x24\x00\x00\x00WAVEfmt "
    with patch.object(sys, "platform", "win32"), patch.object(
        engine, "_synthesize_sapi_wav_sync", return_value=stub_wav
    ) as mock_sapi:
        out = await engine.synthesize_wav("Fallback speech check.", rate=1)
        caps = engine.get_capabilities()

    assert out == stub_wav
    mock_sapi.assert_called_once()
    assert caps["tts_engine"] == "windows_sapi"


def test_voice_api_capabilities_and_tts_endpoint(tmp_path: Path):
    model_file = tmp_path / "kokoro-v1.0.onnx"
    voices_file = tmp_path / "voices-v1.0.bin"
    model_file.write_bytes(b"onnx-stub")
    voices_file.write_bytes(b"voices-stub")

    fake_kokoro = MagicMock()
    fake_kokoro.create.return_value = (np.zeros(1200, dtype=np.float32), 24000)

    from eunice.foundation.api import routes_voice

    local_engine = OfflineVoiceEngine(
        model_name="tiny.en",
        tts_voice="af_heart",
        tts_speed=1.0,
        kokoro_model_path=str(model_file),
        kokoro_voices_path=str(voices_file),
    )

    client = TestClient(app)
    with patch.object(routes_voice, "voice_engine", local_engine), patch.object(
        local_engine, "_load_kokoro_engine", return_value=fake_kokoro
    ):
        caps_res = client.get("/api/voice/capabilities")
        assert caps_res.status_code == 200
        caps_data = caps_res.json()
        assert caps_data["tts_engine"] == "kokoro_onnx"
        assert caps_data["tts_voice"] == "af_heart"

        tts_res = client.post(
            "/api/voice/tts",
            json={"text": "Hello Eunice.", "rate": 1, "voice": "af_bella"},
        )
        assert tts_res.status_code == 200
        assert tts_res.headers["content-type"].startswith("audio/wav")
        assert tts_res.content[:4] == b"RIFF"
        assert tts_res.content[8:12] == b"WAVE"
        assert fake_kokoro.create.call_args.kwargs["voice"] == "af_bella"


@pytest.mark.skipif(
    not (DEFAULT_KOKORO_MODEL.is_file() and DEFAULT_KOKORO_VOICES.is_file()),
    reason="Kokoro ONNX model files not downloaded yet",
)
@pytest.mark.asyncio
async def test_live_kokoro_af_heart_synthesis_produces_valid_wav():
    engine = OfflineVoiceEngine(
        model_name="tiny.en",
        tts_voice="af_heart",
        tts_speed=1.0,
        kokoro_model_path=str(DEFAULT_KOKORO_MODEL),
        kokoro_voices_path=str(DEFAULT_KOKORO_VOICES),
    )
    assert engine.is_kokoro_available() is True

    wav_bytes = await engine.synthesize_wav("Hello, I am Eunice, your local assistant.", rate=1)
    assert wav_bytes[:4] == b"RIFF"
    assert wav_bytes[8:12] == b"WAVE"
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        assert wf.getnframes() > 12000  # > 0.5 seconds of real audio
