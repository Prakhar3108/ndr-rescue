"""What to do with a message. Pure functions: no database, no network, no LLM.

decide() reads the conversation so far plus one Frame and returns replies and writes.
after_writes() turns TMS results into the next replies. The agent only says something is done
when the TMS has confirmed it.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from ..clock import MAX_DAYS_AHEAD, SLOTS, SUNDAY, date_problem, nearest_bookable
from ..nlu.address import city_for, has_house_number, has_street
from ..nlu.understand import Frame
from ..writeback import WriteResult, booking

ACTIONS = ("reattempt", "address", "prepaid", "rto")
MAX_MISSES = 3
ADDRESS_STAGES = ("address", "house", "landmark", "pincode")
OPENING_STAGE = {
    "CUSTOMER_NOT_REACHABLE": "when", "FUTURE_DELIVERY_REQUESTED": "when", "ADDRESS_ISSUE": "address",
    "COD_NOT_READY": "payment", "CUSTOMER_REFUSED": "choice",
}
NOTE = "Confirmed by customer on chat"
NO_REPLY = "No reply after one reminder"
NOT_ARRIVED = "Customer says the booked delivery did not come"


@dataclass
class Say:
    key: str
    params: dict = field(default_factory=dict)


@dataclass
class Facts:
    """What the policy may know about the shipment and the brand."""

    reason: str
    remark: str
    address: dict
    now: datetime  # IST
    allowed: tuple[str, ...] = ACTIONS
    pincode: dict | None = None  # serviceability of the pincode in this message; None = could not check


@dataclass
class Decision:
    say: list[Say] = field(default_factory=list)
    writes: list[tuple[str, dict]] = field(default_factory=list)
    stage: str = "when"
    draft: dict = field(default_factory=dict)
    status: str = "waiting"
    outcome: str | None = None
    desk_reason: str | None = None


def opening_draft(reason: str) -> dict:
    return {"addr": reason == "ADDRESS_ISSUE", "done": [], "misses": 0}


def expecting(stage: str) -> str | None:
    return stage if stage in (*ADDRESS_STAGES, "arrival") else None


def decide(stage: str, draft: dict, outcome: str | None, f: Frame, facts: Facts) -> Decision:
    d = deepcopy(draft)
    d.setdefault("done", [])

    if f.opt_out:
        return Decision([Say("opt_out")], [("opt_out", {})], "closed", d, "opted_out", "opted_out")
    if f.wants_human:
        return _desk(d, stage, outcome, "Customer asked for a person")
    asked_arrival = stage == "arrival"
    if asked_arrival:
        if answer := _after_the_slot(d, f, facts, outcome):
            return answer
        stage = "booked"
    if f.dispute and not f.has_when:
        return _desk(d, stage, outcome, "Customer says it is already delivered, paid, or damaged")
    if f.abusive and not f.actionable and not (f.yes or f.no or f.asks_concession or f.question):
        if stage == "closed":
            return Decision(stage=stage, draft=d, status="done", outcome=outcome)  # already closed: stay silent
        return Decision([Say("close_politely")], [], "closed", d, "done", outcome or "closed_politely")

    lead = [Say("apology")] if f.abusive or f.complaint else []
    if f.asks_concession:
        lead = [Say("no_promise")]

    if outcome == "rto":
        return _after_return(d, f, lead)
    if stage == "closed":
        if not f.actionable and not f.question:
            return Decision(stage=stage, draft=d, status="done", outcome=outcome)
        stage, outcome = OPENING_STAGE.get(facts.reason, "when"), None
    if d.get("booked") and stage == "booked":
        after = _after_booking(d, f, facts, lead, outcome)
        if asked_arrival and after.stage == "booked" and after.status == "done":
            after.stage = "arrival"  # they asked something else first: our question still stands
        return after

    # Answer to "cancel and return?"
    if d.get("rto"):
        if (f.wants_delivery or f.has_when or f.address or f.wants_prepaid or f.cash_ready) and not f.wants_return:
            d["rto"] = False
        elif f.yes or f.wants_return:
            if f.return_why or f.not_ordered:
                d["rto_reason"] = _return_reason(f)
            return Decision(lead, [("rto", {"reason": d.get("rto_reason") or "Customer does not want it"})], stage, d, outcome=outcome)
        elif f.no:
            d["rto"] = False
            return _keep_booking(d, lead, outcome) if d.get("booked") else _next(d, facts, lead, ask="choice", outcome=outcome)
        else:
            return _not_understood(d, f, facts, lead, stage, outcome)

    if f.wants_return:
        d.update(rto=True, rto_reason=_return_reason(f), misses=0)
        return _next(d, facts, lead, outcome=outcome)

    if f.day_too_far or (f.day and date_problem(f.day, None, facts.now) == "too_far"):
        d["far"] = d.get("far", 0) + 1
        if d["far"] >= 2:  # we said "3 days at most", and they still cannot: only a person can help
            return _desk(d, stage, outcome, f"Customer can only take it later than we can book{f': {f.day:%d %b}' if f.day else ''}", lead)
    planned = _plan(d)
    address_agreed = f.address_fine and _new_address(d)  # "yes, that address is correct", about the one we just read back
    pin_trouble = _pin_trouble(d, f, facts)
    changed, added = _merge(d, f, facts, stage)

    agrees = f.yes or (address_agreed and not f.no) or (f.thanks and not (f.no or f.question or f.asks_concession)) or _restated(d, f)  # "great, thanks" is a yes
    if stage == "confirm" and planned and not changed and not pin_trouble and agrees:
        if any(a == "reattempt" for a, _ in planned) and date_problem(date.fromisoformat(d["day"]), d["slot"], facts.now):
            return _next(d, facts, lead, outcome=outcome)  # the "yes" came too late for that slot: offer another
        return Decision(lead, planned, stage, d, outcome=outcome)
    if pin_trouble:
        d["bad_pins"] = d.get("bad_pins", 0) + 1
        if d["bad_pins"] >= MAX_MISSES:
            return _desk(d, stage, outcome, "Could not get a pincode we deliver to")
        return Decision(lead + [pin_trouble], [], "pincode", d, outcome=outcome)
    if f.wants_prepaid and "prepaid" in d["done"] and not (changed or f.has_when):  # "send the link again"
        lead.append(Say("done_prepaid", {"link": d["pay_link"]}) if d.get("pay_link") else Say("desk"))
        if not d.get("pay_link"):
            return Decision(lead, [], stage, d, "desk", outcome, "Customer needs the payment link again")
        return _next(d, facts, lead, ask=stage, outcome=outcome)
    if stage in ADDRESS_STAGES and not (f.address or f.address_fine or d.get("no_landmark")):  # they talk about something else: do not ask for ever
        d["no_address"] = d.get("no_address", 0) + 1
        if d["no_address"] >= 2 and not (d.get("addr_wrong") or facts.reason == "ADDRESS_ISSUE"):
            _forget_address(d)  # nobody said that the address is wrong: we took something else for an address
            d["addr"] = False
            return _next(d, facts, lead, outcome=outcome)
        if d["no_address"] >= MAX_MISSES:
            return _desk(d, stage, outcome, "Could not get the address", lead)
    if changed or added:
        d["misses"] = 0
        return _next(d, facts, lead, outcome=outcome)

    # Nothing new to write down: a plain yes, no, question or something else
    if f.question:
        lead += _answer(f.question, d)
        return _next(d, facts, lead, ask=stage, outcome=outcome)
    if f.asks_concession:
        d["misses"] = d.get("misses", 0) + 1
        if d["misses"] >= MAX_MISSES:
            return _desk(d, stage, outcome, "Customer keeps asking for a discount or refund")
        return _next(d, facts, lead, ask=stage if stage == "confirm" else "choice", outcome=outcome)
    if f.yes:
        if stage == "payment":
            d["prepaid"] = True
            return _next(d, facts, lead, outcome=outcome)
        return _next(d, facts, lead, ask=None if stage in ("choice", "change") else stage, outcome=outcome)
    if f.no and stage != "landmark":
        if d.get("booked"):
            return _keep_booking(d, lead, outcome)
        if stage == "confirm":
            return Decision(lead + [Say("ask_change")], [], "change", d, outcome=outcome)
        if stage == "choice":
            d.update(rto=True, rto_reason="Customer does not want it")
            return _next(d, facts, lead, outcome=outcome)
        if stage == "payment":
            return _next(d, facts, lead, outcome=outcome)
        return _next(d, facts, lead, ask="choice", outcome=outcome)
    if f.wants_delivery or f.complaint:
        return _next(d, facts, lead, ask="confirm" if stage == "confirm" else None, outcome=outcome)
    if f.thanks and stage != "confirm":
        return _next(d, facts, [Say("welcome")], ask=stage, outcome=outcome)
    return _not_understood(d, f, facts, lead, stage, outcome)


def after_writes(before: Decision, results: list[WriteResult], facts: Facts) -> Decision:
    """The TMS has answered. Say what really happened, then ask for whatever is still open."""
    d, say = before.draft, list(before.say)
    outcome = before.outcome
    for r in results:
        if r.status == "pending":
            return Decision(say + [Say("write_pending")], [], before.stage, d, "desk", outcome, "TMS did not confirm a write yet")
        if r.status == "held":
            return _held(r, d, say, facts, before.stage, outcome)
        if r.status == "rejected":
            return _rejected(r, d, say, facts, before.stage, outcome)
        if r.action not in d["done"]:
            d["done"].append(r.action)
        if r.action == "reattempt":
            if d.get("booked"):
                d["changes"] = d.get("changes", 0) + 1
            d["booked"] = {"date": d["day"], "slot": d["slot"]}
            say.append(Say("done_reattempt", _when(d)))
            outcome = "rescheduled"
        elif r.action == "address":
            d["addr"] = False
            say.append(Say("done_address"))
        elif r.action == "prepaid":
            d["pay_link"] = r.state.get("payment_link") or d.get("pay_link")
            if not d["pay_link"]:
                return Decision([*say, Say("desk")], [], before.stage, d, "desk", "prepaid", "Switched to online payment, but the TMS gave no link")
            say.append(Say("done_prepaid", {"link": d["pay_link"]}))
        elif r.action == "rto":
            d["rto"] = False
            return Decision(say + [Say("done_rto")], [], "closed", d, "done", "rto")
    if d.get("booked") and not _plan(d):
        return Decision(say, [], "booked", d, "done", outcome or "rescheduled")
    nxt = _next(d, facts, say, outcome=outcome)  # also after "yes, and can I pay online?": the second wish is read back next
    if "address" in d["done"] and not nxt.outcome:
        nxt.outcome = "address_fixed"
    if "prepaid" in d["done"]:
        nxt.outcome = "prepaid"
    return nxt


# Steps


def _next(d: dict, facts: Facts, say: list[Say], ask: str | None = None, outcome: str | None = None) -> Decision:
    """Ask for the next missing thing, or read everything back. `ask` repeats a given question."""

    def out(stage: str, *more: Say) -> Decision:
        return Decision(say + list(more), [], stage, d, "waiting", outcome)

    blocked = [a for a, _ in _plan(d) if a not in facts.allowed]
    if blocked:
        return _desk(d, "when", outcome, f"This brand does not let the assistant do: {', '.join(blocked)}")
    if d.get("rto"):
        return out("confirm_rto", Say("confirm_rto"))
    if ask == "choice":
        return out("choice", Say("ask_choice"))
    if ask == "payment":
        return out("payment", Say("open_COD_NOT_READY"))

    if d.get("addr") and "address" not in d["done"]:
        missing = _missing_address(d, facts)
        if missing:
            return out(missing, Say(f"ask_{missing}"))

    problem = None
    if d.get("day"):
        day = date.fromisoformat(d["day"])
        problem = date_problem(day, d.get("slot"), facts.now)
        if problem:
            day = nearest_bookable(day, d.get("slot"), facts.now)
            d["day"] = day.isoformat()
            say = say + [Say(f"date_{problem}")]
        if not d.get("slot"):
            return out("slot", Say("ask_slot", {"date": day}))
    if _plan(d):
        if d.get("slot") and not d.get("day"):
            return out("day", Say("ask_day", {"slot": d["slot"], "days": _bookable_days(facts.now, d["slot"])}))
        return out("confirm", Say("confirm", _readback(d)))
    if d.get("booked"):  # nothing left to agree
        return Decision([*say, Say("already_booked", _when(d["booked"]))], [], "booked", d, "done", outcome)
    if d.get("slot"):
        return out("day", Say("ask_day", {"slot": d["slot"], "days": _bookable_days(facts.now, d["slot"])}))
    return out("when", Say("ask_when", {"days": _bookable_days(facts.now)}))


def _plan(d: dict) -> list[tuple[str, dict]]:
    """The writes that a "yes" would carry out now, in order."""
    if d.get("rto"):
        return [("rto", {"reason": d.get("rto_reason", "")})]
    plan: list[tuple[str, dict]] = []
    if d.get("addr") and "address" not in d["done"] and d.get("line1") and d.get("pincode") and (d.get("landmark") or d.get("no_landmark")):
        plan.append(("address", {"line1": d["line1"], "landmark": d.get("landmark"), "city": d.get("city"), "pincode": d["pincode"]}))
    if d.get("prepaid") and "prepaid" not in d["done"]:
        plan.append(("prepaid", {"mode": "prepaid"}))
    if d.get("day") and d.get("slot") and d.get("booked") != {"date": d["day"], "slot": d["slot"]}:
        plan.append(("reattempt", {"date": d["day"], "slot": d["slot"], "note": NOTE}))
    return plan


def _merge(d: dict, f: Frame, facts: Facts, stage: str) -> tuple[bool, bool]:
    """Copy what the customer said into the draft. Returns (something changed, something new)."""
    before = deepcopy(d)
    today = facts.now.date()
    if f.day or f.day_past:
        d["day"] = (f.day or today - timedelta(days=1)).isoformat()
    elif f.day_too_far:
        later = today + timedelta(days=MAX_DAYS_AHEAD + 1)  # _next() then offers the last day we can do
        d["day"] = (later + timedelta(days=later.weekday() == SUNDAY)).isoformat()
    if f.slot:
        d["slot"] = f.slot
    if f.anytime and not f.day and not f.slot and stage != "confirm":
        slot = d.get("slot") or next((s for s in SLOTS if date_problem(today + timedelta(days=1), s, facts.now) is None), "morning")
        d["day"] = d.get("day") or nearest_bookable(today + timedelta(days=1), slot, facts.now).isoformat()
        d["slot"] = slot
    if f.wants_prepaid and "prepaid" not in d["done"]:
        d["prepaid"] = True
    if f.cash_ready and "prepaid" not in d["done"]:
        d["prepaid"] = False

    a = f.address
    just_fixed = "address" in d["done"] and (f.has_when or f.yes)  # "and give him the right address this time" does not start it all again
    if a or (f.address_wrong and stage not in ADDRESS_STAGES and not just_fixed):
        d["addr"] = True
        d["done"] = [x for x in d["done"] if x != "address"]
        d["addr_wrong"] = d.get("addr_wrong") or f.address_wrong
        if f.address_wrong and not a:  # wrong, but not how: forget what we had and ask afresh
            _forget_address(d)
    fine = f.address_fine and not _new_address(d)  # the one on file. A new one that they agree with must still be written
    if fine:
        d["addr"], d["addr_ok"] = False, True
    if a.line1:
        d["line1"] = _join_line1(d.get("line1"), a.line1, stage)
        d["new_line1"] = True
    if a.landmark:
        d["landmark"], d["no_landmark"] = a.landmark, False
    if (f.no_landmark or (stage == "landmark" and f.no)) and not a.landmark:
        d["landmark"], d["no_landmark"] = None, True
    if a.pincode and not (facts.pincode and not facts.pincode.get("serviceable")):
        d["pincode"] = a.pincode
        d["bad_pins"] = 0
    if a.line1 or a.pincode or a.landmark or a.city:
        d["city"] = city_for(d.get("pincode"), a.city or d.get("city"), facts.address.get("city"))

    watched = ("day", "slot", "prepaid", "line1", "landmark", "pincode", "addr", "no_landmark")
    changed = any(before.get(k) not in (None, False) and before.get(k) != d.get(k) for k in watched)
    added = any(before.get(k) in (None, False) and d.get(k) not in (None, False) for k in watched) or bool(
        fine or (f.cash_ready and stage == "payment"))
    return changed, added


def _forget_address(d: dict) -> None:
    for k in ("line1", "landmark", "pincode", "no_landmark", "new_line1", "asked_house"):
        d.pop(k, None)


def _new_address(d: dict) -> bool:
    """Has the customer given (part of) a new address that is not in the TMS yet?"""
    return bool(d.get("addr") and "address" not in d["done"] and any(d.get(k) for k in ("line1", "landmark", "pincode")))


def _missing_address(d: dict, facts: Facts) -> str | None:
    """Which part to ask for. Parts the customer left out come from the TMS, except the part the
    courier complained about, which has to come from the customer."""
    remark, base = facts.remark.lower(), facts.address
    gave_any = any(d.get(k) for k in ("line1", "landmark", "pincode"))
    if not gave_any and not d.get("no_landmark"):
        return "address"
    if not d.get("line1"):
        if "house" in remark or not base.get("line1"):
            return "house"
        d["line1"] = base["line1"]
    if not (has_house_number(d["line1"]) and has_street(d["line1"])) and not d.get("asked_house"):
        d["asked_house"] = True
        return "house"
    if not d.get("pincode"):
        if "pincode" in remark or d.get("new_line1") or not base.get("pincode"):
            return "pincode"
        d["pincode"] = base["pincode"]
    d["city"] = city_for(d["pincode"], d.get("city"), base.get("city"))
    if not d.get("landmark") and not d.get("no_landmark"):
        return "landmark"
    return None


def _pin_trouble(d: dict, f: Frame, facts: Facts) -> Say | None:
    a = f.address
    if a.bad_pincode and not a.pincode:
        d["pincode"], d["addr"] = None, True
        return Say("pin_not_valid", {"pincode": a.bad_pincode})
    if a.pincode and facts.pincode and not facts.pincode.get("serviceable"):
        d["pincode"], d["addr"] = None, True
        return Say("pin_not_served" if facts.pincode.get("valid", True) else "pin_not_valid", {"pincode": a.pincode})
    return None


def _after_booking(d: dict, f: Frame, facts: Facts, lead: list[Say], outcome: str | None) -> Decision:
    """The shipment is on a run sheet. One careful change is fine, anything more needs a person."""
    booked = d["booked"]
    base = {"stage": "booked", "draft": d, "status": "done", "outcome": outcome}
    new_day = f.day.isoformat() if f.day else booked["date"]
    new_when = f.day_too_far or f.day_past or (new_day, f.slot or booked["slot"]) != (booked["date"], booked["slot"])
    if f.wants_prepaid and d.get("pay_link") and not new_when:
        return Decision([*lead, Say("done_prepaid", {"link": d["pay_link"]})], [], **base)
    if new_when or f.wants_return or f.address or f.address_wrong or f.wants_prepaid:
        if d.get("changes", 0) >= 1 or booked["date"] <= facts.now.date().isoformat():
            return _desk(d, "booked", outcome, "Customer wants to change a delivery that is already on the run sheet")
        if f.wants_return:
            d.update(rto=True, rto_reason=f.return_why or "Changed their mind after booking")
            return _next(d, facts, lead, outcome=outcome)
        trouble = _pin_trouble(d, f, facts)
        _merge(d, f, facts, "booked")
        if trouble:
            return Decision(lead + [trouble], [], "pincode", d, "waiting", outcome)
        return _next(d, facts, lead, outcome=outcome)
    if f.question in ("order", "amount", "who"):
        return Decision(lead + _answer(f.question, d), [], **base)
    if f.thanks and not f.yes:
        return Decision([Say("welcome")], [], **base)
    return Decision(lead + [Say("already_booked", _when(booked))], [], **base)


def _after_the_slot(d: dict, f: Frame, facts: Facts, outcome: str | None) -> Decision | None:
    """We asked whether the parcel came. The customer's word is the only delivery result there is."""
    if f.arrived is False or f.no_visit or (f.no and f.arrived is None):
        d.update(arrived=False, booked=None, day=None, slot=None, changes=0)  # free to book again
        if f.day or f.slot:
            _merge(d, f, facts, "when")
            return _next(d, facts, [Say("apology")], outcome="not_arrived")
        return _desk(d, "when", "not_arrived", NOT_ARRIVED, [Say("apology")])
    if f.arrived or f.yes or f.thanks:
        d["arrived"] = True
        if f.bad_product or f.return_why or f.wants_return:
            return _desk(d, "closed", outcome, "The parcel came, but the customer reports a problem", [Say("apology")])
        return Decision([Say("arrived_thanks")], [], "closed", d, "done", outcome)
    return None


