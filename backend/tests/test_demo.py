"""The public demo: open to anyone, but only for its own sandbox shipments."""

import subprocess
import sys

import pytest
from sqlalchemy import select

from app.api import demo
from app.db import Conversation


@pytest.fixture
async def d(make_world):
    demo._starts.clear()
    async with make_world(demo_mode=True) as running:
        yield running


async def begin(d, reason="CUSTOMER_NOT_REACHABLE"):
    r = await d.http.post("/api/demo/start", json={"reason_code": reason, "language": "en"})
    assert r.status_code == 200
    return r.json()


async def say(d, token, text):
    return (await d.http.post(f"/api/chat/{token}/messages", json={"text": text})).json()["messages"]


async def test_a_visitor_can_book_and_see_why_it_was_booked(d):
    chat = await begin(d)
    for t in ("kal nahi, parso shaam ko aana", "haan"):
        await say(d, chat["chat_token"], t)
    seen = (await d.http.get(f"/api/demo/{chat['chat_token']}")).json()
    [write] = seen["writes"]
    assert write["status"] == "confirmed" and write["why"]["asked"] == "kal nahi, parso shaam ko aana" and write["why"]["answer"] == "haan"
    assert "25 Dec" in write["why"]["read_back"] and seen["booked"]
    assert (await d.http.get(f"/api/demo/{chat['chat_token']}/tms")).json()["next_attempt"] == {"date": "2026-12-25", "slot": "evening"}


async def test_the_drill_loses_one_answer_and_still_books_once(d):
    chat = await begin(d)
    await say(d, chat["chat_token"], "tomorrow evening")
    await d.http.post(f"/api/demo/{chat['chat_token']}/lose-answer")
    assert "Done" in (await say(d, chat["chat_token"], "yes"))[0]["text"]
    seen = (await d.http.get(f"/api/demo/{chat['chat_token']}")).json()
    assert seen["writes"][0]["attempts"] == 2 and not seen["armed"] and any(e["kind"] == "WRITE_RETRIED" for e in seen["timeline"])
    assert d.tms.events(chat["awb"])["REATTEMPT_SCHEDULED"] == 1


async def test_silence_reminds_once_then_hands_over(d):
    token = (await begin(d))["chat_token"]
    d.clock.advance(hours=13)  # 23:00: visitors come at any hour
    kinds = []
    for _ in range(2):
        assert (await d.http.post(f"/api/demo/{token}/silence")).status_code == 200
        kinds = [e["kind"] for e in (await d.http.get(f"/api/demo/{token}")).json()["timeline"]]
    assert kinds.count("REMINDER_SENT") == 1 and kinds[-1] == "HANDED_TO_DESK"
    assert (await d.http.post(f"/api/demo/{token}/silence")).status_code == 422


async def test_jumping_past_the_slot_asks_whether_it_came(d):
    token = (await begin(d))["chat_token"]
    assert (await d.http.post(f"/api/demo/{token}/after-slot")).status_code == 422  # nothing booked yet
    for t in ("tomorrow evening", "yes"):
        await say(d, token, t)
    assert (await d.http.post(f"/api/demo/{token}/after-slot")).status_code == 200
    assert "arrive" in (await d.http.get(f"/api/chat/{token}")).json()["messages"][-1]["text"]


async def test_the_desk_can_book_the_same_slot_again_after_it_did_not_come(d):
    """In the demo the slot is still ahead, so the TMS already shows it. The customer must hear about it all the same."""
    chat = await begin(d)
    for t in ("tomorrow morning", "yes"):
        await say(d, chat["chat_token"], t)
    await d.http.post(f"/api/demo/{chat['chat_token']}/after-slot")
    await say(d, chat["chat_token"], "no, nobody came")
    async with d.app.state.sessions() as s:
        conv = await s.scalar(select(Conversation).where(Conversation.chat_token == chat["chat_token"]))
    result = await d.agent.desk_write(conv.id, "Fatima", "reattempt", {"date": "2026-12-24", "slot": "morning"})
    assert result.status == "confirmed" and not result.duplicate
    seen = (await d.http.get(f"/api/demo/{chat['chat_token']}")).json()
    assert seen["outcome"] == "rescheduled" and "Done" in (await d.http.get(f"/api/chat/{chat['chat_token']}")).json()["messages"][-1]["text"]
    assert (await d.agent.desk_write(conv.id, "Fatima", "reattempt", {"date": "2026-12-24", "slot": "morning"})).duplicate


async def test_the_demo_key_opens_nothing_else(d):
    d.tms.add("REAL1", "CUSTOMER_NOT_REACHABLE", "en")
    real, _ = await d.agent.start("REAL1", "tms_test_key")
    for method, path in (("GET", ""), ("GET", "/tms"), ("POST", "/silence"), ("POST", "/lose-answer"), ("POST", "/after-slot")):
        assert (await d.http.request(method, f"/api/demo/{real.chat_token}{path}")).status_code == 404
    assert (await d.http.get("/api/shipments")).status_code == 401


