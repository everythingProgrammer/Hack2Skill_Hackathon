"""Run matching for a report's extracted items and store the results."""

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..api_schedule import WbsTree
from ..models import Activity, ItemMatch, MatchCandidate, ReportExtraction, WbsNode
from .embeddings import GeminiEmbedder, meaning_scorer
from .scorer import ActivityDoc, match_item


def project_docs(db: Session, project_id: int) -> list[ActivityDoc]:
    tree = WbsTree(list(db.scalars(select(WbsNode).where(WbsNode.project_id == project_id))))
    return [
        ActivityDoc(a.id, a.activity_id, a.name, tree.path(a.wbs_id))
        for a in db.scalars(select(Activity).where(Activity.project_id == project_id))
    ]


def match_extraction(
    db: Session, extraction: ReportExtraction, project_id: int, embedder: Optional[GeminiEmbedder] = None
) -> None:
    if extraction.status != "ok" or not extraction.items:
        return
    docs = project_docs(db, project_id)
    meaning = meaning_scorer(db, embedder) if embedder else None
    for item in extraction.items:
        result = match_item(item.location, item.activity, docs, meaning)
        db.add(
            ItemMatch(
                extracted_item_id=item.id,
                project_id=project_id,
                band=result.band,
                reason=result.reason,
                method=result.method,
                candidates=[
                    MatchCandidate(
                        activity_id=c.activity.id,
                        rank=n + 1,
                        score=c.score,
                        name_score=c.name_score,
                        location_score=c.location_score,
                        meaning_score=c.meaning_score,
                    )
                    for n, c in enumerate(result.candidates)
                ],
            )
        )
    db.commit()
