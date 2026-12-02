"""Saves a parsed schedule into the database."""

from sqlalchemy.orm import Session

from ..models import Activity, Project, Relationship, WbsNode
from .types import ParsedProject


def save_project(db: Session, parsed: ParsedProject, source_kind: str, source_name: str) -> Project:
    project = Project(
        source_kind=source_kind,
        source_name=source_name,
        source_uid=parsed.source_uid,
        code=parsed.code,
        name=parsed.name,
        data_date=parsed.data_date,
    )
    db.add(project)
    db.flush()

    # WBS nodes: insert all first, then link parents (order in the file can vary).
    wbs_by_uid: dict[int, WbsNode] = {}
    for w in parsed.wbs:
        node = WbsNode(project_id=project.id, source_uid=w.source_uid, code=w.code, name=w.name)
        db.add(node)
        wbs_by_uid[w.source_uid] = node
    db.flush()
    for w in parsed.wbs:
        if w.parent_source_uid in wbs_by_uid:
            wbs_by_uid[w.source_uid].parent_id = wbs_by_uid[w.parent_source_uid].id

    act_by_uid: dict[int, Activity] = {}
    for a in parsed.activities:
        wbs = wbs_by_uid.get(a.wbs_source_uid) if a.wbs_source_uid is not None else None
        act = Activity(
            project_id=project.id,
            wbs_id=wbs.id if wbs else None,
            source_uid=a.source_uid,
            activity_id=a.activity_id,
            name=a.name,
            activity_type=a.activity_type,
            status=a.status,
            percent_complete_type=a.percent_complete_type,
            percent_complete=a.percent_complete,
            duration_percent_complete=a.duration_percent_complete,
            physical_percent_complete=a.physical_percent_complete,
            start=a.start,
            finish=a.finish,
            actual_start=a.actual_start,
            actual_finish=a.actual_finish,
        )
        db.add(act)
        act_by_uid[a.source_uid] = act
    db.flush()

    for r in parsed.relationships:
        pred = act_by_uid.get(r.predecessor_source_uid)
        succ = act_by_uid.get(r.successor_source_uid)
        if pred is None or succ is None:
            continue  # link to an activity in another project; not stored for now
        db.add(
            Relationship(
                project_id=project.id,
                predecessor_id=pred.id,
                successor_id=succ.id,
                type=r.type,
                lag_hours=r.lag_hours,
            )
        )

    db.commit()
    db.refresh(project)
    return project
