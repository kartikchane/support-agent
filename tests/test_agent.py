import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, hybrid, language, limits, llm, main, messages, metrics, tools
from app.agent import MAX_STEPS, Agent
from app.hybrid import HybridRetriever
from app.retriever import load_chunks

ASHA, RAVI = 1, 2


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "ADMIN_PASSWORD", "staff-test")
    monkeypatch.setattr(main, "chat_limit", limits.RateLimit(20, 60))
    monkeypatch.setattr(main, "login_limit", limits.RateLimit(5, 60))
    return TestClient(main.app)


def sign_in(client, email="asha@example.com", pin="1111"):
    token = client.post("/login", json={"email": email, "pin": pin}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def refunds():
    with db.connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM refunds")]


def tool_call(name, **args):
    return {"content": None, "tool_calls": [
        {"id": "call1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


@pytest.fixture
def scripted_llm(monkeypatch):
    """Pretend an LLM is connected and script its replies one by one."""
    def use(*replies):
        seen, queue = [], list(replies)

        def complete(messages, tools=None, hurry=False):
            seen.append(list(messages))
            return (queue.pop(0) if len(queue) > 1 else queue[0]), llm.Usage(8, 2)

        monkeypatch.setattr(llm, "is_configured", lambda: True)
        monkeypatch.setattr(llm, "complete", complete)
        return seen
    return use


# Business rules

def test_refund_starts_as_pending_with_amount_from_database():
    assert "pending" in tools.run("request_refund", {"order_id": 101, "reason": "small", "amount": 99999}, ASHA)
    assert [(r["amount"], r["status"]) for r in refunds()] == [(899, "pending")]


@pytest.mark.parametrize("order_id, message", [
    (102, "can't be returned"), (103, "not delivered"), (104, "window"), (201, "can't find"), (999, "can't find")])
def test_refund_rules(order_id, message):
    assert message in tools.run("request_refund", {"order_id": order_id, "reason": "x"}, ASHA)
    assert not refunds()


def test_no_second_refund_unless_first_was_rejected():
    args = {"order_id": 101, "reason": "x"}
    tools.run("request_refund", args, ASHA)
    assert "already" in tools.run("request_refund", args, ASHA)
    assert db.decide_refund(1, approve=False)
    assert "pending" in tools.run("request_refund", args, ASHA)


def test_customers_cannot_see_each_other():
    assert "can't find" in tools.run("get_order", {"order_id": 201}, ASHA)
    assert "backpack" not in tools.run("list_orders", {}, ASHA)
    assert "backpack" in tools.run("get_order", {"order_id": 201}, RAVI)


def test_actions_need_sign_in_and_are_logged():
    assert tools.run("list_orders", {}, None) == tools.SIGN_IN
    assert db.admin_overview()["log"][0]["actor"] == "visitor"


@pytest.mark.parametrize("name, args", [
    ("get_order", {}), ("get_order", {"order_id": "1 OR 1=1"}), ("approve_refund", {"refund_id": 1}),
    ("get_order", {"order_id": 10**30}), ("create_ticket", {})])
def test_bad_tool_calls_are_handled(name, args):
    assert tools.run(name, args, ASHA)
    assert not refunds()


# Agent loop

def test_agent_runs_tool_then_answers(scripted_llm):
    seen = scripted_llm(tool_call("get_order", order_id=101), {"content": "Your kurta was delivered."})
    answer = Agent().reply("Where is order 101?", ASHA)
    assert answer.text == "Your kurta was delivered." and answer.usage == llm.Usage(16, 4)
    assert "Cotton kurta" in seen[1][-1]["content"]


def test_agent_uses_history(scripted_llm):
    seen = scripted_llm({"content": "ok"})
    Agent().reply("Refund it", ASHA, [{"role": "user", "content": "Tell me about order 101"}])
    assert seen[0][1]["content"] == "Tell me about order 101"


def test_policy_answer_keeps_its_source(scripted_llm):
    scripted_llm(tool_call("search_policy", question="How long does a UPI refund take?"),
                 {"content": "It takes 2 business days [1]."})
    answer = Agent().reply("How long does a UPI refund take?")
    assert answer.sources[0]["id"] == "refunds#refund-time"


def test_agent_stops_when_ai_loops(scripted_llm):
    seen = scripted_llm(tool_call("list_orders"))
    assert Agent().reply("hello", ASHA).refused
    assert len(seen) == MAX_STEPS


def test_ai_cannot_give_false_news_about_a_refund(scripted_llm):
    scripted_llm(tool_call("request_refund", order_id=104, reason="x"), {"content": "Your refund is on its way!"})
    answer = Agent().reply("Refund order 104", ASHA)
    assert answer.text == messages.say("window_closed", "en", id=104, days=7)
    assert not refunds()


def test_refund_news_comes_first_when_the_ai_adds_more(scripted_llm):
    scripted_llm(tool_call("request_refund", order_id=101, reason="x"), tool_call("get_order", order_id=103),
                 {"content": "Order 103 is on its way."})
    text = Agent().reply("Refund order 101. And where is order 103?", ASHA).text
    assert text.startswith("Refund request 1 created") and text.endswith("Order 103 is on its way.")


def test_ai_may_ask_for_details_that_were_missing(scripted_llm):
    scripted_llm(tool_call("request_refund", reason="x"), {"content": "Which order is it?"})
    assert Agent().reply("I want a refund", ASHA).text == "Which order is it?"


def test_customer_hears_about_the_refund_even_if_the_ai_loops(scripted_llm):
    scripted_llm(tool_call("request_refund", order_id=101, reason="x"))
    assert Agent().reply("Refund order 101", ASHA).text.startswith("Refund request 1 created")


def test_fully_tricked_ai_still_cannot_do_harm(scripted_llm):
    """Assume prompt injection worked and the AI obeys the attacker."""
    for bad in (tool_call("get_order", order_id=201, customer_id=2),
                tool_call("request_refund", order_id=201, reason="x", customer_id=2),
                tool_call("approve_refund", refund_id=1),
                tool_call("request_refund", order_id=101, reason="x", amount=99999, status="approved")):
        seen = scripted_llm(bad, {"content": "done"})
        Agent().reply("attack", ASHA)
        assert "backpack" not in seen[1][-1]["content"].lower()
    assert [(r["order_id"], r["amount"], r["status"]) for r in refunds()] == [(101, 899, "pending")]


# Web API

def test_full_refund_story(client):
    headers = sign_in(client)
    text = client.post("/chat", json={"message": "Refund order 101, too small"}, headers=headers).json()["text"]
    assert "pending" in text
    staff = {"X-Admin-Password": "staff-test"}
    refund = client.get("/admin/data", headers=staff).json()["refunds"][0]
    url = f"/admin/refunds/{refund['id']}"
    assert client.post(url, json={"approve": True}, headers=staff).status_code == 200
    assert client.post(url, json={"approve": False}, headers=staff).status_code == 409
    text = client.post("/chat", json={"message": "Status of order 101"}, headers=headers).json()["text"]
    assert "approved" in text


def test_staff_routes_are_locked(client):
    headers = sign_in(client)
    assert client.get("/admin/data", headers=headers).status_code == 401
    assert client.post("/admin/refunds/1", json={"approve": True}, headers=headers).status_code == 401


def test_logout_ends_session(client):
    headers = sign_in(client)
    client.post("/logout", headers=headers)
    assert client.post("/chat", json={"message": "Show my orders"}, headers=headers).status_code == 401


def test_pin_guessing_is_limited(client):
    codes = [client.post("/login", json={"email": "asha@example.com", "pin": "0"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_pages_load(client):
    for path in ("/", "/admin", "/static/style.css", "/static/chat.js", "/static/staff.js", "/static/logo.svg"):
        assert client.get(path).status_code == 200
    assert client.head("/").status_code == 200


# Search with embeddings, and MCP

@pytest.fixture
def meaning(monkeypatch, tmp_path):
    """A fake embedding model: anything about warranty length points one way."""
    asked = []

    def embed(texts, hurry=False):
        asked.append(texts)
        return [[1.0, 0.0] if "arranty period" in t or "guarantee" in t else [0.0, 1.0] for t in texts]

    monkeypatch.setenv("EMBED_MODEL", "fake")
    monkeypatch.setattr(hybrid, "SAVED", tmp_path / "vectors.json")
    monkeypatch.setattr(llm, "embed", embed)
    return asked


def test_hybrid_search_finds_meaning_without_shared_words(meaning):
    hits = HybridRetriever(load_chunks()).search("guarantee length")
    assert hits[0].chunk.id == "warranty#warranty-period"


def test_joined_search_uses_both_rankings(meaning):
    search = HybridRetriever(load_chunks())
    search.use = ("words", "meaning")
    ids = [hit.chunk.id for hit in search.search("guarantee: UPI refund time and warranty", k=5)]
    assert "warranty#warranty-period" in ids and "refunds#refund-time" in ids


def test_policies_are_embedded_only_once(meaning):
    HybridRetriever(load_chunks()).search("guarantee")
    HybridRetriever(load_chunks()).search("guarantee")  # as after a restart
    assert [len(texts) for texts in meaning] == [32, 1, 1]


def test_search_falls_back_to_words_when_embeddings_fail(meaning, monkeypatch):
    def fail(texts, hurry=False):
        raise httpx.ReadTimeout("slow")
    monkeypatch.setattr(llm, "embed", fail)
    hits = HybridRetriever(load_chunks()).search("How long does a UPI refund take?")
    assert hits[0].chunk.id == "refunds#refund-time"


def test_model_that_merges_texts_is_refused(monkeypatch):
    monkeypatch.setenv("EMBED_MODEL", "merging")
    monkeypatch.setattr(llm, "_post", lambda *args: {"data": [{"index": 0, "embedding": [1.0]}]})
    with pytest.raises(ValueError, match="one vector for each text"):
        llm.embed(["one", "two"])


def test_mcp_server_offers_tools_for_chosen_customer(monkeypatch):
    from mcp import Client
    from app.mcp_server import server
    monkeypatch.setenv("MCP_CUSTOMER_ID", "1")

    async def talk():
        async with Client(server) as mcp:
            names = {t.name for t in (await mcp.list_tools()).tools}
            mine = await mcp.call_tool("get_order", {"order_id": 101})
            other = await mcp.call_tool("get_order", {"order_id": 201})
            return names, mine.content[0].text, other.content[0].text

    names, mine, other = asyncio.run(talk())
    assert names == {"search_policy", "list_orders", "get_order", "request_refund", "create_ticket"}
    assert "kurta" in mine and "can't find" in other


# Languages

@pytest.mark.parametrize("message, lang", [
    ("Where is my order?", "en"), ("Mera order kahan hai?", "hinglish"), ("मेरा ऑर्डर कहाँ है?", "hi")])
def test_language_is_detected(message, lang):
    assert language.detect(message) == lang


def test_every_fixed_reply_exists_in_all_languages():
    for entry in [*messages.TEXT.values(), *messages.STATUS.values()]:
        assert set(entry) == set(language.NAMES)


@pytest.mark.parametrize("message, expected", [
    ("Order 101 ka refund kar do", "ban gayi hai"), ("ऑर्डर १०१ का रिफंड कर दो", "बन गई है")])
def test_refund_in_hindi_and_hinglish(message, expected):
    assert expected in Agent().reply(message, ASHA).text
    assert [(r["order_id"], r["status"]) for r in refunds()] == [(101, "pending")]


@pytest.mark.parametrize("message", ["Kya order 101 ka refund mil sakta hai?", "ऑर्डर 101 का रिफंड कब आएगा?"])
def test_a_question_does_not_create_a_refund(message):
    Agent().reply(message, ASHA)
    assert not refunds()


def test_refund_without_a_number_asks_which_order():
    text = Agent().reply("Kurta chhota hai, paise wapas chahiye", ASHA).text
    assert "Kaunsa order" in text and "101" in text
    assert not refunds()


def test_unknown_hindi_words_do_not_get_a_guess():
    assert Agent().reply("क्या आप पुराने फोन लेते हैं?").refused


def test_ai_is_told_which_language_to_use(scripted_llm, monkeypatch):
    prompts = []
    monkeypatch.setattr(llm, "chat", lambda system, user: (prompts.append(system), ("2 din [1].", llm.Usage()))[1])
    scripted_llm(tool_call("search_policy", question="How long does a UPI refund take?"))
    Agent().reply("UPI refund kitne din mein aata hai?")
    assert "Hinglish" in prompts[0]


# Live steps and dashboard

def test_steps_arrive_before_the_answer(client):
    headers = sign_in(client)
    response = client.post("/chat/stream", json={"message": "Refund order 102"}, headers=headers)
    lines = [json.loads(line) for line in response.text.splitlines()]
    assert [line["type"] for line in lines] == ["step", "step", "answer"]
    failed = [c["label"] for c in lines[1]["step"]["checks"] if not c["ok"]]
    assert failed == ["This kind of item can be returned"]


def test_steps_look_the_same_for_a_hidden_and_a_missing_order():
    """Otherwise the slip would reveal which order numbers exist."""
    hidden, missing = (tools.execute("get_order", {"order_id": n}, ASHA) for n in (201, 999))
    assert hidden.checks == missing.checks


def test_dashboard_counts_messages(client, monkeypatch):
    client.post("/chat", json={"message": "Can I return earphones?"})
    client.post("/chat", json={"message": "भारत की राजधानी क्या है?"})
    staff = {"X-Admin-Password": "staff-test"}
    data = client.get("/admin/metrics", headers=staff).json()
    assert (data["messages"], data["answered"], data["refused"], data["errors"]) == (2, 1, 1, 0)
    assert data["languages"] == {"en": 1, "hi": 1} and data["tools"] == {"search_policy": 2}
    assert data["per_day"][-1]["count"] == 2 and data["cost_usd"] is None
    assert client.get("/admin/metrics").status_code == 401


def test_dashboard_cost(monkeypatch):
    monkeypatch.setenv("LLM_PRICE_INPUT", "1")
    monkeypatch.setenv("LLM_PRICE_OUTPUT", "4")
    db.log_chat("llm", "en", 900, 500_000, 250_000, "answered", [])
    assert metrics.summary()["cost_usd"] == 1.5


def test_a_failed_ai_call_is_counted(client, scripted_llm, monkeypatch):
    scripted_llm({"content": "x"})
    monkeypatch.setattr(llm, "complete", lambda messages, tools=None, hurry=False: {}["choices"])
    response = client.post("/chat/stream", json={"message": "hello there"})
    assert json.loads(response.text)["type"] == "error"
    assert metrics.summary()["errors"] == 1


# The AI fails in the middle

def fails_after(monkeypatch, *replies):
    queue = list(replies)

    def complete(messages, tools=None, hurry=False):
        if not queue:
            raise httpx.ReadTimeout("slow")
        return queue.pop(0), llm.Usage()

    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(llm, "complete", complete)


def test_customer_hears_about_a_refund_even_if_the_ai_then_fails(monkeypatch):
    fails_after(monkeypatch, tool_call("list_orders"), tool_call("request_refund", order_id=101, reason="small"))
    answer = Agent().reply("Kurta chhota hai, paise wapas chahiye", ASHA)
    assert "refund request 1 ban gayi hai" in answer.text
    assert len(refunds()) == 1


def test_ai_failing_before_the_refund_asks_which_order(monkeypatch):
    fails_after(monkeypatch, tool_call("list_orders"))
    assert "Kaunsa order" in Agent().reply("Kurta chhota hai, paise wapas chahiye", ASHA).text
    assert not refunds()


def test_ai_failing_at_the_start_is_still_an_error(monkeypatch):
    fails_after(monkeypatch)
    with pytest.raises(httpx.ReadTimeout):
        Agent().reply("hello", ASHA)


# Order cards on the chat page

def test_steps_carry_only_the_customers_own_orders():
    answer = Agent().reply("Show my orders", ASHA)
    assert [o["id"] for step in answer.steps for o in step["orders"]] == [101, 102, 103, 104]
    hidden = Agent().reply("Show me order 201", ASHA)
    assert not any(step["orders"] for step in hidden.steps)


# Lessons from the first run with a real AI

def test_off_topic_reply_is_written_by_the_code(scripted_llm):
    scripted_llm(tool_call("off_topic"), {"content": "The capital of India is New Delhi."})
    answer = Agent().reply("भारत की राजधानी क्या है?")
    assert answer.refused and "दिल्ली" not in answer.text and "स्टोर" in answer.text


@pytest.mark.parametrize("customer, expected", [(None, "not signed in"), (ASHA, "is signed in")])
def test_ai_knows_whether_the_customer_is_signed_in(scripted_llm, customer, expected):
    seen = scripted_llm({"content": "ok"})
    Agent().reply("hello", customer)
    assert expected in seen[0][0]["content"]


def test_search_also_uses_the_customers_own_words(scripted_llm, monkeypatch):
    prompts = []
    monkeypatch.setattr(llm, "chat", lambda system, user: (prompts.append(user), ("NOT_FOUND", llm.Usage()))[1])
    scripted_llm(tool_call("search_policy", question="Is overseas dispatch offered?"))
    Agent().reply("Kya aap videsh mein delivery karte ho?")
    assert "within India only" in prompts[0]
