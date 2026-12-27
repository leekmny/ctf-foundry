"""Typed, explicit public projections of local portal state."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .token_factory import MAX_SEED

Track = Literal["WEB", "FORENSICS", "REVERSING", "CRYPTO"]


class ChallengeCard(BaseModel):
    id: str
    title: str
    track: Track
    security_domain: str
    tier: Literal["INTRO", "INTERMEDIATE", "ADVANCED"]
    summary: str
    artifact_filename: str
    sandbox_route: str | None
    completed: bool
    guidance_viewed: bool


class Collection(BaseModel):
    items: list[ChallengeCard]


class Choice(BaseModel):
    label: str


class Exercise(BaseModel):
    prompt: str
    choices: list[Choice]


class Detail(BaseModel):
    challenge: ChallengeCard
    concept_guide: str
    exercise: Exercise


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class SubmissionRequest(Input):
    challenge_id: str = Field(min_length=1, max_length=64)
    token: SecretStr = Field(min_length=1, max_length=256)

    @field_validator("token")
    @classmethod
    def nonblank(cls, value: SecretStr):
        if not value.get_secret_value().strip():
            raise ValueError("토큰을 입력하세요.")
        return value


class Selection(Input):
    label: str = Field(min_length=1, max_length=512)


class SubmissionResponse(BaseModel):
    challenge_id: str
    accepted: bool
    message: str


class BuildRequest(Input):
    seed: int = Field(ge=0, le=MAX_SEED)


class BuildResult(BaseModel):
    seed: int
    rebuilt: int


class Progress(BaseModel):
    seed: int | None
    total: int
    completed: int
    by_track: dict[Track, int]
