"""An in-memory TMS that copies the behaviour we measured on the sandbox, plus failures on demand.

Copied quirks: an idempotency key is global to the tenant and replays the FIRST response even if
the body, the shipment or the current state is different; writes without a key are never deduped;
a re-attempt is accepted after an RTO; an address or prepaid write leaves the NDR open.
"""

import copy
import json
import random
import re
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta

import httpx

from app.clock import SLOTS, SUNDAY, Clock

BASE_NDR = {
    "brand": "Wakefit",
    "courier_remark": "Phone switched off, no answer at door",
    "attempt_no": 1,
    "attempted_at": "2026-12-23T03:00:00.000Z",
    "payment_mode": "COD",
    "cod_amount": 399,
    "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"},
    "items": [{"sku": "SKU8413", "name": "Kurta", "qty": 1}],
}


class FakeTms(httpx.AsyncBaseTransport):
    """faults(request, call_number) returns None or one of:
    '500' (not applied), 'lost_500' / 'lost_drop' / 'lost_garbage' (applied, response lost),
    'drop' (never arrived), '429'.
    """

    def __init__(self, clock: Clock, faults: Callable[[httpx.Request, int], str | None] | None = None):
        self.clock, self.faults = clock, faults
        self.ndrs: dict[str, dict] = {}
        self.ships: dict[str, dict] = {}
        self.idem: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.unserviceable = re.compile(r"^(999|000)")

    def add(self, awb: str, reason_code: str, language: str | None = None, name: str = "Kavya Sharma",
            phone: str = "9167021521", **over) -> str:
        ndr = {**copy.deepcopy(BASE_NDR), **over, "awb": awb, "ndr_id": f"NDR-{awb}", "reason_code": reason_code,
               "customer": {"name": name, "phone": phone, "preferred_language": language}, "status": "open"}
        self.ndrs[awb] = ndr
        self.ships[awb] = {
            "awb": awb, "brand": ndr["brand"], "status": "NDR", "payment_mode": "COD",
            "cod_amount": ndr["cod_amount"], "address": dict(ndr["address"]), "next_attempt": None,
            "opted_out": False, "payment_link": None,
            "timeline": [{"at": ndr["attempted_at"], "event": "DELIVERY_FAILED", "detail": reason_code}],
        }
        return awb

    def events(self, awb: str) -> Counter:
        return Counter(e["event"] for e in self.ships[awb]["timeline"])

    # HTTP

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        self.calls.append((request.method, request.url.path))
        fault = self.faults(request, len(self.calls)) if self.faults else None
        if fault == "429":
            return _resp(429, {"error": {"code": "RATE_LIMITED", "message": "Too many requests"}}, {"Retry-After": "2"})
        if fault == "500":
            return _resp(500, {"error": {"code": "INTERNAL", "message": "Something went wrong"}})
        if fault == "drop":
            raise httpx.ConnectError("connection refused", request=request)
        response = self._route(request)
        if fault == "lost_500":
            return _resp(500, {"error": {"code": "INTERNAL", "message": "Something went wrong"}})
        if fault == "lost_drop":
            raise httpx.ReadTimeout("timed out", request=request)
        if fault == "lost_garbage":
            return httpx.Response(200, content=b'{"awb": "DLV', headers={"content-type": "application/json"})
        return response

    def _route(self, request: httpx.Request) -> httpx.Response:
        path, body = request.url.path, json.loads(request.content or b"{}")
        if request.method == "GET":
            if path == "/v1/ndr":
                return self._list(request.url.params)
            if m := re.fullmatch(r"/v1/shipments/(\w+)", path):
                ship = self.ships.get(m[1])
                return _resp(200, ship) if ship else _error(404, "NOT_FOUND", "No such shipment")
            if m := re.fullmatch(r"/v1/pincodes/(\w+)", path):
                valid = bool(re.fullmatch(r"\d{6}", m[1]))
                return _resp(200, {"pincode": m[1], "valid": valid,
                                   "serviceable": valid and not self.unserviceable.match(m[1])})
        if m := re.fullmatch(r"/v1/shipments/(\w+)/([\w-]+)", path):
            key = request.headers.get("Idempotency-Key")
            if key and key in self.idem:
                return _resp(200, self.idem[key])
            result = self._write(m[1], m[2], body)
            if key and result.status_code == 200:
                self.idem[key] = json.loads(result.content)
            return result
        if path == "/v1/sandbox/tenants":
            return _resp(201, {"api_key": f"tms_sandbox_{len(self.calls)}", "name": body.get("name")})
        if path == "/v1/sandbox/ndr":
            awb = self.add(f"DLVS{len(self.ndrs):06d}", body.get("reason_code", "CUSTOMER_NOT_REACHABLE"),
                           body.get("language"), body.get("customer_name", "Kavya Sharma"))
            return _resp(201, self.ndrs[awb])
        return _error(404, "NOT_FOUND", "No such route")

    def _list(self, params) -> httpx.Response:
        if awb := params.get("awb"):
            rows = [self.ndrs[awb]] if awb in self.ndrs else []
            return _resp(200, {"data": rows, "page": 1, "per_page": 1, "total": len(rows), "next_page": None})
        rows = [n for n in self.ndrs.values() if n["status"] == params.get("status", "open")]
        page, per = int(params.get("page", 1)), min(int(params.get("per_page", 50)), 50)
        chunk = rows[(page - 1) * per: page * per]
        return _resp(200, {"data": chunk, "page": page, "per_page": per, "total": len(rows),
                           "next_page": page + 1 if page * per < len(rows) else None})

    def _write(self, awb: str, action: str, body: dict) -> httpx.Response:
        ship = self.ships.get(awb)
        if not ship:
            return _error(404, "NOT_FOUND", "No such shipment")
        if ship["opted_out"] and action != "opt-out":
            return _error(409, "OPTED_OUT", "Customer opted out of messages")
        if action == "reattempt":
            today = self.clock.ist().date()
            try:
                day = date.fromisoformat(body.get("date", ""))
            except ValueError:
                day = None
            if not day or not today <= day <= today + timedelta(days=3):
                return _error(422, "BAD_DATE", "date out of range")
            if day.weekday() == SUNDAY:
                return _error(422, "SUNDAY", "No deliveries on Sunday")
            if body.get("slot") not in SLOTS:
                return _error(422, "BAD_SLOT", "bad slot")
            ship.update(status="REATTEMPT_SCHEDULED", next_attempt={"date": body["date"], "slot": body["slot"]})
            self.ndrs[awb]["status"] = "closed"
            self._log(ship, "REATTEMPT_SCHEDULED", f"{body['date']} {body['slot']}")
        elif action == "address":
            pin = str(body.get("pincode", ""))
            if not re.fullmatch(r"\d{6}", pin):
                return _error(422, "BAD_PINCODE", "pincode must be 6 digits")
            if len(body.get("line1") or "") < 5:
                return _error(422, "BAD_ADDRESS", "line1 is required")
            if self.unserviceable.match(pin):
                return _error(422, "NOT_SERVICEABLE", "We do not deliver to this pincode")
            ship["address"] = {"line1": body["line1"], "landmark": body.get("landmark"),
                               "city": body.get("city") or ship["address"]["city"], "pincode": pin}
            self._log(ship, "ADDRESS_UPDATED", f"{body['line1']}, {pin}")
        elif action == "payment-mode":
            if body.get("mode") != "prepaid":
                return _error(422, "BAD_MODE", "Only prepaid is supported")
            ship.update(payment_mode="PREPAID_PENDING", payment_link=f"https://pay.dellivery.example/{awb}")
            self._log(ship, "PAYMENT_LINK_SENT", ship["payment_link"])
        elif action == "rto":
            ship.update(status="RTO_CONFIRMED")
            self.ndrs[awb]["status"] = "closed"
            self._log(ship, "RTO_CONFIRMED", body.get("reason", ""))
        elif action == "opt-out":
            ship["opted_out"] = True
            self._log(ship, "CUSTOMER_OPTED_OUT", "")
        else:
            return _error(404, "NOT_FOUND", "No such route")
        return _resp(200, {k: v for k, v in ship.items() if k not in ("timeline", "brand", "cod_amount")})

    def _log(self, ship: dict, event: str, detail: str) -> None:
        ship["timeline"].append({"at": self.clock.now().isoformat(), "event": event, "detail": detail})


def random_faults(seed: int, rate: float = 0.4) -> Callable[[httpx.Request, int], str | None]:
    rng = random.Random(seed)
    kinds = ["500", "lost_500", "lost_drop", "lost_garbage", "drop", "429"]
    return lambda request, n: rng.choice(kinds) if rng.random() < rate else None


def _resp(status: int, body: dict, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(body).encode(), headers={"content-type": "application/json", **(headers or {})})


def _error(status: int, code: str, message: str) -> httpx.Response:
    return _resp(status, {"error": {"code": code, "message": message}})
