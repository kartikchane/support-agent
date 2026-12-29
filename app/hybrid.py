"""Better search: embeddings (match meaning), with BM25 (matches words) as the backup.

Used only when EMBED_MODEL is set. Three choices were compared on the dev
questions with evals/run_search_eval.py, and meaning alone was the best. Joining
both is still possible, with Reciprocal Rank Fusion: a section scores
1 / (60 + rank) in each list.
"""
import hashlib
import json
import logging
import math
import os
from pathlib import Path

import httpx

from app import llm
from app.retriever import Hit, Retriever

log = logging.getLogger("uvicorn.error")
SAVED = Path(__file__).resolve().parent.parent / "data" / ".vectors.json"


def cosine(a: list[float], b: list[float]) -> float:
    size = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b)) / size if size else 0.0


class HybridRetriever(Retriever):
    use = ("meaning",)  # or ("words", "meaning") to join both
    vectors: list[list[float]] | None = None

    def load_vectors(self) -> None:
        """Embed the policies once, and keep the result until a policy or the model changes."""
        texts = [f"{c.title}. {c.text}" for c in self.chunks]
        key = hashlib.sha256(json.dumps([os.environ["EMBED_MODEL"], texts]).encode()).hexdigest()
        try:
            saved = json.loads(SAVED.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if saved.get("key") != key:
            saved = {"key": key, "vectors": llm.embed(texts)}
            try:
                SAVED.write_text(json.dumps(saved), encoding="utf-8")
            except OSError:
                pass  # a read-only disk only means embedding again at the next start
        self.vectors = saved["vectors"]

    def search(self, question: str, k: int = 3, meaning: str = "") -> list[Hit]:
        """`question` holds the words to match; `meaning` is the full sentence, in any language."""
        try:
            if self.vectors is None:
                self.load_vectors()
            target = llm.embed([meaning or question], hurry=True)[0]
        except httpx.HTTPError as error:
            if not llm.USE_BACKUP:  # an evaluation must not mix two kinds of search
                raise
            log.warning("Search by meaning failed, using words only. %s", llm.explain(error)[1])
            return super().search(question, k)
        return self.combine(question, target, k)

    def combine(self, question: str, target: list[float], k: int = 3) -> list[Hit]:
        by_words = super().search(question, k=len(self.chunks))
        rankings = []
        if "words" in self.use:
            rankings.append([hit.chunk for hit in by_words])
        if "meaning" in self.use:
            pairs = sorted(zip(self.chunks, self.vectors), key=lambda p: cosine(target, p[1]), reverse=True)
            rankings.append([chunk for chunk, _ in pairs])
        scores: dict[str, float] = {}
        for ranking in rankings:
            for rank, chunk in enumerate(ranking, 1):
                scores[chunk.id] = scores.get(chunk.id, 0) + 1 / (60 + rank)
        coverage = {hit.chunk.id: hit.coverage for hit in by_words}
        best = sorted((c for c in self.chunks if c.id in scores), key=lambda c: scores[c.id], reverse=True)
        return [Hit(c, scores[c.id], coverage.get(c.id, 0.0)) for c in best[:k]]
