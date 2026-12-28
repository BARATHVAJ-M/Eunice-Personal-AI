"""Phase 4 verification tests: WebSocket PCM16 streaming STT, offline SAPI WAV TTS, and legacy cleanup."""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from eunice.core.voice.engine import OfflineVoiceEngine, compute_rms_pcm16, pcm16_to_wav_bytes, strip_markdown_for_speech
from eunice.foundation.api.server import app

EUNICE_DIR = Path(__file__).resolve().parents[1]


def _make_pcm16_sine_or_level(level: int = 2000, samples: int = 1600) -> bytes:
    return struct.pack(f"<{samples}h", *([level] * samples))


def test_voice_capabilities_reports_installed_offline_engines():
    client = TestClient(app)
    resp = client.get("/api/voice/capabilities")
    assert resp.status_code == 200
    data = resp.json()
    assert data["stt_ready"] is True
    assert data["stt_model"] == "tiny.en"
    assert data["websocket_ready"] is True
    assert "tts_ready" in data
    assert "sapi_voices" in data


def test_pcm16_helpers_handle_rms_and_wav_header():
    pcm = _make_pcm16_sine_or_level(level=2000, samples=800)
    rms = compute_rms_pcm16(pcm)
    assert abs(rms - 2000.0) < 1e-6

    wav_bytes = pcm16_to_wav_bytes(pcm, sample_rate=16000)
    assert wav_bytes[:4] == b"RIFF"
    assert wav_bytes[8:12] == b"WAVE"


def test_websocket_voice_ws_streams_pcm16_without_temp_files():
    captured_sources = []

    def fake_transcribe(source):
        captured_sources.append(source)
        return "Hello from offline streaming Whisper"

    fake_engine = OfflineVoiceEngine(model_name="tiny.en", custom_transcriber=fake_transcribe)
    pcm_chunk = _make_pcm16_sine_or_level(level=2500, samples=1600)

    client = TestClient(app)
    with patch("eunice.foundation.api.routes_voice.voice_engine", fake_engine):
        with client.websocket_connect("/api/voice/ws") as ws:
            ws.send_bytes(pcm_chunk)
            speech_evt = ws.receive_json()
            assert speech_evt["type"] == "speech_start"

            ws.send_json({"type": "flush"})
            final_evt = ws.receive_json()
            assert final_evt == {
                "type": "final",
                "text": "Hello from offline streaming Whisper",
            }
            ws.send_json({"type": "stop"})

    assert len(captured_sources) == 1
    assert not isinstance(captured_sources[0], (str, Path)), "WebSocket STT must stay in-memory without temp files"
    assert isinstance(captured_sources[0], np.ndarray) and captured_sources[0].dtype == np.float32


def test_tts_endpoint_strips_markdown_and_validates_input():
    assert strip_markdown_for_speech("**Hello** `world` [link](https://example.com)") == "Hello world link"

    client = TestClient(app)
    empty_resp = client.post("/api/voice/tts", json={"text": "   "})
    assert empty_resp.status_code == 400

    if sys.platform == "win32":
        ok_resp = client.post("/api/voice/tts", json={"text": "EUNICE offline voice test."})
        assert ok_resp.status_code == 200
        assert ok_resp.headers["content-type"].startswith("audio/wav")
        assert ok_resp.content[:4] == b"RIFF"
        assert ok_resp.content[8:12] == b"WAVE"


def test_legacy_ui_and_llamaindex_code_removed():
    assert not (EUNICE_DIR / "ui").exists(), "Legacy eunice/ui directory should be retired after React migration"
    assert (EUNICE_DIR / "ui-dist" / "index.html").is_file()

    for py_file in EUNICE_DIR.rglob("*.py"):
        if ".venv" in py_file.parts or "__pycache__" in py_file.parts:
            continue
        content = py_file.read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"^\s*(?:from|import)\s+llama_index\b", content, re.MULTILINE), (
            f"Legacy llama_index import remains in {py_file}"
        )
