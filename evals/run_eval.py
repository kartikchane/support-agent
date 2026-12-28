"""Measure how good the assistant is.

    python -m evals.run_eval          score the test questions, save results
    python -m evals.run_eval --tune   compare refusal limits on the dev questions

Questions are split in half. Settings are chosen on "dev" and the score is
reported on "test", so the score is not flattered by the tuning.
"""
import argparse
import csv
import statistics
import time
from pathlib import Path

from dotenv import load_dotenv

from app.answer import SupportAssistant
from evals.store import ai_ms, progress, run_patiently, save

HERE = Path(__file__).resolve().parent


def load_questions(split: str) -> list[dict]:
    with open(HERE / "questions.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    return rows[0::2] if split == "dev" else rows[1::2]


def normalise(text: str) -> str:
    return " ".join(text.lower().replace(",", "").split())


def evaluate(assistant: SupportAssistant, rows: list[dict]) -> dict:
    found = correct = refused_ok = answerable = tokens = 0
    times, failures, mode = [], [], "offline"
    for number, row in enumerate(rows, 1):
        progress(number, len(rows))
        start, ai_start = time.perf_counter(), ai_ms()
        answer = assistant.ask(row["question"])
        # In AI mode, count the AI's own time and not the pauses for the free limit.
        times.append((ai_ms() - ai_start) or (time.perf_counter() - start) * 1000)
        tokens += answer.usage.input + answer.usage.output
        mode = answer.mode
        if row["section"]:
            answerable += 1
            top = [h.chunk.id for h in assistant.retriever.search(row["question"])]
            found += row["section"] in top
            ok = not answer.refused and row["fact"] in normalise(answer.text)
            correct += ok
        else:
            ok = answer.refused
            refused_ok += ok
        if not ok:
            failures.append((row["question"], row["section"] or "should refuse", answer.text))
    unanswerable = len(rows) - answerable
    return {
        "mode": mode,
        "n": len(rows),
        "found": (found, answerable),
        "correct": (correct, answerable),
        "refused": (refused_ok, unanswerable),
        "overall": (correct + refused_ok, len(rows)),
        "median_ms": statistics.median(times),
        "tokens": tokens / len(rows),
        "failures": failures,
    }


def pct(pair: tuple[int, int]) -> str:
    return f"{100 * pair[0] / pair[1]:.0f}% ({pair[0]}/{pair[1]})"


def report(r: dict) -> str:
    lines = [
        f"# Results on {r['n']} test questions ({r['mode']} mode)",
        "",
        "| Measure | Score |",
        "|---|---|",
        f"| Overall correct | {pct(r['overall'])} |",
        f"| Right section in top 3 | {pct(r['found'])} |",
        f"| Answerable questions answered correctly | {pct(r['correct'])} |",
        f"| Unanswerable questions refused | {pct(r['refused'])} |",
        f"| Median response time | {r['median_ms']:.1f} ms |",
        f"| Average tokens per question | {r['tokens']:.0f} |",
        "",
        "## Failures",
        "",
    ]
    lines += [f"- **{q}** (expected: {want})  \n  Got: {got}" for q, want, got in r["failures"]]
    return "\n".join(lines) + "\n"


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--tune", action="store_true")
    if parser.parse_args().tune:
        for limit in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
            r = evaluate(SupportAssistant(min_coverage=limit), load_questions("dev"))
            print(f"limit {limit}: overall {pct(r['overall'])}, "
                  f"answered {pct(r['correct'])}, refused {pct(r['refused'])}")
        return
    r = evaluate(SupportAssistant(), load_questions("test"))
    text = report(r)
    (HERE / f"results_{r['mode']}.md").write_text(text, encoding="utf-8")
    save("policy", r["overall"])
    print(text)


if __name__ == "__main__":
    run_patiently(main, "policy")
