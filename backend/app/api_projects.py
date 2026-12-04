"""Schedule import endpoints."""

import os
import tempfile
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from .config import PROJECT_ROOT, UPLOADS_DIR
from .db import get_db
from .models import Activity, Project, Relationship, ScheduleUpdate, SourceFile, WbsNode
from .schedule.mpxj_reader import detect_xer_charset
from .schedule.mpxj_writer import FORMATS, ActivityValues, export_schedule
from .schedule.source import XerFileSource
from .schedule.store import save_project

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _summary(db: Session, project: Project) -> dict:
    def count(model) -> int:
        return db.scalar(select(func.count()).select_from(model).where(model.project_id == project.id)) or 0

    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "source": project.source_kind,
        "source_name": project.source_name,
        "data_date": project.data_date.isoformat() if project.data_date else None,
        "imported_at": project.imported_at.isoformat(),
        "counts": {
            "wbs": count(WbsNode),
            "activities": count(Activity),
            "relationships": count(Relationship),
        },
    }


@router.post("/import-xer")
def import_xer(
    file: UploadFile = File(...),
    charset: Optional[str] = Form(None, description="Leave empty to auto-detect"),
    db: Session = Depends(get_db),
) -> list[dict]:
    if not (file.filename or "").lower().endswith(".xer"):
        raise HTTPException(400, "Please upload a Primavera P6 .xer file.")

    raw = file.file.read()
    charset = charset or detect_xer_charset(raw)
    # Keep the original file: exports (Phase 6) start from it.
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOADS_DIR / f"{uuid.uuid4().hex}.xer"
    path.write_bytes(raw)
    source = XerFileSource(path, charset=charset)
    try:
        parsed_projects = source.load()
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(422, f"Could not read this XER file: {exc}") from exc

    if not parsed_projects:
        path.unlink(missing_ok=True)
        raise HTTPException(422, "No projects found in this XER file.")

    saved = [save_project(db, p, source.kind, file.filename or "upload.xer") for p in parsed_projects]
    for p in saved:
        db.add(SourceFile(project_id=p.id, path=str(path), charset=charset))
    db.commit()
    return [_summary(db, p) for p in saved]


@router.get("")
def list_projects(db: Session = Depends(get_db)) -> list[dict]:
    projects = db.scalars(select(Project).order_by(Project.id.desc())).all()
    return [_summary(db, p) for p in projects]


def _source_file(db: Session, project: Project) -> tuple[Path, str]:
    """The original XER for a project. Projects imported before Phase 6 didn't keep
    their file; for those we look for a file with the same name in the project folder."""
    kept = db.scalar(select(SourceFile).where(SourceFile.project_id == project.id))
    if kept and Path(kept.path).exists():
        return Path(kept.path), kept.charset
    fallback = PROJECT_ROOT / Path(project.source_name).name
    if fallback.suffix.lower() == ".xer" and fallback.exists():
        return fallback, detect_xer_charset(fallback.read_bytes())
    raise HTTPException(409, "The original XER file for this project is missing. Import it again to export.")


@router.get("/{project_id}/export.{fmt}")
def export_project(project_id: int, fmt: str, db: Session = Depends(get_db)) -> FileResponse:
    """Download the schedule with every applied update, as MSPDI (.xml) or XER (.xer)."""
    if fmt not in FORMATS:
        raise HTTPException(404, "Export formats are .xml (MSPDI) and .xer.")
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found.")
    source, charset = _source_file(db, project)

    changed_ids = select(ScheduleUpdate.activity_id).where(ScheduleUpdate.project_id == project_id)
    changes = [
        ActivityValues(
            source_uid=a.source_uid,
            activity_id=a.activity_id,
            status=a.status,
            percent_complete_type=a.percent_complete_type,
            percent_complete=a.percent_complete,
            actual_start=a.actual_start,
            actual_finish=a.actual_finish,
            finish=a.finish,
        )
        for a in db.scalars(select(Activity).where(Activity.id.in_(changed_ids)))
    ]

    fd, tmp = tempfile.mkstemp(suffix=f".{fmt}")
    os.close(fd)
    try:
        export_schedule(source, charset, project.source_uid, changes, fmt, Path(tmp))
    except Exception as exc:
        os.unlink(tmp)
        raise HTTPException(500, f"Export failed: {exc}") from exc
    stem = Path(project.source_name).stem or project.code
    return FileResponse(
        tmp,
        filename=f"{stem} - SiteSync update.{fmt}",
        media_type="application/xml" if fmt == "xml" else "application/octet-stream",
        background=BackgroundTask(os.unlink, tmp),
    )
