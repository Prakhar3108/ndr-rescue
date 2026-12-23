# Discovery note: NDR Rescue pilot at Dellivery

*Sources: client brief, kick-off call, 2,000 NDR events, 300 conversations, and probing the TMS sandbox. Design choices: [decisions.md](decisions.md).*

## 1. The problem in one paragraph

A failed COD delivery is usually a **conversation that never happened**, not a customer who does not want the parcel. The desk reaches only ~35% of customers, and usually after the courier has already marked the parcel for return. In the pilot data, 1,734 of 2,000 failures (87%) have a cause a short chat can fix: nobody was home (757), bad address (462), "come later" (270), no cash (245). Only 266 were refusals. So the lever is **speed and reach of first contact**, then writing a *correct* outcome into the TMS.

## 2. Users and today's process

| Who | What they need |
|---|---|
| **Customer** | Fix it in under a minute, in their language, without a call |
| **NDR desk** (Fatima, 40 people) | Only the cases that need a human, with context and one-click takeover |
| **Ops head** (Ritu) | RTO going down, proof of how many were rescued, cost per rescue for finance |
| **TMS team** (Karan) | No duplicate writes, no hammering a fragile legacy system |
| **Courier** | One correct re-attempt on the run sheet. They are penalised for double bookings |
| **Brand** | No promises made in its name (it billed Dellivery for a 10% discount last year) |

**Today:** courier marks NDR → spreadsheet → desk calls → ~35% answer → agent retypes the outcome in the TMS, often too late.
**Pilot:** NDR reaches us by poll (webhook only speeds it up) → chat opens in the customer's language → outcome collected and **confirmed back** → written once to the TMS → only exceptions reach the desk.

## 3. Success metrics

| Metric | Baseline | 4-week target | How we measure it |
|---|---|---|---|
| RTO rate, pilot brands | 31% | < 24% | RTO ÷ NDR shipments, **against a 10% hold-out** |
| Re-attempt success | unknown | > 70% | Each customer is asked once, after the slot |
| Median time to resolve | unknown | < 2 h | Failed attempt → outcome confirmed in the TMS |
| Contacted within 30 min | ~0% | > 95% in contact hours | First message − failed attempt |
| Cost per rescued shipment | unknown | < ₹10 | (LLM + messaging) ÷ rescued |
| Guardrails | n/a | **0** | Duplicate re-attempts, promises made, messages after STOP |

**Size of prize:** 31% → 24% on 2,000 NDRs is 140 fewer returns, or ₹21,000 to ₹28,000 in freight.
**Leading vs lagging:** the TMS has no "delivered" event, so *rescued* means a re-attempt confirmed in the TMS. That must not be sold to finance as "delivered". If the customer later says it did not come, it stops counting. The hold-out shows what the desk would have saved anyway.

## 4. Scope

**In:** all five NDR reasons · English, Hindi, Hinglish, Tamil (native script and Roman) · new slot, corrected address with pincode check, landmark, prepaid switch, confirmed return · one reminder, then the desk · STOP · console with takeover · brand settings · cost and accuracy.

**Out, on purpose:**

| Left out | Why |
|---|---|
| Outbound voice call | Ritu: *"One reminder. Then it comes to my team. We don't spam."* It needs her sign-off first |
| Real WhatsApp number | Meta verification takes over 5 days. The web chat uses the same API |
| Refunds, discounts | Nobody may promise them, so the agent cannot |
| Undoing a return | The parcel may already be moving, so a person decides |
| Predicting failures | No delivery outcomes in the data to learn from |

## 5. What the data and the sandbox told us that the call did not

1. **"RTO 31%" needs a definition.** If 18% of shipments fail first time, 31% cannot be of all shipments. We assume it means 31% *of NDR shipments*.
2. **902 of 2,000 failures (45%) happen between 9 pm and 8 am.** "Within 30 minutes" and "don't spam" collide, so these wait until 8 am.
3. **Fixing an address or switching to prepaid does not schedule a delivery.** The NDR stays open in the TMS. The agent must go on to collect a slot, or the parcel sits in the hub.
4. **Idempotency keys can hide a wrong booking.** Reusing a key with a new slot returns `200 OK` and keeps the *old* slot (details in decisions.md).
5. **The TMS accepts a re-attempt after a confirmed return**, and a pincode from another city. Our rules must protect us.
6. **All 151 "house number missing" addresses do have a number in the TMS.** The courier remark cannot be trusted blindly, so we ask the customer.

## 6. Risks

| Risk | Mitigation | Owner |
|---|---|---|
| Duplicate, wrong or overwritten re-attempt | Date read back; one key per *decision*; a look at the shipment before every write | FDE |
| Personal data reaching an LLM | Addresses parsed locally, never sent. Outbound prompts masked, checked, and visible in the console | FDE, Legal |
| Promise made to a customer | Replies are fixed templates. The check stops human agents too | FDE, Brands |
| TMS outage | Backoff, saved write queue, honest message, desk alert | Karan |
| Messaging someone who said STOP | Rule-based detection, checked before every send | Legal |
| "Rescued" looks good but RTO does not move | Hold-out, arrival question, delivery feed in week 1 | Ritu |

## 7. Questions to close with Ritu's team

1. What is the denominator behind 31%, and which brands and weeks does it cover?
2. Is 8 am to 9 pm acceptable for contact hours, with night failures messaged at 8 am?
3. Can we get delivered / RTO-received events? Until then, may we ask once "did it arrive?" after a booked slot?
4. After a booking, how late can a customer change the slot before the run sheet is printed?
5. May a delivery move to a different city, or does that always go to the desk?
