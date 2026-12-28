import csv

import httpx
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.answer import SupportAssistant
from app.main import app
from app.retriever import Retriever, load_chunks, tokenize
from evals import store
from evals.run_eval import HERE, normalise

client = TestClient(app)


@pytest.fixture
def fake_llm(monkeypatch):
    """Pretend an LLM is connected and choose what it replies."""
    def use(reply):
        monkeypatch.setattr(llm, "is_configured", lambda: True)
        monkeypatch.setattr(llm, "chat", lambda system, user: (reply, llm.Usage(30, 12)))
    return use


def test_word_forms_match():
    assert tokenize("returned") == tokenize("returns") == tokenize("returning")


def test_finds_right_section():
    top = Retriever(load_chunks()).search("How long does a UPI refund take?")[0]
    assert top.chunk.id == "refunds#refund-time"


def test_every_eval_fact_is_in_its_section():
    sections = {c.id: normalise(c.text) for c in load_chunks()}
    with open(HERE / "questions.csv", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["section"]:
                assert row["fact"] in sections[row["section"]], row["question"]


def test_refuses_unrelated_question():
    answer = SupportAssistant().ask("What is the capital of France?")
    assert answer.refused and not answer.sources


def test_llm_answer_keeps_only_cited_sources(fake_llm):
    fake_llm("It takes 2 business days [1].")
    answer = SupportAssistant().ask("How long does a UPI refund take?")
    assert not answer.refused
    assert [s["id"] for s in answer.sources] == ["refunds#refund-time"]
    assert answer.usage == llm.Usage(30, 12)


@pytest.mark.parametrize("reply", ["NOT_FOUND", "It takes 2 days.", "It takes 2 days [9]."])
def test_llm_answer_without_real_source_is_refused(fake_llm, reply):
    fake_llm(reply)
    assert SupportAssistant().ask("How long does a UPI refund take?").refused


def test_api_answers():
    response = client.post("/chat", json={"message": "Can I return earphones?"})
    assert response.status_code == 200
    assert "cannot be returned" in response.json()["text"]


def test_api_rejects_bad_input():
    assert client.post("/chat", json={"message": ""}).status_code == 422
    assert client.post("/chat", json={"message": "a" * 501}).status_code == 422


def test_api_hides_llm_error_details(fake_llm, monkeypatch):
    fake_llm("")
    def fail(messages, tools=None, hurry=False):
        raise httpx.ConnectError("secret detail")
    monkeypatch.setattr(llm, "complete", fail)
    response = client.post("/chat", json={"message": "Can I return earphones?"})
    assert response.status_code == 502
    assert "secret" not in response.text


def test_home_page_loads():
    assert "Nimbu Store" in client.get("/").text


def test_llm_request_and_reply_format(monkeypatch):
    sent = {}

    def post(url, headers, json, timeout):
        sent.update(url=url, body=json)
        reply = {"choices": [{"message": {"content": " hi "}}], "usage": {"prompt_tokens": 4, "completion_tokens": 1, "total_tokens": 7}}
        return httpx.Response(200, json=reply, request=httpx.Request("POST", url))

    monkeypatch.setenv("LLM_BASE_URL", "https://ai.example/v1/")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    monkeypatch.setattr(httpx, "post", post)
    assert llm.chat("rules", "hello") == ("hi", llm.Usage(4, 3))  # hidden thinking counts as output
    assert sent["url"] == "https://ai.example/v1/chat/completions"
    assert [m["role"] for m in sent["body"]["messages"]] == ["system", "user"]


def test_busy_ai_is_tried_again_then_reported(monkeypatch):
    calls = []

    def post(url, headers, json, timeout):
        calls.append(url)
        return httpx.Response(429, request=httpx.Request("POST", url))

    for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.setenv(key, "https://ai.example")
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(llm, "RETRY_WAITS", (0,))
    monkeypatch.setattr(llm, "_busy_until", {})
    response = client.post("/chat", json={"message": "Can I return earphones?"})
    assert len(calls) == 2
    assert response.status_code == 502 and "usage limit" in response.json()["detail"]


@pytest.mark.parametrize("problem", [503, "timeout"])
def test_backup_model_is_used_when_the_first_is_busy(monkeypatch, problem):
    asked = []

    def post(url, headers, json, timeout):
        asked.append(json["model"])
        request = httpx.Request("POST", url)
        if json["model"] == "first":
            if problem == "timeout":
                raise httpx.ReadTimeout("slow", request=request)
            return httpx.Response(problem, request=request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]}, request=request)

    for key, value in {"LLM_BASE_URL": "https://ai.example", "LLM_API_KEY": "k",
                       "LLM_MODEL": "first", "LLM_BACKUP_MODEL": "second"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(llm, "_busy_until", {})
    assert llm.chat("rules", "one")[0] == "hi"
    assert llm.chat("rules", "two")[0] == "hi"
    assert asked == ["first", "second", "second"]  # the busy model is left alone for a while


def test_hurry_means_one_short_round(monkeypatch):
    waits = []

    def post(url, headers, json, timeout):
        waits.append(timeout)
        raise httpx.ReadTimeout("slow", request=httpx.Request("POST", url))

    for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.setenv(key, "https://ai.example")
    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(httpx.ReadTimeout):
        llm.complete([], hurry=True)
    assert waits == [llm.HURRY_TIMEOUT]


def test_wrong_key_does_not_try_the_backup(monkeypatch):
    asked = []

    def post(url, headers, json, timeout):
        asked.append(json["model"])
        return httpx.Response(401, request=httpx.Request("POST", url))

    for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "LLM_BACKUP_MODEL"):
        monkeypatch.setenv(key, "https://ai.example")
    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(httpx.HTTPStatusError) as caught:
        llm.chat("rules", "hello")
    assert len(asked) == 1 and "LLM_API_KEY" in llm.explain(caught.value)[1]


def test_sources_are_numbered_in_the_order_shown(fake_llm):
    fake_llm("First [3]. Second [1].")
    answer = SupportAssistant().ask("How long does a UPI refund take?")
    assert answer.text == "First [2]. Second [1]." and len(answer.sources) == 2


def test_evaluation_waits_for_the_limit_and_continues_after_a_stop(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "HERE", tmp_path)
    monkeypatch.setattr(store.time, "sleep", lambda seconds: slept.append(seconds))
    request, slept, script = httpx.Request("POST", "https://ai.example"), [], []

    def post(path, body, models, hurry):
        problem = script.pop(0)
        if problem:
            raise httpx.HTTPStatusError("429", request=request, response=httpx.Response(429, text=problem, request=request))
        return {"answer": body["n"]}

    monkeypatch.setattr(llm, "_post", post)
    script[:] = ['{"quotaId": "PerMinute", "retryDelay": "34s"}', "", '{"quotaId": "PerDay"}']
    ai = store.PatientAI("test")
    assert ai("/chat", {"n": 1}, ["m"]) == {"answer": 1} and 35 in slept
    with pytest.raises(httpx.HTTPStatusError) as caught:
        ai("/chat", {"n": 2}, ["m"])
    assert "today" in llm.explain(caught.value)[1]

    again = store.PatientAI("test")
    assert again("/chat", {"n": 1}, ["m"]) == {"answer": 1}  # kept, so nothing is asked again
    assert not script
