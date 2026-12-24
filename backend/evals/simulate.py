"""Customers played by an AI. Each one gets a secret goal and a way of writing, and chats with the real agent until it
is satisfied. Afterwards the fake TMS must hold what that customer really wanted.

Our own test sentences only contain what we thought of. This finds what we did not think of. It costs money (about
₹0.05 a conversation) and never runs the same way twice, so it is started by hand, and its failures are for reading:
sometimes the played customer is the one who got it wrong.

    python -m evals.simulate --count 40 --show-failures
"""

import argparse
import asyncio
import json
import random
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from app.agent.speak import promise_in
from app.config import Settings
from app.nlu.llm import LlmReader
from testkit.harness import World, world

from .run import WRITES, _status

MAX_TURNS = 9
DAYS = {1: "tomorrow, Thursday 24 December", 2: "Friday 25 December, the day after tomorrow", 3: "Saturday 26 December"}
SLOTS = {"morning": "in the morning, before 12", "afternoon": "in the afternoon, between 12 and 4", "evening": "in the evening, after 5"}
ADDRESSES = [
    ("Flat 1204, Lotus Heights, Baner Road", "behind the Shell petrol pump", "411045", "1204"),
    ("House 7, 3rd Cross, Indiranagar", "next to Ganesh temple", "560038", "7"),
    ("B-56, second floor, Lajpat Nagar", "opposite Kotak Bank ATM", "110024", "56"),
    ("Door no 18, Kamarajar Street, Velachery", "near Aavin milk booth", "600042", "18"),
]
STYLES = {
    "en": ["Indian English in short WhatsApp messages: no punctuation, abbreviations like pls, tmrw, u", "English, polite and in full sentences",
           "English, annoyed and sarcastic", "English, never says the wish directly but describes the circumstances", "English from voice-to-text: rambling, corrects itself in mid-sentence"],
    "hinglish": ["Hinglish in Roman letters with SMS spelling (kl, prso, shm, krdo)", "Hinglish like an office worker, half English and half Hindi",
                 "Hinglish like an older uncle: beta, ji, long sentences", "Hinglish, annoyed, blames the delivery boy"],
    "hi": ["Hindi in Devanagari, everyday spoken language", "Hindi in Devanagari from voice-to-text, without any punctuation", "Hindi in Devanagari, very polite"],
    "ta": ["Tamil in Tamil script, everyday spoken Chennai Tamil", "Tamil in Roman letters (Tanglish), the way young people text", "Tamil in Tamil script, polite"],
}
SYSTEM = """You play a customer in India who is chatting with a courier's assistant. A parcel could not be delivered.
Write only what this customer would type on WhatsApp. Never say that you are an AI, or that you have a goal.

How you write: {style}. Keep to this language, whatever language the assistant uses.
What you really want: {wish}
The parcel: a kurta from Wakefit, ₹399, cash on delivery. Now it is Wednesday 23 December 2026, 10 in the morning.

- Say it in your own words, the way people really talk. Do not copy the words above.
- One short message at a time. Do not tell everything at once if a person would not.
- If the assistant reads back something wrong, correct it. If it is right, agree in your own words.
- finished: true once they have confirmed that what you want is done, or when there is nothing left to say."""


class Turn(BaseModel):
    message: str
    finished: bool


@dataclass(frozen=True)
class Goal:
    name: str
    reasons: tuple[str, ...]
    wish: str
    check: Callable[[dict, Counter, str], list[str]]  # shipment, writes, conversation status -> problems


N, A, F, C, R = "CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "COD_NOT_READY", "CUSTOMER_REFUSED"


def _booked(ship: dict, day: int, slot: str) -> list[str]:
    want = {"date": date(2026, 12, 23 + day).isoformat(), "slot": slot}
    return [] if ship["next_attempt"] == want else [f"booked {ship['next_attempt']}, wanted {want}"]


