# NDR Rescue

[![Checks](https://github.com/Prakhar3108/ndr-rescue/actions/workflows/ci.yml/badge.svg)](https://github.com/Prakhar3108/ndr-rescue/actions/workflows/ci.yml)

An agent that saves failed cash-on-delivery orders. It messages the customer on a WhatsApp-style chat in English, Hindi, Hinglish or Tamil, agrees a fix, and writes it to the transport system **exactly once**.

**Try it: https://ndr-rescue-9rym.onrender.com** (free hosting: after a quiet time, the first visit takes about a minute)

![The front page: a chat in Tamil with its meaning in English, and next to it every step behind it, with a lost TMS answer that was retried safely](docs/demo.jpg)

## See it in two minutes

No sign-in needed.

1. Tap **Refused**, then answer *"I did not refuse it! Bring it tomorrow evening"*.
2. Press **Lose the courier system's next answer**, then say yes. The TMS books it, we never hear back, and the retry still leaves exactly one booking in the TMS's own record.
3. Press **Jump to after the delivery** and answer that nobody came.
4. **Open it on the ops desk.** It is on top of the queue. *Why was it booked like this?* shows what the customer asked, what we read back, and what they answered.

Try it in Hindi or Tamil too: every message is explained in English, for you and for the people at the desk.

![The ops desk: the customer who was promised a delivery, the conversation in Tamil and English, and why it was booked](docs/console.jpg)

| Read this | For |
|---|---|
| [docs/discovery.md](docs/discovery.md) | Users, process, metrics, scope, risks, open questions |
| [docs/decisions.md](docs/decisions.md) | Options we weighed, and how the TMS really behaves |
| [docs/evaluation.md](docs/evaluation.md) | Accuracy, including first-run scores on unseen wording, and cost |

## The idea

**Rules decide. The LLM only helps to understand. Templates speak.**

```mermaid
flowchart LR
  TMS[(Dellivery TMS)] -- poll, webhook as a hint --> P[Poller]
  P --> S
  C[Customer chat] <--> S[Agent service]
  subgraph turn [One turn, LangGraph]
    G[guard: STOP, takeover] --> U[understand: rules first] --> E[enrich: pincode] --> D[decide: pure Python] --> A[act] --> R[respond: templates]
  end
  S --> turn
  U -. masked text, only if unsure .-> L[OpenAI]
  A --> W[(Write ledger)] -- one key per decision --> TMS
  S <--> O[Ops console]
```

- **Never double-books.** Each confirmed decision is saved with its own idempotency key before the first TMS call. Retries reuse the key, and a `200` is only believed if the shipment really shows the change.
- **Never overwrites someone else.** It looks at the shipment before every write. If a return or a booking was made meanwhile, it holds back, says so, and asks again.
- **Addresses never reach an LLM.** They are parsed locally. Everything else is masked, checked again, and the exact text sent is visible in the console.
- **Cannot promise a discount.** Replies are fixed templates. The same check stops human agents too.
- **Never leaves a customer hanging.** If anything breaks in a turn, the chat goes to a person and the customer is told.
- **Works without an LLM key**, and during an LLM outage.
- **Measures itself.** A hold-out group shows what the desk would have saved anyway, and customers are asked once whether the parcel came.

## Run it

Needs Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 22+.

```bash
cp .env.example backend/.env                                       # set DEMO_MODE=true: it makes its own TMS sandbox key
(cd web && npm ci && npm run build && cp -r dist ../backend/static)
cd backend && uv sync && uv run uvicorn app.asgi:app
```

Open http://localhost:8000. With `DEMO_MODE=true` you get the public front page, otherwise sign in with the `OPS_PASSWORD` from your `.env`.

```bash
uv run python -m pytest -n auto          # 439 tests, about a minute
uv run python -m evals.run               # accuracy report, with the LLM if a key is set (about 0.6 rupees)
uv run python -m evals.simulate --count 20 --show-failures           # an AI plays 20 customers (needs a key, about 0.5 rupees)
uv run python ../scripts/live_check.py --url http://localhost:8000   # against the real sandbox
```

## Test hooks

Set `EVAL_HOOKS_ENABLED=true`. Without it these routes do not exist.

| Request | Answer |
|---|---|
| `POST /api/eval/conversations` `{"awb", "tms_api_key"}` | `{"conversation_id", "messages": [{"text"}]}` |
| `POST /api/eval/conversations/{id}/messages` `{"text"}` | `{"messages": [{"text"}]}`, once any TMS write has finished |

## Deploy

`render.yaml` is a Render blueprint: one Docker service on the free plan. In Render: **New → Blueprint →** this repository, then enter `OPENAI_API_KEY`, or leave it empty. The demo makes its own TMS sandbox key. Check it with `scripts/live_check.py --url https://<your-app>`.

The free plan puts a quiet service to sleep after 15 minutes. The next visitor waits about a minute, and earlier chats are forgotten. The app's own part of that is about 13 seconds on a tenth of a processor and 512 MB. In 17 conversations right after such a start, the slowest reply took 3 to 6 seconds. GitHub measures both on every push, against the real sandbox. Its 750 free hours a month are shared by all free services in one Render workspace. A real pilot needs better: set `plan: 0.5c-512mb`, add a `disk` mounted at `/var/data`, and set `DATABASE_URL` to `sqlite+aiosqlite:////var/data/ndr.db` (about $7.25 a month). For PostgreSQL, set `DATABASE_URL` to its address.

## Where things are

```
backend/app/nlu/        understanding: language, dates, addresses, what a "not" denies, STOP, optional LLM
backend/app/agent/      policy (decisions), graph (one turn), service (conversations), templates
backend/app/tms/        TMS client, rate limiter, and the failure drill for the demo
backend/app/writeback.py  the ledger that makes writes happen exactly once
backend/app/pii.py      masking and the check before anything leaves
backend/testkit/        fake TMS with the sandbox's real quirks, and failures on demand
backend/evals/          evaluation sets and runner
web/                    ops console and customer chat
```

## What is covered

| Brief | Where |
|---|---|
| M1 Discovery | `docs/discovery.md` |
| M2 TMS integration | `app/tms/`, `tests/test_tms_client.py` |
| M3 Conversation agent | `app/agent/`, `app/nlu/`, `evals/` |
| M4 Write-back and timeline | `app/writeback.py`, `tests/test_writeback.py`, `tests/test_changed_elsewhere.py` |
| M5 Ops console | `web/`, `app/api/ops.py`, `app/metrics.py` |
| M6 Safety | `app/pii.py`, `tests/test_safety.py` |
| G1 Evaluation and cost, G2 Brand settings | `evals/`, `app/brands.py` |
| Bonus: pincode check, Hindi and Tamil script | live in every conversation |

**Left out on purpose:** the outbound voice call. Ritu said "one reminder, then it comes to my team", so it needs her decision first.

## Known limits

- A real WhatsApp number needs Meta business verification, so the channel is a web chat.
- The sandbox has no "delivered" event. *Rescued* means the TMS confirmed a new slot. Whether the parcel arrived, only the customer can tell us.
- One process only: the rate limiter and conversation locks are in memory.
- The rules alone get about half of very indirect wording right, with the LLM it is 86% ([evaluation](docs/evaluation.md)). Run it with a key.
