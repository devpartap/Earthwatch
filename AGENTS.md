# EarthWatch

Build an India-first satellite investigation showcase. A visitor asks a question in a Nuxt chat, follows the investigation on a revolving globe and inspects the imagery and measurements behind the answer. Start with visible surface water. The first end-to-end question is “In what year after 2020 was Dal Lake the driest?”

## 🔒 Working method — first-principles 4-step algorithm

Apply these IN ORDER to every task — feature, refactor, dependency, process.
Never skip to a later step while an earlier one still has an answer pending.

1. **Question the requirement — ALWAYS FIRST.** Before implementing anything,
   ask: is this actually necessary, and what goal does it serve (₹/video,
   25/day, consistency, dev speed)? Requirements are challengeable no matter
   who they came from — the plan, the user, or a previous Claude session. If a
   requirement can't be traced to a goal, raise it with the user before
   building it. "Less dumb" beats "well executed but pointless".
2. **Delete.** Prefer removing code/deps/steps/abstractions over adding them.
   No speculative generality; the best part is no part. If you haven't had to
   add anything back later, you're not deleting enough.
3. **Simplify & optimize** — only what survived deletion. Never optimize
   (or clean up, or harden) code that should not exist.
4. **Accelerate** — tighten cycle time only after simplifying: faster dev loop
   (fake providers, local models, focused tests), then pipeline speed.

## Working in this repository

- Read the [plan index](plan/README.md) and the relevant topic before editing. Inspect current code first. The plan describes intended work.
- Keep one Git repository. Follow [app instructions](app/AGENTS.md) for Nuxt and [core instructions](core/AGENTS.md) for Python. Run each project's commands in its own directory.
- Before committing, review the staged changes and prefix the commit subject with `[core]` for Python or `[app]` for Nuxt. Use `[core][app]` when a commit changes both subprojects.
- Keep scientific calculations in Python. Group Python modules by responsibility under `core/src/`. Follow the [runtime plan](plan/runtime.md) for anonymous preflight streams and future investigation jobs. Coordinate API changes across both projects and update the [runtime plan](plan/runtime.md) when the contract changes.
- Enforce geography, compute and spending limits in the backend. Aim for ₹0/month. Keep credentials out of the browser, logs and Git. Keep offline tests independent of paid services.
- Trace every reported measurement to evidence. Disclose missing coverage, cached results and uncertainty. Never infer water volume, drought or cause from visible water area alone.
- Test the affected path and record what was actually verified. Update the relevant plan files when decisions change. Keep the root README accurate for the working software, including setup, provenance and measured results.
- Known limitation for the square selection milestone. A confirmed square may contain nearby rivers, ponds or other lakes and may miss parts of the named feature. Defer feature masking for now. Describe measurements as covering the selected square until a separate feature boundary is verified.
