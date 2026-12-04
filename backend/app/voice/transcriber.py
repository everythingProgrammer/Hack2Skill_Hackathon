"""Phase 7: turn a recorded voice report into text with Gemini.

Record-then-transcribe: the browser records while the supervisor holds the
button, then sends the clip. Gemini writes down what was said (Hinglish in
Latin letters, corrections kept as spoken) and says whether the audio was
clear enough. The supervisor checks and can fix the text before sending.
"""

import json
from typing import Literal, Optional, Protocol

from pydantic import BaseModel, Field

from ..config import GEMINI_API_KEY, GEMINI_MODEL, GOOGLE_CLOUD_LOCATION, GOOGLE_CLOUD_PROJECT, USE_VERTEX_AI, gemini_http_options

INSTRUCTIONS = """You transcribe short voice progress reports from construction site supervisors in India.
They speak English, Hindi or Hinglish, often outdoors with machines, hammering, traffic or other people
talking in the background.

Rules:
- Write exactly what the supervisor said, word for word. Do not summarise, translate or fix grammar.
- Write Hindi and Hinglish in Latin letters (e.g. "slab ka kaam 60 percent ho gaya"), not Devanagari.
- Keep self-corrections and interruptions as spoken (e.g. "50 percent... nahi nahi, 60 percent").
  Drop pure filler sounds (umm, aah).
- Write numbers as digits ("60 percent", "Part 3", "20 December").
- Ignore background noise and other people's voices that are not the supervisor's report.
- Never invent words you could not hear. If a word is unclear, write [unclear] in its place.

Then judge the audio:
- "clear": every word of the report could be heard.
- "noisy": background noise, but the report was understood; mention any [unclear] parts in `issue`.
- "unusable": silence, too short, or the important parts (place, work, percent) could not be heard.
  Put a short reason in `issue`, e.g. "too much machine noise", "no speech".
"""


class Transcription(BaseModel):
    transcript: str = Field(description="What the supervisor said, word for word")
    language: Literal["english", "hindi", "hinglish", "other", "none"]
    audio_quality: Literal["clear", "noisy", "unusable"]
    issue: Optional[str] = Field(default=None, description="Short reason when the audio was noisy or unusable")


class TranscriptionError(RuntimeError):
    pass


class Transcriber(Protocol):
    model_name: str

    def transcribe(self, audio: bytes, mime_type: str) -> Transcription: ...


class GeminiTranscriber:
    def __init__(self, model_name: str = GEMINI_MODEL):
        from google import genai

        if USE_VERTEX_AI:
            if not GOOGLE_CLOUD_PROJECT:
                raise TranscriptionError("GOOGLE_CLOUD_PROJECT is not set in .env (needed for Vertex AI).")
            self.client = genai.Client(vertexai=True, project=GOOGLE_CLOUD_PROJECT, location=GOOGLE_CLOUD_LOCATION, http_options=gemini_http_options())
        elif GEMINI_API_KEY:
            self.client = genai.Client(api_key=GEMINI_API_KEY, http_options=gemini_http_options())
        else:
            raise TranscriptionError("No Gemini access configured in .env.")
        self.model_name = model_name

    def transcribe(self, audio: bytes, mime_type: str) -> Transcription:
        from google.genai import types

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=[
                    types.Part.from_bytes(data=audio, mime_type=mime_type),
                    "Transcribe this site progress report and judge the audio.",
                ],
                config=types.GenerateContentConfig(
                    system_instruction=INSTRUCTIONS,
                    response_mime_type="application/json",
                    response_schema=Transcription,
                    temperature=0,
                ),
            )
        except Exception as exc:
            raise TranscriptionError(f"Gemini call failed: {exc}") from exc
        if isinstance(response.parsed, Transcription):
            return response.parsed
        try:
            return Transcription.model_validate(json.loads(response.text or ""))
        except Exception as exc:
            raise TranscriptionError(f"Gemini returned something we couldn't read: {response.text!r}") from exc


_default: Optional[Transcriber] = None


def get_transcriber() -> Transcriber:
    """FastAPI dependency. Tests replace it with a fake."""
    global _default
    if _default is None:
        _default = GeminiTranscriber()
    return _default