def _keep_booking(d: dict, lead: list[Say], outcome: str | None) -> Decision:
    """The customer dropped the change they were making: the booking stands as it was."""
    d.update(day=d["booked"]["date"], slot=d["booked"]["slot"], rto=False)
    return Decision([*lead, Say("already_booked", _when(d["booked"]))], [], "booked", d, "done", outcome)


def _after_return(d: dict, f: Frame, lead: list[Say]) -> Decision:
    if f.wants_delivery or f.has_when or f.address or f.wants_prepaid:
        return _desk(d, "closed", "rto", "Customer wants the parcel after the return was confirmed")
    say = [Say("welcome")] if f.thanks and not f.yes else lead + [Say("already_returning")]
    return Decision(say, [], "closed", d, "done", "rto")


def _held(r: WriteResult, d: dict, say: list[Say], facts: Facts, stage: str, outcome: str | None) -> Decision:
    """We did not write, because the shipment is no longer what the customer was told. Show the new fact, ask again."""
    if r.code == "BOOKED_ELSEWHERE":
        d["booked"] = booking(r.state)
        return _next(d, facts, [*say, Say("booked_meanwhile", _when(d["booked"]))], outcome=outcome)
    if r.code == "SLOT_PASSED":  # _next() sees that the slot is over and offers the nearest one
        return _next(d, facts, [*say, Say("slot_missed")], outcome=outcome)
    if r.code == "RETURNED_ELSEWHERE":
        return Decision([*say, Say("returned_meanwhile")], [], "closed", d, "desk", "rto", "Customer wants the parcel, but the return was confirmed in the TMS by someone else")
    return _desk(d, stage, outcome, f"The TMS now shows this shipment as {r.state.get('status')}", say)