async def test_many_visitors_cannot_use_up_the_tms(d):
    for _ in range(demo.STARTS_PER_MINUTE):
        await begin(d)
    assert (await d.http.post("/api/demo/start", json={"reason_code": "ADDRESS_ISSUE"})).status_code == 429


async def test_the_demo_makes_its_own_sandbox_key_and_keeps_it(make_world):
    demo._starts.clear()
    keys = []
    for _ in range(2):  # a start and a restart on the same database
        async with make_world(demo_mode=True, tms_api_key="") as w:
            keys.append(w.app.state.settings.tms_api_key)
            await begin(w)
    assert keys[0].startswith("tms_sandbox_") and keys[0] == keys[1]


async def test_visitors_do_not_use_the_pilots_key(d):
    pilot = d.app.state.clients.get("tms_test_key")._limiter
    before = len(d.tms.calls)
    for _ in range(demo.VISITOR_KEYS + 1):
        await begin(d)
    keys = [p for _m, p in d.tms.calls[before:] if p == "/v1/sandbox/tenants"]
    assert len(keys) == demo.VISITOR_KEYS and len(d.app.state.clients._clients) >= demo.VISITOR_KEYS and pilot is d.app.state.clients.get("tms_test_key")._limiter


async def test_a_sandbox_that_is_down_at_the_start_is_asked_again(make_world):
    demo._starts.clear()
    down = {"now": True}
    async with make_world(demo_mode=True, tms_api_key="", faults=lambda _r, _n: "500" if down["now"] else None) as w:
        assert (await w.http.post("/api/demo/start", json={"reason_code": "ADDRESS_ISSUE"})).status_code == 503
        down["now"] = False
        await begin(w)


async def test_without_a_key_and_without_demo_mode_nothing_is_made_up(make_world):
    async with make_world(tms_api_key="") as w:
        await w.app.state.jobs.poll_and_contact()
        assert not w.app.state.settings.tms_api_key and not w.tms.calls


async def test_without_demo_mode_there_is_no_demo(w):
    assert (await w.http.post("/api/demo/start", json={"reason_code": "ADDRESS_ISSUE"})).status_code in (404, 405)
    assert (await w.http.get("/api/login-info")).json() == {"demo": False, "demo_password": None}


def test_the_app_starts_without_its_heavy_packages():
    """A free host puts us to sleep. Its next visitor waits for the start, so the start must not load what can come later."""
    code = "import sys, app.main; print(sorted({'langgraph', 'langchain_core', 'openai'} & set(sys.modules)))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=90)
    assert out.stdout.strip() == "[]", out.stdout + out.stderr


async def test_the_first_message_waits_until_the_graph_is_loaded(d):
    assert d.app.state.agent.graph is None
    chat = await begin(d)
    assert "evening" in (await say(d, chat["chat_token"], "tomorrow evening"))[-1]["text"]
    assert d.app.state.agent.graph is not None


async def test_a_chat_in_tamil_can_be_followed_in_english(d):
    chat = (await d.http.post("/api/demo/start", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "ta"})).json()
    await say(d, chat["chat_token"], "நாளை மாலை வாருங்கள்")
    customer_sees = (await d.http.get(f"/api/chat/{chat['chat_token']}")).json()["messages"]
    behind = (await d.http.get(f"/api/demo/{chat['chat_token']}")).json()
    ours, theirs = [m for m in customer_sees if m["from"] == "them"], [m for m in customer_sees if m["from"] == "me"]
    assert set(behind["english"]) == {str(m["id"]) for m in ours}
    assert "could not reach you" in behind["english"][str(ours[0]["id"])] and "evening" in behind["english"][str(ours[1]["id"])]
    assert [e["detail"]["message"] for e in behind["timeline"] if e["kind"] == "UNDERSTOOD"] == [theirs[0]["id"]]
    assert not any("english" in m for m in customer_sees)  # the customer reads their own language


async def test_an_english_chat_needs_no_english_line(d):
    chat = await begin(d)
    await say(d, chat["chat_token"], "tomorrow evening")
    assert (await d.http.get(f"/api/demo/{chat['chat_token']}")).json()["english"] == {}


async def test_a_visitor_finds_work_on_the_desk(d):
    jobs = d.app.state.jobs
    await jobs.play_examples(pause=0)
    async with d.app.state.sessions() as s:
        rows = [c for c in (await s.scalars(select(Conversation))).all() if c.source == "example"]
    how = [(c.status, c.outcome) for c in rows]
    assert [c.status for c in rows].count("desk") == 3 and how.count(("done", "rescheduled")) == 5
    assert ("done", "rto") in how and ("opted_out", "opted_out") in how and [c.status for c in rows].count("waiting") == 2
    assert {c.language for c in rows} == {"en", "hi", "ta", "hinglish"}
    token = (await d.http.post("/api/login", json={"name": "Asha", "password": d.app.state.settings.ops_password})).json()["token"]
    assert (await d.http.get("/api/metrics", headers={"Authorization": f"Bearer {token}"})).json()["examples"] == len(rows)  # the page says so
    await jobs.play_examples(pause=0)  # once is enough
    async with d.app.state.sessions() as s:
        assert len((await s.scalars(select(Conversation))).all()) == len(rows)
