"""Test hooks for the automated evaluation. Only mounted when EVAL_HOOKS_ENABLED=true."""

from fastapi import APIRouter, HTTPException, Request

from ..agent.service import NotFound
from ..tms.client import TmsRejected, TmsUnavailable
from .schemas import EvalStart, TextIn

router = APIRouter(prefix="/api/eval", tags=["evaluation hooks"])


@router.post("/conversations")
async def start(body: EvalStart, request: Request) -> dict:
    try:
        conv, said = await request.app.state.agent.start(body.awb, body.tms_api_key, source="eval")
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except TmsRejected as exc:
        raise HTTPException(exc.status if exc.status in (401, 403, 404) else 502, f"TMS: {exc}") from None
    except TmsUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    return {"conversation_id": conv.id, "messages": [{"text": t} for t in said]}


@router.post("/conversations/{conversation_id}/messages")
async def message(conversation_id: str, body: TextIn, request: Request) -> dict:
    try:
        said = await request.app.state.agent.handle(conversation_id, body.text, body.client_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    return {"messages": [{"text": t} for t in said]}
