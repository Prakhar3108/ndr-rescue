"""Per-brand settings: tone, allowed actions, languages, contact hours."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from .agent.policy import ACTIONS
from .db import BrandConfig
from .nlu.language import LANGUAGES


class BrandSettings(BaseModel):
    tone: str = Field("friendly", pattern="^(friendly|formal)$")
    allowed_actions: list[str] = list(ACTIONS)
    languages: list[str] = list(LANGUAGES)
    contact_from_hour: int = Field(8, ge=0, le=23)
    contact_until_hour: int = Field(21, ge=1, le=24)
    ask_if_arrived: bool = True  # one question after a booked slot

    @field_validator("allowed_actions")
    @classmethod
    def _known_actions(cls, v: list[str]) -> list[str]:
        if set(v) - set(ACTIONS):
            raise ValueError(f"allowed_actions must be among {ACTIONS}")
        return [a for a in ACTIONS if a in v]

    @field_validator("languages")
    @classmethod
    def _known_languages(cls, v: list[str]) -> list[str]:
        if not v or set(v) - set(LANGUAGES):
            raise ValueError(f"languages must be one or more of {LANGUAGES}")
        return [x for x in LANGUAGES if x in v]

    def speaks(self, language: str) -> str:
        return language if language in self.languages else ("en" if "en" in self.languages else self.languages[0])

    def in_contact_hours(self, now_ist: datetime) -> bool:
        return self.contact_from_hour <= now_ist.hour < self.contact_until_hour


async def brand_settings(session: AsyncSession, brand: str) -> BrandSettings:
    row = await session.get(BrandConfig, brand)
    return BrandSettings(**row.config) if row else BrandSettings()


async def save_brand_settings(session: AsyncSession, brand: str, settings: BrandSettings, who: str, now: datetime) -> None:
    row = await session.get(BrandConfig, brand)
    if row is None:
        row = BrandConfig(brand=brand, config={}, updated_at=now)
        session.add(row)
    row.config, row.updated_by, row.updated_at = settings.model_dump(), who, now
    await session.commit()
