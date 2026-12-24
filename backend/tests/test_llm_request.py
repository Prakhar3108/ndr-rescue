"""The real OpenAI SDK against a fake endpoint: is the request right, and do we read the answer?"""

import json
from datetime import date, timedelta

import httpx
import pytest
from openai import AsyncOpenAI

from app.config import Settings
from app.nlu.llm import LlmReader

WEDNESDAY = date(2026, 12, 23)


def reader(handler, **settings) -> LlmReader:
    settings = Settings(_env_file=None, openai_api_key="sk-test", **settings)
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return LlmReader(settings, AsyncOpenAI(api_key="sk-test", http_client=http, max_retries=0))


def answer(text: str) -> dict:
    return {
        "id": "resp_1", "object": "response", "created_at": 1, "status": "completed", "model": "gpt-6-luna", "output": [
            {"id": "msg_1", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": text, "annotations": []}]}],
        "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        "usage": {"input_tokens": 420, "output_tokens": 30, "total_tokens": 450, "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}},
    }


async def test_request_is_strict_unstored_and_the_answer_is_parsed():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content), path=request.url.path)
        return httpx.Response(200, json=answer('{"intents": ["deliver_again"], "day": "tomorrow", "slot": "evening", "language": "hinglish"}'))

    llm = reader(handler)
    result = await llm.read("kal ho payega kya shaam ke time", "when", "CUSTOMER_NOT_REACHABLE", WEDNESDAY)
    assert result.reading.day == "tomorrow" and result.reading.slot == "evening"
    assert seen["path"] == "/v1/responses" and seen["store"] is False and seen["reasoning"] == {"effort": "none"} and seen["temperature"] == 0
    assert seen["text"]["format"]["strict"] is True and "tools" not in seen
    assert "Wednesday, 23 December" in seen["input"][1]["content"]
    assert round(llm.cost_inr(result), 4) == round((420 * 0.10 + 30 * 0.50) / 1e6 * 90, 4)


async def test_errors_and_nonsense_fall_back_to_the_rules():
    for response in (httpx.Response(500, json={"error": {"message": "x"}}), httpx.Response(200, json=answer("not json")), httpx.Response(401, json={"error": {"message": "bad key"}})):
        result = await reader(lambda _r, r=response: r).read("x", "when", "ADDRESS_ISSUE", WEDNESDAY)
        assert result.reading is None and result.error


async def test_the_daily_budget_stops_us_until_tomorrow():
    llm = reader(lambda _r: httpx.Response(200, json=answer('{"intents": ["yes"], "day": "none", "slot": "none", "language": "en"}')), llm_daily_budget_inr=0.01)
    n = 0
    while llm.available(WEDNESDAY) and n < 50:
        await llm.read("x", "when", "ADDRESS_ISSUE", WEDNESDAY)
        n += 1
    assert 1 < n < 10 and not llm.available(WEDNESDAY) and llm.available(WEDNESDAY + timedelta(days=1))


@pytest.mark.parametrize("status,body,still_asked", [
    (401, {"message": "bad key", "code": "invalid_api_key"}, False), (429, {"message": "no money", "code": "insufficient_quota"}, False), (500, {"message": "x"}, True),
])
async def test_a_refusal_we_can_foresee_is_not_waited_for_again(status, body, still_asked):
    llm = reader(lambda _r: httpx.Response(status, json={"error": body}))
    await llm.read("x", "when", "ADDRESS_ISSUE", WEDNESDAY)
    assert llm.available(WEDNESDAY) is still_asked
