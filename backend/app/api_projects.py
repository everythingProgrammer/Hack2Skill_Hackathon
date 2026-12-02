"""Schedule import endpoints."""

import tempfile
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Activity, Project, Relationship, WbsNode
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

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "upload.xer"
        path.write_bytes(file.file.read())
        source = XerFileSource(path, charset=charset or None)
        try:
            parsed_projects = source.load()
        except Exception as exc:
            raise HTTPException(422, f"Could not read this XER file: {exc}") from exc

    if not parsed_projects:
        raise HTTPException(422, "No projects found in this XER file.")

    saved = [save_project(db, p, source.kind, file.filename or "upload.xer") for p in parsed_projects]
    return [_summary(db, p) for p in saved]


@router.get("")
def list_projects(db: Session = Depends(get_db)) -> list[dict]:
    projects = db.scalars(select(Project).order_by(Project.id.desc())).all()
    return [_summary(db, p) for p in projects]
