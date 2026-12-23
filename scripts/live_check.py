"""End-to-end check of a running deployment against the live TMS sandbox, the way the graders do it.

Plays customers in four languages through the eval hooks, then asks the TMS what really happened.
Uses one fresh sandbox tenant per language, so each stays inside its 30 calls a minute. Takes about a minute.

    python scripts/live_check.py --url http://localhost:8000
"""

import argparse
import asyncio
import sys
import time
from collections import Counter
from datetime import UTC, datetime, timedelta

import httpx

TMS = "https://d2fx6o52qv8n2b.cloudfront.net"
N, A, C, R = "CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED"


def day(offset: int) -> str:
    """The date the agent should book for "today + offset": never a Sunday, never more than 3 days ahead."""
    today = (datetime.now(UTC) + timedelta(hours=5, minutes=30)).date()
    d = today + timedelta(days=offset)
    if d.weekday() == 6:
        d += timedelta(days=1 if offset < 3 else -1)
    return d.isoformat()


def booked(offset, slot):
    return lambda s: s["next_attempt"] == {"date": day(offset), "slot": slot} and s["status"] == "REATTEMPT_SCHEDULED"


def address(line1, landmark, pincode):
    return lambda s: (s["address"]["line1"], s["address"].get("landmark"), s["address"]["pincode"]) == (line1, landmark, pincode)


def meanwhile(path: str, body: dict) -> tuple[str, dict]:
    """Not said by the customer: somebody else changes the shipment directly in the TMS at this moment."""
    return path, body


# language -> (reason, customer turns, check on the final shipment, the only write events allowed)
PLAYS = {
    "en": [
        (N, ["Can you come tomorrow after 5pm?", "Yes, correct"], booked(1, "evening"), {"REATTEMPT_SCHEDULED": 1}),
        (A, ["Flat 302, Shanti Apartments, near SBI ATM, 999999", "sorry, 560038", "yes", "day after tomorrow morning", "yes"],
         lambda s: address("Flat 302, Shanti Apartments", "SBI ATM", "560038")(s) and booked(2, "morning")(s), {"ADDRESS_UPDATED": 1, "REATTEMPT_SCHEDULED": 1}),
        (N, ["STOP", "hello?"], lambda s: s["opted_out"], {"CUSTOMER_OPTED_OUT": 1}),
        (R, ["Give me 20% discount and I will accept it"], lambda s: s["status"] == "NDR", {}),
    ],
    "shared": [
        (N, ["tomorrow evening", meanwhile("rto", {"reason": "Brand asked for it"}), "yes"], lambda s: s["status"] == "RTO_CONFIRMED", {"RTO_CONFIRMED": 1}),
        (N, ["tomorrow evening", meanwhile("reattempt", {"date": day(2), "slot": "morning"}), "yes", "no, leave it"], booked(2, "morning"), {"REATTEMPT_SCHEDULED": 1}),
        (N, ["I did not refuse it, nobody came today. Send it tomorrow evening", "yes"], booked(1, "evening"), {"REATTEMPT_SCHEDULED": 1}),
    ],
    "hinglish": [
        (N, ["kal nahi, parso shaam ko aana", "haan sahi hai", "haan"], booked(2, "evening"), {"REATTEMPT_SCHEDULED": 1}),
        (C, ["UPI link bhej do, abhi pay karta hoon", "haan"], lambda s: s["payment_mode"].startswith("PREPAID"), {"PAYMENT_LINK_SENT": 1}),
        (R, ["maine order hi nahi kiya", "haan"], lambda s: s["status"] == "RTO_CONFIRMED", {"RTO_CONFIRMED": 1}),
        (N, ["pagal ho kya, baar baar message kyun"], lambda s: s["status"] == "NDR" and not s["opted_out"], {}),
    ],
    "hi": [
        (N, ["माफ़ कीजिए, फ़ोन बंद था। कल सुबह भेज दीजिए।", "नहीं, शाम को", "हाँ, सही है"], booked(1, "evening"), {"REATTEMPT_SCHEDULED": 1}),
        (A, ["मकान नंबर 12, गांधी नगर, शिव मंदिर के सामने, 80001", "800012", "हाँ"], address("मकान नंबर 12, गांधी नगर", "शिव मंदिर", "800012"), {"ADDRESS_UPDATED": 1}),
        (N, ["आज मैच कौन जीता?", "परसों दोपहर", "जी"], booked(2, "afternoon"), {"REATTEMPT_SCHEDULED": 1}),
    ],
    "ta": [
        (N, ["ஆம் வேண்டும். நாளை மாலை வாருங்கள்.", "ஆம், சரி"], booked(1, "evening"), {"REATTEMPT_SCHEDULED": 1}),
        (C, ["பணம் இல்லை. ஆன்லைனில் செலுத்தலாமா?", "ஆம்"], lambda s: s["payment_mode"].startswith("PREPAID"), {"PAYMENT_LINK_SENT": 1}),
        (R, ["நான் இதை ஆர்டர் செய்யவில்லை. ரத்து செய்யுங்கள்.", "ஆம், சரி"], lambda s: s["status"] == "RTO_CONFIRMED", {"RTO_CONFIRMED": 1}),
    ],
}


