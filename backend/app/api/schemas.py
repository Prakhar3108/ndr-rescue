import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from ..nlu.text import storable

# Clean first, then validate: a customer's broken emoji must not cost them their message
Clean = Annotated[str, BeforeValidator(lambda v: storable(v) if isinstance(v, str) else v)]


class EvalStart(BaseModel):
    awb: str = Field(min_length=1, max_length=40)
    tms_api_key: str = Field(min_length=1, max_length=200)


class TextIn(BaseModel):
    text: Annotated[Clean, BeforeValidator(lambda v: v[:5000] if isinstance(v, str) else v)]
    client_id: str | None = Field(None, max_length=64)


class Note(BaseModel):
    text: Clean = Field(min_length=1, max_length=500)


class Login(BaseModel):
    name: Clean = Field(min_length=1, max_length=60)
    password: str


class DeskWrite(BaseModel):
    action: Literal["reattempt", "address", "prepaid", "rto"]
    date: datetime.date | None = None
    slot: Literal["morning", "afternoon", "evening"] | None = None
    line1: Clean | None = Field(None, min_length=5, max_length=160)
    landmark: Clean | None = Field(None, max_length=80)
    pincode: str | None = Field(None, pattern=r"^[1-9]\d{5}$")
    reason: Clean | None = Field(None, max_length=120)

    def payload(self) -> dict:
        if self.action == "reattempt":
            if not (self.date and self.slot):
                raise ValueError("Pick a date and a slot.")
            return {"date": self.date.isoformat(), "slot": self.slot}
        if self.action == "address":
            if not (self.line1 and self.pincode):
                raise ValueError("House and street, and a 6-digit pincode, are required.")
            return {"line1": self.line1, "landmark": self.landmark or None, "pincode": self.pincode}
        if self.action == "prepaid":
            return {"mode": "prepaid"}
        return {"reason": self.reason or "Return confirmed by the desk"}


class DemoNdr(BaseModel):
    reason_code: Literal["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "COD_NOT_READY", "CUSTOMER_REFUSED"]
    language: Literal["en", "hi", "ta"] | None = None
    customer_name: Clean = Field("Asha Demo", min_length=1, max_length=60)


class Outreach(BaseModel):
    limit: int = Field(10, ge=1, le=25)
