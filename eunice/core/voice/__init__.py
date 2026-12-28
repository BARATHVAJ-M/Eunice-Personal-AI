"""Offline Local Voice Engine (Whisper STT + Windows SAPI WAV TTS)."""
from eunice.core.voice.engine import OfflineVoiceEngine, strip_markdown_for_speech, voice_engine

__all__ = ["OfflineVoiceEngine", "strip_markdown_for_speech", "voice_engine"]
