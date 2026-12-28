"""Tests for strict offline-first Whisper loading and offline RapidOCR integration."""
from __future__ import annotations

import base64
import io
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image, ImageDraw, ImageFont

from eunice.core.chat.service import ChatService
from eunice.core.documents.extractor import extract_document
from eunice.core.documents.ocr import (
    extract_text_from_base64_images,
    extract_text_from_image_bytes,
    is_ocr_available,
)
from eunice.core.schemas.contracts import Message
from eunice.core.voice.engine import OfflineVoiceEngine
from eunice.execution.modules.os.connector import OSConnector


def _render_text_png_bytes(text: str = "EUNICE OFFLINE OCR") -> bytes:
    img = Image.new("RGB", (640, 140), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=36)
    draw.text((28, 42), text, fill=(0, 0, 0), font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_whisper_loads_local_files_only_first_and_falls_back_when_uncached():
    engine = OfflineVoiceEngine(model_name="tiny.en")
    seen_calls = []

    class FakeWhisperModel:
        def __init__(self, model_name, **kwargs):
            seen_calls.append((model_name, kwargs))

    with patch("faster_whisper.WhisperModel", FakeWhisperModel):
        loaded = engine._load_whisper_model()
        assert loaded is not None
        assert len(seen_calls) == 1
        assert seen_calls[0][1]["local_files_only"] is True

    # Fallback to local_files_only=False only if cached load raises
    engine2 = OfflineVoiceEngine(model_name="tiny.en")
    fallback_calls = []

    def fake_whisper_uncached(model_name, **kwargs):
        fallback_calls.append(kwargs["local_files_only"])
        if kwargs["local_files_only"]:
            raise FileNotFoundError("not cached yet")
        return MagicMock()

    with patch("faster_whisper.WhisperModel", side_effect=fake_whisper_uncached):
        engine2._load_whisper_model()
        assert fallback_calls == [True, False]


@pytest.mark.asyncio
async def test_live_rapidocr_extracts_text_from_bytes_base64_and_os_connector(tmp_path: Path):
    assert is_ocr_available() is True
    png_bytes = _render_text_png_bytes("EUNICE OFFLINE OCR 2026")
    extracted = extract_text_from_image_bytes(png_bytes)
    assert "EUNICE" in extracted.upper()
    assert "2026" in extracted

    b64 = base64.b64encode(png_bytes).decode("ascii")
    b64_text = extract_text_from_base64_images([b64])
    assert "EUNICE" in b64_text.upper()

    img_path = tmp_path / "sample_ocr.png"
    img_path.write_bytes(png_bytes)
    os_conn = OSConnector()
    res = await os_conn.execute("ocr_image", {"path": str(img_path)})
    assert res.success is True
    assert "EUNICE" in res.output["text"].upper()
    assert res.output["chars"] > 5


def test_scanned_pdf_uses_offline_ocr_when_page_contains_image(tmp_path: Path):
    png_bytes = _render_text_png_bytes("CHAPTER ONE SUMMARY OPERATING SYSTEMS")
    pdf_path = tmp_path / "scanned_notes.pdf"

    # Build a 1-page PDF containing only an image (zero selectable text)
    with Image.open(io.BytesIO(png_bytes)) as im:
        im.save(pdf_path, format="PDF")

    result = extract_document(pdf_path, "scanned_notes.pdf")
    assert result.status == "indexed"
    assert result.page_count == 1
    assert len(result.pages) == 1
    assert "CHAPTER" in result.pages[0].text.upper()
    assert result.warning and "OCR" in result.warning


@pytest.mark.asyncio
async def test_chat_service_injects_ocr_and_skips_vit_on_pure_ocr_prompt():
    png_bytes = _render_text_png_bytes("HELLO FAST TEXT")
    b64 = base64.b64encode(png_bytes).decode("ascii")

    memory_svc = MagicMock()
    memory_svc.build_memory_context = AsyncMock(return_value="")
    memory_svc.short_term = MagicMock()
    memory_svc.short_term.record_message = AsyncMock()
    memory_svc.short_term.get_recent_messages = AsyncMock(
        return_value=[Message(conversation_id="c1", role="user", content="extract text from this image", images=[b64])]
    )

    conv_repo = MagicMock()
    conv_repo.get_conversation = AsyncMock(
        return_value={"conversation_id": "c1", "title": "OCR", "model_name": "qwen3.5:4b", "is_pinned": 0}
    )
    conv_repo.update_conversation = AsyncMock()

    seen_payloads = []

    async def fake_stream_events(messages, **_kwargs):
        seen_payloads.append(messages)
        yield {"type": "content", "content": "HELLO FAST TEXT"}

    ollama = MagicMock()
    ollama.resolve_chat_model = AsyncMock(return_value="qwen3.5:4b")
    ollama.chat_stream_events = fake_stream_events

    soul = MagicMock()
    soul.build_chat_prompt = MagicMock(return_value="You are EUNICE.")

    svc = ChatService(
        memory_service=memory_svc,
        conv_repo=conv_repo,
        ollama_client=ollama,
        soul_svc=soul,
        history_limit=20,
    )

    async for _frame in svc.stream_turn("c1", "extract text from this image", images=[b64]):
        pass

    assert len(seen_payloads) == 1
    sys_msg = seen_payloads[0][0]["content"]
    user_msg = seen_payloads[0][-1]
    assert "Offline OCR Extracted Text" in sys_msg
    assert "HELLO" in sys_msg.upper()
    assert "images" not in user_msg  # Pure OCR query skipped heavy ViT image pass

    # Mixed visual query keeps BOTH OCR text AND image attached
    memory_svc.short_term.get_recent_messages = AsyncMock(
        return_value=[Message(conversation_id="c2", role="user", content="describe the colors and text in this image", images=[b64])]
    )
    async for _frame in svc.stream_turn("c2", "describe the colors and text in this image", images=[b64]):
        pass

    assert len(seen_payloads) == 2
    assert "Offline OCR Extracted Text" in seen_payloads[1][0]["content"]
    assert seen_payloads[1][-1].get("images") == [b64]
