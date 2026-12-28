"""100% Offline Local Voice API: Batch STT, Real-Time WebSocket STT & Windows SAPI WAV TTS."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel, Field

from eunice.core.voice.engine import compute_rms_pcm16, strip_markdown_for_speech, voice_engine
from eunice.foundation.utils.logger import logger

router = APIRouter(tags=["Voice"])

MAX_WS_PCM_BYTES = 16000 * 2 * 30  # 30 seconds @ 16kHz mono PCM16
VAD_SPEECH_RMS_THRESHOLD = 180.0
VAD_SILENCE_SECONDS = 1.2


class TtsRequest(BaseModel):
    text: str
    rate: int = Field(default=1, ge=-10, le=10)
    voice_index: int = Field(default=0, ge=0, le=20)
    voice: Optional[str] = Field(default=None, max_length=64)


@router.get("/voice/capabilities")
async def get_voice_capabilities():
    """Returns offline STT, TTS, and WebSocket audio streaming readiness."""
    return await asyncio.to_thread(voice_engine.get_capabilities)


@router.post("/voice/transcribe")
async def transcribe_voice(request: Request):
    """Transcribes raw recorded audio bytes 100% locally via faster-whisper."""
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio upload.")

    ctype = request.headers.get("content-type") or ""
    try:
        text = await voice_engine.transcribe_encoded_audio(data=data, content_type=ctype)
        return {"text": text}
    except ImportError as exc:
        logger.warning(f"faster-whisper not installed: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Offline voice transcription requires 'faster-whisper' installed in .venv.",
        )
    except Exception as exc:
        logger.exception("Offline voice transcription failed")
        raise HTTPException(status_code=500, detail=f"Voice transcription failed: {exc}")


@router.post("/voice/tts")
async def synthesize_voice_wav(payload: TtsRequest):
    """Synthesizes 100% offline WAV speech locally using Windows SAPI."""
    clean = strip_markdown_for_speech(payload.text)
    if not clean:
        raise HTTPException(status_code=400, detail="No speakable text provided.")

    try:
        wav_bytes = await voice_engine.synthesize_wav(
            text=clean,
            rate=payload.rate,
            voice_index=payload.voice_index,
            voice=payload.voice,
        )
        if not wav_bytes:
            raise HTTPException(status_code=400, detail="TTS produced empty audio.")
        return Response(content=wav_bytes, media_type="audio/wav")
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ImportError as exc:
        raise HTTPException(status_code=503, detail=f"Offline TTS dependency missing: {exc}")
    except Exception as exc:
        logger.error(f"Offline SAPI TTS synthesis failed: {exc}")
        raise HTTPException(status_code=500, detail=f"Offline TTS failed: {exc}")


@router.websocket("/voice/ws")
async def voice_stream_websocket(websocket: WebSocket):
    """Streams mono 16kHz PCM16 frames with RMS silence VAD into in-memory faster-whisper."""
    await websocket.accept()
    pcm_buffer = bytearray()
    heard_speech = False
    last_speech_ts: Optional[float] = None

    async def flush_buffer(explicit: bool = False) -> None:
        nonlocal heard_speech, last_speech_ts
        if not pcm_buffer:
            heard_speech = False
            last_speech_ts = None
            if explicit:
                await websocket.send_json({"type": "final", "text": ""})
            return
        audio_snapshot = bytes(pcm_buffer)
        pcm_buffer.clear()
        heard_speech = False
        last_speech_ts = None
        try:
            text = await voice_engine.transcribe_pcm16(audio_snapshot, sample_rate=16000)
            await websocket.send_json({"type": "final", "text": text})
        except ImportError as exc:
            logger.warning(f"WebSocket STT unavailable: {exc}")
            await websocket.send_json({"type": "error", "detail": f"STT unavailable: {exc}"})
        except Exception as exc:
            logger.exception("WebSocket offline transcription failed")
            await websocket.send_json({"type": "error", "detail": f"Transcription error: {exc}"})

    try:
        while True:
            message = await websocket.receive()
            msg_type = message.get("type")
            if msg_type == "websocket.disconnect":
                break

            if message.get("bytes") is not None:
                chunk = message["bytes"]
                if not chunk:
                    continue
                if len(pcm_buffer) + len(chunk) > MAX_WS_PCM_BYTES:
                    await flush_buffer()

                pcm_buffer.extend(chunk)
                rms = compute_rms_pcm16(chunk)
                now = time.monotonic()
                if rms >= VAD_SPEECH_RMS_THRESHOLD:
                    if not heard_speech:
                        heard_speech = True
                        await websocket.send_json({"type": "speech_start"})
                    last_speech_ts = now
                elif heard_speech and last_speech_ts is not None and (now - last_speech_ts) >= VAD_SILENCE_SECONDS:
                    await flush_buffer()

            elif message.get("text") is not None:
                try:
                    ctrl = json.loads(message["text"])
                except json.JSONDecodeError:
                    ctrl = {"type": str(message["text"]).strip().lower()}
                action = str(ctrl.get("type") or "").lower()
                if action == "flush":
                    await flush_buffer(explicit=True)
                elif action == "reset":
                    pcm_buffer.clear()
                    heard_speech = False
                    last_speech_ts = None
                elif action == "stop":
                    await flush_buffer(explicit=True)
                    break
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug(f"Voice WebSocket session ended: {exc}")