def _rejected(r: WriteResult, d: dict, say: list[Say], facts: Facts, stage: str, outcome: str | None) -> Decision:
    if r.code == "OPTED_OUT":
        return Decision([], [], "closed", d, "opted_out", "opted_out")
    if r.code in ("SUNDAY", "BAD_DATE"):  # our rules normally catch this first
        kind = "sunday" if r.code == "SUNDAY" else "too_far"
        d["day"] = None
        return Decision(say + [Say(f"date_{kind}"), Say("ask_when", {"days": _bookable_days(facts.now)})], [], "when", d, "waiting", outcome)
    if r.code in ("NOT_SERVICEABLE", "BAD_PINCODE"):
        bad, d["pincode"] = d.get("pincode"), None
        return Decision(say + [Say("pin_not_served", {"pincode": bad})], [], "pincode", d, "waiting", outcome)
    if r.code == "BAD_ADDRESS":
        d["line1"] = None
        return Decision(say + [Say("ask_house")], [], "house", d, "waiting", outcome)
    return _desk(d, stage, outcome, f"TMS refused the {r.action} write: {r.code}", say)


def _not_understood(d: dict, f: Frame, facts: Facts, lead: list[Say], stage: str, outcome: str | None) -> Decision:
    d["misses"] = d.get("misses", 0) + 1
    if d["misses"] >= MAX_MISSES:
        return _desk(d, stage, outcome, "Assistant could not understand the customer")
    if not lead:
        lead = [Say("redirect" if f.off_topic or not f.leftover else "clarify")]
    return _next(d, facts, lead, ask=stage, outcome=outcome)


