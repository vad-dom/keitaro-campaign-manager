"""HTTP request and response models."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class CreateCampaignRequest(BaseModel):
    name: str = Field(min_length=1)
    geo: str
    offer_id: int = Field(gt=0)

    @field_validator("name")
    @classmethod
    def name_must_not_be_whitespace_only(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be empty")
        return value
