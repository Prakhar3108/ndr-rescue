"""Client for the Dellivery TMS: retries with backoff, rate limiting, pagination.

A write is only ever sent with an idempotency key, because a 5xx or a dropped connection does
not tell us whether the write happened.
"""

import asyncio
import hashlib
import logging
import random
import time
from collections.abc import AsyncIterator, Callable

import httpx

from .limiter import RateLimiter

log = logging.getLogger("tms")

BACKGROUND_DEADLINE_S = 600.0
WRITE_PATHS = {
    "reattempt": "reattempt",
    "address": "address",
    "prepaid": "payment-mode",
    "rto": "rto",
    "opt_out": "opt-out",
}


class TmsError(Exception):
    def __init__(self, message: str, status: int | None = None, code: str | None = None):
        super().__init__(message)
        self.status, self.code = status, code


class TmsRejected(TmsError):
    """The TMS understood and said no (4xx). Retrying will not help."""


class TmsUnavailable(TmsError):
    """Retries ran out. For a write this means the outcome is UNKNOWN, not that it failed."""


def tenant_of(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:16]


class TmsClient:
    def __init__(
        self,
        api_key: str,
        http: httpx.AsyncClient,
        limiter: RateLimiter,
        *,
        read_deadline_s: float = 65.0,
        write_deadline_s: float = 65.0,
        read_back_deadline_s: float = 8.0,
        sleep=asyncio.sleep,
        clock=time.monotonic,
    ):
        self.api_key = api_key
        self.tenant = tenant_of(api_key)
        self._http, self._limiter = http, limiter
        self._read_deadline_s, self._write_deadline_s = read_deadline_s, write_deadline_s
        self._read_back_deadline_s = read_back_deadline_s
        self._sleep, self._clock = sleep, clock

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json: dict | None = None,
        idempotency_key: str | None = None,
        background: bool = False,
        deadline_s: float | None = None,
        on_retry: Callable[[int, str], None] | None = None,
    ) -> dict:
        if background:  # polling has a small budget and nobody is waiting: let it queue, not give up half way
            deadline_s = BACKGROUND_DEADLINE_S
        deadline = self._clock() + (deadline_s or (self._read_deadline_s if method == "GET" else self._write_deadline_s))
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        if not self.api_key.isascii() or not self.api_key.isprintable():
            raise TmsRejected("The TMS key has characters that a key cannot have", 401, "UNAUTHORIZED")
        attempt, problem = 0, "rate limited"
        while await self._limiter.acquire(background, deadline):
            attempt += 1
            delay = min(0.4 * 2 ** (attempt - 1), 8.0) * random.uniform(0.7, 1.3)
            try:
                resp = await self._http.request(method, path, params=params, json=json, headers=headers)
                if resp.status_code == 429:
                    retry_after = _seconds(resp.headers.get("Retry-After"))
                    self._limiter.pause(retry_after)
                    problem, delay = "rate limited", 0.0
                elif resp.status_code >= 500:
                    problem = f"HTTP {resp.status_code}"
                elif resp.status_code >= 400:
                    err = _error_of(resp)
                    raise TmsRejected(err["message"], resp.status_code, err["code"])
                else:
                    return resp.json()
            except httpx.RequestError as exc:  # includes broken compressed bodies
                problem = type(exc).__name__
            except ValueError:  # a cut-off or non-JSON body: the write may still have happened
                problem = "unreadable response"
            if on_retry:
                on_retry(attempt, problem)
            log.warning("tms retry method=%s attempt=%d problem=%s", method, attempt, problem)
            if self._clock() + delay > deadline:
                break
            await self._sleep(delay)
        raise TmsUnavailable(f"TMS unavailable after {attempt} attempts: {problem}")

    # Reads

    async def ndr(self, awb: str, background: bool = False) -> dict | None:
        rows = (await self._request("GET", "/v1/ndr", params={"awb": awb}, background=background))["data"]
        return next((r for r in rows if r["awb"] == awb), None)

    async def open_ndrs(self, start_page: int = 1) -> AsyncIterator[tuple[int, list[dict]]]:
        """Every page of the open NDR feed, as (page number, rows)."""
        page: int | None = start_page
        while page:
            body = await self._request(
                "GET", "/v1/ndr", params={"status": "open", "page": page, "per_page": 50}, background=True
            )
            yield page, body["data"]
            page = body.get("next_page")

    async def shipment(self, awb: str, background: bool = False, deadline_s: float | None = None) -> dict:
        return await self._request("GET", f"/v1/shipments/{awb}", background=background, deadline_s=deadline_s)

    async def read_back(self, awb: str) -> dict:
        """A quick look at the shipment after a write whose answer we did not get."""
        return await self._request("GET", f"/v1/shipments/{awb}", deadline_s=self._read_back_deadline_s)

    async def pincode(self, pincode: str) -> dict:
        return await self._request("GET", f"/v1/pincodes/{pincode}")

    # Writes

    def time_left(self) -> Callable[[], float]:
        """Looking at a shipment and then writing to it share one time limit, because a customer is waiting."""
        end = self._clock() + self._write_deadline_s
        return lambda: max(end - self._clock(), self._read_back_deadline_s)

    async def write(self, awb: str, action: str, payload: dict, idempotency_key: str, on_retry=None, deadline_s: float | None = None) -> dict:
        if not idempotency_key:
            raise ValueError("TMS writes need an idempotency key")
        return await self._request(
            "POST",
            f"/v1/shipments/{awb}/{WRITE_PATHS[action]}",
            json=payload,
            idempotency_key=idempotency_key,
            on_retry=on_retry,
            deadline_s=deadline_s,
        )

    async def register_webhook(self, url: str) -> dict:
        return await self._request("POST", "/v1/webhooks", json={"url": url})

    async def create_test_ndr(self, reason_code: str, language: str | None, customer_name: str) -> dict:
        body = {"reason_code": reason_code, "customer_name": customer_name}
        if language:
            body["language"] = language
        return await self._request("POST", "/v1/sandbox/ndr", json=body)


