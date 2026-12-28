"""Numbers for the staff dashboard."""
import json
import math
import os
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import db

IST = timezone(timedelta(hours=5, minutes=30))
EVAL_FILE = Path(__file__).resolve().parent.parent / "evals" / "results.json"


def _price(name: str) -> float | None:
    """US dollars per 1 million tokens, from .env."""
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return None


def _cost(rows: list[dict]) -> float | None:
    price_in, price_out = _price("LLM_PRICE_INPUT"), _price("LLM_PRICE_OUTPUT")
    if price_in is None or price_out is None:
        return None
    return sum(r["input_tokens"] * price_in + r["output_tokens"] * price_out for r in rows) / 1_000_000


def _percentile(values: list[int], share: float) -> int:
    """The value that `share` of all replies are at or below."""
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * share) - 1]


def _evals() -> dict:
    try:
        return json.loads(EVAL_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def summary(days: int = 14) -> dict:
    today = db.now().astimezone(IST).date()
    first = today - timedelta(days=days - 1)
    start = datetime(first.year, first.month, first.day, tzinfo=IST).astimezone(timezone.utc)
    with db.connect() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM chats WHERE at >= ?", (start.isoformat(),))]
        refunds = {r["status"]: r["n"] for r in con.execute(
            "SELECT status, COUNT(*) AS n FROM refunds GROUP BY status")}
    per_day = Counter(datetime.fromisoformat(r["at"]).astimezone(IST).date() for r in rows)
    outcomes = Counter(r["outcome"] for r in rows)
    times = [r["ms"] for r in rows if r["outcome"] != "error"]
    return {
        "days": days,
        "messages": len(rows),
        "answered": outcomes["answered"],
        "refused": outcomes["refused"],
        "errors": outcomes["error"],
        "median_ms": round(statistics.median(times)) if times else None,
        "p95_ms": _percentile(times, 0.95) if times else None,
        "tokens": sum(r["input_tokens"] + r["output_tokens"] for r in rows),
        "cost_usd": _cost(rows),
        "per_day": [{"day": f"{first + timedelta(days=i):%d %b}", "count": per_day[first + timedelta(days=i)]}
                    for i in range(days)],
        "languages": dict(Counter(r["lang"] for r in rows).most_common()),
        "tools": dict(Counter(t for r in rows for t in r["tools"].split(",") if t).most_common()),
        "refunds": refunds,
        "evals": _evals(),
    }
