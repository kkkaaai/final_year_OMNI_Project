"""
Thin OpenAI-compatible Whisper client. Works against either OpenAI or Groq
depending on which key is set — Groq wins when both are present because it's
meaningfully faster on short clips. Both expose the same multipart endpoint
shape (`/v1/audio/transcriptions` + `model` + `response_format=text`).
"""

import httpx

from app.config import settings

DEFAULT_FILENAME = "clip.wav"


class WhisperError(RuntimeError):
    pass


def _select_provider() -> tuple[str, str, str]:
    """Return (label, url, api_key, model) for whichever provider has a key."""
    if settings.groq_api_key:
        return ("groq", "https://api.groq.com/openai/v1/audio/transcriptions",
                settings.groq_api_key, "whisper-large-v3-turbo")
    if settings.openai_api_key:
        return ("openai", "https://api.openai.com/v1/audio/transcriptions",
                settings.openai_api_key, "whisper-1")
    raise WhisperError("no transcription provider configured (set GROQ_API_KEY or OPENAI_API_KEY)")


async def transcribe(audio: bytes, filename: str = DEFAULT_FILENAME, mime: str = "audio/wav") -> str:
    if not audio:
        raise WhisperError("empty audio payload")
    try:
        label, url, api_key, model = _select_provider()
    except WhisperError:
        raise

    headers = {"Authorization": f"Bearer {api_key}"}
    files = {"file": (filename, audio, mime)}
    data = {"model": model, "response_format": "text"}

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=headers, files=files, data=data)
    except httpx.HTTPError as exc:
        raise WhisperError(f"{label} network error: {exc}") from exc

    if response.status_code >= 400:
        raise WhisperError(f"{label} {response.status_code}: {response.text[:200]}")

    text = response.text.strip().strip('"')
    if not text:
        raise WhisperError(f"{label} returned empty transcript")
    return text
