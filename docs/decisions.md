# Design decisions

## 1. Which kind of agent?

| Option | Good | Bad | Verdict |
|---|---|---|---|
| **A. Button menu bot** | Cheap, predictable | Customers type freely ("kal shaam ko bhej do bhaiya"), addresses do not fit in buttons | Rejected |
| **B. LLM agent that calls the TMS itself** | Quick to demo, sounds natural | It can promise a discount, book twice, or put an address in an OpenAI log. Behaviour differs from run to run, and every message costs money | Rejected: it breaks three client constraints |
| **C. Rules decide, LLM only helps to understand** | Testable, auditable, safe, near-zero cost | More work up front, replies less chatty | **Chosen** |

**The LLM never decides, never writes to the TMS and never speaks to a customer.** It turns a masked message into a small JSON object. Python decides what to do, and approved templates do the talking.

```
customer message
  → guard       STOP / human takeover / already closed
  → understand  local rules first; masked LLM call only when rules are unsure
  → enrich      pincode serviceability (cached)
  → decide      pure Python policy: what is missing? confirm? act? hand over?
  → act         TMS write through the ledger
  → respond     template in the customer's language
```

This runs as a LangGraph graph: each box is a node, so every turn is traceable and each node is testable alone.

## 2. Why addresses never reach the LLM

Legal said no phone numbers or addresses in third-party AI logs. But collecting an address *is* the job. So:

- addresses are parsed by a **local parser** (house, landmark, pincode; four languages);
- if that parser is unsure we ask one field at a time, then the desk. We never fall back to the LLM;
- everything else is masked, then an **egress check** refuses to send if it still finds a phone, a long number, or any part of the customer's name or address;
- the exact text that left the building is stored and shown in the console, so Legal can check it.

## 3. Rules first, LLM second

Rules handle a message alone when they recognise nearly all of it. The LLM gets the rest. This gives ₹0 cost and ~0 ms for the common cases, and **the service still works with no API key or during an OpenAI outage**.

## 4. Writing to the TMS exactly once

What the sandbox does (measured, not documented):

| Test | Result |
|---|---|
| Same key, same body | Deduplicated |
| Same key, **different slot** | `200 OK`, **old slot kept**, no error |
| Slot A (key 1) → slot B (key 2) → slot A (key 1) | Response says A, shipment is **still B** |
| Same key on another shipment | `200 OK` with the *first* shipment's data, nothing written |
| No key | Every retry is a new booking |

So the usual trick (key = hash of the payload) silently fails when a customer changes their mind and back. Instead:

1. A **decision** (customer said yes) creates a row in `write_intents` with its own key, committed **before** the first request.
2. Every retry of that decision reuses the key. A new decision always gets a new one.
3. The response is **checked**: right shipment, right date, right slot. A `200` alone proves nothing.
4. If retries run out we read the shipment back. If it is still unclear, the row stays pending, a worker keeps trying with the same key, the customer is told the truth, and the desk is alerted.
5. The same booking requested twice makes no call at all.

## 5. Changing a booking

One change is allowed after booking, with a fresh confirmation. A second change, or a change to a delivery due today, goes to the desk, because the run sheet may already be out.

## 6. Rate limit: 30 a minute, shared

Everything on one key shares the 30 calls. Background polling may use at most 18 per minute, so a customer's "yes" never waits behind a page of the NDR feed. `Retry-After` pauses the whole key. The limiter lives in one process; running two instances would need Redis.

## 7. Stack

Each row had at least two good options. The tie-breaker was what the engineer who has to support it on-site knows best.

| Layer | Choice | Also considered |
|---|---|---|
| API | Python, FastAPI, async | Spring Boot, Node |
| Agent flow | LangGraph | Hand-written state machine |
| Data | PostgreSQL (SQLite locally) | MongoDB. Rejected: the ledger needs transactions and unique constraints |
| LLM | OpenAI, structured output | Any provider: one class to swap |
| Console | React, TypeScript, Tailwind, React Query | Streamlit. Rejected: takeover needs a real UI |
| Hosting | Docker on Render | AWS. More setup than a 5-day pilot deserves |

## 8. What we took from others

We studied established projects that met the same problems, and took only what serves this brief.

| Project | Idea | What we did with it |
|---|---|---|
| [Chatwoot](https://github.com/chatwoot/chatwoot) | Ready-made replies, private notes | Replies **in the customer's language** with English labels, so a desk agent can answer in Tamil without knowing it. Notes only colleagues see |
| [Rasa](https://github.com/RasaHQ/rasa) | Corrections and cancellations are normal, plan for them | "No, leave it" returns to the booking that stood before |
| [τ-bench](https://github.com/sierra-research/tau2-bench) | Pass the same task every time | `evals.run --repeat 4` under different failures |
| [Presidio](https://github.com/data-privacy-stack/presidio) | ID formats are personal data too | PAN numbers and one-time codes are masked |
| NDR products (ClickPost, Shipmozo, Base) | A parcel goes back after 2 or 3 tries, and calls are worth most on valuable orders. Tag the reasons | The desk queue puts repeat failures first, then value. The reason for a return goes into the TMS and the numbers |

**Our own addition:** we count customers who say *nobody came*, by city. The courier reported an attempt, so each one is a claim worth checking against GPS.

**Not taken:** discounts to win back a refused order (some NDR products suggest it) because Ritu forbids them, and automatic voice calls, which are her decision.

## 9. Known limits

- One process: the rate limiter and conversation locks are in memory.
- Slot hours (morning to 12, afternoon to 4, evening to 8) are our assumption.
- The web chat stands in for WhatsApp. Message prices in the cost figure are list prices, not a bill.
