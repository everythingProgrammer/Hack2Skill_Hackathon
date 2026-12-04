"""Progress reports (Phase 3): save the report, then extract structured fields with AI."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_schedule import WbsTree
from .db import get_db
from .matching.embeddings import GeminiEmbedder, get_embedder
from .matching.service import match_extraction
from .models import ExtractedItem, ItemMatch, PlannerDecision, Project, Report, ReportExtraction, VoiceClip, WbsNode
from .reports.extractor import ExtractionError, Extractor, get_extractor

router = APIRouter(prefix="/api/reports", tags=["reports"])


class NewReport(BaseModel):
    text: str = Field(min_length=3, max_length=4000)
    reporter_name: str = Field(default="Site supervisor", max_length=100)
    project_id: Optional[int] = None
    parent_report_id: Optional[int] = None  # set when answering a follow-up question
    report_date: Optional[date] = None  # defaults to today
    voice_clip_id: Optional[int] = None  # set when the text came from a voice recording (Phase 7)


def _parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _text_for_ai(db: Session, report: Report) -> str:
    """What the AI reads. An answer to a follow-up question is read together with
    the earlier report and the question, so "30 percent" makes sense on its own."""
    if report.parent_report_id is None:
        return report.text
    parent = db.get(Report, report.parent_report_id)
    question = parent.extractions[-1].follow_up_question if parent and parent.extractions else None
    # A question from the planner (Phase 5) wins over the AI's own follow-up question.
    asked = db.scalar(
        select(PlannerDecision)
        .where(PlannerDecision.report_id == report.parent_report_id, PlannerDecision.decision == "clarify")
        .order_by(PlannerDecision.id.desc())
    )
    if asked is not None:
        # The planner sent back one item. Show the AI only that item, so items the
        # planner already approved or rejected don't come back as new ones.
        item = asked.item
        return (
            f"Earlier report (only this part was unclear): {item.source_phrase}\n"
            f"It was read as: activity={item.activity or 'not said'}, location={item.location or 'not said'}, "
            f"percent={item.percent_complete if item.percent_complete is not None else 'not said'}\n"
            f"Question asked by the planner: {asked.note}\n"
            f"Supervisor's answer: {report.text}\n"
            "Combine the unclear part and the answer into one complete reading. Report only this one piece of work."
        )
    return (
        f"Earlier report: {parent.text if parent else ''}\n"
        f"Question asked: {question or '(none)'}\n"
        f"Supervisor's answer: {report.text}\n"
        "Combine the earlier report and the answer into one complete reading."
    )


def _run_extraction(db: Session, report: Report, extractor: Extractor) -> ReportExtraction:
    model_name = getattr(extractor, "model_name", "unknown")
    try:
        result = extractor.extract(_text_for_ai(db, report), report.report_date)
    except ExtractionError as exc:
        extraction = ReportExtraction(report_id=report.id, model=model_name, status="failed", error=str(exc))
        db.add(extraction)
        db.commit()
        return extraction

    extraction = ReportExtraction(
        report_id=report.id,
        model=model_name,
        status="ok",
        language=result.language,
        corrections=result.corrections,
        missing=result.missing,
        follow_up_question=result.follow_up_question,
    )
    extraction.items = [
        ExtractedItem(
            location=i.location,
            activity=i.activity,
            percent_complete=i.percent_complete,
            expected_completion=_parse_date(i.expected_completion),
            source_phrase=i.source_phrase,
        )
        for i in result.items
    ]
    db.add(extraction)
    db.commit()
    return extraction


def _match_out(match: Optional[ItemMatch], trees: dict[int, WbsTree], db: Session) -> Optional[dict]:
    if match is None:
        return None
    if match.project_id not in trees:
        trees[match.project_id] = WbsTree(
            list(db.scalars(select(WbsNode).where(WbsNode.project_id == match.project_id)))
        )
    tree = trees[match.project_id]
    return {
        "id": match.id,
        "band": match.band,
        "reason": match.reason,
        "method": match.method,
        "candidates": [
            {
                "rank": c.rank,
                "score": c.score,
                "name_score": c.name_score,
                "location_score": c.location_score,
                "meaning_score": c.meaning_score,
                "activity": {
                    "id": c.activity.id,
                    "activity_id": c.activity.activity_id,
                    "name": c.activity.name,
                    "location": tree.path(c.activity.wbs_id),
                    "status": c.activity.status,
                    "percent_complete": round(c.activity.percent_complete, 1),
                },
            }
            for c in match.candidates
        ],
    }


def _decision_brief(db: Session, item_id: int) -> Optional[dict]:
    d = db.scalar(select(PlannerDecision).where(PlannerDecision.extracted_item_id == item_id))
    if d is None:
        return None
    return {
        "decision": d.decision,
        "planner_name": d.planner_name,
        "note": d.note,
        "decided_at": d.decided_at.isoformat(),
        "activity_id": d.activity.activity_id if d.activity else None,
        "approved_percent": d.approved_percent,
    }


def _voice_out(report: Report) -> Optional[dict]:
    """For a voice report: what the AI heard, and whether the supervisor changed it before sending."""
    clip = report.voice_clip
    if clip is None:
        return None
    return {
        "clip_id": clip.id,
        "transcript": clip.transcript,
        "audio_quality": clip.audio_quality,
        "edited": (clip.transcript or "").strip() != report.text.strip(),
    }


def _out(report: Report, db: Session, trees: Optional[dict[int, WbsTree]] = None) -> dict:
    trees = {} if trees is None else trees
    latest = report.extractions[-1] if report.extractions else None
    return {
        "id": report.id,
        "project_id": report.project_id,
        "parent_report_id": report.parent_report_id,
        "reporter_name": report.reporter_name,
        "source": report.source,
        "text": report.text,
        "voice": _voice_out(report),
        "report_date": report.report_date.isoformat(),
        "created_at": report.created_at.isoformat(),
        "extraction": None
        if latest is None
        else {
            "id": latest.id,
            "model": latest.model,
            "status": latest.status,
            "error": latest.error,
            "language": latest.language,
            "corrections": latest.corrections,
            "missing": latest.missing,
            "follow_up_question": latest.follow_up_question,
            "items": [
                {
                    "location": i.location,
                    "activity": i.activity,
                    "percent_complete": i.percent_complete,
                    "expected_completion": i.expected_completion.isoformat() if i.expected_completion else None,
                    "source_phrase": i.source_phrase,
                    "match": _match_out(i.matches[-1] if i.matches else None, trees, db),
                    "decision": _decision_brief(db, i.id),
                }
                for i in latest.items
            ],
        },
    }


@router.post("")
def create_report(
    body: NewReport,
    db: Session = Depends(get_db),
    extractor: Extractor = Depends(get_extractor),
    embedder: Optional[GeminiEmbedder] = Depends(get_embedder),
) -> dict:
    if body.project_id is not None and db.get(Project, body.project_id) is None:
        raise HTTPException(404, "Project not found")
    if body.parent_report_id is not None and db.get(Report, body.parent_report_id) is None:
        raise HTTPException(404, "Earlier report not found")
    clip = None
    if body.voice_clip_id is not None:
        clip = db.get(VoiceClip, body.voice_clip_id)
        if clip is None:
            raise HTTPException(404, "Voice recording not found")
        if clip.report_id is not None:
            raise HTTPException(409, "This recording was already sent as a report.")

    # Save the original report first, so it is kept even if extraction fails.
    report = Report(
        project_id=body.project_id,
        parent_report_id=body.parent_report_id,
        reporter_name=body.reporter_name.strip() or "Site supervisor",
        text=body.text,
        report_date=body.report_date or date.today(),
        source="voice" if clip else "text",
    )
    db.add(report)
    db.flush()
    if clip is not None:
        clip.report_id = report.id  # links the recording and the AI's transcript to what was sent
    db.commit()

    extraction = _run_extraction(db, report, extractor)
    if report.project_id is not None:
        match_extraction(db, extraction, report.project_id, embedder)
    db.refresh(report)
    return _out(report, db)


@router.post("/{report_id}/extract")
def re_extract(
    report_id: int,
    db: Session = Depends(get_db),
    extractor: Extractor = Depends(get_extractor),
    embedder: Optional[GeminiEmbedder] = Depends(get_embedder),
) -> dict:
    """Run extraction again (e.g. after a failure), then matching. Earlier results are kept."""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    extraction = _run_extraction(db, report, extractor)
    if report.project_id is not None:
        match_extraction(db, extraction, report.project_id, embedder)
    db.refresh(report)
    return _out(report, db)


@router.post("/{report_id}/match")
def re_match(
    report_id: int, db: Session = Depends(get_db), embedder: Optional[GeminiEmbedder] = Depends(get_embedder)
) -> dict:
    """Match the latest extraction against the schedule again. Earlier matches are kept."""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    if report.project_id is None:
        raise HTTPException(400, "This report isn't linked to a project, so there is no schedule to match against.")
    if not report.extractions or report.extractions[-1].status != "ok":
        raise HTTPException(400, "The AI hasn't read this report yet. Use Try again first.")
    match_extraction(db, report.extractions[-1], report.project_id, embedder)
    db.refresh(report)
    return _out(report, db)


@router.get("")
def list_reports(project_id: Optional[int] = None, limit: int = 20, db: Session = Depends(get_db)) -> list[dict]:
    query = select(Report).order_by(Report.id.desc()).limit(min(limit, 100))
    if project_id is not None:
        query = query.where(Report.project_id == project_id)
    trees: dict[int, WbsTree] = {}
    return [_out(r, db, trees) for r in db.scalars(query)]
