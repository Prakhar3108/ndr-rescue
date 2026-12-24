"""The console API: sign-in, takeover, manual writes, filters, numbers."""

import pytest

from testkit.harness import KEY


@pytest.fixture
async def desk(w):
    r = await w.http.post("/api/login", json={"name": "Fatima", "password": "rescue-demo"})
    w.http.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return w


async def test_everything_needs_a_sign_in(w):
    for path in ("/api/shipments", "/api/metrics", "/api/brands"):
        assert (await w.http.get(path)).status_code == 401
    assert (await w.http.post("/api/login", json={"name": "x", "password": "wrong"})).status_code == 401


async def test_eval_hooks_do_not_exist_unless_enabled(make_world):
    async with make_world(eval_hooks_enabled=False) as w:
        assert (await w.http.post("/api/eval/conversations", json={"awb": "x", "tms_api_key": "y"})).status_code in (404, 405)


async def test_eval_hook_contract(w):
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    r = (await w.http.post("/api/eval/conversations", json={"awb": "DLV1", "tms_api_key": KEY})).json()
    assert set(r) == {"conversation_id", "messages"} and set(r["messages"][0]) == {"text"}
    r2 = (await w.http.post(f"/api/eval/conversations/{r['conversation_id']}/messages", json={"text": "hi"})).json()
    assert set(r2) == {"messages"} and set(r2["messages"][0]) == {"text"}
    assert (await w.http.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": KEY})).status_code == 404
    assert (await w.http.post("/api/eval/conversations/nope/messages", json={"text": "hi"})).status_code == 404


async def test_a_person_takes_over_and_books(desk):
    w = desk
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "hi")
    conv = (await w.agent.start("DLV1", KEY))[0].id
    assert (await w.http.post(f"/api/conversations/{conv}/messages", json={"text": "Hello"})).status_code == 422  # take over first
    await w.http.post(f"/api/conversations/{conv}/takeover")
    assert await w.say(conv, "कल शाम") == ""  # the assistant is quiet
    blocked = await w.http.post(f"/api/conversations/{conv}/messages", json={"text": "Take it and I will give 10% off"})
    assert blocked.status_code == 422 and "promise" in blocked.json()["detail"]
    assert (await w.http.post(f"/api/conversations/{conv}/messages", json={"text": "Namaste, main Fatima"})).status_code == 200
    sunday = await w.http.post(f"/api/conversations/{conv}/write", json={"action": "reattempt", "date": "2026-12-27", "slot": "evening"})
    assert sunday.status_code == 422
    ok = await w.http.post(f"/api/conversations/{conv}/write", json={"action": "reattempt", "date": "2026-12-24", "slot": "evening"})
    assert ok.json()["status"] == "confirmed" and w.tms.ships["DLV1"]["next_attempt"]["slot"] == "evening"

    [row] = (await w.http.get("/api/shipments")).json()["rows"]
    assert row["status"] == "human"
    detail = (await w.http.get(f"/api/shipments/{row['id']}")).json()
    assert "डिलीवर करेंगे" in detail["messages"][-1]["text"]  # the customer was told, in Hindi
    kinds = [e["kind"] for e in detail["timeline"]]
    assert kinds[:2] == ["DELIVERY_FAILED", "NDR_RECEIVED"] and {"TAKEN_OVER", "WRITE_REQUESTED", "WRITE_CONFIRMED", "OUTCOME"} <= set(kinds)
    assert detail["writes"][0]["actor"] == "Fatima"


