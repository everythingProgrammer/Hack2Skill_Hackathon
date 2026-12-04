"""Database tables."""

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_kind: Mapped[str] = mapped_column(String(20))  # "xer_file" today, "p6_api" later
    source_name: Mapped[str] = mapped_column(String(255))  # uploaded file name
    source_uid: Mapped[int] = mapped_column(Integer)  # P6 proj_id
    code: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(255))
    data_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    wbs_nodes: Mapped[list["WbsNode"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    activities: Mapped[list["Activity"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    relationships: Mapped[list["Relationship"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class WbsNode(Base):
    __tablename__ = "wbs_nodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wbs_nodes.id"))
    source_uid: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(255))

    project: Mapped[Project] = relationship(back_populates="wbs_nodes")


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    wbs_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wbs_nodes.id"))
    source_uid: Mapped[int] = mapped_column(Integer)
    activity_id: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(255))
    activity_type: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))
    percent_complete_type: Mapped[str] = mapped_column(String(20))
    percent_complete: Mapped[float] = mapped_column(Float)
    duration_percent_complete: Mapped[float] = mapped_column(Float)
    physical_percent_complete: Mapped[float] = mapped_column(Float)
    start: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finish: Mapped[Optional[datetime]] = mapped_column(DateTime)
    actual_start: Mapped[Optional[datetime]] = mapped_column(DateTime)
    actual_finish: Mapped[Optional[datetime]] = mapped_column(DateTime)

    project: Mapped[Project] = relationship(back_populates="activities")
    wbs: Mapped[Optional[WbsNode]] = relationship()


class Relationship(Base):
    __tablename__ = "relationships"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    predecessor_id: Mapped[int] = mapped_column(ForeignKey("activities.id"))
    successor_id: Mapped[int] = mapped_column(ForeignKey("activities.id"))
    type: Mapped[str] = mapped_column(String(2))
    lag_hours: Mapped[float] = mapped_column(Float)

    project: Mapped[Project] = relationship(back_populates="relationships")


# ---------------------------------------------------------------- Phase 3: reports


class Report(Base):
    """A supervisor's progress report, exactly as given. Never edited after saving.

    A clarification or correction is saved as a new report pointing at the
    earlier one through parent_report_id.
    """

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), index=True)
    parent_report_id: Mapped[Optional[int]] = mapped_column(ForeignKey("reports.id"))
    reporter_name: Mapped[str] = mapped_column(String(100))
    reporter_role: Mapped[str] = mapped_column(String(20), default="supervisor")
    source: Mapped[str] = mapped_column(String(10), default="text")  # "text" now, "voice" in Phase 7
    text: Mapped[str] = mapped_column(String)
    report_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    extractions: Mapped[list["ReportExtraction"]] = relationship(
        back_populates="report", order_by="ReportExtraction.id"
    )


@event.listens_for(Report, "before_update")
def _reports_are_read_only(mapper, connection, target: Report) -> None:
    raise ValueError("Reports are never changed after saving. Save a new report that points to this one instead.")


class ReportExtraction(Base):
    """One AI reading of a report. Re-running extraction adds a new row; old ones are kept."""

    __tablename__ = "report_extractions"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    model: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(10))  # "ok" or "failed"
    error: Mapped[Optional[str]] = mapped_column(String)
    language: Mapped[Optional[str]] = mapped_column(String(20))
    corrections: Mapped[list] = mapped_column(JSON, default=list)
    missing: Mapped[list] = mapped_column(JSON, default=list)
    follow_up_question: Mapped[Optional[str]] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    report: Mapped[Report] = relationship(back_populates="extractions")
    items: Mapped[list["ExtractedItem"]] = relationship(
        back_populates="extraction", cascade="all, delete-orphan", order_by="ExtractedItem.id"
    )


class ExtractedItem(Base):
    __tablename__ = "extracted_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    extraction_id: Mapped[int] = mapped_column(ForeignKey("report_extractions.id"), index=True)
    location: Mapped[Optional[str]] = mapped_column(String(255))
    activity: Mapped[Optional[str]] = mapped_column(String(255))
    percent_complete: Mapped[Optional[float]] = mapped_column(Float)
    expected_completion: Mapped[Optional[date]] = mapped_column(Date)
    source_phrase: Mapped[str] = mapped_column(String)

    extraction: Mapped[ReportExtraction] = relationship(back_populates="items")
    matches: Mapped[list["ItemMatch"]] = relationship(order_by="ItemMatch.id")


# ---------------------------------------------------------------- Phase 4: matching


class ItemMatch(Base):
    """One matching run for an extracted item: its band and top candidates.

    Matching again (e.g. after a re-import) adds a new row; old ones are kept.
    A match is only a suggestion. Nothing changes in the schedule until the
    planner approves it (Phase 5).
    """

    __tablename__ = "item_matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    extracted_item_id: Mapped[int] = mapped_column(ForeignKey("extracted_items.id"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    band: Mapped[str] = mapped_column(String(10))  # high / medium / low
    reason: Mapped[str] = mapped_column(String)
    method: Mapped[str] = mapped_column(String(20))  # "fuzzy" or "fuzzy+meaning"
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    candidates: Mapped[list["MatchCandidate"]] = relationship(
        back_populates="match", cascade="all, delete-orphan", order_by="MatchCandidate.rank"
    )