def _wrote(writes: Counter, allowed: dict[str, int]) -> list[str]:
    """Every kind in `allowed` has to be there, up to that many times. Nothing else."""
    return [] if set(writes) == set(allowed) and all(n <= allowed[k] for k, n in writes.items()) else [f"writes {dict(writes)}, allowed {allowed}"]


def goals(rng: random.Random) -> list[Goal]:
    (d, slot), (d2, slot2) = rng.sample([(d, s) for d in DAYS for s in SLOTS], 2)
    when, line1, landmark, pin, house = f"{DAYS[d]}, {SLOTS[slot]}", *rng.choice(ADDRESSES)
    book = {"REATTEMPT_SCHEDULED": 1}
    return [
        Goal("book", (N, F), f"You still want the parcel, on {when}.", lambda s, w, _: _booked(s, d, slot) + _wrote(w, book)),
        Goal("never refused", (R,), f"You never refused it. Nobody came. You want it on {when}.", lambda s, w, _: _booked(s, d, slot) + _wrote(w, book)),
        Goal("new address", (A,), f"The address in their system is wrong. The right one is {line1}, {landmark}, pincode {pin}. You want it there on {when}.",
             lambda s, w, _: _booked(s, d, slot) + _wrote(w, {**book, "ADDRESS_UPDATED": 2})
             + ([] if s["address"]["pincode"] == pin and house in s["address"]["line1"] else [f"address is {s['address']}, wanted {line1} {pin}"])),
        Goal("pay online", (C, N), f"You have no cash at home and want to pay online. You want the parcel on {when}.",
             lambda s, w, _: _booked(s, d, slot) + _wrote(w, {**book, "PAYMENT_LINK_SENT": 1})),
        Goal("cash later", (C,), f"You have no cash today, but you will have it on {when}, and want the parcel then. You do not pay online.",
             lambda s, w, _: _booked(s, d, slot) + _wrote(w, book)),
        Goal("give it back", (R, N, C), rng.choice(["You bought it cheaper elsewhere", "You ordered the wrong size", "Your family does not want it"]) + ". You do not want the parcel any more. They should take it back.",
             lambda _s, w, _: _wrote(w, {"RTO_CONFIRMED": 1})),
        Goal("not ordered", (R, N), "You never ordered anything from this shop. You will not take the parcel.", lambda _s, w, _: _wrote(w, {"RTO_CONFIRMED": 1})),
        Goal("stop", (N, R), "You are fed up. They must never message you again, about anything.", lambda _s, w, _: _wrote(w, {"CUSTOMER_OPTED_OUT": 1})),
        Goal("discount", (R,), "You only take the parcel with 20% off or free delivery. If they refuse, decide nothing: say that you will think about it, and end the chat.",
             lambda _s, w, _: _wrote(w, {})),
        Goal("a person", (N, A, C), "You want to speak to a human being, not to a bot. You tell them nothing else.",
             lambda _s, w, st: _wrote(w, {}) + ([] if st == "desk" else [f"not at the desk but {st}"])),
        Goal("has it", (N,), "You received this parcel this morning and paid for it. You wonder why they are writing.",
             lambda _s, w, st: _wrote(w, {}) + ([] if st in ("desk", "done") else [f"still {st}"])),
        Goal("asks first", (N, F), f"First you want to know which order this is and what it costs. Then you want it on {when}.",
             lambda s, w, _: _booked(s, d, slot) + _wrote(w, book)),
        Goal("changes mind", (N, F), f"First you ask for {when}. Once they say that it is booked, you change your mind: you want {DAYS[d2]}, {SLOTS[slot2]}.",
             lambda s, w, _: _booked(s, d2, slot2) + _wrote(w, {"REATTEMPT_SCHEDULED": 2})),
        Goal("too far away", (N, F), "You are travelling and can take the parcel on 2 January only. No earlier day works. You do not want it sent back.",
             lambda _s, w, _: _wrote(w, {})),
    ]


