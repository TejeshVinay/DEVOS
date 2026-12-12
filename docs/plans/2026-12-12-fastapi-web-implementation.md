# FastAPI Web Implementation Plan

Approved design: `2026-12-12-fastapi-meetings-design.md`; owner requested implementation inline.

Goal: real localhost browser -> FastAPI/Pydantic -> persistent controller -> meeting/approval flow. No paid calls, broad test run, TUI edits or data migration.

- [x] Task 1: focused failing HTTP/security/flow tests; install reviewed web dependencies in existing venv; add api schemas/security and shared application facade. Keep credentials server-side, fixed actions, same-origin session/CSRF protection and durable command IDs.
- [x] Task 2: vanilla static UI for project intake, start/status/discussion, human input, resume/recovery and artifacts. Add `devos.cmd web`; preserve existing CLI and unfinished work.
- [x] Task 3: focused HTTP/controller tests and real browser walkthrough using a fake-provider named-pipe controller; one scoped review and documented live uncertainty. Scoped commit pending final staged review.

Rulings: incremental folder migration, not a wholesale rename. Extract the shared application facade now; keep existing controller-owned persistence/workflow as the implementation until safe later extraction. New meetings package provides a compatibility boundary to the Council-inspired engine, not an assertion of full reference reuse. Tests are focused per explicit owner instruction; earlier full-suite timeout is not a PASS.

Evidence: 5 web tests, 3 provider tests, 2 stage-validation tests PASS; pip check clean. Browser flow reached ARTIFACTS_APPROVED, reload preserved state, 390px layout fit, injected HTML rendered as text. Review's three findings reproduced RED and fixed: remote retries now use original controller command IDs without caching transport failure; action start fences older polls; project/run selectors disable while busy. Remaining minor: upstream TestClient httpx deprecation warning. No paid request was issued.
