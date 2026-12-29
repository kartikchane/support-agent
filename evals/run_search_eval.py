"""Which search finds the right policy: by words, by meaning, or both?

    python -m evals.run_search_eval          compare on the dev questions, to choose
    python -m evals.run_search_eval --test   measure on the test questions, to report

Needs EMBED_MODEL in .env. It uses no chat model, so it is quick and saves the free limit.
"""
import argparse
import csv
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
CHOICES = {"Words only (BM25)": ("words",), "Meaning only (embeddings)": ("meaning",),
           "Both together": ("words", "meaning")}


def load(name: str, part: int) -> list[dict]:
    with open(HERE / name, encoding="utf-8", newline="") as file:
        return [row for row in list(csv.DictReader(file))[part::2] if row["section"]]


def main():
    load_dotenv()
    from app import language, llm
    from app.hybrid import HybridRetriever
    from app.retriever import load_chunks

    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    part = 1 if parser.parse_args().test else 0
    if not llm.embeddings_configured():
        raise SystemExit("Add EMBED_MODEL to .env first, together with the LLM settings.")

    search = HybridRetriever(load_chunks())
    search.load_vectors()
    lines = [f"# Search results on the {'test' if part else 'dev'} questions", "",
             "| Questions | Search | Right section first | Right section in top 3 |", "|---|---|---|---|"]
    missed = []
    for title, name in (("English", "questions.csv"), ("Hindi and Hinglish", "questions_hi.csv")):
        rows = load(name, part)
        targets = llm.embed([row["question"] for row in rows])
        for label, use in CHOICES.items():
            search.use = use
            first = top = 0
            for row, target in zip(rows, targets):
                found = [h.chunk.id for h in search.combine(language.search_words(row["question"]), target)]
                first += found[:1] == [row["section"]]
                top += row["section"] in found
                if use == HybridRetriever.use and row["section"] not in found:
                    missed.append(f"- {row['question']} (expected: {row['section']}, found: {', '.join(found)})")
            show = lambda n: f"{100 * n / len(rows):.0f}% ({n}/{len(rows)})"
            lines.append(f"| {title} | {label} | {show(first)} | {show(top)} |")
    text = "\n".join([*lines, "", "## Missed by the search that the app uses", "", *(missed or ["None."])]) + "\n"
    (HERE / f"search_results_{'test' if part else 'dev'}.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    from evals.store import run_patiently
    run_patiently(main, "search")
