"""The structured result we ask Gemini to return for a progress report."""

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ExtractedItem(BaseModel):
    location: Optional[str] = Field(
        None,
        description="Where the work is, in English, e.g. 'Building A, Part 3, First Floor' or 'Wadi Bridge 132+750 EB'. Null if not said.",
    )
    activity: Optional[str] = Field(
        None, description="What work it is, in English, e.g. 'slab casting', 'blockwork'. Null if not said."
    )
    percent_complete: Optional[float] = Field(
        None, description="Final % complete for this work, 0 to 100, after any self-correction. Null if not said."
    )
    expected_completion: Optional[str] = Field(
        None, description="Expected finish date as YYYY-MM-DD, resolved against the report date. Null if not said."
    )
    source_phrase: str = Field(description="The supervisor's own words this item came from, copied as spoken.")


class ExtractionResult(BaseModel):
    language: Literal["english", "hindi", "hinglish", "other"] = Field(
        description="Language of the report. Hindi words in Latin letters mixed with English is 'hinglish'."
    )
    items: list[ExtractedItem] = Field(description="One item per piece of work mentioned.")
    corrections: list[str] = Field(
        default_factory=list,
        description="Self-corrections the supervisor made, e.g. '50% corrected to 60%'. Empty if none.",
    )
    missing: list[str] = Field(
        default_factory=list,
        description="Fields needed for a schedule update that the report did not give: 'location', 'activity', 'percent_complete'.",
    )
    follow_up_question: Optional[str] = Field(
        None,
        description="One short question to ask the supervisor if location, activity or % is missing or unclear, in the report's language. Null if nothing is missing.",
    )
