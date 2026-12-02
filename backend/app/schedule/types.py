"""Plain data objects for a schedule, independent of where it came from.

Every ScheduleSource (XER file today, P6 REST API later) returns these, so the
rest of the app never needs to know about MPXJ or Primavera directly.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class ParsedWbs:
    source_uid: int  # P6 wbs_id
    code: str  # full dotted path, e.g. "TERMINAL-2.2.4.1"
    name: str
    parent_source_uid: Optional[int]


@dataclass
class ParsedActivity:
    source_uid: int  # P6 task_id (internal, unique in the file)
    activity_id: str  # P6 "Activity ID" users see, e.g. "BA-P1-30"
    name: str
    wbs_source_uid: Optional[int]
    activity_type: str  # TASK_DEPENDENT, START_MILESTONE, ...
    status: str  # NOT_STARTED, IN_PROGRESS, COMPLETED
    percent_complete_type: str  # DURATION, PHYSICAL, UNITS
    duration_percent_complete: float
    physical_percent_complete: float
    start: Optional[datetime]  # actual start if started, else planned/early start
    finish: Optional[datetime]  # actual finish if finished, else early finish
    actual_start: Optional[datetime]
    actual_finish: Optional[datetime]

    @property
    def percent_complete(self) -> float:
        """The % a P6 user sees, which depends on the activity's % complete type."""
        if self.percent_complete_type == "PHYSICAL":
            return self.physical_percent_complete
        return self.duration_percent_complete


@dataclass
class ParsedRelationship:
    predecessor_source_uid: int
    successor_source_uid: int
    type: str  # FS, SS, FF, SF
    lag_hours: float


@dataclass
class ParsedProject:
    source_uid: int  # P6 proj_id
    code: str  # P6 project ID, e.g. "TERMINAL-2"
    name: str
    data_date: Optional[datetime]
    wbs: list[ParsedWbs] = field(default_factory=list)
    activities: list[ParsedActivity] = field(default_factory=list)
    relationships: list[ParsedRelationship] = field(default_factory=list)
