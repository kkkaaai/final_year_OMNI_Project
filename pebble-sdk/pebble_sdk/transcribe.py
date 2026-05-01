"""Optional transcription helpers.

Not required to use the SDK — callers can bring their own STT. `openai` is
an optional dependency (`pip install pebble-sdk[transcribe]`).
"""

from __future__ import annotations

import io
import os
import re
import wave
from pathlib import Path
from typing import Optional

DEFAULT_ENV_PATHS = (
    Path(".env"),
    Path("agent-control/backend/.env"),
    Path("../.env"),
    Path("../../.env"),
)


def resolve_openai_key(extra_env_paths: Optional[list[Path]] = None) -> Optional[str]:
    """Find an OpenAI key in the environment or common .env locations.

    Mirrors the resolution order from `mic_check.py` so users don't need to
    re-configure when moving to the SDK.
    """
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return key
    candidates = list(DEFAULT_ENV_PATHS) + list(extra_env_paths or [])
    for candidate in candidates:
        try:
            if not candidate.exists():
                continue
            for line in candidate.read_text().splitlines():
                m = re.match(r'\s*OPENAI_API_KEY\s*=\s*"?([^"\s]+)"?', line)
                if m:
                    return m.group(1)
        except OSError:
            continue
    return None


def pcm_to_wav_bytes(pcm: bytes, sr: int = 16000, bits: int = 16, ch: int = 1) -> bytes:
    """Wrap raw PCM in a WAV container (in-memory) for the Whisper API."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(max(1, bits // 8))
        w.setframerate(sr)
        w.writeframes(pcm)
    return buf.getvalue()


def whisper_transcribe(
    pcm: bytes,
    sr: int = 16000,
    bits: int = 16,
    ch: int = 1,
    api_key: Optional[str] = None,
    model: str = "whisper-1",
) -> str:
    """Transcribe a raw PCM clip via OpenAI Whisper. Raises on API error."""
    try:
        from openai import OpenAI
    except ImportError as e:
        raise ImportError(
            "whisper_transcribe() requires the openai SDK. Install with "
            "`pip install pebble-sdk[transcribe]`."
        ) from e

    key = api_key or resolve_openai_key()
    if not key:
        raise RuntimeError(
            "OPENAI_API_KEY not set (checked env and common .env locations)."
        )

    wav_bytes = pcm_to_wav_bytes(pcm, sr=sr, bits=bits, ch=ch)
    client = OpenAI(api_key=key)
    # The OpenAI SDK's file argument accepts a (filename, bytes) tuple.
    rsp = client.audio.transcriptions.create(
        model=model,
        file=("pebble.wav", wav_bytes, "audio/wav"),
        response_format="text",
    )
    return str(rsp).strip()
