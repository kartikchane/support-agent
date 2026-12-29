"""Shared by the evaluation scripts: patience with free AI limits, and one results file."""
import hashlib
import json
import logging
import os
import re
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx

from app import llm

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results.json"


class PatientAI:
    """Stands in for llm._post while an evaluation runs.

    It leaves a gap between requests, waits when the free limit is reached, and
    keeps every reply in a file. After a stop, the same command continues from there.
    """
    gap = 4.5        # seconds between chat requests, about 13 a minute
    embed_gap = 1.0  # embeddings have a limit of their own, and a higher one

    def __init__(self, name: str):
        self.file = HERE / f".progress_{name}.json"
        self.replies = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        self.post, self.last_call, self.ms = llm._post, 0.0, 0.0
        if self.replies:
            print(f"Continuing. {len(self.replies)} AI replies are kept from last time.")

    def __call__(self, path: str, body: dict, models: list[str], hurry: bool = False) -> dict:
        key = hashlib.sha256(json.dumps([path, body, models], sort_keys=True).encode()).hexdigest()
        if key not in self.replies:
            reply, ms = self._ask(path, body, models)
            self.replies[key] = {"reply": reply, "ms": ms}
            self.file.write_text(json.dumps(self.replies), encoding="utf-8")
        self.ms += self.replies[key]["ms"]
        return self.replies[key]["reply"]

    def _ask(self, path: str, body: dict, models: list[str]) -> tuple[dict, float]:
        for attempt in range(1, 9):
            gap = self.embed_gap if path == "/embeddings" else self.gap
            time.sleep(max(0.0, self.last_call + gap - time.monotonic()))
            self.last_call = started = time.monotonic()
            try:
                reply = self.post(path, body, models, hurry=True)  # one round, no backup model
                return reply, (time.monotonic() - started) * 1000
            except httpx.HTTPError as error:
                if attempt == 8 or not llm.is_busy(error) or llm.is_daily_limit(error):
                    raise
                wait = _asked_to_wait(error) or min(15 * attempt, 60)
                self.gap = min(self.gap * 1.3, 15)
                print(f"\n  The AI's limit is reached or it is busy. Waiting {wait} s, this is normal.")
                time.sleep(wait)
        raise AssertionError("unreachable")


def _asked_to_wait(error: httpx.HTTPError) -> int | None:
    """Google says in its reply how many seconds to wait."""
    text = error.response.text if isinstance(error, httpx.HTTPStatusError) else ""
    match = re.search(r'"retryDelay":\s*"(\d+)', text)
    return min(int(match[1]) + 1, 90) if match else None


def ai_ms() -> float:
    """Time spent by the AI itself so far, without the waiting in between."""
    return llm._post.ms if isinstance(llm._post, PatientAI) else 0.0


def progress(done: int, total: int) -> None:
    if llm.is_configured():
        print(f"\r  Question {done} of {total}", end="\n" if done == total else "", flush=True)


def run_patiently(main: Callable[[], None], name: str) -> None:
    logging.getLogger("uvicorn.error").setLevel(logging.ERROR)
    llm.USE_BACKUP = False  # a score must belong to one model
    llm.HURRY_TIMEOUT = 60
    llm._post = ai = PatientAI(name)
    try:
        main()
    except (httpx.HTTPError, KeyboardInterrupt) as error:
        reason = "You stopped it." if isinstance(error, KeyboardInterrupt) else llm.explain(error)[1]
        raise SystemExit(f"\nStopped: {reason}\nThe {len(ai.replies)} replies so far are kept. "
                         "Run the same command again later to continue.")
    ai.file.unlink(missing_ok=True)


def save(name: str, score: tuple[int, int]) -> None:
    """The staff dashboard reads this file."""
    mode = "llm" if llm.is_configured() else "offline"
    results = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    entry = {"right": score[0], "total": score[1], "date": f"{date.today()}"}
    if mode == "llm":
        entry["model"] = os.environ["LLM_MODEL"]
        if llm.embeddings_configured():
            entry["search"] = os.environ["EMBED_MODEL"]
    results.setdefault(mode, {})[name] = entry
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
