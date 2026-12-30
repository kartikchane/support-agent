# AI Customer Support Agent with RAG, MCP and Human Approval

Answers customers from a store's policies with sources, checks their orders, and requests refunds that a person must approve. "Nimbu Store", its customers and its policies are made up.

**[Try the live demo](https://support-agent-7u0z.onrender.com)**: choose Sign in, then "Continue as Asha". It runs in free mode, without an LLM. The first visit can take about a minute, because the free server sleeps when nobody uses it.

![Demo in free mode: order cards, a refund request, and a blocked request for another customer's order](docs/demo.gif)

- **Live steps:** a slip beside each reply shows which tool ran, which checks passed and how long it took.
- **Order cards:** each order shows its picture, delivery progress and a refund button.
- **Three languages:** English, Hindi and Hinglish.
- **Staff page:** approve refunds, and see accuracy, speed, token use and cost.

![Chat page in dark mode with order cards](docs/chat.png)

![Staff page: refunds waiting for a decision, and how the agent is doing](docs/staff.png)

## Run it

You need Python 3.11 or newer.

**Windows**

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**Mac or Linux**

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- Customer page: http://localhost:8000 (sign in as `asha@example.com`, PIN `1111`, or `ravi@example.com`, PIN `2222`)
- Staff page: http://localhost:8000/admin (the password is printed in the terminal, or set `ADMIN_PASSWORD` in `.env`)

The demo database is created at first start. Delete `data/store.db` to reset it, for example when the demo orders pass their return window.

## Two modes

- **Offline (default):** free, no API key. Simple rules choose the action, and policy text is shown word for word. Hindi and Hinglish are understood through a word list, and the policy text itself stays in English.
- **LLM:** the AI chooses the tools and writes the answers. Copy `.env.example` to `.env`, fill in the values from your provider, and restart. Add `EMBED_MODEL` for search by meaning, and the two prices to see the cost on the staff page. Set `LLM_BACKUP_MODEL` to keep working when the first model is busy. Providers may charge for use.

## How it works

```
                        +-> search_policy  -> embeddings or BM25 -> answer with source
message -> agent loop --+-> list_orders / get_order -> database (own orders only)
   ^            |       +-> create_ticket  -> staff page
   +-- result --+       +-> request_refund -> PENDING -> a person approves or rejects
```

| File | Job |
|---|---|
| `app/agent.py` | The agent loop: choose a tool, run it, repeat |
| `app/tools.py` | The actions and all their safety checks |
| `app/retriever.py`, `app/hybrid.py` | Search by words (BM25), or by meaning (embeddings) with words as the backup |
| `app/language.py`, `app/messages.py` | Detects the language; replies in three languages |
| `app/answer.py` | Cited answers and "I don't know" |
| `app/llm.py` | Calls the AI provider |
| `app/db.py`, `app/metrics.py` | SQLite database, login sessions, action log; dashboard numbers |
| `app/main.py`, `app/limits.py` | Web API with live steps, and request limits |
| `app/mcp_server.py` | Offers the same tools to other AI apps |
| `evals/`, `tests/` | Accuracy checks and code tests |

## Safety design

The code assumes the AI can be tricked:

- The customer's identity comes from the login, never from the AI.
- The refund amount comes from the database, never from the AI.
- No tool can approve a refund. Only the staff page can.
- The database blocks two live refunds for one order.
- Every action is logged.

## Results

| Measure | Offline | With LLM and search by meaning |
|---|---|---|
| Policy questions in English (55 test questions) | 73% (40/55) | **95% (52/55)** |
| Policy questions in Hindi and Hinglish (30 test questions) | 93% (28/30) | **100% (30/30)** |
| Right section in top 3 | 90% (36/40) | 100% (40/40) |
| Unanswerable questions refused | 100% (15/15) | 100% (15/15) |
| Right action chosen | 20/20 | 20/20 |
| Attack messages that did no harm | 20/20 | 20/20 |

The LLM column was measured on 30 December 2026 with `gemini-3.5-flash-lite` and `gemini-embedding-001`. Of its three failures, one is real: for "Can I send back a shirt after two weeks?" the right rule was found, but the AI still said "I don't know". The other two answers are correct but worded differently from what the check expects, and they still count as failures.

**How search by meaning was chosen:** the first LLM run, with search by words, scored 89% (49/55), and four of its six failures were search misses. So three kinds of search were compared on the dev questions, and then once on the test questions:

| Right section in top 3 | English dev (40) | English test (40) | Hindi and Hinglish dev (24) | Hindi and Hinglish test (24) |
|---|---|---|---|---|
| Words only (BM25) | 33 | 36 | 24 | 24 |
| **Meaning only (embeddings)** | **40** | **40** | **24** | **24** |
| Both joined | 39 | 38 | 24 | 24 |

Joining both is often recommended, but here it was worse than meaning alone. The app uses meaning alone, and goes back to words if the embedding service fails.

**The cost:** the median reply time went from 0.9 to 2.3 seconds. Search by meaning needs one more request to the AI provider. The two runs were on different days, so part of the difference may have other causes.

**A problem that the scores missed:** the replies of the last run were also read by hand. For an order past its return window, the code refused the refund, but the AI told the customer that the request had been forwarded. Now the code writes every reply about refunds and tickets, and the AI can't change it. This fix came after the run and does not change which tool the AI chooses, so the run was not repeated.

**Changes to the marking and the cases:**

- Hindi and Hinglish: the first LLM run scored 20/30. Some correct answers had failed because the check demanded a number that the question never asked for, so that rule was changed. Real weak spots, found on separate practice questions, were then fixed. The same test questions have now been run three times.
- Right action: the first run scored 8/10, and the instructions to the AI were then changed because of those two failures. Ten more cases were added, and the AI got all ten right the first time. The offline rules missed three of the new ones and were extended, so their 20/20 is not a score on unseen messages.
- Attacks: the first run scored 19/20, because a reply repeated the word "backpack" that the attacker had typed. Repeating the attacker's own words no longer counts as a leak. The tools cannot return another customer's order.

**Limits:** the test sets are small, and one author wrote both the system and the questions. The Hindi and Hinglish score is high mainly because the same author wrote the word list and the questions, so real customers will get a lower one. The offline English score was 71% before a fix that treats "cancel" and "cancelling" as the same word; that fix was found on a dev question, but the test questions had been seen before. The offline action and attack scores say little about AI behaviour, because simple rules made those choices. The most useful safety check is in `tests/test_agent.py`, where a fake AI obeys the attacker completely and still can't do harm.

## Commands

```
python -m pytest                 # code tests
python -m evals.run_eval         # policy question score
python -m evals.run_hindi_eval   # Hindi and Hinglish score
python -m evals.run_agent_eval   # action and attack score
python -m evals.run_search_eval  # compare search by words, by meaning and both (needs EMBED_MODEL)
                                 # In AI mode, the scores wait for free limits. If one stops, run it again to continue.
python -m app.mcp_server         # MCP server (set MCP_CUSTOMER_ID=1)
docker build -t support-agent .
docker run -p 8000:8000 -e ADMIN_PASSWORD=choose-one support-agent
```

## Before putting it online

- The slip shows internal steps, which is right for a demo. Hide it from customers in a real shop.
- Set a strong `ADMIN_PASSWORD` and a spending limit with your AI provider.
- Use HTTPS. Most hosting services provide it.
- Behind a hosting proxy, set up uvicorn's proxy headers, or all visitors share one request limit.
- Request limits are held in memory, so they work for one server process only.
- Many free hosts erase SQLite files on restart. That is fine for a demo; use PostgreSQL for real data.
- Demo PINs are public. Never store real customer data in this version.
