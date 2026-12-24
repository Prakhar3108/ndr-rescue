# Evaluation

`python -m evals.run` plays every conversation through the real HTTP API against a fake TMS that copies the sandbox. A conversation passes only if **all** of these hold: the final TMS state is right, there is exactly one write of each expected kind and no other, the reply is in the customer's language, and no message contains a promise.

## Results (local rules only, unless it says LLM)

| Set | Conversations | First run | Now |
|---|---|---|---|
| 300 samples from the pilot pack | 300 | 283 ¹ | **300** |
| Hard cases (written by us) | 116 | 104 ¹ | **116** |
| Held-out set 1 | 59 | **49 (83%)** | 59 |
| Held-out set 2 | 50 | **41 (82%)** | 50 |
| Held-out set 3 | 48 | **41 (85%)** | 48 |
| Held-out set 4 | 86 | **78 (91%)** | 86 |

**What the LLM adds.** Held-out set 5 is indirect, everyday wording ("keep it, I changed my mind", "phone se de du to chalega?"). Each version ran on it exactly once, before anything was adjusted:

| Held-out set 5, first run | Right | LLM cost |
|---|---|---|
| Rules only | 32 of 58 (55%) | ₹0 |
| **Rules and LLM** (`gpt-6-luna`) | **50 of 58 (86%)** | ₹0.27 for 42 messages |

The LLM caught every STOP that the rules missed. The rules still have the last word on denied refusals, on written dates, and on addresses, which never leave our server.

That run also showed what was missing: the model did not know today's date, so it booked "the 25th" for the 26th. Since those fixes, all 717 conversations pass with the LLM, for ₹0.62 in total. That is a check against regressions, not a measure of new wording: for that, trust the 86%.

**It cannot run away with the money.** At most ₹5 a day (`LLM_DAILY_BUDGET_INR`), and ten minutes of silence after the provider refuses a key or a payment. The rules carry on alone.

¹ 17 of the sample failures and some of the hard ones were a bug in the evaluator: it searched the customer's words for promises too.

## Customers played by an AI

Our own sentences only contain what we thought of. So `python -m evals.simulate` lets an LLM play the customer. Each one gets a secret goal (book, correct the address, pay online, change their mind, ask for a discount, reach a person...) and one of 15 ways of writing, from SMS spelling to voice typing. Afterwards the TMS must hold what that customer really wanted. Every round had 140 new customers and cost about ₹4:

| Round | Got what they wanted | Fixed afterwards |
|---|---|---|
| 1 | 120 (86%) | "Yes, the address is correct" lost the new address. "Before 12" was read as the afternoon |
| 2 | 128 (91%) | "Please stop booking that date" was taken as STOP |
| 3 | 131 (94%) | "Not Thursday the 24th, Friday the 25th" booked Thursday |
| 4 | **131 (94%)** | "No one came to the door, before 12" was taken for an address, and we asked for a pincode in circles |

In round 4, eight of the nine others left before answering "shall I send it back?" or before changing their mind, so nothing was booked wrongly. A real customer would get a reminder there. All findings are tests now ([test_ai_customers.py](../backend/tests/test_ai_customers.py)).

## Right every time, not on average

τ-bench, the best-known benchmark for service agents, reports *pass^k*: did the agent pass the same task on **every** one of k tries? We do the same, with a different pattern of TMS failures on each try (40% of requests fail, about half of those after the write was applied).

| Test | Result |
|---|---|
| Hard and held-out sets, 4 tries each (`--repeat 4`) | 359 of 359 passed all 4 |
| All 659 conversations with careless typing (`--typos`: a mistake in about 1 in 6 longer Roman-letter words, addresses and STOP left alone) | 645 (97.9%) |
| Random conversations made to break things: 5,000+ messages | No crash, no double write, no past slot, no message after STOP |
| The same while other people change the shipments, the TMS goes down and days pass: 8,000+ messages | Nobody's return or booking overwritten unannounced, nobody messaged at night by the clockwork, nobody asked twice whether the parcel came |

## How to read this

- **100% on the samples means little.** The 300 contain only 136 different dialogues made from templates.
- **The honest numbers are the first runs, 82 to 91%**: how the rules did on wording they had never seen. After each first run we fixed the causes, so those sets now guard against regressions and no longer measure anything new. We wrote both the rules and the sentences, so expect real customers to score lower.
- Set 4 came after we found that the reader heard "refuse" in "I did **not** refuse" and booked "today" from "nobody came **today**, send it tomorrow". It now asks what a "not" denies ([denial.py](../backend/app/nlu/denial.py)) and whether a day belongs to the story or to the wish ([dates.py](../backend/app/nlu/dates.py)).
- Most first-run misses were harmless: the agent asked again. Two were not. "2nd half" was read as the 2nd of the month, and "I don't want to receive any more messages" was not recognised as STOP. In set 4 it was "take this number off your list". STOP therefore has its own file and its own tests ([stop.py](../backend/app/nlu/stop.py)).

## Cost per rescued shipment

₹0.21 to ₹0.50 in the simulated sets, against Ritu's limit of ₹10.

| Part | Assumption |
|---|---|
| First message and reminder | ₹0.115 each (WhatsApp utility template, India, third-party list price: confirm with Meta) |
| Replies inside 24 hours | ₹0 |
| LLM, when used | ₹0.0065 per message, measured (about 600 tokens on `gpt-6-luna`, at ₹90 to the dollar) |

**Not included:** desk time for handed-over cases, WhatsApp provider fees, GST and hosting. Desk time will be the largest of these. The simulated customers also reply far more often than real ones will. At a 20% rescue rate the messaging cost would be about ₹1.10 per rescue.

## Live check

`python scripts/live_check.py --url <deployment>` plays 17 conversations in four languages against the real sandbox through the eval hooks, then reads the shipments back from the TMS. In two of them somebody else changes the shipment just before the customer says yes. Last run: 17 of 17.
