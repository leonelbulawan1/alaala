"""Pydantic request/response schemas (API boundary validation)."""

from __future__ import annotations

import datetime as dt
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Mode = Literal["verbatim", "light_fix", "review"]
# Syntactic email check. (email-validator's EmailStr rejects reserved demo domains such as
# ".test", which we deliberately use so no demo address can belong to a real person.)
EmailStr = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$", max_length=254)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class RegisterOwnerIn(Strict):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    display_name: str = Field(min_length=2, max_length=120)
    handle: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    pronoun: Literal["he", "she", "they"] = "he"


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    display_name: str


class OwnerSettingsIn(Strict):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    pronoun: Literal["he", "she", "they"] | None = None
    default_writing_mode: Mode | None = None


class EntryIn(Strict):
    entry_type: Literal["text", "letter"] = "text"
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=50_000)
    entry_date: date
    tags: list[str] = Field(default_factory=list, max_length=20)
    writing_mode: Mode | None = None
    recipient: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{1,39}$")

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        return [t.strip().lower() for t in v if t.strip()]


class RevisionIn(Strict):
    content: str = Field(min_length=1, max_length=50_000)
    title: str | None = Field(default=None, max_length=200)
    writing_mode: Mode | None = None


class PreviewIn(Strict):
    content: str = Field(min_length=1, max_length=50_000)
    mode: Mode


class BeneficiaryIn(Strict):
    handle: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    display_name: str = Field(min_length=2, max_length=120)
    relationship: str = Field(default="", max_length=80)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=10, max_length=200)


class TrusteeIn(Strict):
    handle: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    display_name: str = Field(min_length=2, max_length=120)
    contact: str = Field(default="", max_length=200)


class PolicyIn(Strict):
    source: str = Field(min_length=1, max_length=20_000)


class QuestionIn(Strict):
    question: str = Field(min_length=1, max_length=1000)


class DeathTriggerIn(Strict):
    owner_handle: str
    confirmation: str


class SimulatedDateIn(Strict):
    date: dt.date | None = None


class TrusteeUnavailableIn(Strict):
    owner_handle: str
    since: date | None = None


class TamperIn(Strict):
    owner_handle: str
    sequence: int = Field(ge=1)


class ChangePasswordIn(Strict):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class InviteIn(Strict):
    email: EmailStr | None = None


class AcceptInviteIn(Strict):
    password: str = Field(min_length=10, max_length=200)


class BeneficiaryLoginIn(Strict):
    email: EmailStr | None = None
    password: str = Field(min_length=10, max_length=200)