class MatchCandidate(Base):
    __tablename__ = "match_candidates"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("item_matches.id"), index=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"))
    rank: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Float)  # 0-100 ranking signal, not a probability
    name_score: Mapped[Optional[float]] = mapped_column(Float)
    location_score: Mapped[Optional[float]] = mapped_column(Float)
    meaning_score: Mapped[Optional[float]] = mapped_column(Float)

    match: Mapped[ItemMatch] = relationship(back_populates="candidates")
    activity: Mapped[Activity] = relationship()


class ActivityEmbedding(Base):
    """Cached Gemini embedding of an activity's "name at location" text."""

    __tablename__ = "activity_embeddings"

    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), index=True)
    model: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(String)
    vector: Mapped[list] = mapped_column(JSON)


# ---------------------------------------------------------------- Phase 5: planner review


class PlannerDecision(Base):
    """The planner's decision on one extracted item. Written once, never changed (audit record).

    approve   the planner chose the activity and the values to apply (applied to the
              schedule in Phase 6; approving alone changes nothing)
    reject    nothing will change
    clarify   sent back to the supervisor with a question; their answer is a new report
    """

    __tablename__ = "planner_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    extracted_item_id: Mapped[int] = mapped_column(ForeignKey("extracted_items.id"), index=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    match_id: Mapped[Optional[int]] = mapped_column(ForeignKey("item_matches.id"))
    decision: Mapped[str] = mapped_column(String(10))  # approve / reject / clarify
    planner_name: Mapped[str] = mapped_column(String(100))
    note: Mapped[Optional[str]] = mapped_column(String)  # reason, or the question for the supervisor
    decided_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    # What the report proposed (as extracted), and the top suggested activity.
    proposed_activity_id: Mapped[Optional[int]] = mapped_column(ForeignKey("activities.id"))
    proposed_band: Mapped[Optional[str]] = mapped_column(String(10))
    proposed_percent: Mapped[Optional[float]] = mapped_column(Float)
    proposed_finish: Mapped[Optional[date]] = mapped_column(Date)

    # What the planner approved (approve only).
    activity_id: Mapped[Optional[int]] = mapped_column(ForeignKey("activities.id"))
    approved_percent: Mapped[Optional[float]] = mapped_column(Float)
    approved_finish: Mapped[Optional[date]] = mapped_column(Date)

    # The chosen activity's values at decision time, before any change.
    original_percent: Mapped[Optional[float]] = mapped_column(Float)
    original_status: Mapped[Optional[str]] = mapped_column(String(20))
    original_start: Mapped[Optional[datetime]] = mapped_column(DateTime)
    original_finish: Mapped[Optional[datetime]] = mapped_column(DateTime)

    activity: Mapped[Optional[Activity]] = relationship(foreign_keys=[activity_id])
    proposed_activity: Mapped[Optional[Activity]] = relationship(foreign_keys=[proposed_activity_id])
    item: Mapped[ExtractedItem] = relationship()
    report: Mapped[Report] = relationship()


@event.listens_for(PlannerDecision, "before_update")
def _decisions_are_read_only(mapper, connection, target: PlannerDecision) -> None:
    raise ValueError("Planner decisions are an audit record and are never changed.")


# ---------------------------------------------------------------- Phase 6: apply and export


class SourceFile(Base):
    """The original schedule file a project was imported from (kept so exports
    start from the planner's real file, with everything we don't read intact)."""

    __tablename__ = "source_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True)
    path: Mapped[str] = mapped_column(String)
    charset: Mapped[str] = mapped_column(String(30))


class ScheduleUpdate(Base):
    """One approved decision applied to one activity: the values before and after.

    Written once, never changed (audit record). Together with PlannerDecision it
    answers: who reported what, who approved what, and what actually changed.
    """

    __tablename__ = "schedule_updates"

    id: Mapped[int] = mapped_column(primary_key=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("planner_decisions.id"), unique=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), index=True)
    applied_by: Mapped[str] = mapped_column(String(100))
    applied_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    before: Mapped[dict] = mapped_column(JSON)  # percent_complete, status, actual_start, actual_finish, finish
    after: Mapped[dict] = mapped_column(JSON)

    decision: Mapped[PlannerDecision] = relationship()
    activity: Mapped[Activity] = relationship()


@event.listens_for(ScheduleUpdate, "before_update")
def _updates_are_read_only(mapper, connection, target: ScheduleUpdate) -> None:
    raise ValueError("Applied updates are an audit record and are never changed.")


# ---------------------------------------------------------------- Phase 7: voice


class VoiceClip(Base):
    """A recorded voice report and what the AI heard. The audio file is kept, so the
    report the supervisor finally sent can always be compared with what they said."""

    __tablename__ = "voice_clips"

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_name: Mapped[str] = mapped_column(String(100))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"))
    audio_path: Mapped[str] = mapped_column(String)
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    model: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(10))  # "ok" or "failed"
    error: Mapped[Optional[str]] = mapped_column(String)
    transcript: Mapped[Optional[str]] = mapped_column(String)  # what the AI heard, never edited
    language: Mapped[Optional[str]] = mapped_column(String(20))
    audio_quality: Mapped[Optional[str]] = mapped_column(String(10))  # clear / noisy / unusable
    issue: Mapped[Optional[str]] = mapped_column(String)
    report_id: Mapped[Optional[int]] = mapped_column(ForeignKey("reports.id"), unique=True)  # set when sent
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


Report.voice_clip = relationship(VoiceClip, uselist=False, viewonly=True)