async def test_filters_and_metrics(desk):
    w = desk
    for i, (reason, lang, turns) in enumerate([
        ("CUSTOMER_NOT_REACHABLE", "en", ["tomorrow morning", "yes"]), ("CUSTOMER_REFUSED", "hi", ["नहीं चाहिए", "हाँ"]),
        ("COD_NOT_READY", "ta", ["ஆன்லைன்", "ஆம்"]), ("ADDRESS_ISSUE", "en", []),
    ]):
        w.tms.add(f"DLV{i}", reason, lang)
        conv, _ = await w.open(f"DLV{i}")
        for t in turns:
            await w.say(conv, t)
    m = (await w.http.get("/api/metrics")).json()
    assert (m["contacted"], m["replied"], m["rescued"], m["rescued_pct"], m["fixed_waiting_for_slot"]) == (4, 3, 1, 25.0, 1)
    assert m["outcomes"] == {"rescheduled": 1, "rto": 1, "prepaid": 1, "open": 1} and m["cost_per_rescue_inr"] == 0.46

    async def awbs(**params):
        return {r["awb"] for r in (await w.http.get("/api/shipments", params=params)).json()["rows"]}

    assert await awbs(state="rescheduled") == {"DLV0"} and await awbs(language="ta") == {"DLV2"}
    assert await awbs(reason="ADDRESS_ISSUE") == {"DLV3"} and await awbs(q="dlv1") == {"DLV1"}


async def test_poll_reads_the_feed_and_respects_age(desk):
    w = desk
    for i in range(60):
        w.tms.add(f"OLD{i}", "CUSTOMER_NOT_REACHABLE", "en", attempted_at="2026-12-01T05:00:00Z")
    w.tms.add("FRESH", "CUSTOMER_NOT_REACHABLE", "en", attempted_at="2026-12-23T04:00:00Z")
    jobs = w.app.state.jobs
    assert await jobs.poll() == 61 and await jobs.poll() == 0
    assert await jobs.contact_next(25) == 1  # only the fresh one is contacted automatically
    assert (await w.http.post("/api/outreach", json={"limit": 5})).json() == {"contacted": 5}  # a person may do more


async def test_webhook_needs_its_secret(w):
    assert (await w.http.post("/api/webhooks/tms/wrong", json={"awb": "x"})).status_code == 404
    assert (await w.http.post("/api/webhooks/tms/hook-secret", json={"type": "ndr.created", "data": {"awb": "x"}})).status_code == 202


async def test_nobody_can_step_into_a_running_automated_test(desk):
    """The public demo opens the desk to anyone, and a takeover would silence the assistant in the middle of a test."""
    w = desk
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await w.open("DLV1")
    for path, body in (("takeover", {}), ("release", {}), ("messages", {"text": "hi"}), ("write", {"action": "rto"})):
        r = await w.http.post(f"/api/conversations/{conv}/{path}", json=body)
        assert r.status_code == 422 and "automated test" in r.json()["detail"]
    assert "Please check" in await w.say(conv, "tomorrow evening")


async def test_brand_settings_round_trip(desk):
    w = desk
    body = {"tone": "formal", "allowed_actions": ["reattempt"], "languages": ["en", "hi"], "contact_from_hour": 9, "contact_until_hour": 20, "ask_if_arrived": False}
    assert (await w.http.put("/api/brands/Plum", json=body)).status_code == 200
    assert {"brand": "Plum", **body} in (await w.http.get("/api/brands")).json()
    assert (await w.http.put("/api/brands/Plum", json={**body, "tone": "rude"})).status_code == 422


async def test_automated_tests_do_not_wait_in_the_desks_queue(desk):
    w = desk
    for awb in ("DLV1", "DLV2"):
        w.tms.add(awb, "CUSTOMER_NOT_REACHABLE", "en")
    test, _ = await w.open("DLV1")
    real = (await w.agent.start("DLV2", KEY))[0].id
    for conv in (test, real):
        await w.say(conv, "I want to talk to a person")
    queue = (await w.http.get("/api/shipments?state=desk")).json()["rows"]
    assert [r["awb"] for r in queue] == ["DLV2"] and (await w.http.get("/api/metrics")).json()["needs_desk"] == 1
    assert {r["awb"] for r in (await w.http.get("/api/shipments")).json()["rows"]} == {"DLV1", "DLV2"}  # still there to read
