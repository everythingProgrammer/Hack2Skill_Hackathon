"""Optional "meaning" score from Gemini embeddings (through Vertex AI or an API key).

Activity embeddings are cached in the database, so each activity is sent once.
If embeddings fail for any reason, matching carries on with RapidFuzz only.
"""

import logging
import math
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import (
    gemini_http_options,
    EMBEDDING_MODEL,
    GEMINI_API_KEY,
    GOOGLE_CLOUD_LOCATION,
    GOOGLE_CLOUD_PROJECT,
    MATCH_USE_EMBEDDINGS,
    USE_VERTEX_AI,
)
from ..models import ActivityEmbedding
from .scorer import ActivityDoc

log = logging.getLogger(__name__)

# Cosine similarity of related construction phrases sits roughly between 0.55 and 0.95.
# Map that range onto 0-100 so it sits on the same scale as the other scores.
COS_LOW, COS_HIGH = 0.55, 0.95


def to_score(cos: float) -> float:
    return max(0.0, min(100.0, 100 * (cos - COS_LOW) / (COS_HIGH - COS_LOW)))


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class GeminiEmbedder:
    def __init__(self, model: str = EMBEDDING_MODEL):
        from google import genai

        if USE_VERTEX_AI:
            self.client = genai.Client(vertexai=True, project=GOOGLE_CLOUD_PROJECT, location=GOOGLE_CLOUD_LOCATION, http_options=gemini_http_options())
        else:
            self.client = genai.Client(api_key=GEMINI_API_KEY, http_options=gemini_http_options())
        self.model = model
        self.last_error: Optional[str] = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types

        config = types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY", output_dimensionality=768)
        try:
            res = self.client.models.embed_content(model=self.model, contents=texts, config=config)
            return [e.values for e in res.embeddings]
        except Exception:
            if len(texts) == 1:
                raise
            # Some models take one text per call.
            out = []
            for t in texts:
                res = self.client.models.embed_content(model=self.model, contents=t, config=config)
                out.append(res.embeddings[0].values)
            return out


def meaning_scorer(db: Session, embedder: "GeminiEmbedder"):
    """Returns a function the scorer calls: (query, activities) -> meaning scores, or None on failure."""

    def score(query: str, docs: list[ActivityDoc]) -> Optional[list[float]]:
        try:
            cached = {
                e.activity_id: e.vector
                for e in db.scalars(
                    select(ActivityEmbedding).where(
                        ActivityEmbedding.activity_id.in_([d.id for d in docs]),
                        ActivityEmbedding.model == embedder.model,
                    )
                )
            }
            todo = [d for d in docs if d.id not in cached]
            if todo:
                for d, vec in zip(todo, embedder.embed([d.text for d in todo])):
                    cached[d.id] = vec
                    db.add(ActivityEmbedding(activity_id=d.id, model=embedder.model, text=d.text, vector=vec))
                db.commit()
            q = embedder.embed([query])[0]
            embedder.last_error = None
            return [to_score(cosine(q, cached[d.id])) for d in docs]
        except Exception as exc:  # never let embeddings break matching
            db.rollback()
            embedder.last_error = str(exc)[:300]
            log.warning("Embeddings unavailable, using RapidFuzz only: %s", exc)
            return None

    return score


_default: Optional[GeminiEmbedder] = None


def get_embedder() -> Optional[GeminiEmbedder]:
    """FastAPI dependency. None means RapidFuzz only. Tests replace it."""
    global _default
    if not MATCH_USE_EMBEDDINGS or not (USE_VERTEX_AI or GEMINI_API_KEY):
        return None
    if _default is None:
        try:
            _default = GeminiEmbedder()
        except Exception as exc:
            log.warning("Could not set up embeddings: %s", exc)
            return None
    return _default
