"""Score the Hindi and Hinglish questions.

    python -m evals.run_hindi_eval          score the test half, save results
    python -m evals.run_hindi_eval --dev    look at the dev half while improving,
                                            with every reply, in .dev_replies.md

The policies are in English and the answers may not be, so this cannot compare
sentences. An answer is right when it names the correct policy section and
contains the key number, for example 2 for "2 business days". A number is
needed only when the question asks for one ("how many days", "how much").
"""
import argparse
import csv
import os
import re
import tempfile
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent


def is_right(row: dict, answer) -> bool:
    from app.language import DIGITS
    if not row["section"]:
        return answer.refused
    numbers = re.findall(r"\d+", answer.text.translate(DIGITS).replace(",", ""))
    named = row["section"] in [source["id"] for source in answer.sources]
    return named and (not row["number"] or row["number"] in numbers)


def named(answer) -> str:
    return ", ".join(s["id"] for s in answer.sources) or ("said I don't know" if answer.refused else "none")


def main():
    load_dotenv()
    from app import db, language, llm
    from app.agent import Agent
    from evals.store import progress, save

    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", action="store_true")
    dev = parser.parse_args().dev
    with open(HERE / "questions_hi.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))[0 if dev else 1::2]

    score = {"hinglish": [0, 0], "hi": [0, 0]}
    failures, replies, same_language = [], [], 0
    agent = Agent()
    with tempfile.TemporaryDirectory() as folder:
        os.environ["DB_PATH"] = str(Path(folder) / "eval.db")
        db.init()
        for number, row in enumerate(rows, 1):
            progress(number, len(rows))
            answer = agent.reply(row["question"])
            right = is_right(row, answer)
            score[row["language"]][0] += right
            score[row["language"]][1] += 1
            same_language += language.detect(answer.text) == row["language"]
            if not right:
                failures.append(f"- **{row['question']}** (expected: {row['section'] or 'should refuse'})  \n"
                                f"  Source: {named(answer)}  \n  Reply: {answer.text}")
            used = " > ".join(s["tool"] or s["title"] for s in answer.steps)
            replies.append(f"{'ok ' if right else 'BAD'} {row['question']}\n    expected: {row['section'] or 'refuse'} "
                           f"{row['number']}\n    source: {named(answer)}\n    steps: {used}\n    reply: {answer.text}\n")

    total = (score["hinglish"][0] + score["hi"][0], len(rows))
    mode = "llm" if llm.is_configured() else "offline"
    show = lambda pair: f"{100 * pair[0] / pair[1]:.0f}% ({pair[0]}/{pair[1]})"
    lines = [f"# Hindi and Hinglish results on {len(rows)} {'dev' if dev else 'test'} questions ({mode} mode)", "",
             "| Measure | Score |", "|---|---|",
             f"| Overall correct | {show(total)} |",
             f"| Hinglish | {show(score['hinglish'])} |",
             f"| Hindi | {show(score['hi'])} |"]
    if mode == "llm":
        lines.append(f"| Replied in the customer's language | {show((same_language, len(rows)))} |")
    text = "\n".join([*lines, "", "## Failures", "", *(failures or ["None."])]) + "\n"
    print(text)
    if dev:
        (HERE / ".dev_replies.md").write_text("\n".join(replies), encoding="utf-8")
    else:
        (HERE / f"hindi_results_{mode}.md").write_text(text, encoding="utf-8")
        save("hindi", total)


if __name__ == "__main__":
    from evals.store import run_patiently
    run_patiently(main, "hindi")
