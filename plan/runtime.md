# Agent runtime and API

[Plan index](README.md)

Use FastAPI and Pydantic in `core/`, shared Python analysis functions and a Nuxt client in `app/`. Use LangGraph for explicit state transitions and LangChain for Gemini integration. Start with Gemini Flash-Lite and three responsibilities in one graph.

## Investigation lifecycle

1. **Conversation.** Extract the place, interval, metric and objective. Ask the smallest question that resolves a material ambiguity. Save the thread and pause with a LangGraph interrupt. Resume from the answer without redoing completed work. Explain inaccessible data and unsupported capabilities.
2. **Planning.** Produce a typed selection of supported tools and arguments. Python validates the plan, resolves the polygon, checks cached evidence and enforces [budgets](geography.md). Route excessive requests back to the user with feasible alternatives.
3. **Execution.** A Python worker retrieves and processes approved observations. Emit progress from completed operations. Persist per-observation checkpoints. Check cancellation and the remaining deadline before each operation. Time waiting for clarification does not consume compute time.
4. **Reporting.** Give Gemini compact verified measurements and evidence IDs. Compute rankings, differences and percentages in Python. Validate cited IDs and numbers against the results. Fall back to a deterministic table and limitations if generation or verification fails.

Expose only typed, allowlisted tools. Keep arbitrary code, file paths, remote URLs and credentials out of model control. Revalidate follow-ups when parameters change. Reuse evidence when the question changes but inputs stay the same.

## Proposed HTTP interface

| Method and path | Purpose |
| --- | --- |
| POST /api/v1/investigations | Submit a question and optional map selection, return an ID and state |
| POST /api/v1/investigations/{id}/answers | Resume a pending clarification |
| GET /api/v1/investigations/{id}/events | Stream progress and terminal states over SSE |
| GET /api/v1/investigations/{id} | Restore current state, report and evidence after reconnect |
| POST /api/v1/investigations/{id}/cancel | Stop further work and retain verified results |
| GET /api/v1/assets/{id} | Serve authorised evidence by opaque ID |
| GET /healthz | Check service health |

Keep frontend types aligned with OpenAPI. Scope private records to the requesting session. Make retries idempotent. Distinguish queued, awaiting clarification, running, complete, partial, unsupported, cancelled and failed states. On timeout, return verified partial evidence and identify skipped work. Never invent progress or imply a cached observation was downloaded live.
