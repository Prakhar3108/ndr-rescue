"""A failure drill for the public demo: the TMS carries out a write, and we "lose" its answer on purpose.

This is what the real TMS does now and then, and what makes naive code book twice. The drill sits below the client,
so everything above it (retry, idempotency key, read-back) does exactly what it does in a real failure.
"""

import re

import httpx


class Drill(httpx.AsyncBaseTransport):
    def __init__(self, inner: httpx.AsyncBaseTransport | None = None):
        self._inner = inner or httpx.AsyncHTTPTransport()
        self.armed: set[str] = set()  # AWBs whose next successful write loses its answer

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self._inner.handle_async_request(request)
        shipment = re.match(r"/v1/shipments/([^/]+)/", request.url.path)
        if request.method == "POST" and shipment and shipment[1] in self.armed and response.status_code == 200:
            self.armed.discard(shipment[1])
            await response.aclose()
            raise httpx.ReadTimeout("answer lost on purpose", request=request)
        return response

    async def aclose(self) -> None:
        await self._inner.aclose()
