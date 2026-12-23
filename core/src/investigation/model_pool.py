"""Single-process request and input-token budgets for preflight."""

from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime
from time import monotonic
from zoneinfo import ZoneInfo

import httpx
from google.genai.errors import APIError
from langchain_google_genai.chat_models import GoogleConnectionError, GoogleTimeoutError
from pydantic import ValidationError

PACIFIC = ZoneInfo("America/Los_Angeles")


@dataclass
class Reservation:
    started: float
    tokens: int


@dataclass
class Model:
    name: str
    rpm: int
    tpm: int
    rpd: int
    minute: deque[Reservation] = field(default_factory=deque, init=False)
    day: date | None = field(default=None, init=False)
    used: int = field(default=0, init=False)
    blocked_until: float = field(default=0, init=False)

    def available(self, now: float, today: date, tokens: int) -> bool:
        if self.day != today:
            self.day, self.used = today, 0
        while self.minute and self.minute[0].started <= now - 60:
            self.minute.popleft()
        return (now >= self.blocked_until and self.used < self.rpd
                and len(self.minute) < self.rpm
                and sum(r.tokens for r in self.minute) + tokens <= self.tpm)

    def failover(self, exc: Exception) -> bool:
        """Back off only the affected model. Stop on shared credentials or bad requests."""
        error = exc if isinstance(exc, APIError) else exc.__cause__
        delay = 60
        if isinstance(error, APIError):
            if error.code not in (404, 408, 429, 500, 502, 503, 504):
                return False
            if error.code == 404:
                delay = 3600
            if error.code == 429:
                retry = getattr(error.response, "headers", {}).get("Retry-After", "")
                if retry.isdecimal() and len(retry) <= 8:
                    delay = max(delay, int(retry))
                if "perday" in str(error.details).lower().replace(" ", ""):
                    self.used = self.rpd
        elif not isinstance(exc, (TimeoutError, httpx.TransportError, GoogleTimeoutError,
                                  GoogleConnectionError, ValidationError)):
            return False
        self.blocked_until = max(self.blocked_until, monotonic() + delay)
        return True


# AI Studio limits supplied for this project. Only listed generateContent models.
MODELS = [
    Model("gemini-3.1-flash-lite", 15, 250_000, 500),
    Model("gemini-3.5-flash-lite", 15, 250_000, 500),
    Model("gemma-4-26b-a4b-it", 30, 16_000, 14_400),
    Model("gemma-4-31b-it", 30, 16_000, 14_400),
    Model("gemini-2.5-flash-lite", 10, 250_000, 20),
    Model("gemini-3.6-flash", 5, 250_000, 20),
    Model("gemini-3.8-flash", 5, 250_000, 20),
    Model("gemini-4-hydrogen", 5, 250_000, 20),
    Model("gemini-helium", 5, 250_000, 20),
]


def reserve(tried: set[str], tokens: int) -> tuple[Model, Reservation] | None:
    # No await between checking and reserving, including for concurrent SSE streams.
    now, today = monotonic(), datetime.now(PACIFIC).date()
    eligible = (m for m in MODELS if m.name not in tried and m.available(now, today, tokens))
    # Prefer Flash Lite for latency, then Gemma, then the 20/day models.
    model = min(eligible, key=lambda m: (
        m.rpd <= 20, m.name.startswith("gemma"), len(m.minute) / m.rpm, m.used / m.rpd,
    ), default=None)
    if model is None:
        return None
    reservation = Reservation(now, tokens)
    model.minute.append(reservation)
    model.used += 1
    return model, reservation
