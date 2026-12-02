"""Read endpoints for the schedule viewer (Phase 2)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Activity, Project, WbsNode

router = APIRouter(prefix="/api/projects/{project_id}", tags=["schedule"])

SEPARATOR = " › "


def _project_or_404(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


class WbsTree:
    """The project's WBS, with readable location paths like "Building A › Part 3 › First Floor"."""

    def __init__(self, nodes: list[WbsNode]):
        self.nodes = {n.id: n for n in nodes}
        self.children: dict[Optional[int], list[int]] = {}
        for n in sorted(nodes, key=lambda n: n.id):  # import order = P6 order
            self.children.setdefault(n.parent_id, []).append(n.id)
        self._paths: dict[int, str] = {}

    def path(self, wbs_id: Optional[int]) -> str:
        """Names from just below the project node down to this node."""
        if wbs_id is None or wbs_id not in self.nodes:
            return ""
        if wbs_id not in self._paths:
            names, node = [], self.nodes[wbs_id]
            while node is not None and node.parent_id is not None:  # skip the project's own root node
                names.append(node.name)
                node = self.nodes.get(node.parent_id)
            self._paths[wbs_id] = SEPARATOR.join(reversed(names))
        return self._paths[wbs_id]

    def subtree(self, wbs_id: int) -> set[int]:
        found, stack = set(), [wbs_id]
        while stack:
            current = stack.pop()
            found.add(current)
            stack.extend(self.children.get(current, []))
        return found

    def in_tree_order(self) -> list[tuple[WbsNode, int]]:
        """(node, depth) pairs, parents before children, in P6 order."""
        out: list[tuple[WbsNode, int]] = []

        def walk(parent: Optional[int], depth: int) -> None:
            for child in self.children.get(parent, []):
                out.append((self.nodes[child], depth))
                walk(child, depth + 1)

        walk(None, 0)
        return out


def _tree(db: Session, project_id: int) -> WbsTree:
    return WbsTree(list(db.scalars(select(WbsNode).where(WbsNode.project_id == project_id))))


@router.get("/wbs")
def list_wbs(project_id: int, db: Session = Depends(get_db)) -> list[dict]:
    _project_or_404(db, project_id)
    tree = _tree(db, project_id)
    direct: dict[Optional[int], int] = {}
    for wbs_id in db.scalars(select(Activity.wbs_id).where(Activity.project_id == project_id)):
        direct[wbs_id] = direct.get(wbs_id, 0) + 1
    return [
        {
            "id": node.id,
            "parent_id": node.parent_id,
            "code": node.code,
            "name": node.name,
            "depth": depth,
            "path": tree.path(node.id),
            "activity_count": sum(direct.get(i, 0) for i in tree.subtree(node.id)),
        }
        for node, depth in tree.in_tree_order()
    ]


@router.get("/activities")
def list_activities(
    project_id: int,
    q: Optional[str] = None,
    wbs_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
) -> dict:
    """Activities, optionally filtered.

    q        words to find in the activity ID, name or location (all words must match)
    wbs_id   only activities in this WBS node or below it
    status   NOT_STARTED, IN_PROGRESS or COMPLETED
    """
    _project_or_404(db, project_id)
    tree = _tree(db, project_id)
    allowed_wbs = tree.subtree(wbs_id) if wbs_id is not None else None
    words = (q or "").lower().split()

    rows = []
    for a in db.scalars(select(Activity).where(Activity.project_id == project_id)):
        if allowed_wbs is not None and a.wbs_id not in allowed_wbs:
            continue
        if status and a.status != status:
            continue
        location = tree.path(a.wbs_id)
        haystack = f"{a.activity_id} {a.name} {location}".lower()
        if any(w not in haystack for w in words):
            continue
        rows.append(
            {
                "id": a.id,
                "activity_id": a.activity_id,
                "name": a.name,
                "wbs_id": a.wbs_id,
                "location": location,
                "activity_type": a.activity_type,
                "status": a.status,
                "percent_complete": round(a.percent_complete, 1),
                "start": a.start.isoformat() if a.start else None,
                "finish": a.finish.isoformat() if a.finish else None,
            }
        )

    rows.sort(key=lambda r: (r["start"] or "9999", r["activity_id"]))
    return {"total": len(rows), "activities": rows}
