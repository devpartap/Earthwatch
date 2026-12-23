"""Run one bounded quarterly investigation, checkpointing completed samples."""

import asyncio
import json
import logging
from time import monotonic
from typing import Literal, TypedDict

from fastapi.concurrency import run_in_threadpool
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict

from investigation import preflight
from analysis.history import History

logger = logging.getLogger("uvicorn.error.earthwatch.history")


class Finding(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    action: Literal["minimum"]
    year: int
    mean_km2: float
    citations: list[str]


class State(TypedDict, total=False):
    job: History
    quarter: dict
    result: dict


async def sample(state: State):
    quarter = await run_in_threadpool(state["job"].sample)
    logger.debug("event=sample_result year=%d quarter=%d day=%s pixels=%d rejected=%d",
                 quarter["year"], quarter["quarter"], quarter.get("day"),
                 quarter["pixels"], len(quarter.get("rejected", [])))
    return {"quarter": quarter}


async def report(state: State):
    job = state["job"]
    if job.result is not None:
        return {"result": job.result}
    result = await run_in_threadpool(job.compare)
    result["verified"] = False
    if len(result["minima"]) == 1:
        year = result["minima"][0]
        evidence = {
            f"{r['year']}Q{r['quarter']}": result["matched"][i]
            for i, r in enumerate(job.rows)
        }
        citations = [key for key in evidence if key.startswith(str(year))]
        result["citations"] = citations
        remaining = job.reads.deadline - monotonic()
        if preflight.API_KEY and remaining > 1:
            try:
                async with asyncio.timeout(remaining):
                    finding = await preflight.interpret(
                        json.dumps({"means": result["means"], "quarters": evidence}),
                        "Return the minimum annual mean without rounding. Cite its four quarter keys in order.",
                        logger,
                        Finding,
                    )
                    # Only render the typed fields after an exact match, never generated prose.
                    result["verified"] = finding == Finding(
                        action="minimum",
                        year=year,
                        mean_km2=result["means"][year],
                        citations=citations,
                    )
            except TimeoutError:
                logger.info("report_timeout")
    logger.debug("event=report_result means=%s minima=%s verified=%s",
                 result["means"], result["minima"], result["verified"])
    job.result = result
    return {"result": result}


def route(state: State):
    job = state["job"]
    return "sample" if len(job.rows) < job.request.periods else "report"


graph = StateGraph(State)
graph.add_node("sample", sample)
graph.add_node("report", report)
graph.add_conditional_edges(START, route, ["sample", "report"])
graph.add_conditional_edges("sample", route, ["sample", "report"])
graph.add_edge("report", END)
workflow = graph.compile()
