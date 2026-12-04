"""Voice reports (Phase 7): upload a recording, get back what the AI heard.

Nothing is reported yet at this point: the supervisor reads the transcript,
fixes it if needed and sends it as a normal report (with voice_clip_id), so a
mis-heard word never reaches the planner without the supervisor seeing it.
"""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .config import UPLOADS_DIR
from .db import get_db
from .models import Project, VoiceClip
from .voice.transcriber import Transcriber, TranscriptionError, get_transcriber

router = APIRouter(prefix="/api/voice", tags=["voice"])

MAX_BYTES = 10 * 1024 * 1024  # about 10 minutes of compressed speech; reports are seconds long
MIN_BYTES = 1000
EXTENSIONS = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav",
              "audio/x-wav": "wav", "audio/aac": "aac", "audio/flac": "flac", "audio/aiff": "aiff"}


def _clip_out(c: VoiceClip) -> dict:
    return {
        "clip_id": c.id,
        "status": c.status,
        "error": c.error,
        "transcript": c.transcript,
        "language": c.language,
        "audio_quality": c.audio_quality,
        "issue": c.issue,
        # Ask for a new recording rather than send something the AI could barely hear.
        "rerecord": c.status != "ok" or c.audio_quality == "unusable" or not (c.transcript or "").strip(),
        "model": c.model,
    }


@router.post("/transcribe")
def transcribe(
    audio: UploadFile = File(...),
    reporter_name: str = Form("Site supervisor"),
    project_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
    transcriber: Transcriber = Depends(get_transcriber),
) -> dict:
    mime = (audio.content_type or "").split(";")[0].strip().lower()
    if mime not in EXTENSIONS:
        raise HTTPException(415, f"Unsupported audio type {mime or 'unknown'}.")
    if project_id is not None and db.get(Project, project_id) is None:
        raise HTTPException(404, "Project not found")
    data = audio.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Recording is too long. Keep voice reports under a few minutes.")
    if len(data) < MIN_BYTES:
        raise HTTPException(400, "Recording is too short. Hold the button while you speak.")

    folder = UPLOADS_DIR / "voice"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.{EXTENSIONS[mime]}"
    path.write_bytes(data)  # kept: the original recording is part of the audit record

    clip = VoiceClip(
        reporter_name=reporter_name.strip() or "Site supervisor",
        project_id=project_id,
        audio_path=str(path),
        mime_type=mime,
        size_bytes=len(data),
        model=getattr(transcriber, "model_name", "unknown"),
        status="ok",
    )
    try:
        result = transcriber.transcribe(data, mime)
        clip.transcript = result.transcript.strip()
        clip.language = result.language
        clip.audio_quality = result.audio_quality
        clip.issue = result.issue
    except TranscriptionError as exc:
        clip.status, clip.error = "failed", str(exc)
    db.add(clip)
    db.commit()
    return _clip_out(clip)


@router.get("/clips/{clip_id}")
def get_clip(clip_id: int, db: Session = Depends(get_db)) -> dict:
    clip = db.get(VoiceClip, clip_id)
    if clip is None:
        raise HTTPException(404, "Recording not found")
    return {**_clip_out(clip), "report_id": clip.report_id, "created_at": clip.created_at.isoformat()}


@router.get("/clips/{clip_id}/audio")
def get_audio(clip_id: int, db: Session = Depends(get_db)) -> FileResponse:
    """Play back the original recording (for the planner or an audit)."""
    clip = db.get(VoiceClip, clip_id)
    if clip is None:
        raise HTTPException(404, "Recording not found")
    return FileResponse(clip.audio_path, media_type=clip.mime_type)
