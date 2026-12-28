"""100% Offline Speech-to-Text (faster-whisper) & Human Female Neural TTS (Kokoro-82M) + SAPI fallback."""
from __future__ import annotations

from array import array
import asyncio
import importlib.util
import io
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Callable, List, Optional
import wave

import numpy as np

from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger

_EUNICE_ROOT = Path(__file__).resolve().parents[2]
_KOKORO_FEMALE_VOICES = ("af_heart", "af_bella", "af_sarah", "af_nicole", "bf_emma")


def _resolve_model_path(raw_path: Optional[str]) -> str:
    cleaned = (raw_path or "").strip()
    if not cleaned:
        return ""
    p = Path(cleaned)
    if not p.is_absolute():
        p = _EUNICE_ROOT / p
    return str(p)


def _kokoro_lang_for_voice(voice_name: str) -> str:
    norm = (voice_name or "af_heart").strip().lower()
    if norm.startswith(("bf_", "bm_")):
        return "en-gb"
    return "en-us"


def _rate_to_kokoro_speed(rate: int, base_speed: float = 1.0) -> float:
    adjusted = float(base_speed) + ((int(rate) - 1) * 0.05)
    return round(max(0.75, min(1.35, adjusted)), 3)


def strip_markdown_for_speech(text: str) -> str:
    """Strips Markdown syntax cleanly before offline speech synthesis."""
    cleaned = re.sub(r"```[\s\S]*?```", " Code block omitted. ", text or "")
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"[*_~>-]{1,3}", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def compute_rms_pcm16(pcm_bytes: bytes) -> float:
    """Computes RMS amplitude for little-endian signed 16-bit PCM frames."""
    usable_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable_len <= 0:
        return 0.0
    samples = array("h")
    samples.frombytes(pcm_bytes[:usable_len])
    if sys.byteorder != "little":
        samples.byteswap()
    total_sq = sum(s * s for s in samples)
    return math.sqrt(total_sq / len(samples))


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wraps raw mono PCM16 frames in an in-memory RIFF/WAV header."""
    usable_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes[:usable_len])
    return buf.getvalue()


def pcm16_to_float32(pcm_bytes: bytes) -> np.ndarray:
    """Converts little-endian mono PCM16 bytes into a normalized float32 array in [-1.0, 1.0]."""
    usable_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable_len <= 0:
        return np.zeros(0, dtype=np.float32)
    samples = np.frombuffer(pcm_bytes[:usable_len], dtype="<i2")
    return samples.astype(np.float32) / 32768.0


class OfflineVoiceEngine:
    """Thread-safe local Whisper STT and Windows SAPI WAV TTS engine."""

    def __init__(
        self,
        model_name: str = "tiny.en",
        custom_transcriber: Optional[Callable[[object], str]] = None,
        tts_voice: Optional[str] = None,
        tts_speed: Optional[float] = None,
        kokoro_model_path: Optional[str] = None,
        kokoro_voices_path: Optional[str] = None,
    ):
        self.model_name = model_name
        self._whisper_model = None
        self._custom_transcriber = custom_transcriber
        self._stt_lock = asyncio.Lock()
        self._tts_lock = asyncio.Lock()
        self._kokoro_engine = None
        self._warmup_task: Optional[asyncio.Task] = None

        voice_cfg = getattr(settings, "voice", None)
        self.tts_voice = (
            (tts_voice if tts_voice is not None else getattr(voice_cfg, "tts_voice", "af_heart"))
            or "af_heart"
        ).strip()
        self.tts_speed = float(
            tts_speed if tts_speed is not None else getattr(voice_cfg, "tts_speed", 1.0)
        )
        raw_model = (
            kokoro_model_path
            if kokoro_model_path is not None
            else getattr(voice_cfg, "kokoro_model_path", "storage/models/kokoro/kokoro-v1.0.onnx")
        )
        raw_voices = (
            kokoro_voices_path
            if kokoro_voices_path is not None
            else getattr(voice_cfg, "kokoro_voices_path", "storage/models/kokoro/voices-v1.0.bin")
        )
        self.kokoro_model_path = _resolve_model_path(raw_model)
        self.kokoro_voices_path = _resolve_model_path(raw_voices)

    def _load_whisper_model(self):
        if self._whisper_model is None:
            from faster_whisper import WhisperModel

            try:
                self._whisper_model = WhisperModel(
                    self.model_name,
                    device="cpu",
                    compute_type="int8",
                    local_files_only=True,
                )
            except Exception as exc:
                logger.info(
                    f"Whisper model '{self.model_name}' not cached locally ({exc}); downloading..."
                )
                self._whisper_model = WhisperModel(
                    self.model_name,
                    device="cpu",
                    compute_type="int8",
                    local_files_only=False,
                )
        return self._whisper_model

    def _transcribe_source_sync(self, audio_source: object) -> str:
        if self._custom_transcriber is not None:
            return str(self._custom_transcriber(audio_source) or "").strip()
        model = self._load_whisper_model()
        segments, _info = model.transcribe(audio_source, beam_size=1, vad_filter=True)
        return " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip()).strip()

    async def transcribe_pcm16(self, pcm_bytes: bytes, sample_rate: int = 16000) -> str:
        """Transcribes mono PCM16 bytes in-memory; passes 16kHz directly as float32 ndarray."""
        if len(pcm_bytes) < 640:
            return ""
        if sample_rate == 16000:
            audio_source: object = pcm16_to_float32(pcm_bytes)
        else:
            audio_source = io.BytesIO(pcm16_to_wav_bytes(pcm_bytes, sample_rate=sample_rate))
        async with self._stt_lock:
            return await asyncio.to_thread(self._transcribe_source_sync, audio_source)

    async def transcribe_encoded_audio(self, data: bytes, content_type: str = "") -> str:
        """Transcribes uploaded audio bytes (direct float32 for 16kHz mono WAV/PCM16, PyAV otherwise)."""
        ctype = (content_type or "").lower()
        if "pcm" in ctype or "l16" in ctype:
            return await self.transcribe_pcm16(data, sample_rate=16000)
        if "wav" in ctype:
            try:
                with wave.open(io.BytesIO(data), "rb") as wf:
                    if wf.getnchannels() == 1 and wf.getsampwidth() == 2 and wf.getframerate() == 16000:
                        frames = wf.readframes(wf.getnframes())
                        if len(frames) < 640:
                            return ""
                        audio_np = pcm16_to_float32(frames)
                        async with self._stt_lock:
                            return await asyncio.to_thread(self._transcribe_source_sync, audio_np)
            except wave.Error:
                pass
            async with self._stt_lock:
                return await asyncio.to_thread(self._transcribe_source_sync, io.BytesIO(data))

        suffix = ".ogg" if "ogg" in ctype else ".webm"
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(data)
                tmp_path = tmp.name
            async with self._stt_lock:
                return await asyncio.to_thread(self._transcribe_source_sync, tmp_path)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    @staticmethod
    def list_sapi_voices() -> List[str]:
        if sys.platform != "win32":
            return []
        try:
            import comtypes
            import comtypes.client

            comtypes.CoInitialize()
            try:
                voice = comtypes.client.CreateObject("SAPI.SpVoice")
                voices = voice.GetVoices()
                return [str(voices.Item(i).GetDescription()) for i in range(voices.Count)]
            finally:
                comtypes.CoUninitialize()
        except Exception:
            return []

    @staticmethod
    def _synthesize_sapi_wav_sync(text: str, rate: int = 1, voice_index: int = 0) -> bytes:
        import comtypes
        import comtypes.client

        clean_text = strip_markdown_for_speech(text)
        if not clean_text:
            return b""

        tmp_path = None
        comtypes.CoInitialize()
        try:
            fd, tmp_path = tempfile.mkstemp(suffix=".wav")
            os.close(fd)

            voice = comtypes.client.CreateObject("SAPI.SpVoice")
            voice.Rate = max(-10, min(10, int(rate)))
            voices = voice.GetVoices()
            if voices.Count > 0 and 0 <= voice_index < voices.Count:
                voice.Voice = voices.Item(voice_index)

            stream = comtypes.client.CreateObject("SAPI.SpFileStream")
            # SSFMCreateForWrite = 3
            stream.Open(tmp_path, 3, False)
            try:
                voice.AudioOutputStream = stream
                voice.Speak(clean_text)
            finally:
                stream.Close()

            with open(tmp_path, "rb") as f:
                return f.read()
        finally:
            comtypes.CoUninitialize()
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def is_kokoro_available(self) -> bool:
        if self._kokoro_engine is not None:
            return True
        if not self.kokoro_model_path or not self.kokoro_voices_path:
            return False
        if not (os.path.isfile(self.kokoro_model_path) and os.path.isfile(self.kokoro_voices_path)):
            return False
        return (
            importlib.util.find_spec("kokoro_onnx") is not None
            and importlib.util.find_spec("soundfile") is not None
        )

    def _load_kokoro_engine(self):
        if self._kokoro_engine is None:
            from kokoro_onnx import Kokoro

            self._kokoro_engine = Kokoro(self.kokoro_model_path, self.kokoro_voices_path)
        return self._kokoro_engine

    def _synthesize_kokoro_wav_sync(
        self,
        clean_text: str,
        rate: int = 1,
        voice: Optional[str] = None,
    ) -> bytes:
        import soundfile as sf

        kokoro = self._load_kokoro_engine()
        target_voice = (voice or self.tts_voice or "af_heart").strip()
        speed = _rate_to_kokoro_speed(rate, base_speed=self.tts_speed)
        lang = _kokoro_lang_for_voice(target_voice)
        samples, sample_rate = kokoro.create(
            clean_text,
            voice=target_voice,
            speed=speed,
            lang=lang,
        )
        buf = io.BytesIO()
        sf.write(buf, samples, sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def schedule_warmup(self) -> None:
        """Non-blocking background warmup so the first Kokoro TTS sentence has zero cold-load lag."""
        if not self.is_kokoro_available() or self._kokoro_engine is not None:
            return
        if self._warmup_task is not None and not self._warmup_task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def _warm() -> None:
            try:
                async with self._tts_lock:
                    await asyncio.to_thread(self._load_kokoro_engine)
                logger.info(f"Kokoro-82M voice warmed up (voice={self.tts_voice}).")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(f"Kokoro-82M warmup skipped: {exc}")

        self._warmup_task = loop.create_task(_warm())

    async def shutdown(self) -> None:
        """Cancels any pending background TTS warmup cleanly."""
        if self._warmup_task is not None and not self._warmup_task.done():
            self._warmup_task.cancel()
            await asyncio.gather(self._warmup_task, return_exceptions=True)
        self._warmup_task = None

    async def synthesize_wav(
        self,
        text: str,
        rate: int = 1,
        voice_index: int = 0,
        voice: Optional[str] = None,
    ) -> bytes:
        """Synthesizes natural speech into WAV bytes 100% offline (Kokoro-82M preferred, SAPI fallback)."""
        clean_text = strip_markdown_for_speech(text)
        if not clean_text:
            return b""

        if self.is_kokoro_available():
            async with self._tts_lock:
                return await asyncio.to_thread(
                    self._synthesize_kokoro_wav_sync,
                    clean_text,
                    rate,
                    voice,
                )

        if sys.platform != "win32":
            raise RuntimeError("Offline TTS is unavailable: Kokoro models missing and host is not Windows.")
        async with self._tts_lock:
            return await asyncio.to_thread(self._synthesize_sapi_wav_sync, clean_text, rate, voice_index)

    def get_capabilities(self) -> dict:
        stt_ready = self._custom_transcriber is not None or (
            importlib.util.find_spec("faster_whisper") is not None
        )
        ws_ready = (
            importlib.util.find_spec("websockets") is not None
            or importlib.util.find_spec("wsproto") is not None
        )
        kokoro_ready = self.is_kokoro_available()
        sapi_voices = self.list_sapi_voices() if sys.platform == "win32" else []
        sapi_ready = sys.platform == "win32" and importlib.util.find_spec("comtypes") is not None and len(sapi_voices) > 0
        tts_ready = kokoro_ready or sapi_ready
        tts_engine = "kokoro_onnx" if kokoro_ready else ("windows_sapi" if sapi_ready else "browser_speech_synthesis")
        return {
            "stt_ready": stt_ready,
            "stt_model": self.model_name,
            "tts_ready": tts_ready,
            "tts_engine": tts_engine,
            "tts_voice": self.tts_voice if kokoro_ready else None,
            "tts_voices": list(_KOKORO_FEMALE_VOICES) if kokoro_ready else sapi_voices,
            "sapi_voices": sapi_voices,
            "websocket_ready": ws_ready,
        }


voice_engine = OfflineVoiceEngine(model_name="tiny.en")
