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
5. The same booking requested twice is not written twice.

**Look before every write.** Desks, brands and couriers change the same shipments, and the TMS has no "only if unchanged" write. Before each decision we read the shipment and compare it with what the customer was last told:

| The TMS now shows | We |
|---|---|
| Exactly what the customer wants | Write nothing, and say it is done |
| A return confirmed by someone else | Hold the write, and hand over to a person |
| A booking made by someone else | Tell the customer about it and ask again |
| After an outage: a slot that is already over | Hold the write, say sorry, and offer the next slot |
| Nothing, because it cannot be read | Never write blind. The decision waits, and the worker looks again |

This costs one read per decision. A change made in the fraction of a second between our look and our write can still be overwritten. Only the TMS could close that gap.

## 5. Reading: the two mistakes that hurt most

**What does a "not" deny?** "I did *not* refuse", "wapas *mat* bhejo" and "வேண்டாம்னு சொல்ல*ல*" are built from refusal words but ask for the parcel. English puts the "not" in front, Hindi and Tamil behind. `denial.py` finds denied refusals before we look for a return. The same question separates STOP ("don't send me messages") from "don't send it back"; `stop.py` holds nothing but STOP.

**Is a day a wish or part of the story?** In "nobody came *today*, send it *tomorrow*" the verb next to the day decides: before it in English, after it in Hindi and Tamil (`dates.py`).

## 6. Changing a booking

One change is allowed after booking, with a fresh confirmation. A second change, or a change to a delivery due today, goes to the desk, because the run sheet may already be out.

## 7. Rate limit: 30 a minute, shared

Everything on one key shares the 30 calls. Background polling may use at most 18 per minute, so a customer's "yes" never waits behind a page of the NDR feed. `Retry-After` pauses the whole key. The limiter lives in one process; running two instances would need Redis.

## 8. Stack

Each row had at least two good options. The tie-breaker was what the engineer who has to support it on-site knows best.

| Layer | Choice | Also considered |
|---|---|---|
| API | Python, FastAPI, async | Spring Boot, Node |
| Agent flow | LangGraph | Hand-written state machine |
| Data | SQLite: a throwaway file for the demo link, a persistent disk for a pilot. PostgreSQL when it grows. Every test runs on both | MongoDB. Rejected: the ledger needs transactions and unique constraints |
| LLM | OpenAI, structured output | Any provider: one class to swap |
| Console | React, TypeScript, Tailwind, React Query | Streamlit. Rejected: takeover needs a real UI |
| Hosting | Docker on Render: the free plan for the demo link, a small plan with a disk for a pilot. The free plan sleeps when nobody visits. We do not ping ourselves awake, which would work around the host's limits. We made the start short instead | AWS. More setup than a 5-day pilot deserves |

## 9. Measuring, not claiming

- **Hold-out.** A share of fresh failures (`HOLDOUT_PCT`) is left to the desk, chosen by a hash of the AWB so that nobody can pick. The assistant never messages them. Both groups are followed the same way, and everyone assigned counts, reached or not.
- **Did it arrive?** One question after the booked slot, inside contact hours, never repeated. "No" goes to the top of the desk's queue and is taken out of the rescued count.
- **Failure drill.** In the public demo anyone can make the TMS lose its next answer. The drill sits below the client, so what you watch is the real retry code.

## 10. What we took from others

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

## 11. Known limits

- One process: the rate limiter and conversation locks are in memory.
- Slot hours (morning to 12, afternoon to 4, evening to 8) are our assumption.
- The web chat stands in for WhatsApp. Message prices in the cost figure are list prices, not a bill.
