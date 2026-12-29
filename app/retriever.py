"""Step 1 of RAG: find the policy sections that best match a question.

Uses BM25, a classic keyword-ranking formula, written by hand so that every
line can be explained. Embeddings can be added later and compared against it.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

POLICY_DIR = Path(__file__).resolve().parent.parent / "data" / "policies"

STOPWORDS = set(
    "a an and any are as at be been before by can could did do does for from get "
    "give had has have how i if in into is it its long many may me much my of on "
    "or our should so take that the their them there they this to us was we what "
    "when where which who will with would you your".split()
)


@dataclass(frozen=True)
class Chunk:
    id: str       # for example "refunds#refund-time"
    title: str
    text: str


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float     # BM25 score: higher is a better match
    coverage: float  # 0 to 1: how much of the question this section contains


def stem(word: str) -> str:
    """Very small stemmer, so 'returned' and 'returns' both become 'return'."""
    for ending in ("ing", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            word = word[: -len(ending)]
            break
    # 'cancelling' leaves 'cancell', so a doubled last letter becomes single.
    if len(word) > 3 and word[-1] == word[-2]:
        word = word[:-1]
    return word.rstrip("e") if len(word) > 3 else word


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [stem(w) for w in words if w not in STOPWORDS]


def load_chunks(folder: Path = POLICY_DIR) -> list[Chunk]:
    """Split each policy file at its '## ' headings: one section, one chunk."""
    chunks = []
    for path in sorted(folder.glob("*.md")):
        for part in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
            title, _, body = part.partition("\n")
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            chunks.append(Chunk(f"{path.stem}#{slug}", title.strip(), " ".join(body.split())))
    if not chunks:
        raise ValueError(f"No policy sections found in {folder}")
    return chunks


class Retriever:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        # The title is counted twice because it says what the section is about.
        self.counts = [Counter(tokenize(f"{c.title} {c.title} {c.text}")) for c in chunks]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.avg_length = sum(self.lengths) / len(self.lengths)
        self.doc_freq = Counter(word for c in self.counts for word in c)

    def idf(self, word: str) -> float:
        """Rare words get a high weight, common words a low one."""
        n = self.doc_freq[word]
        return math.log(1 + (len(self.chunks) - n + 0.5) / (n + 0.5))

    def search(self, question: str, k: int = 3, meaning: str = "") -> list[Hit]:
        """`meaning` is used only by HybridRetriever."""
        words = set(tokenize(question))
        total = sum(self.idf(w) for w in words)
        hits = []
        for chunk, counts, length in zip(self.chunks, self.counts, self.lengths):
            score = matched = 0.0
            for word in words:
                tf = counts[word]
                if tf:
                    norm = self.k1 * (1 - self.b + self.b * length / self.avg_length)
                    score += self.idf(word) * tf * (self.k1 + 1) / (tf + norm)
                    matched += self.idf(word)
            if score:
                hits.append(Hit(chunk, score, matched / total))
        return sorted(hits, key=lambda h: h.score, reverse=True)[:k]
