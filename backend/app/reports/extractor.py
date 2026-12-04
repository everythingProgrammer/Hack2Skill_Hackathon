"""Turns a free-text progress report into structured fields.

GeminiExtractor calls Google Gemini with a fixed JSON schema. Tests use a fake
extractor, so they never need a key or spend credits.
"""

import json
from datetime import date
from typing import Protocol

from ..config import (
    gemini_http_options,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GOOGLE_CLOUD_LOCATION,
    GOOGLE_CLOUD_PROJECT,
    USE_VERTEX_AI,
)
from .schema import ExtractionResult

INSTRUCTIONS = """You read short progress reports from construction site supervisors in India.
Reports may be in English, Hindi (Devanagari or Latin letters) or Hinglish, and are often
transcribed speech: filler words, repetitions, interruptions and self-corrections are normal.

Extract every piece of work the supervisor reports on. Rules:
- Write location and activity in plain English, translating or transliterating Hindi.
  Keep zone, floor, part, chainage and building names exactly (e.g. "Part 3", "132+750", "EB").
- If the supervisor corrects themselves ("50 percent... nahi, 60"; "Friday... sorry, Saturday"),
  use the corrected value and record the correction in `corrections`.
- "complete", "pura ho gaya", "khatam", "done" with no number means 100%.
  "start hua hai" / "just started" with no number: leave percent_complete null.
- Resolve relative dates against the report date ("kal" = tomorrow, "agle Monday" = the next Monday
  after the report date, "end of the month" = last day of that month). Output YYYY-MM-DD.
- Never guess values that were not said. Put anything missing for a schedule update
  (location, activity, percent_complete) in `missing`, and ask one short follow-up question
  in the same language style the supervisor used.
"""


class Extractor(Protocol):
    model_name: str

    def extract(self, text: str, report_date: date) -> ExtractionResult: ...


class ExtractionError(RuntimeError):
    pass


class GeminiExtractor:
    """Calls Gemini with an AI Studio API key, or through Vertex AI when
    GOOGLE_GENAI_USE_VERTEXAI=true (uses your gcloud sign-in, billed to the Cloud project)."""

    def __init__(self, api_key: str = GEMINI_API_KEY, model_name: str = GEMINI_MODEL, vertex: bool = USE_VERTEX_AI):
        from google import genai

        if vertex:
            if not GOOGLE_CLOUD_PROJECT:
                raise ExtractionError("GOOGLE_CLOUD_PROJECT is not set in .env (needed for Vertex AI).")
            self.client = genai.Client(vertexai=True, project=GOOGLE_CLOUD_PROJECT, location=GOOGLE_CLOUD_LOCATION, http_options=gemini_http_options())
        else:
            if not api_key:
                raise ExtractionError("GEMINI_API_KEY is not set. Add it to the .env file in the project folder.")
            self.client = genai.Client(api_key=api_key, http_options=gemini_http_options())
        self.model_name = model_name

    def extract(self, text: str, report_date: date) -> ExtractionResult:
        from google.genai import types

        prompt = f"Report date: {report_date.isoformat()} ({report_date.strftime('%A')})\n\nReport:\n{text}"
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=INSTRUCTIONS,
                    response_mime_type="application/json",
                    response_schema=ExtractionResult,
                    temperature=0,
                ),
            )
        except Exception as exc:
            raise ExtractionError(f"Gemini call failed: {exc}") from exc

        if isinstance(response.parsed, ExtractionResult):
            return response.parsed
        try:
            return ExtractionResult.model_validate(json.loads(response.text or ""))
        except Exception as exc:
            raise ExtractionError(f"Gemini returned something we couldn't read: {response.text!r}") from exc


class MissingKeyExtractor:
    """Used when no key is set: reports are still saved, extraction is marked failed."""

    model_name = "none"

    def extract(self, text: str, report_date: date) -> ExtractionResult:
        raise ExtractionError("GEMINI_API_KEY is not set. Add it to the .env file in the project folder.")


_default: Extractor | None = None


def get_extractor() -> Extractor:
    """FastAPI dependency. Tests replace it with a fake."""
    global _default
    if _default is None:
        _default = GeminiExtractor() if (GEMINI_API_KEY or USE_VERTEX_AI) else MissingKeyExtractor()
    return _default
