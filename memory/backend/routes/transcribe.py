"""Audio transcription endpoint using OpenAI Whisper."""

import logging

from fastapi import APIRouter, UploadFile, File

router = APIRouter()
logger = logging.getLogger("omnimemory.transcribe")


@router.post("/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """Transcribe audio file via OpenAI Whisper."""
    import openai
    from config import settings

    audio_data = await file.read()
    logger.info(f"Transcribing {len(audio_data)} bytes of audio")

    client = openai.OpenAI(api_key=settings.openai_api_key)
    response = client.audio.transcriptions.create(
        model="whisper-1",
        file=("recording.m4a", audio_data, "audio/m4a"),
    )

    return {"text": response.text}
