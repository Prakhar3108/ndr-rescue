"""One customer turn as a LangGraph graph.

guard -> understand -> enrich -> decide -> act -> respond

The conversation itself lives in our database, so the graph needs no checkpointer: it is the flow
of a single turn, not a second copy of the state.
"""

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..db import LlmCall
from ..nlu.llm import merge
from ..nlu.understand import Frame, is_opt_out, understand
from ..pii import PiiLeak, check_egress, mask
from ..tms.client import TmsError
from ..writeback import WriteResult
from .policy import ADDRESS_STAGES, NO_REPLY, NOT_ARRIVED, Decision, Facts, after_writes, decide, expecting


class TurnState(TypedDict, total=False):
    ctx: Any  # TurnContext: session, rows and clients for this turn
    text: str
    silent: bool
    frame: Frame
    facts: Facts
    decision: Decision
    results: list[WriteResult]


async def guard(state: TurnState) -> TurnState:
    """Decide whether the assistant may speak at all."""
    conv = state["ctx"].conversation
    if conv.status == "opted_out":
        return {"silent": True}
    if conv.status == "human":  # a person is typing; only STOP still gets through
        return {"silent": not is_opt_out(state["text"])}
    return {"silent": False}


async def understand_message(state: TurnState) -> TurnState:
    ctx, text = state["ctx"], state["text"]
    conv, ship = ctx.conversation, ctx.shipment
    today = ctx.clock.ist().date()
    frame = understand(text, today, expecting(conv.stage), conv.language)
    # A message with address parts, or sent while we collect one, never leaves this machine
    may_ask = ctx.llm and ctx.llm.available(today) and frame.unsure and not frame.address and not frame.address_wrong and conv.stage not in ADDRESS_STAGES
    if may_ask:
        masked = mask(text, ship.customer_name, ship.address)
        try:
            check_egress(masked, ship.customer_name, ship.address)
        except PiiLeak as leak:
            ctx.event("LLM_SKIPPED", {"why": f"possible personal data: {leak}"})
            return {"frame": frame}
        result = await ctx.llm.read(masked, conv.stage, ship.reason_code, today)
        cost = ctx.llm.cost_inr(result)
        conv.llm_cost_inr += cost
        ctx.session.add(LlmCall(
            conversation_id=conv.id, model=result.model, masked_input=masked, ok=result.reading is not None, error=result.error,
            output=result.reading.model_dump() if result.reading else {}, input_tokens=result.input_tokens,
            output_tokens=result.output_tokens, cost_inr=cost, latency_ms=result.latency_ms, created_at=ctx.clock.now()))
        if result.reading:
            frame = merge(frame, result.reading, today)
    return {"frame": frame}


async def enrich(state: TurnState) -> TurnState:
    """Look up what the policy needs to know: is this pincode served?"""
    ctx, frame = state["ctx"], state["frame"]
    facts = ctx.facts()
    if frame.address.pincode:
        await ctx.session.commit()  # do not hold a database connection while we wait for the TMS
        try:
            facts.pincode = await ctx.clients.pincode(ctx.client.api_key, frame.address.pincode)
            ctx.event("PINCODE_CHECKED", {"serviceable": bool(facts.pincode.get("serviceable"))})
        except TmsError:
            ctx.event("PINCODE_CHECK_FAILED", {})  # the address write itself still rejects bad pincodes
    return {"facts": facts}


async def decide_next(state: TurnState) -> TurnState:
    ctx, frame = state["ctx"], state["frame"]
    conv = ctx.conversation
    if frame.language:
        conv.language = ctx.brand.speaks(frame.language)
    waits_for_person = conv.status == "desk" and conv.desk_reason not in (NO_REPLY, NOT_ARRIVED)
    if waits_for_person and not (frame.actionable or frame.opt_out):
        return {"silent": True}  # the desk will answer; do not talk over them
    decision = decide(conv.stage, conv.draft, conv.outcome, frame, state["facts"])
    if frame.no_visit:
        ctx.event("CLAIMED_NO_VISIT", {}, actor="customer")
    if conv.stage == "arrival" and (arrived := decision.draft.get("arrived")) is not None:
        ctx.event("ARRIVED" if arrived else "NOT_ARRIVED", {}, actor="customer")
    ctx.event("UNDERSTOOD", {**frame.summary(), "next": decision.stage, "message": ctx.heard}, actor="agent")
    return {"decision": decision}


async def act(state: TurnState) -> TurnState:
    """Carry out confirmed decisions, one at a time, stopping at the first that does not go through."""
    ctx, decision = state["ctx"], state["decision"]
    results: list[WriteResult] = []
    for action, payload in decision.writes:
        live = results[-1].state if results else None  # the answer to one write is the look before the next
        result = await ctx.ledger.write(ctx.session, ctx.client, ctx.shipment, ctx.conversation, action, payload, live=live, together_with=decision.writes)
        results.append(result)
        if result.status != "confirmed":
            break
    if decision.status == "opted_out":  # never message again, whatever the TMS said
        return {"results": results}
    return {"results": results, "decision": after_writes(decision, results, state["facts"])}


async def respond(state: TurnState) -> TurnState:
    state["ctx"].apply(state["decision"])
    return {}


def build_graph():
    g = StateGraph(TurnState)
    for name, node in [("guard", guard), ("understand", understand_message), ("enrich", enrich),
                       ("decide", decide_next), ("act", act), ("respond", respond)]:
        g.add_node(name, node)
    g.add_edge(START, "guard")
    g.add_conditional_edges("guard", lambda s: "stop" if s["silent"] else "go", {"stop": END, "go": "understand"})
    g.add_edge("understand", "enrich")
    g.add_edge("enrich", "decide")
    g.add_conditional_edges(
        "decide", lambda s: "stop" if s["silent"] else ("write" if s["decision"].writes else "reply"),
        {"stop": END, "write": "act", "reply": "respond"})
    g.add_edge("act", "respond")
    g.add_edge("respond", END)
    return g.compile()