class TmsClients:
    """One client and one rate limiter per TMS key, sharing a connection pool."""

    def __init__(self, settings, transport: httpx.AsyncBaseTransport | None = None, sleep=asyncio.sleep):
        self._settings, self._sleep = settings, sleep
        self._http = httpx.AsyncClient(
            base_url=settings.tms_base_url,
            timeout=httpx.Timeout(settings.tms_timeout_s, connect=5.0),
            transport=transport,
        )
        self._clients: dict[str, TmsClient] = {}
        self._pincodes: dict[str, tuple[float, dict]] = {}

    def get(self, api_key: str) -> TmsClient:
        if api_key not in self._clients:
            s = self._settings
            limiter = RateLimiter(s.tms_rate_per_minute, s.tms_background_per_minute, sleep=self._sleep)
            self._clients[api_key] = TmsClient(
                api_key, self._http, limiter, read_deadline_s=s.tms_read_deadline_s, write_deadline_s=s.tms_write_deadline_s,
                read_back_deadline_s=s.tms_read_back_deadline_s, sleep=self._sleep,
            )
        return self._clients[api_key]

    async def pincode(self, api_key: str, pincode: str) -> dict:
        """Serviceability is the same for everyone and rarely changes, so cache it for a day."""
        hit = self._pincodes.get(pincode)
        if hit and time.monotonic() - hit[0] < 86400:
            return hit[1]
        result = await self.get(api_key).pincode(pincode)
        self._pincodes[pincode] = (time.monotonic(), result)
        return result

    async def sandbox_key(self, name: str) -> str:
        """A fresh sandbox tenant. Needs no key, so it cannot go through a client."""
        for delay in (0.5, 1, 2, 4):
            try:
                resp = await self._http.post("/v1/sandbox/tenants", json={"name": name})
                if resp.is_success:
                    return resp.json()["api_key"]
            except (httpx.RequestError, ValueError, KeyError):
                pass
            await self._sleep(delay)
        raise TmsUnavailable("The TMS sandbox gave us no key")

    async def close(self) -> None:
        await self._http.aclose()


def _seconds(value: str | None) -> float:
    try:
        return max(float(value), 0.5)
    except (TypeError, ValueError):
        return 5.0


def _error_of(resp: httpx.Response) -> dict:
    try:
        err = resp.json()["error"]
        return {"code": err.get("code"), "message": err.get("message", "")}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"code": None, "message": f"HTTP {resp.status_code}"}
