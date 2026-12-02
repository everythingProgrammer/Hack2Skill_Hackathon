"""Reads Primavera P6 .xer files with the MPXJ Python package.

MPXJ is a Java library; the Python package runs it through JPype, so a Java
runtime (11 or newer) must be installed, but there is no separate service.
"""

import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

import jpype

from .types import ParsedActivity, ParsedProject, ParsedRelationship, ParsedWbs

_jvm_lock = threading.Lock()


def java_status() -> str:
    """'ok' if a Java runtime can be found, otherwise a short reason."""
    try:
        jpype.getDefaultJVMPath()
        return "ok"
    except Exception as exc:  # JVMNotFoundException and friends
        return f"Java not found ({exc.__class__.__name__}). Install Java 11 or newer."


def _ensure_jvm() -> None:
    # Called once when the app starts, from the main thread. Starting the JVM
    # from a short-lived worker thread (as a request handler would) can hang.
    with _jvm_lock:
        if not jpype.isJVMStarted():
            import mpxj  # noqa: F401  (adds the MPXJ jars to the class path)

            jpype.startJVM()


def detect_xer_charset(raw: bytes) -> str:
    """Guess the text encoding of an XER file.

    XER files don't say which encoding they use. UTF-8 is tried first. Older
    files exported on Windows use a code page; files with Arabic names (like the
    "Detailed Program" sample) use windows-1256, where most non-ASCII bytes in
    names fall in 0xC1-0xFE. Everything else is treated as windows-1252.
    """
    try:
        raw.decode("utf-8")
        return "UTF-8"
    except UnicodeDecodeError:
        pass
    # Only look at the tables that hold names people read (WBS and activities).
    # Other tables, like currencies, often contain stray symbols.
    high: list[int] = []
    table = b""
    for line in raw.splitlines():
        if line.startswith(b"%T"):
            table = line.split(b"\t")[1].strip()
        elif table in (b"TASK", b"PROJWBS") and line.startswith(b"%R"):
            high.extend(b for b in line if b >= 0x80)
    if len(high) > 20 and sum(0xC1 <= b <= 0xFE for b in high) / len(high) > 0.8:
        return "windows-1256"
    return "windows-1252"


def _dt(value) -> Optional[datetime]:
    if value is None:
        return None
    return datetime.fromisoformat(str(value))


def _num(value) -> float:
    return 0.0 if value is None else float(value.doubleValue())


def _relation_type(rel) -> str:
    return {"FINISH_START": "FS", "START_START": "SS", "FINISH_FINISH": "FF", "START_FINISH": "SF"}.get(
        str(rel.getType().name()), str(rel.getType())
    )


def _lag_hours(rel, project) -> float:
    lag = rel.getLag()
    if lag is None:
        return 0.0
    from org.mpxj import TimeUnit

    hours = lag.convertUnits(TimeUnit.HOURS, project.getProjectProperties())
    return float(hours.getDuration())


def start_java() -> None:
    """Start Java now if it is installed; does nothing otherwise."""
    if java_status() == "ok":
        _ensure_jvm()


def read_xer(path: str | Path, charset: Optional[str] = None) -> list[ParsedProject]:
    """Read every project in an XER file."""
    _ensure_jvm()
    from java.nio.charset import Charset
    from org.mpxj.primavera import PrimaveraXERFileReader

    path = Path(path)
    charset = charset or detect_xer_charset(path.read_bytes())
    reader = PrimaveraXERFileReader()
    reader.setCharset(Charset.forName(charset))

    return [_convert(project) for project in reader.readAll(str(path))]


def _convert(project) -> ParsedProject:
    props = project.getProjectProperties()
    parsed = ParsedProject(
        source_uid=int(props.getUniqueID().intValue()),
        code=str(props.getProjectID()),
        name=str(props.getName()),
        data_date=_dt(props.getStatusDate()),
    )

    for task in project.getTasks():
        parent = task.getParentTask()
        parent_uid = int(parent.getUniqueID().intValue()) if parent is not None else None

        if task.getActivityType() is None:  # WBS node, not an activity
            parsed.wbs.append(
                ParsedWbs(
                    source_uid=int(task.getUniqueID().intValue()),
                    code=str(task.getWBS()),
                    name=str(task.getName()),
                    parent_source_uid=parent_uid,
                )
            )
            continue

        parsed.activities.append(
            ParsedActivity(
                source_uid=int(task.getUniqueID().intValue()),
                activity_id=str(task.getActivityID()),
                name=str(task.getName()),
                wbs_source_uid=parent_uid,
                activity_type=str(task.getActivityType().name()),
                status=str(task.getActivityStatus().name()) if task.getActivityStatus() else "NOT_STARTED",
                percent_complete_type=str(task.getPercentCompleteType().name())
                if task.getPercentCompleteType()
                else "DURATION",
                duration_percent_complete=_num(task.getPercentageComplete()),
                physical_percent_complete=_num(task.getPhysicalPercentComplete()),
                start=_dt(task.getStart()),
                finish=_dt(task.getFinish()),
                actual_start=_dt(task.getActualStart()),
                actual_finish=_dt(task.getActualFinish()),
            )
        )

        for rel in task.getPredecessors():
            parsed.relationships.append(
                ParsedRelationship(
                    predecessor_source_uid=int(rel.getPredecessorTask().getUniqueID().intValue()),
                    successor_source_uid=int(rel.getSuccessorTask().getUniqueID().intValue()),
                    type=_relation_type(rel),
                    lag_hours=_lag_hours(rel, project),
                )
            )

    return parsed
