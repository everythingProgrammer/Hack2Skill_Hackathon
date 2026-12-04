"""Planner review: every proposed update waits here for the planner.

Phase 5: approving records what should change; rejecting records that nothing will.
Phase 6: the planner applies approved decisions to the schedule (POST /apply);
each change is kept with the activity's values before and after.
"""

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_reports import _match_out, _voice_out
from .api_schedule import WbsTree
from .db import get_db
from .models import Activity, ExtractedItem, PlannerDecision, Report, ScheduleUpdate, WbsNode
from .roles import require_planner
from .schedule.apply import apply_approved, pending_approvals

router = APIRouter(prefix="/api/review", tags=["review"])

BAND_ORDER = {"low": 0, "medium": 1, "high": 2}


def _children(db: Session, report_ids: list[int]) -> dict[int, list[Report]]:
    out: dict[int, list[Report]] = {}
    if report_ids:
        for r in db.scalars(select(Report).where(Report.parent_report_id.in_(report_ids)).order_by(Report.id)):
            out.setdefault(r.parent_report_id, []).append(r)
    return out


def _decision_of(db: Session, item_id: int) -> Optional[PlannerDecision]:
    return db.scalar(select(PlannerDecision).where(PlannerDecision.extracted_item_id == item_id))


def _item_out(item: ExtractedItem) -> dict:
    return {
        "location": item.location,
        "activity": item.activity,
        "percent_complete": item.percent_complete,
        "expected_completion": item.expected_completion.isoformat() if item.expected_completion else None,
        "source_phrase": item.source_phrase,
    }


def _report_out(r: Report) -> dict:
    return {
        "id": r.id,
        "parent_report_id": r.parent_report_id,
        "reporter_name": r.reporter_name,
        "source": r.source,
        "voice": _voice_out(r),
        "text": r.text,
        "report_date": r.report_date.isoformat(),
        "created_at": r.created_at.isoformat(),
    }


@router.get("/queue")
def queue(project_id: int, db: Session = Depends(get_db)) -> list[dict]:
    """Items waiting for the planner: from each report's latest reading, matched, not yet decided.

    A report the supervisor has since answered (a follow-up report points to it) is
    replaced by that answer, so its items leave the queue.
    """
    reports = list(db.scalars(select(Report).where(Report.project_id == project_id).order_by(Report.id)))
    answered = _children(db, [r.id for r in reports])
    decided = {
        d.extracted_item_id
        for d in db.scalars(
            select(PlannerDecision).where(PlannerDecision.report_id.in_([r.id for r in reports] or [0]))
        )
    }
    trees: dict[int, WbsTree] = {}
    out = []
    for r in reports:
        if r.id in answered or not r.extractions or r.extractions[-1].status != "ok":
            continue
        extraction = r.extractions[-1]
        for item in extraction.items:
            if item.id in decided or not item.matches:
                continue
            match = item.matches[-1]
            out.append(
                {
                    "item_id": item.id,
                    "report": _report_out(r),
                    "item": _item_out(item),
                    "follow_up_question": extraction.follow_up_question,
                    "match": _match_out(match, trees, db),
                }
            )
    # Clear ones first, so the planner can work through them quickly; low ones last.
    out.sort(key=lambda x: (-BAND_ORDER[x["match"]["band"]], x["report"]["id"]))
    return out


class Decision(BaseModel):
    decision: Literal["approve", "reject", "clarify"]
    activity_id: Optional[int] = None  # approve: the activity the planner chose (any activity in the project)
    percent_complete: Optional[float] = Field(default=None, ge=0, le=100)
    expected_finish: Optional[date] = None
    note: Optional[str] = Field(default=None, max_length=1000)


@router.post("/items/{item_id}/decision")
def decide(
    item_id: int, body: Decision, db: Session = Depends(get_db), planner: str = Depends(require_planner)
) -> dict:
    item = db.get(ExtractedItem, item_id)
    if item is None:
        raise HTTPException(404, "Item not found")
    report = item.extraction.report
    if not item.matches or report.project_id is None:
        raise HTTPException(400, "This item was never matched to a schedule, so there is nothing to decide.")
    if _decision_of(db, item_id) is not None:
        raise HTTPException(409, "This item already has a decision. Decisions are final and kept for the audit.")

    match = item.matches[-1]
    top = match.candidates[0] if match.candidates else None
    decision = PlannerDecision(
        extracted_item_id=item.id,
        report_id=report.id,
        match_id=match.id,
        decision=body.decision,
        planner_name=planner,
        note=(body.note or "").strip() or None,
        proposed_activity_id=top.activity_id if top else None,
        proposed_band=match.band,
        proposed_percent=item.percent_complete,
        proposed_finish=item.expected_completion,
    )

    if body.decision == "approve":
        activity = db.get(Activity, body.activity_id) if body.activity_id is not None else None
        if activity is None or activity.project_id != report.project_id:
            raise HTTPException(400, "Choose the activity to update (from the candidates or the schedule).")
        percent = body.percent_complete if body.percent_complete is not None else item.percent_complete
        if percent is None:
            raise HTTPException(400, "The report gave no % complete. Enter one, or send it back to the supervisor.")
        decision.activity_id = activity.id
        decision.approved_percent = percent
        decision.approved_finish = body.expected_finish if body.expected_finish is not None else item.expected_completion
        decision.original_percent = activity.percent_complete
        decision.original_status = activity.status
        decision.original_start = activity.start
        decision.original_finish = activity.finish
    elif body.decision == "clarify" and not decision.note:
        raise HTTPException(400, "Write the question for the supervisor.")

    db.add(decision)
    db.commit()
    return _decision_out(decision, db)


