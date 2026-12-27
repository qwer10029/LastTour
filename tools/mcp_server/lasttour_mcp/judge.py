"""Screenshot review contract, independent of provider and transport."""

from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Detail = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Defect(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    category: Literal["black_frame", "clipping", "ui_overlap", "text_readability", "other"]
    location: Detail
    description: Detail
    suggested_fix: Detail


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    passed: bool
    severity: Literal["none", "low", "medium", "high", "critical"]
    defects: list[Defect]

    @model_validator(mode="after")
    def consistent(self) -> "Verdict":
        if self.passed != (self.severity == "none") or self.passed == bool(self.defects):
            raise ValueError("A pass requires severity none and no defects, a failure requires both")
        return self


def parse_verdict(response: str) -> Verdict:
    """Reject malformed JSON, coercions, extra fields and inconsistent verdicts."""
    return Verdict.model_validate_json(response)


def judge_screenshot(png: bytes, review: Callable[[bytes], str]) -> Verdict:
    """Send one image to the injected reviewer and validate its complete response."""
    return parse_verdict(review(png))
