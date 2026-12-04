"""Phase 6: write the updated schedule back out with MPXJ.

We start from the original XER file, change only the activities the planner
approved, and write either:
  - MSPDI (.xml): Microsoft Project's XML format; P6 can import it too.
  - XER (.xer): Primavera's own format.

This is file-based on purpose (no live P6 connection). A live P6 REST adapter
would replace this module without changing the rest of the app.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from .mpxj_reader import _ensure_jvm

FORMATS = {"xml": "MSPDI (Microsoft Project XML)", "xer": "Primavera P6 XER"}


@dataclass
class ActivityValues:
    """The values we write for one changed activity (matched by P6's unique id)."""

    source_uid: int
    activity_id: str
    status: str  # NOT_STARTED / IN_PROGRESS / COMPLETED
    percent_complete_type: str
    percent_complete: float
    actual_start: Optional[datetime]
    actual_finish: Optional[datetime]
    finish: Optional[datetime]


def _ldt(value: Optional[datetime]):
    if value is None:
        return None
    from java.time import LocalDateTime

    return LocalDateTime.of(value.year, value.month, value.day, value.hour, value.minute)


def _set_values(task, v: ActivityValues) -> None:
    from java.lang import Double
    from org.mpxj import ActivityStatus, Duration, TaskField

    pct = Double(float(v.percent_complete))
    task.setActivityStatus(ActivityStatus.valueOf(v.status))
    if v.percent_complete_type == "PHYSICAL":
        task.setPhysicalPercentComplete(pct)
    else:
        # P6 works out duration % complete from the remaining duration, so set both.
        task.setPercentageComplete(pct)
        total = task.getDuration()
        if total is not None:
            done = float(v.percent_complete) / 100.0
            task.setActualDuration(Duration.getInstance(total.getDuration() * done, total.getUnits()))
            task.setRemainingDuration(Duration.getInstance(total.getDuration() * (1 - done), total.getUnits()))
    if v.percent_complete >= 100:
        units = task.getDuration().getUnits() if task.getDuration() is not None else None
        if units is not None:
            task.setRemainingDuration(Duration.getInstance(0.0, units))

    task.setActualStart(_ldt(v.actual_start))
    task.setActualFinish(_ldt(v.actual_finish))
    if v.finish is not None:
        finish = _ldt(v.finish)
        task.setFinish(finish)
        task.setEarlyFinish(finish)
        task.setRemainingEarlyFinish(finish)
        if v.status != "COMPLETED":
            task.setExpectedFinish(finish)  # P6 "Expected Finish": what the site said

    # Keep the P6 Activity ID visible in Microsoft Project (it has no such column).
    task.set(TaskField.TEXT1, v.activity_id)


def export_schedule(
    source_path: Path,
    charset: str,
    project_uid: int,
    changes: list[ActivityValues],
    fmt: str,
    out_path: Path,
) -> int:
    """Write the project with `changes` applied. Returns how many activities changed."""
    if fmt not in FORMATS:
        raise ValueError(f"Unknown format {fmt!r}")
    _ensure_jvm()
    from java.nio.charset import Charset
    from org.mpxj import TaskField
    from org.mpxj.mspdi import MSPDIWriter
    from org.mpxj.primavera import PrimaveraXERFileReader, PrimaveraXERFileWriter

    reader = PrimaveraXERFileReader()
    reader.setCharset(Charset.forName(charset))
    projects = list(reader.readAll(str(source_path)))
    project = next((p for p in projects if int(p.getProjectProperties().getUniqueID().intValue()) == project_uid), None)
    if project is None:
        raise ValueError("This project is not in its source file any more.")

    by_uid = {c.source_uid: c for c in changes}
    changed = 0
    for task in project.getTasks():
        if task.getActivityType() is None:
            continue
        if fmt == "xml" and task.getActivityID() is not None:
            task.set(TaskField.TEXT1, task.getActivityID())
        values = by_uid.get(int(task.getUniqueID().intValue()))
        if values is not None:
            _set_values(task, values)
            changed += 1

    if fmt == "xml":
        MSPDIWriter().write(project, str(out_path))
    else:
        writer = PrimaveraXERFileWriter()
        writer.setCharset(Charset.forName(charset))
        writer.write(project, str(out_path))
    return changed


def read_mspdi(path: Path) -> dict[int, dict]:
    """Read an MSPDI file back (for the re-import check): values by unique id."""
    _ensure_jvm()
    from org.mpxj import TaskField
    from org.mpxj.mspdi import MSPDIReader

    def dt(value) -> Optional[datetime]:
        return None if value is None else datetime.fromisoformat(str(value))

    out = {}
    for task in MSPDIReader().read(str(path)).getTasks():
        if task.getUniqueID() is None or task.get(TaskField.TEXT1) is None:
            continue  # summary rows (WBS) have no activity id
        pct = task.getPercentageComplete()
        out[int(task.getUniqueID().intValue())] = {
            "activity_id": str(task.get(TaskField.TEXT1)),
            "name": str(task.getName()),
            "percent_complete": float(pct.doubleValue()) if pct is not None else 0.0,
            "physical_percent_complete": float(task.getPhysicalPercentComplete().doubleValue())
            if task.getPhysicalPercentComplete() is not None
            else 0.0,
            "actual_start": dt(task.getActualStart()),
            "actual_finish": dt(task.getActualFinish()),
            "finish": dt(task.getFinish()),
        }
    return out
