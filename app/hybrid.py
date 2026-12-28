"""Optional better search: BM25 (matches words) plus embeddings (match meaning).

Used only when EMBED_MODEL is set. The two rankings are joined with
Reciprocal Rank Fusion: a section scores 1 / (60 + rank) in each list.
"""
import math

from app import llm
from app.retriever import Hit, Retriever


def cosine(a: list[float], b: list[float]) -> float:
    size = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b)) / size if size else 0.0


class HybridRetriever(Retriever):
    vectors: list[list[float]] | None = None

    def search(self, question: str, k: int = 3) -> list[Hit]:
        keyword_hits = super().search(question, k=len(self.chunks))
        if self.vectors is None:  # done once, on the first question
            self.vectors = llm.embed([f"{c.title}. {c.text}" for c in self.chunks])
        target = llm.embed([question])[0]
        by_meaning = sorted(zip(self.chunks, self.vectors),
                            key=lambda pair: cosine(target, pair[1]), reverse=True)
        scores: dict[str, float] = {}
        for ranking in ([h.chunk for h in keyword_hits], [c for c, _ in by_meaning]):
            for rank, chunk in enumerate(ranking, 1):
                scores[chunk.id] = scores.get(chunk.id, 0) + 1 / (60 + rank)
        coverage = {h.chunk.id: h.coverage for h in keyword_hits}
        best = sorted(self.chunks, key=lambda c: scores[c.id], reverse=True)[:k]
        return [Hit(c, scores[c.id], coverage.get(c.id, 0.0)) for c in best]