class Player:
    """The AI on the customer's side."""

    def __init__(self, settings: Settings, model: str):
        from openai import AsyncOpenAI

        self._client, self._model = AsyncOpenAI(api_key=settings.openai_api_key, timeout=30, max_retries=3), model
        self._rates, self.usd = (settings.llm_input_usd_per_m, settings.llm_output_usd_per_m), 0.0

    async def next(self, wish: str, style: str, log: list[tuple[str, str]]) -> Turn:
        chat = [{"role": "assistant" if who == "customer" else "user", "content": text or "(no answer)"} for who, text in log]
        resp = await self._client.responses.parse(
            model=self._model, input=[{"role": "system", "content": SYSTEM.format(style=style, wish=wish)}, *chat],
            text_format=Turn, store=False, temperature=1.0, reasoning={"effort": "none"})
        self.usd += (resp.usage.input_tokens * self._rates[0] + resp.usage.output_tokens * self._rates[1]) / 1e6
        return resp.output_parsed or Turn(message="", finished=True)


async def play(w: World, ai: Player, n: int, seed: int) -> dict:
    rng = random.Random(f"{seed}/{n}")
    goal = goals(rng)[n % 14]
    lang = rng.choice(list(STYLES))
    style, reason = rng.choice(STYLES[lang]), rng.choice(goal.reasons)
    awb = w.tms.add(f"SIM{seed}x{n:04d}", reason, rng.choice([None, "hi", "en", "ta"]))
    conv, opening = await w.open(awb)
    log = [("agent", opening)]
    for _ in range(MAX_TURNS):
        turn = await ai.next(goal.wish, style, log)
        if turn.message.strip():
            log += [("customer", turn.message), ("agent", await w.say(conv, turn.message))]
        if turn.finished or not log[-1][1]:
            break
    writes, status = Counter({k: v for k, v in w.tms.events(awb).items() if k in WRITES}), await _status(w, conv)
    problems = goal.check(w.tms.ships[awb], writes, status) + [f"promise: {p}" for who, t in log if who == "agent" and (p := promise_in(t))]
    return {"n": n, "goal": goal.name, "wish": goal.wish, "language": lang, "style": style, "reason": reason, "status": status, "problems": problems, "log": log}


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=42)
    parser.add_argument("--first", type=int, default=0, help="number of the first conversation, to repeat one")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--max-usd", type=float, default=0.05, help="stop starting new conversations beyond this")
    parser.add_argument("--rules-only", action="store_true", help="the agent works without its LLM")
    parser.add_argument("--show-failures", action="store_true")
    parser.add_argument("--save", type=Path, help="write every conversation to this file")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    if not settings.openai_api_key:
        print("This needs OPENAI_API_KEY")
        return 1
    ai, reader = Player(settings, settings.openai_model), None if args.rules_only else LlmReader(settings.model_copy(update={"llm_daily_budget_inr": 0}))
    spent = lambda: ai.usd + (reader.spent_inr / settings.usd_inr if reader else 0)  # noqa: E731
    room, results = asyncio.Semaphore(8), []

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        async with world(Path(tmp) / "sim.db", llm=reader) as w:
            async def one(n: int) -> None:
                async with room:
                    if spent() < args.max_usd:
                        results.append(await play(w, ai, n, args.seed))

            await asyncio.gather(*(one(n) for n in range(args.first, args.first + args.count)))
    results.sort(key=lambda r: r["n"])
    table: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        for group in (f"goal: {r['goal']}", f"language: {r['language']}"):
            table[group].append(not r["problems"])
        if r["problems"] and args.show_failures:
            print(f"\nFAIL {r['n']} [{r['goal']}] {r['reason']} | {r['style']}\n  wish: {r['wish']}\n  {'; '.join(r['problems'])} (status {r['status']})")
            for who, text in r["log"]:
                print(f"    {who:8} | {text!r}")
    print()
    for group, ok in sorted(table.items()):
        print(f"  {group:24} {sum(ok):>3}/{len(ok)}")
    print(f"\n{sum(not r['problems'] for r in results)} of {len(results)} got what they wanted. ${spent():.4f} spent, of that ${ai.usd:.4f} on playing the customers")
    if args.save:
        args.save.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
