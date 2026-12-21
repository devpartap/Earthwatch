"""Check the requested scope and resolve a globe target."""

import re
from collections.abc import Iterator
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Scope(BaseModel):
    type: Literal["scope_checked"] = "scope_checked"
    metric: str = "Annual mean visible open-water area"
    first_year: int
    last_year: int
    quarters: int


class Location(BaseModel):
    type: Literal["location_resolved"] = "location_resolved"
    name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Outcome(BaseModel):
    type: Literal["unsupported", "preview_complete"]
    message: str


# Camera targets only. See README for sources. Never use as study boundaries.
TARGETS = {
    "dal lake": Location(name="Dal Lake, Srinagar", latitude=34.09722, longitude=74.86278),
    "bhatsa reservoir": Location(name="Bhatsa Reservoir, Maharashtra", latitude=19.548, longitude=73.431),
}
MAX_QUARTERS = 24


def run_preflight(question: str) -> Iterator[Scope | Location | Outcome]:
    question = " ".join(question.casefold().split()).rstrip("?.")
    match = re.fullmatch(
        r"(?:(?:in )?(?:what|which) year(?: after ([0-9]{4}))?|when) "
        r"was (.+?) (?:the driest|driest|at its smallest)(?: after ([0-9]{4}))?",
        question,
    )
    if not match or match[2] not in TARGETS or (match[1] and match[3]):
        yield Outcome(
            type="unsupported",
            message="Try “In what year after 2020 was Dal Lake the driest?” "
            "The preview also supports Bhatsa Reservoir.",
        )
        return

    first = int(match[1] or match[3] or 2020) + 1
    last = date.today().year - 1
    quarters = (last - first + 1) * 4
    if not 0 < quarters <= MAX_QUARTERS:
        yield Outcome(
            type="unsupported",
            message=f"Choose 1–6 complete years ending in {last} (maximum 24 quarters).",
        )
        return

    yield Scope(first_year=first, last_year=last, quarters=quarters)
    yield TARGETS[match[2]]
    yield Outcome(
        type="preview_complete",
        message="Map target only. No study boundary has been verified or imagery analysed.",
    )
