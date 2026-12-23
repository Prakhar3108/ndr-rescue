# NDR Rescue

An agent that saves failed cash-on-delivery orders. It messages the customer on a WhatsApp-style chat in English, Hindi, Hinglish or Tamil, agrees a fix, and writes it to the transport system **exactly once**.

![The desk: shipments, a Tamil conversation with ready-made replies, and the shipment's timeline](docs/console.jpg)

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
- **Addresses never reach an LLM.** They are parsed locally. Everything else is masked, checked again, and the exact text sent is visible in the console.
- **Cannot promise a discount.** Replies are fixed templates. The same check stops human agents too.
- **Never leaves a customer hanging.** If anything breaks in a turn, the chat goes to a person and the customer is told.
- **Works without an LLM key**, and during an LLM outage.

## Run it

Needs Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 22+.

```bash
curl -X POST https://d2fx6o52qv8n2b.cloudfront.net/v1/sandbox/tenants \
  -H 'content-type: application/json' -d '{"name":"my-test"}'      # gives you a TMS key

cp .env.example backend/.env                                       # paste the key as TMS_API_KEY
(cd web && npm ci && npm run build && cp -r dist ../backend/static)
cd backend && uv sync && uv run uvicorn app.asgi:app
```

Open http://localhost:8000 and sign in with the `OPS_PASSWORD` from your `.env`. **Try as a customer** creates a failed delivery and opens its chat. **Desk** shows it live.

```bash
uv run python -m pytest -n auto          # 145 tests, about a minute
uv run python -m evals.run               # accuracy report
uv run python ../scripts/live_check.py --url http://localhost:8000   # against the real sandbox
```

## Test hooks

Set `EVAL_HOOKS_ENABLED=true`. Without it these routes do not exist.

| Request | Answer |
|---|---|
| `POST /api/eval/conversations` `{"awb", "tms_api_key"}` | `{"conversation_id", "messages": [{"text"}]}` |
| `POST /api/eval/conversations/{id}/messages` `{"text"}` | `{"messages": [{"text"}]}`, once any TMS write has finished |

## Deploy

`render.yaml` is a Render blueprint (Docker and PostgreSQL). In Render: **New → Blueprint →** this repository, then enter `TMS_API_KEY` and, if you have one, `OPENAI_API_KEY`. Check it with `scripts/live_check.py --url https://<your-app>`.

## Where things are

```
backend/app/nlu/        understanding: language, dates, addresses, STOP, optional LLM
backend/app/agent/      policy (decisions), graph (one turn), service (conversations), templates
backend/app/tms/        TMS client and rate limiter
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
| M4 Write-back and timeline | `app/writeback.py`, `tests/test_writeback.py` |
| M5 Ops console | `web/`, `app/api/ops.py`, `app/metrics.py` |
| M6 Safety | `app/pii.py`, `tests/test_safety.py` |
| G1 Evaluation and cost, G2 Brand settings | `evals/`, `app/brands.py` |
| Bonus: pincode check, Hindi and Tamil script | live in every conversation |

**Left out on purpose:** the outbound voice call. Ritu said "one reminder, then it comes to my team", so it needs her decision first.

## Known limits

- A real WhatsApp number needs Meta business verification, so the channel is a web chat.
- The sandbox has no "delivered" event. *Rescued* means the TMS confirmed a new slot, not that the parcel arrived.
- One process only: the rate limiter and conversation locks are in memory.
- The LLM path has been tested against a mocked OpenAI endpoint, not with a live key.
