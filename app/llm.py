"""Calls any AI provider that offers OpenAI-compatible endpoints."""
import logging
import os
import time
from dataclasses import dataclass

import httpx

# What can go wrong when calling the AI: network, provider, or an unexpected reply.
ERRORS = (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError)

# Seconds to wait between rounds when every model is busy.
# The evaluation scripts replace these with longer times.
RETRY_WAITS: tuple[int, ...] = (2, 4)
PATIENCE = 20          # start no new round after this many seconds
TIMEOUT = 15           # seconds to wait for one reply
HURRY_TIMEOUT = 6      # the same, when a fixed reply is ready to use instead
REST = 60              # seconds to leave a busy model alone before trying it again
USE_BACKUP = True      # the evaluation scripts turn this off, so a score belongs to one model

log = logging.getLogger("uvicorn.error")
_busy_until: dict[str, float] = {}


@dataclass(frozen=True)
class Usage:
    """Tokens sent to the AI (input) and written by it (output)."""
    input: int = 0
    output: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.input + other.input, self.output + other.output)


def is_configured() -> bool:
    return all(os.getenv(k) for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"))


def embeddings_configured() -> bool:
    return is_configured() and bool(os.getenv("EMBED_MODEL"))


def is_busy(error: Exception) -> bool:
    """Problems that may go away by waiting or by using another model."""
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in (429, 500, 502, 503, 504)
    return isinstance(error, httpx.TimeoutException)


def is_daily_limit(error: Exception) -> bool:
    """Waiting a minute does not help when the whole day's limit is used up."""
    return isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 429 \
        and "PerDay" in error.response.text


def _post(path: str, body: dict, models: list[str], hurry: bool = False) -> dict:
    """Try each model in turn. If all are busy, wait a little and go round again.

    `hurry` means only one short round, because the caller has another way to answer.
    """
    started = time.monotonic()
    for wait in (None,) if hurry else (*RETRY_WAITS, None):
        # A model that was just busy goes last.
        for model in sorted(models, key=lambda name: _busy_until.get(name, 0) > time.monotonic()):
            try:
                response = httpx.post(
                    os.environ["LLM_BASE_URL"].rstrip("/") + path,
                    headers={"Authorization": f"Bearer {os.environ['LLM_API_KEY']}"},
                    json={**body, "model": model},
                    timeout=HURRY_TIMEOUT if hurry else TIMEOUT,
                )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPError as error:
                if not is_busy(error):
                    raise
                problem = error
                _busy_until[model] = time.monotonic() + REST
                log.warning("%s is busy: %s", model, explain(error)[1])
        if wait is None or time.monotonic() - started > PATIENCE:
            raise problem
        time.sleep(wait)


def _chat_models() -> list[str]:
    backup = os.getenv("LLM_BACKUP_MODEL") if USE_BACKUP else None
    return [os.environ["LLM_MODEL"], *([backup] if backup else [])]


def explain(error: Exception) -> tuple[str, str]:
    """Return (message for the customer, hint for the developer)."""
    code = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
    if is_daily_limit(error):
        return ("The AI has reached its limit for today. Please try again tomorrow.",
                "429: today's free limit for this model is used up. Google resets it at midnight Pacific time")
    if code == 429:
        return ("The AI has reached its usage limit. Please wait a minute and try again.",
                "429: too many requests in a short time, wait a minute")
    if is_busy(error):
        return ("The AI is busy right now. Please wait a minute and try again.",
                f"{code or 'No reply in time'}: the provider is overloaded, your key is fine")
    hints = {400: "400: check LLM_API_KEY and LLM_MODEL", 401: "401: check LLM_API_KEY",
             403: "403: this key is not allowed", 404: "404: check LLM_MODEL and LLM_BASE_URL"}
    return ("The AI service is not responding. Please try again.",
            hints.get(code, f"{type(error).__name__} {code or ''}".strip()))


def complete(messages: list[dict], tools: list[dict] | None = None,
             hurry: bool = False) -> tuple[dict, Usage]:
    """Return the AI's message (text or tool calls) and the tokens used."""
    body = {"messages": messages}
    if tools:
        body["tools"] = tools
    data = _post("/chat/completions", body, _chat_models(), hurry)
    used = data.get("usage") or {}
    sent = used.get("prompt_tokens") or 0
    # Everything after the prompt is billed as output, including hidden "thinking".
    written = max((used.get("total_tokens") or 0) - sent, used.get("completion_tokens") or 0)
    return data["choices"][0]["message"], Usage(sent, written)


def chat(system: str, user: str) -> tuple[str, Usage]:
    message, usage = complete([
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ])
    return (message.get("content") or "").strip(), usage


def embed(texts: list[str], hurry: bool = False) -> list[list[float]]:
    """Turn texts into vectors, where similar meanings are close together."""
    vectors = []
    for start in range(0, len(texts), 50):
        batch = texts[start:start + 50]
        data = _post("/embeddings", {"input": batch}, [os.environ["EMBED_MODEL"]], hurry)["data"]
        if len(data) != len(batch):
            raise ValueError("EMBED_MODEL must return one vector for each text. Try gemini-embedding-001.")
        vectors += [row["embedding"] for row in sorted(data, key=lambda row: row.get("index") or 0)]
    return vectors
