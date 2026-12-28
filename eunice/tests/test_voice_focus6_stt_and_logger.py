"""Focus #6 TDD tests: Direct float32 Whisper STT, PyAV WAV compatibility, WS empty-flush & logger exception capture."""
from __future__ import annotations

import io
from pathlib import Path
import struct
from unittest.mock import patch
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from eunice.core.voice.engine import OfflineVoiceEngine, pcm16_to_float32
from eunice.foundation.api.server import app

EUNICE_DIR = Path(__file__).resolve().parents[1]


def _make_wav_bytes(sample_rate: int = 16000, channels: int = 1, duration_sec: float = 0.6) -> bytes:
    num_samples = int(sample_rate * duration_sec)
    frames = struct.pack(f"<{num_samples * channels}h", *([0] * (num_samples * channels)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(frames)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_transcribe_pcm16_passes_normalized_float32_to_real_whisper():
    pcm = struct.pack("<16000h", *([16384] * 16000))
    arr = pcm16_to_float32(pcm)
    assert isinstance(arr, np.ndarray)
    assert arr.dtype == np.float32
    assert len(arr) == 16000
    assert np.allclose(arr[0], 0.5, atol=1e-4)

    seen_sources = []
    engine = OfflineVoiceEngine(model_name="tiny.en")
    orig_sync = engine._transcribe_source_sync

    def spy_sync(src):
        seen_sources.append(src)
        return orig_sync(src)

    engine._transcribe_source_sync = spy_sync  # type: ignore[method-assign]
    text = await engine.transcribe_pcm16(pcm, sample_rate=16000)
    assert isinstance(text, str)
    assert len(seen_sources) == 1
    assert isinstance(seen_sources[0], np.ndarray)
    assert seen_sources[0].dtype == np.float32


@pytest.mark.asyncio
async def test_transcribe_encoded_wav_16khz_and_44khz_succeeds_without_typeerror():
    engine = OfflineVoiceEngine(model_name="tiny.en")

    wav_16k = _make_wav_bytes(sample_rate=16000, channels=1)
    res_16k = await engine.transcribe_encoded_audio(wav_16k, content_type="audio/wav")
    assert isinstance(res_16k, str)

    wav_44k = _make_wav_bytes(sample_rate=44100, channels=2)
    res_44k = await engine.transcribe_encoded_audio(wav_44k, content_type="audio/wav")
    assert isinstance(res_44k, str)


def test_voice_ws_stop_empty_emits_final_and_logs_errors():
    client = TestClient(app)

    # 1. Explicit stop on empty buffer should emit final empty frame instead of leaving client hanging
    with client.websocket_connect("/api/voice/ws") as ws:
        ws.send_json({"type": "stop"})
        frame = ws.receive_json()
        assert frame == {"type": "final", "text": ""}

    # 2. Unexpected STT failure must be logged via logger.exception
    def broken_transcribe(_src):
        raise RuntimeError("simulated stt failure")

    broken_engine = OfflineVoiceEngine(model_name="tiny.en", custom_transcriber=broken_transcribe)
    pcm_chunk = struct.pack("<1600h", *([2000] * 1600))
    with (
        patch("eunice.foundation.api.routes_voice.voice_engine", broken_engine),
        patch("eunice.foundation.api.routes_voice.logger") as spy_logger,
    ):
        with client.websocket_connect("/api/voice/ws") as ws:
            ws.send_bytes(pcm_chunk)
            speech_evt = ws.receive_json()
            assert speech_evt["type"] == "speech_start"

            ws.send_json({"type": "stop"})
            err_evt = ws.receive_json()
            assert err_evt["type"] == "error"
            assert spy_logger.exception.called


def test_use_voice_loop_has_resume_muted_gain_and_ws_onclose():
    hook_ts = (EUNICE_DIR / "frontend" / "src" / "hooks" / "useVoiceLoop.ts").read_text(encoding="utf-8")
    assert "ws.onclose" in hook_ts
    assert "createGain" in hook_ts
    assert ".resume()" in hook_ts