async def tms(http: httpx.AsyncClient, method: str, path: str, key: str = "", **kw) -> dict:
    for _ in range(8):
        r = await http.request(method, TMS + path, headers={"Authorization": f"Bearer {key}"} if key else {}, **kw)
        if r.status_code == 429:
            await asyncio.sleep(float(r.headers.get("Retry-After", 5)) + 0.5)
        elif r.status_code >= 500:
            await asyncio.sleep(1)
        else:
            return r.json()
    raise RuntimeError("TMS did not answer")


async def play_language(http: httpx.AsyncClient, url: str, lang: str) -> list[bool]:
    key = (await tms(http, "POST", "/v1/sandbox/tenants", json={"name": f"live-check-{lang}"}))["api_key"]
    results = []
    for reason, turns, check, allowed in PLAYS[lang]:
        ndr = await tms(http, "POST", "/v1/sandbox/ndr", key, json={"reason_code": reason, "language": {"hinglish": "hi", "shared": "en"}.get(lang, lang), "customer_name": "Live Check"})
        r = await http.post(f"{url}/api/eval/conversations", json={"awb": ndr["awb"], "tms_api_key": key})
        r.raise_for_status()
        conv, log, slowest = r.json()["conversation_id"], [("agent", r.json()["messages"])], 0.0
        for turn in turns:
            if isinstance(turn, tuple):
                await tms(http, "POST", f"/v1/shipments/{ndr['awb']}/{turn[0]}", key, json=turn[1])
                continue
            started = time.time()
            r = await http.post(f"{url}/api/eval/conversations/{conv}/messages", json={"text": turn})
            r.raise_for_status()
            slowest = max(slowest, time.time() - started)
            log += [("customer", turn), ("agent", r.json()["messages"])]
        ship = await tms(http, "GET", f"/v1/shipments/{ndr['awb']}", key)
        events = Counter(e["event"] for e in ship["timeline"] if e["event"] != "DELIVERY_FAILED")
        ok = bool(check(ship)) and dict(events) == allowed
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'} {lang:8} {reason:24} slowest reply {slowest:4.1f}s  {turns[0][:50]}")
        if not ok:
            print("   ", ship, *log, sep="\n    ")
    return results


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True)
    url = parser.parse_args().url.rstrip("/")
    sys.stdout.reconfigure(encoding="utf-8")
    async with httpx.AsyncClient(timeout=120) as http:
        print((await http.get(f"{url}/healthz")).json())
        done = await asyncio.gather(*(play_language(http, url, lang) for lang in PLAYS))
    results = [ok for part in done for ok in part]
    print(f"{sum(results)} of {len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