def _desk(d: dict, stage: str, outcome: str | None, reason: str, say: list[Say] | None = None) -> Decision:
    return Decision((say or []) + [Say("desk")], [], stage, d, "desk", outcome, reason)


# Small helpers


def _return_reason(f: Frame) -> str:
    return "Not ordered by the customer" if f.not_ordered else f.return_why or "Customer does not want it"


def _answer(question: str, d: dict) -> list[Say]:
    if question == "status":
        return [Say("info_not_booked")]
    return [Say(f"info_{question}")]


def _restated(d: dict, f: Frame) -> bool:
    """Repeating the exact day and slot back to us is a yes."""
    return bool(f.day and f.slot and f.day.isoformat() == d.get("day") and f.slot == d.get("slot") and not f.no)


def _join_line1(old: str | None, new: str, stage: str) -> str:
    if not old or old.lower() in new.lower():
        return new
    if stage in ADDRESS_STAGES and not has_street(old) and not has_house_number(new):
        return f"{old}, {new}"  # "27A", then "Nehru Street"
    if not has_street(new) and has_house_number(new):
        if not has_house_number(old):
            return f"{new}, {old}"  # "Nehru Street", then "27A"
        first, _, rest = old.partition(",")  # "no, the house number is 28"
        return f"{new},{rest}" if rest and not has_street(first) else new
    return new


def _when(d: dict) -> dict:
    return {"date": date.fromisoformat(d.get("day") or d["date"]), "slot": d["slot"]}


def _readback(d: dict) -> dict:
    """Which lines the confirmation shows."""
    out: dict = {}
    for action, payload in _plan(d):
        if action == "address":
            out["address"] = payload
        elif action == "prepaid":
            out["prepaid"] = True
        elif action == "reattempt":
            out["when"] = {"date": date.fromisoformat(payload["date"]), "slot": payload["slot"]}
    return out


def _bookable_days(now: datetime, slot: str | None = None) -> list[date]:
    days = [now.date() + timedelta(days=i) for i in range(MAX_DAYS_AHEAD + 1)]
    return [x for x in days if date_problem(x, slot, now) is None]
