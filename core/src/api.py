"""Anonymous, request-scoped investigation preview."""

import asyncio
import json
import logging
import traceback
from threading import BoundedSemaphore
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from imagery import Unavailable
from measurements import Selection, measure_water
from preflight import Rejection, run_preflight, suggest_region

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
    include_region: bool = False
    question: str = Field(min_length=1, max_length=500)


@app.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/investigations", responses={
    200: {"content": {"text/event-stream": {}}},
    422: {"description": "Invalid question or unresolved target"},
    429: {"description": "Local model quota exhausted"},
    503: {"description": "Preview provider unavailable"},
}, response_class=Response)
async def investigate(inquiry: Inquiry) -> Response:
    """Resolve the target before committing HTTP headers."""
    log = RequestLog(logging.getLogger("uvicorn.error.earthwatch"), {"request_id": uuid4().hex[:12]})
    started = monotonic()
    log.info("event=start")
    try:
        result = await run_preflight(inquiry.question, log)
        if isinstance(result, Rejection):
            log.info("event=unsupported elapsed_ms=%d", (monotonic() - started) * 1000)
            return JSONResponse(result.model_dump(), status_code=result.status)

        scope, target = result
        message = ("Sentinel-2 scenes found for each quarter at the map point. "
                   "Boundary, full-area coverage and cloud-free pixels remain unverified.")
        if scope.vegetation:
            message += " Greenness alone cannot establish forest loss."
        if target.attribution:
            message += f" {target.attribution}"
        end = json.dumps({"type": "preview_complete", "message": message})

        async def frames():
            yield f"data: {scope.model_dump_json()}\n\n"
            yield f"data: {target.model_dump_json()}\n\n"
            if inquiry.include_region:
                region = await suggest_region(target)
                yield f"data: {json.dumps(region)}\n\n"
            log.info("event=preview_complete elapsed_ms=%d", (monotonic() - started) * 1000)
            yield f"data: {end}\n\n"

        return StreamingResponse(frames(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    except (asyncio.CancelledError, GeneratorExit):
        log.info("event=cancelled elapsed_ms=%d", (monotonic() - started) * 1000)
        raise
    except Exception as exc:
        # Raw tracebacks and exception messages can contain user input or credentials.
        frame = traceback.extract_tb(exc.__traceback__, limit=-1)[0]
        log.error("event=failed error=%s function=%s line=%d elapsed_ms=%d",
                  type(exc).__name__, frame.name, frame.lineno, (monotonic() - started) * 1000)
        return JSONResponse(
            Rejection(message="EarthWatch hit an unexpected error. Please try again.").model_dump(),
            status_code=500,
        )


observation_slots = BoundedSemaphore(2)


def observation_response(selection: Selection) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if not observation_slots.acquire(blocking=False):
        return JSONResponse({"message": "Two observations are running. Try again shortly."}, 429)
    try:
        return JSONResponse(measure_water(selection), headers=headers)
    except Unavailable as exc:
        return JSONResponse({"message": str(exc)}, 422, headers=headers)
    except Exception as exc:
        logging.getLogger("uvicorn.error.earthwatch").error("observation_failed error=%s", type(exc).__name__)
        return JSONResponse({"message": "Could not read Sentinel-2 imagery. Please retry."}, 503, headers=headers)
    finally:
        observation_slots.release()


@app.post("/api/v1/observations")
async def observe(selection: Selection) -> JSONResponse:
    """Measure candidate open water on a single UTC date within a confirmed square."""
    return await run_in_threadpool(observation_response, selection)
