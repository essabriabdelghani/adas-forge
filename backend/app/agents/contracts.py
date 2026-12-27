"""External proposals carry no approval status, identity or version."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.domain.models import Asil, BlockKind
from app.reliability import Failure, guard


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Classification(Proposal):
    id: str = Field(min_length=1)
    kind: BlockKind
    description: str = Field(min_length=1, max_length=400)


class Classifications(Proposal):
    blocks: list[Classification] = Field(min_length=1, max_length=500)


class Draft(Proposal):
    id: str = Field(pattern=r"^REQ-[0-9]{3}$")
    text: str = Field(min_length=1, max_length=4096)
    block_ids: list[str] = Field(min_length=1, max_length=500)
    asil: Asil
    verification: Literal["test", "simulation", "analysis", "inspection"]
    rationale: str = Field(min_length=1, max_length=4096)


class Drafts(Proposal):
    requirements: list[Draft] = Field(min_length=1, max_length=500)


def validate_response(raw, schema, block_ids):
    try:
        guard(raw)
        value = schema.model_validate(raw)
    except (ValidationError, TypeError, ValueError):
        raise Failure("llm_output") from None
    if isinstance(value, Classifications):
        ids = [r.id for r in value.blocks]
        if len(ids) != len(block_ids) or set(ids) != block_ids:
            raise Failure("llm_output")
        return value.blocks
    if len({r.id for r in value.requirements}) != len(value.requirements):
        raise Failure("llm_output")
    for row in value.requirements:
        if set(row.block_ids) - block_ids or len(set(row.block_ids)) != len(row.block_ids):
            raise Failure("llm_output")
    return value.requirements
