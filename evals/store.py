"""Shared by the evaluation scripts: patience with the AI provider, and one results file."""
import json
import os
from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx

from app import llm

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results.json"


def run_patiently(main: Callable[[], None]) -> None:
    """Free AI plans allow few requests a minute, so wait longer before giving up."""
    llm.RETRY_WAITS = (15, 30, 60)
    llm.PATIENCE = 600
    llm.TIMEOUT = llm.HURRY_TIMEOUT = 60
    llm.USE_BACKUP = False
    try:
        main()
    except httpx.HTTPError as error:
        raise SystemExit(f"Stopped, nothing was saved. The AI provider refused. {llm.explain(error)[1]}")


def save(name: str, score: tuple[int, int]) -> None:
    """The staff dashboard reads this file."""
    mode = "llm" if llm.is_configured() else "offline"
    results = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    entry = {"right": score[0], "total": score[1], "date": f"{date.today()}"}
    if mode == "llm":
        entry["model"] = os.environ["LLM_MODEL"]
    results.setdefault(mode, {})[name] = entry
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
