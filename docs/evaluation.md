# Evaluation

`python -m evals.run` plays every conversation through the real HTTP API against a fake TMS that copies the sandbox. A conversation passes only if **all** of these hold: the final TMS state is right, there is exactly one write of each expected kind and no other, the reply is in the customer's language, and no message contains a promise.

## Results (local rules only, no LLM)

| Set | Conversations | First run | Now |
|---|---|---|---|
| 300 samples from the pilot pack | 300 | 283 ¹ | **300** |
| Hard cases (written by us) | 116 | 104 ¹ | **116** |
| Held-out set 1 | 59 | **49 (83%)** | 59 |
| Held-out set 2 | 50 | **41 (82%)** | 50 |
| Hard + held-out 1, with 40% of TMS requests failing | 175 | | **175** |

¹ 17 of the sample failures and some of the hard ones were a bug in the evaluator: it searched the customer's words for promises too.

## How to read this

- **100% on the samples means little.** The 300 contain only 136 different dialogues made from templates.
- **The honest number is 82 to 83%**: how the rules did on wording they had never seen. After each first run we fixed the causes, so those sets now guard against regressions and no longer measure anything new.
- Most first-run misses were harmless: the agent asked again. Two were not. "2nd half" was read as the 2nd of the month, and "I don't want to receive any more messages" was not recognised as STOP. The second one led to a deliberately wide net for opt-outs.
- **The LLM is not in these numbers.** It is built and its request is tested against a mocked endpoint, but no live key was used. It is meant for exactly the wording the rules miss.

## Cost per rescued shipment

₹0.22 to ₹0.50 in the simulated sets, against Ritu's limit of ₹10.

| Part | Assumption |
|---|---|
| First message and reminder | ₹0.115 each (WhatsApp utility template, India, third-party list price: confirm with Meta) |
| Replies inside 24 hours | ₹0 |
| LLM, when used | about ₹0.005 per message (about 450 tokens on `gpt-6-luna`, at ₹90 to the dollar) |

**Not included:** desk time for handed-over cases, WhatsApp provider fees, GST and hosting. Desk time will be the largest of these. The simulated customers also reply far more often than real ones will. At a 20% rescue rate the messaging cost would be about ₹1.10 per rescue.

## Live check

`python scripts/live_check.py --url <deployment>` plays 14 conversations in four languages against the real sandbox through the eval hooks, then reads the shipments back from the TMS. Last run: 14 of 14.
