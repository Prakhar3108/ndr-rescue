from typing import Literal

from pydantic import BaseModel, Field


class EvalStart(BaseModel):
    awb: str = Field(min_length=1, max_length=40)
    tms_api_key: str = Field(min_length=1, max_length=200)


class TextIn(BaseModel):
    text: str = Field(max_length=5000)
    client_id: str | None = Field(None, max_length=64)


class Login(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    password: str


class DeskWrite(BaseModel):
    action: Literal["reattempt", "address", "prepaid", "rto"]
    date: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    slot: Literal["morning", "afternoon", "evening"] | None = None
    line1: str | None = Field(None, min_length=5, max_length=160)
    landmark: str | None = Field(None, max_length=80)
    pincode: str | None = Field(None, pattern=r"^[1-9]\d{5}$")
    reason: str | None = Field(None, max_length=120)

    def payload(self) -> dict:
        if self.action == "reattempt":
            if not (self.date and self.slot):
                raise ValueError("Pick a date and a slot.")
            return {"date": self.date, "slot": self.slot}
        if self.action == "address":
            if not (self.line1 and self.pincode):
                raise ValueError("House and street, and a 6-digit pincode, are required.")
            return {"line1": self.line1.strip(), "landmark": (self.landmark or "").strip() or None, "pincode": self.pincode}
        if self.action == "prepaid":
            return {"mode": "prepaid"}
        return {"reason": self.reason or "Return confirmed by the desk"}


class DemoNdr(BaseModel):
    reason_code: Literal["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "COD_NOT_READY", "CUSTOMER_REFUSED"]
    language: Literal["en", "hi", "ta"] | None = None
    customer_name: str = Field("Asha Demo", min_length=1, max_length=60)


class Outreach(BaseModel):
    limit: int = Field(10, ge=1, le=25)
