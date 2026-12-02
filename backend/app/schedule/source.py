"""Where schedules come from.

Today the only source is an uploaded XER file. A live Primavera P6 connection
(P6 EPPM REST API) would be another class with the same `load()` method, and
nothing else in the app would need to change.
"""

from pathlib import Path
from typing import Optional, Protocol

from .mpxj_reader import read_xer
from .types import ParsedProject


class ScheduleSource(Protocol):
    def load(self) -> list[ParsedProject]: ...


class XerFileSource:
    """A schedule exported from P6 as an .xer file (file-based, not live)."""

    kind = "xer_file"

    def __init__(self, path: str | Path, charset: Optional[str] = None):
        self.path = Path(path)
        self.charset = charset

    def load(self) -> list[ParsedProject]:
        return read_xer(self.path, self.charset)


# class P6ApiSource:  # future: live connection to P6 EPPM
#     kind = "p6_api"
#     def load(self) -> list[ParsedProject]: ...