def _decision_out(d: PlannerDecision, db: Session, tree: Optional[WbsTree] = None) -> dict:
    def act(a: Optional[Activity]) -> Optional[dict]:
        if a is None:
            return None
        return {"id": a.id, "activity_id": a.activity_id, "name": a.name, "location": tree.path(a.wbs_id) if tree else ""}

    if tree is None:
        tree = WbsTree(list(db.scalars(select(WbsNode).where(WbsNode.project_id == d.report.project_id))))
    return {
        "id": d.id,
        "item_id": d.extracted_item_id,
        "decision": d.decision,
        "planner_name": d.planner_name,
        "decided_at": d.decided_at.isoformat(),
        "note": d.note,
        "report": _report_out(d.report),
        "item": _item_out(d.item),
        "proposed": {
            "band": d.proposed_band,
            "activity": act(d.proposed_activity),
            "percent_complete": d.proposed_percent,
            "expected_finish": d.proposed_finish.isoformat() if d.proposed_finish else None,
        },
        "approved": None
        if d.decision != "approve"
        else {
            "activity": act(d.activity),
            "percent_complete": d.approved_percent,
            "expected_finish": d.approved_finish.isoformat() if d.approved_finish else None,
        },
        "original": None
        if d.decision != "approve"
        else {
            "percent_complete": d.original_percent,
            "status": d.original_status,
            "start": d.original_start.isoformat() if d.original_start else None,
            "finish": d.original_finish.isoformat() if d.original_finish else None,
        },
        "applied": _applied_brief(db.scalar(select(ScheduleUpdate).where(ScheduleUpdate.decision_id == d.id))),
    }


def _applied_brief(u: Optional[ScheduleUpdate]) -> Optional[dict]:
    if u is None:
        return None
    return {"id": u.id, "applied_by": u.applied_by, "applied_at": u.applied_at.isoformat(), "before": u.before, "after": u.after}


def _update_out(u: ScheduleUpdate) -> dict:
    a = u.activity
    return {
        **_applied_brief(u),
        "decision_id": u.decision_id,
        "activity": {"id": a.id, "activity_id": a.activity_id, "name": a.name},
        "approved_by": u.decision.planner_name,
        "report": _report_out(u.decision.report),
    }


@router.get("/updates")
def updates(project_id: int, db: Session = Depends(get_db)) -> dict:
    """What has been applied to the schedule (newest first), and how many approvals are waiting."""
    rows = db.scalars(
        select(ScheduleUpdate).where(ScheduleUpdate.project_id == project_id).order_by(ScheduleUpdate.id.desc())
    )
    return {"pending": len(pending_approvals(db, project_id)), "applied": [_update_out(u) for u in rows]}


@router.post("/apply")
def apply(project_id: int, planner: str = Depends(require_planner), db: Session = Depends(get_db)) -> dict:
    """Apply every approved, not yet applied decision to the schedule. Planner only."""
    done = apply_approved(db, project_id, planner)
    return {"applied": [_update_out(u) for u in done], "pending": len(pending_approvals(db, project_id))}


@router.get("/decisions")
def decisions(project_id: int, db: Session = Depends(get_db)) -> list[dict]:
    """The audit trail: every decision, newest first."""
    tree = WbsTree(list(db.scalars(select(WbsNode).where(WbsNode.project_id == project_id))))
    rows = db.scalars(
        select(PlannerDecision)
        .join(Report, PlannerDecision.report_id == Report.id)
        .where(Report.project_id == project_id)
        .order_by(PlannerDecision.id.desc())
    )
    return [_decision_out(d, db, tree) for d in rows]


@router.get("/questions")
def open_questions(project_id: int, reporter_name: Optional[str] = None, db: Session = Depends(get_db)) -> list[dict]:
    """Questions the planner sent back that the supervisor hasn't answered yet."""
    query = (
        select(PlannerDecision)
        .join(Report, PlannerDecision.report_id == Report.id)
        .where(Report.project_id == project_id, PlannerDecision.decision == "clarify")
        .order_by(PlannerDecision.id)
    )
    if reporter_name:
        query = query.where(Report.reporter_name == reporter_name)
    found = list(db.scalars(query))
    answered = _children(db, [d.report_id for d in found])
    return [
        {
            "decision_id": d.id,
            "question": d.note,
            "planner_name": d.planner_name,
            "asked_at": d.decided_at.isoformat(),
            "report": _report_out(d.report),
            "item": _item_out(d.item),
        }
        for d in found
        if not any(child.created_at >= d.decided_at for child in answered.get(d.report_id, []))
    ]
