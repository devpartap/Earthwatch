"""Anonymous, request-scoped investigation preview."""

import asyncio
import logging
import traceback
from collections.abc import AsyncIterator
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, ConfigDict, Field

from preflight import Location, Outcome, Scope, run_preflight

app = FastAPI(title="EarthWatch")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["POST", "GET"],
)


class RequestLog(logging.LoggerAdapter):
    """Keep concurrent streams distinguishable in Uvicorn's console formatter."""

    def process(self, msg, kwargs):
        msg, kwargs = super().process(msg, kwargs)
        return f"preflight request_id={self.extra['request_id']} {msg}", kwargs


class Inquiry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=500)


@app.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/investigations", response_class=EventSourceResponse)
async def investigate(inquiry: Inquiry) -> AsyncIterator[Scope | Location | Outcome]:
    """Stream JSON in SSE data fields. The final outcome closes the preview."""
    log = RequestLog(logging.getLogger("uvicorn.error.earthwatch"), {"request_id": uuid4().hex[:12]})
    started = monotonic()
    log.info("event=start")
    try:
        async for event in run_preflight(inquiry.question, log):
            if isinstance(event, Outcome):
                log.info("event=%s elapsed_ms=%d", event.type, (monotonic() - started) * 1000)
            yield event
    except (asyncio.CancelledError, GeneratorExit):
        log.info("event=cancelled elapsed_ms=%d", (monotonic() - started) * 1000)
        raise
    except Exception as exc:
        # Raw tracebacks and exception messages can contain user input or credentials.
        frame = traceback.extract_tb(exc.__traceback__, limit=-1)[0]
        log.error("event=failed error=%s function=%s line=%d elapsed_ms=%d",
                  type(exc).__name__, frame.name, frame.lineno, (monotonic() - started) * 1000)
        yield Outcome(type="unsupported", message="EarthWatch hit an unexpected error. Please try again.")
