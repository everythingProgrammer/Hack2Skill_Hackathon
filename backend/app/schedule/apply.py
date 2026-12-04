"""Phase 6: apply the planner's approved decisions to the schedule.

Only approved decisions are applied, each one once. Every change is recorded
as a ScheduleUpdate with the activity's values before and after.
"""

from datetime import date, datetime, time
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, PlannerDecision, Report, ScheduleUpdate

DAY_START = time(8, 0)
DAY_END = time(17, 0)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def snapshot(a: Activity) -> dict:
    return {
        "percent_complete": a.percent_complete,
        "status": a.status,
        "actual_start": _iso(a.actual_start),
        "actual_finish": _iso(a.actual_finish),
        "finish": _iso(a.finish),
    }


def _on(day: date, like: Optional[datetime], default: time) -> datetime:
    """`day` at the same time of day as `like` (the activity's own working hours)."""
    return datetime.combine(day, like.time() if like else default)


def apply_to_activity(a: Activity, percent: float, report_date: date, expected_finish: Optional[date]) -> None:
    percent = max(0.0, min(100.0, float(percent)))
    a.percent_complete = percent
    if a.percent_complete_type == "PHYSICAL":
        a.physical_percent_complete = percent
    else:  # DURATION (and UNITS, which we treat the same way)
        a.duration_percent_complete = percent

    if percent >= 100:
        a.status = "COMPLETED"
    elif percent > 0:
        a.status = "IN_PROGRESS"

    # Work has started by the day it was reported, if P6 doesn't already know an earlier start.
    if percent > 0 and a.actual_start is None:
        a.actual_start = _on(report_date, a.start, DAY_START)
    if percent >= 100:
        if a.actual_finish is None:
            a.actual_finish = _on(report_date, a.finish, DAY_END)
        a.finish = a.actual_finish
    else:
        a.actual_finish = None
        if expected_finish:
            a.finish = _on(expected_finish, a.finish, DAY_END)


def pending_approvals(db: Session, project_id: int) -> list[PlannerDecision]:
    """Approved decisions for this project that haven't been applied yet, oldest first."""
    applied = select(ScheduleUpdate.decision_id)
    return list(
        db.scalars(
            select(PlannerDecision)
            .join(Report, PlannerDecision.report_id == Report.id)
            .where(
                Report.project_id == project_id,
                PlannerDecision.decision == "approve",
                PlannerDecision.id.not_in(applied),
            )
            .order_by(PlannerDecision.decided_at, PlannerDecision.id)
        )
    )


def apply_approved(db: Session, project_id: int, applied_by: str) -> list[ScheduleUpdate]:
    updates = []
    for d in pending_approvals(db, project_id):
        a = d.activity
        if a is None or a.project_id != project_id or d.approved_percent is None:
            continue
        before = snapshot(a)
        apply_to_activity(a, d.approved_percent, d.report.report_date, d.approved_finish)
        update = ScheduleUpdate(
            decision_id=d.id,
            project_id=project_id,
            activity_id=a.id,
            applied_by=applied_by,
            before=before,
            after=snapshot(a),
        )
        db.add(update)
        db.flush()  # the next decision on the same activity starts from these values
        updates.append(update)
    db.commit()
    return updates
