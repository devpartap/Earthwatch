"""Anonymous, request-scoped investigation preview."""

from collections.abc import AsyncIterator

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


class Inquiry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=500)


@app.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/investigations", response_class=EventSourceResponse)
async def investigate(inquiry: Inquiry) -> AsyncIterator[Scope | Location | Outcome]:
    """Stream JSON in SSE data fields. The final outcome closes the preview."""
    for event in run_preflight(inquiry.question):
        yield event
