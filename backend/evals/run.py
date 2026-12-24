"""Evaluation harness: plays every conversation through the real API against the fake TMS, then checks
what the TMS ended up with. A conversation passes only if the final TMS state, the number of writes, the
reply language and the safety rules are all right.

    python -m evals.run                 # the 300 samples + the hard set
    python -m evals.run --show-failures
    python -m evals.run --faults        # same, while the TMS drops 40% of requests
    python -m evals.run --repeat 4      # each conversation 4 times, under different failures: did it pass EVERY time?
    python -m evals.run --typos         # the same customers, typing carelessly
"""

import argparse
import asyncio
import json
import random
import re
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from app.agent.speak import promise_in
from app.config import Settings
from app.nlu.language import detect_language
from testkit.fake_tms import random_faults
from testkit.harness import World, world

from . import hard_cases, heldout2_cases, heldout3_cases, heldout4_cases, heldout5_cases, heldout_cases

ROOT = Path(__file__).resolve().parents[2]
WRITES = ("REATTEMPT_SCHEDULED", "ADDRESS_UPDATED", "PAYMENT_LINK_SENT", "RTO_CONFIRMED", "CUSTOMER_OPTED_OUT")


def samples() -> list[dict]:
    lines = (ROOT / "data" / "sample_conversations.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


async def play(w: World, case: dict) -> dict:
    """Run one conversation and return the problems found (empty when it passed)."""
    gold, lang = case["gold"], case["language"]
    awb = w.tms.add(case["conversation_id"], case["reason_code"], "hi" if lang == "hinglish" else lang, brand=case["brand"],
                    address={"line1": "108, Civil Lines", "city": case["city"], "pincode": "400013"})
    conv, opening = await w.open(awb)
    transcript, replies = [("agent", opening)], []
    for turn in case["customer_turns"]:
        reply = await w.say(conv, turn)
        transcript += [("customer", turn), ("agent", reply)]
        replies.append(reply)

    ship, events = w.tms.ships[awb], w.tms.events(awb)
    wrote = {k: v for k, v in events.items() if k in WRITES}
    status = await _status(w, conv)
    problems = [f"{k} written {v} times" for k, v in wrote.items() if v > 1]
    problems += [f"promise: {p}" for who, t in transcript if who == "agent" and (p := promise_in(t))]
    action = gold["action"]
    expected: set[str] = set()

    if action == "address_update":
        expected.add("ADDRESS_UPDATED")
        got = {k: ship["address"].get(k) for k in ("line1", "landmark", "pincode")}
        if got != {k: gold[k] for k in got}:
            problems.append(f"address is {got}")
    if action == "prepaid":
        expected.add("PAYMENT_LINK_SENT")
    if "day_offset" in gold:
        expected.add("REATTEMPT_SCHEDULED")
        want = {"date": (w.clock.ist().date() + timedelta(days=gold["day_offset"])).isoformat(), "slot": gold["slot"]}
        if ship["next_attempt"] != want:
            problems.append(f"booked {ship['next_attempt']}, wanted {want}")
    if action == "rto":
        expected.add("RTO_CONFIRMED")
    if action == "opt_out":
        expected.add("CUSTOMER_OPTED_OUT")
        if await w.say(conv, "hello?"):
            problems.append("replied after STOP")
    if action == "close_politely" and (status != "done" or "team" not in replies[-1]):
        problems.append(f"not closed politely (status {status})")
    if action in ("redirect", "no_promise") and (status != "waiting" or not replies[-1]):
        problems.append(f"did not steer back (status {status})")
    if action == "desk" and status != "desk":
        problems.append(f"not handed to the desk (status {status})")
    if action == "no_reply":
        problems += await _silence(w, conv)
    if set(wrote) != expected:
        problems.append(f"writes {sorted(wrote)}, wanted {sorted(expected)}")
    last = replies[0] if replies else ""
    if last and customer_language(case) and detect_language(_without_data(last)) != customer_language(case):
        problems.append(f"replied in {detect_language(last)}")
    return {"case": case, "problems": problems, "transcript": transcript}


def customer_language(case: dict) -> str | None:
    first = case["customer_turns"][0]
    said = detect_language(first)
    return case["language"] if said is not None else None


def _without_data(text: str) -> str:
    """Drop the customer's own address from a read-back before judging the language of our reply."""
    return "\n".join(line for line in text.splitlines() if not line.startswith("📍"))


async def _silence(w: World, conv: str) -> list[str]:
    seen = []
    for _ in range(4):
        w.clock.advance(minutes=61)
        await w.agent.remind_and_hand_over()
        seen.append((await _status(w, conv), await _agent_messages(w, conv)))
    w.clock.advance(minutes=-244)
    return [] if seen[-1] == ("desk", 2) and seen[0] == ("waiting", 2) else [f"silence handled wrongly: {seen}"]


async def _status(w: World, conv: str) -> str:
    from app.db import Conversation

    async with w.app.state.sessions() as s:
        return (await s.get(Conversation, conv)).status


async def _agent_messages(w: World, conv: str) -> int:
    async with w.app.state.sessions() as s:
        return len(await w.agent._agent_texts(s, conv))


def careless(case: dict, seed: int = 1) -> dict:
    """The same customer, typing on a phone in a hurry: about one longer word in six gets a mistake.

    Only Roman letters, and never inside an address, where a changed letter would be a different address."""
    rng = random.Random(f"{seed}{case['conversation_id']}")

    def slip(m: re.Match) -> str:
        w = m[0]
        if rng.random() > 0.17:
            return w
        i = rng.randrange(1, len(w) - 1)
        return rng.choice([w[:i] + w[i + 1:], w[:i] + w[i] + w[i:], w[:i] + w[i + 1] + w[i] + w[i + 2:]])

    if case["gold"]["action"] in ("address_update", "opt_out"):
        return case
    return {**case, "customer_turns": [re.sub(r"[A-Za-z]{5,}", slip, t) for t in case["customer_turns"]]}


async def reliability(cases: list[dict], times: int, llm=None) -> dict:
    """tau-bench calls it pass^k: a customer-facing agent has to be right every time, not on average."""
    runs = await asyncio.gather(*(run_set(cases, faults=True, llm=llm, seed=seed) for seed in range(times)))
    ok = [[not r["problems"] for r in run[:-1]] for run in runs]
    return {"times": times, "total": len(cases), "passed_once": sum(map(sum, ok)) / times, "passed_every_time": sum(all(col) for col in zip(*ok, strict=True))}


async def run_set(cases: list[dict], faults: bool, llm=None, seed: int = 7) -> list[dict]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        async with world(Path(tmp) / "eval.db", faults=random_faults(seed) if faults else None, llm=llm) as w:
            results = [await play(w, c) for c in cases]
            costs = await _costs(w)
    return [*results, {"costs": costs}]


async def _costs(w: World) -> dict:
    from app import metrics

    async with w.app.state.sessions() as s:
        m = await metrics.compute(s)
    return {k: m[k] for k in ("cost_inr", "cost_per_rescue_inr", "llm_messages", "rescued", "contacted")}


def summarise(results: list[dict]) -> dict:
    costs = results[-1]["costs"]
    results = results[:-1]
    table: dict[str, Counter] = defaultdict(Counter)
    for r in results:
        for group in (f"action:{r['case']['gold']['action']}", f"language:{r['case']['language']}"):
            table[group]["total"] += 1
            table[group]["passed"] += not r["problems"]
    passed = sum(1 for r in results if not r["problems"])
    return {"total": len(results), "passed": passed, "accuracy_pct": round(100 * passed / len(results), 1),
            "breakdown": {k: dict(v) for k, v in sorted(table.items())}, **costs}


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--show-failures", action="store_true")
    parser.add_argument("--faults", action="store_true", help="the TMS fails 40%% of requests, half of them after applying the write")
    parser.add_argument("--repeat", type=int, default=0)
    parser.add_argument("--typos", action="store_true")
    parser.add_argument("--only", choices=["samples", "hard", "heldout", "heldout2", "heldout3", "heldout4", "heldout5"])
    parser.add_argument("--rules-only", action="store_true", help="leave the LLM out, even if a key is set")
    parser.add_argument("--no-report", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    settings, llm = Settings(), None
    if settings.openai_api_key and not args.rules_only:
        from app.nlu.llm import LlmReader

        llm = LlmReader(settings)
    started, report = time.time(), {"llm": settings.openai_model if llm else "off (local rules only)", "faults": args.faults}
    sets = {"samples": samples(), "hard": hard_cases.as_dicts(), "heldout": heldout_cases.as_dicts(), "heldout2": heldout2_cases.as_dicts(), "heldout3": heldout3_cases.as_dicts(),
            "heldout4": heldout4_cases.as_dicts(), "heldout5": heldout5_cases.as_dicts()}
    if args.only:
        sets = {args.only: sets[args.only]}
    if args.repeat:
        for name, cases in sets.items():
            r = await reliability(cases, args.repeat, llm)
            print(f"{name}: passed once {r['passed_once']:.1f}/{r['total']}, passed all {r['times']} times {r['passed_every_time']}/{r['total']}")
        return 0
    if args.typos:
        sets = {name: [careless(c) for c in cases] for name, cases in sets.items()}
    outcomes = await asyncio.gather(*(run_set(cases, args.faults, llm) for cases in sets.values()))
    for name, results in zip(sets, outcomes, strict=True):
        report[name] = summary = summarise(results)
        print(f"\n{name}: {summary['passed']}/{summary['total']} = {summary['accuracy_pct']}%   cost per rescue ₹{summary['cost_per_rescue_inr']}")
        for group, row in summary["breakdown"].items():
            print(f"  {group:28} {row['passed']:>3}/{row['total']}")
        for r in results[:-1]:
            if r["problems"] and args.show_failures:
                print(f"\n  FAIL {r['case']['conversation_id']} {r['case']['gold']['action']}: {'; '.join(r['problems'])}")
                for who, text in r["transcript"]:
                    print(f"    {who:8} | {text!r}")
    if llm:
        print(f"\nLLM: {llm.calls} calls, ₹{llm.spent_inr:.2f} = ${llm.spent_inr / settings.usd_inr:.4f}, {llm.failed} failed")
    print(f"\n{time.time() - started:.0f}s")
    if not (args.no_report or args.faults or args.only or args.typos):
        (Path(__file__).parent / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
