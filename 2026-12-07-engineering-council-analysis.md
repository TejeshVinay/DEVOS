# Engineering Council — Exhaustive Codebase Analysis

**Repository:** `C:\Users\tejes\OneDrive\Desktop\vinay\DEVOS\engineering-council-main`
**Analysis date:** 2026-12-07
**Scope:** Python backend, React/TypeScript front end, tests, docs, build/run configuration
**Mode:** Read-only, static source analysis (no test execution; see §13)

---

## 0. How to read this report

Every important claim carries a citation as `path:line`. Findings are graded:

| Mark | Meaning |
|---|---|
| **[V]** | Verified directly by reading the cited code in this analysis. |
| **[S]** | Static-review finding from a subsystem pass: the mechanism is visible in code, but the runtime consequence was not reproduced. |
| **[D]** | Documented by the repository itself (`README.md`, `docs/*.md`) and not independently re-derived. |

The repository is **not a Git checkout** (`git rev-parse` fails), so there is no commit history, authorship, or diff provenance. This snapshot is the unit of analysis.

---

## 1. Executive summary

**What this is.** Engineering Council is a Python 3.11+ "agentic engineering team" with two modes:

1. **Planning mode (`meetings/`)** — a persisted, resumable, ten-stage multi-agent meeting that turns a problem statement plus optional repository snapshot into `PRD.md`, `Technical_Approach.md`, `Design.md`, `minutes.md`, and a deterministic verification report.
2. **Build mode (`team/`)** — an autonomous Scrum team that converts the accepted specification into a feature dependency graph, runs parallel developer agents in isolated Git sandboxes, merges into an integration branch, verifies, and leaves `final/<run>` for a human.

Around those sit a **from-scratch coding-agent harness** (a Python port of OpenCode, `harness/`), a **model abstraction layer** (`llm/`), a **graph memory** (`memory/`), an **event-sourced Scrum meeting domain** (`standup/`), an **A2A/gRPC transport** (`council_a2a/`), a **FastAPI + SSE gateway**, and a **React 19 control-plane UI**.

**Scale.**

| Area | Files | LOC |
|---|---:|---:|
| Python (all) | 312 | 46,495 |
| `harness/` | 103 | 13,867 |
| `tests/` (Python) | 89 | 13,356 |
| `team/` | 33 | 5,601 |
| `meetings/` | 23 | 5,289 |
| `gateway/` | 15 | 2,648 |
| `standup/` | 16 | 1,753 |
| `memory/` | 10 | 1,666 |
| `llm/` | 13 | 1,546 |
| `council_a2a/` | 4 | 347 |
| `runlog/` | 2 | 272 |
| `council/` | 4 | 150 |
| Front end TS/TSX | 162 | 16,309 |

**Tests:** 89 Python test files, **817** `def test_*` functions (386 harness, 152 team, 101 meetings, 66 gateway, 48 standup, 34 memory, 15 llm, 8 a2a, 5 runlog, 2 top-level). Front end: ~39 Vitest/Playwright test files, ~223 test blocks. The Python suite is designed to run offline against scripted fake models.

**Verdict.** This is an unusually serious prototype. Its strongest ideas are (a) a **hard, test-enforced module dependency contract**, (b) **durable staged meeting checkpoints with Python-owned identifiers and deterministic verification**, (c) **real Git isolation** (protected `main`, per-developer clones, merge-conflict conversations), (d) a **replayable event-sourced standup domain** with validation, idempotency and torn-tail recovery, and (e) a genuinely broad offline test suite. It is much more than a demo.

It is also a system whose **product claims outrun several concrete invariants**. The most damaging verified issues are: the meeting conversation is capped at **2 turns**, which contradicts `min_turns_each=2` for six developers and silently defeats the "no fixed rounds" design; design review can declare **unanimous agreement with zero votes**; the question gate can **slice the recommended default out of the option list**; the Mermaid fallback can emit a diagram its own linter rejects; and document revision **never re-renders minutes or re-runs design review**. On the build side, model output is trusted through loose truthiness checks (`bool("false")`), A2A failures can abort planning, and the web client ignores `accepted: false`.

The repo's own `docs/STATUS.md` is candid about the biggest product gap: the first real run produced working sprints but **6/10 code**, because verification only ran `pytest` and never checked the spec's "done means". The planned fixes (acceptance checks, contract tests, quality/packaging gates, independent review) are the right ones and are not yet implemented.

**Top ten findings**

1. **Meeting conversation is effectively two speaking turns** (`meetings/config.py:27-28`, `meetings/conversation.py:396-411`). `conversation_max_turns=2` while every one of six developers must speak `2` times; the cap fires before the wrap condition can ever be satisfied.
2. **Zero-vote design approval** (`meetings/design_review.py:61-101`). Failed votes are skipped; if every vote fails, `requests_from([])` is empty and the review sets `agreed=True`.
3. **Recommended default can be dropped from question options** (`meetings/questions.py:38-46`). The default is appended, then the list is truncated to five; a sixth-position default survives in `recommended_default` but not in `options`.
4. **Mermaid fallback violates the linter** (`meetings/mermaid.py:36-38,85-86`). The no-dependency fallback emits `A ~~~ B`; the linter only accepts `-->`, `---`, `==>`, `-.-`.
5. **Revision leaves stale meeting artifacts** (`meetings/meeting.py:348-354,509-520`). Revisions rewrite documents and verify them, but do not re-render `minutes.md` and do not re-run design review.
6. **Loose model-output truthiness** (`team/agile/ceremonies.py:417,500`). `bool("false")` is `True`; `major` only triggers the human gate when it is the literal boolean `True`, so `"true"` bypasses approval.
7. **Memory UPDATE appends rather than replaces** (`memory/graph.py:112-131`, `memory/extract.py:149-157`). Contradictory facts are concatenated, and supersession cannot be undone.
8. **Shared LLM throttle only covers streaming** (`llm/throttle.py:27-49`, `llm/structured.py:175-179`). Meetings, memory and most structured calls bypass the concurrency cap entirely.
9. **Gateway state mutation is unsynchronised** (`gateway/projection.py:83-113`, `gateway/app.py:46-58`). Version assignment, JSONL append and subscriber fan-out have no lock; `Hub.get` can create two runs for one id.
10. **Web client treats refused commands as success** (`HttpWorkspaceRepository.ts:81-91`) and reconnects SSE **without a cursor** (`:93-131`, `gateway/app.py:188-223`), so `accepted:false` is invisible and long disconnects lose events beyond the 200-event replay window.

---

## 2. Topology and scale

### 2.1 Enforced module contract

`tests/test_architecture.py:1-62` encodes the intended dependency graph, and the test fails the build if a module imports outside its allowance:

| Module | Responsibility | May import |
|---|---|---|
| `harness/` | Coding-agent engine: sessions, LLM streaming, tools, permissions, compaction, snapshots, providers | itself |
| `council_a2a/` | Agent-to-Agent protocol over gRPC (official `a2a-sdk`) | itself |
| `memory/` | Project graph, per-agent graphs, cross-project lessons | itself |
| `llm/` | The only model-access layer: providers, registry, structured JSON, retry, throttle | `harness` (request/event types) |
| `runlog/` | One verbose log per run + call tracer | itself |
| `standup/` | Formal Scrum meetings as a replayable event stream | itself |
| `meetings/` | Planning mode: meeting, documents, verification, TUI | `council_a2a`, `runlog`, `llm` |
| `team/` | Build mode: developers, sprints, agile playbook | `harness`, `council_a2a`, `meetings`, `memory`, `runlog`, `llm` |
| `council/` | Application entry point and pipeline | everything |
| `gateway/` | HTTP/SSE adapter for the web UI | everything |

This is a real architectural asset, not a diagram: it prevents the harness from acquiring product policy and keeps model access in one place. The weakness is that `council/` and `gateway/` are unconstrained, so orchestration logic can accrete there without review.

### 2.2 Runtime topology

```text
                         ┌──────────────────────────────┐
                         │  React control plane (:3000) │
                         │  snapshot / commands / SSE   │
                         └──────────────┬───────────────┘
                                        │ HTTP + SSE
                         ┌──────────────▼───────────────┐
                         │  FastAPI gateway (:8000)     │
                         │  Hub → WorkspaceRun          │
                         │  Projection (JSONL)          │
                         │  MeetingBridge/TeamBridge    │
                         └───────┬──────────────┬───────┘
                                 │              │
                    ┌────────────▼───┐   ┌──────▼─────────┐
                    │ meetings/      │   │ team/          │
                    │ 10-stage pod   │   │ Sprint engine  │
                    └───┬────────┬───┘   └───┬────────┬───┘
                        │        │           │        │
                  council_a2a  llm/      harness/   memory/
                     (gRPC)   providers   sessions   graphs
                        │                    │
                  agent servers         SQLite + Git sandboxes
```

Persistent surfaces:

| Surface | Location | Form |
|---|---|---|
| Meeting artifacts | `output/<project>/` | JSON stage files + Markdown |
| Build state | `output/<project>/build/…` | `state.json`, task logs, docs |
| Git | bare remote + per-developer clones | `main` protected, `integration/<run>`, `feature/<id>`, `final/<run>` |
| Harness sessions | SQLite (WAL) | `session`, `session_message`, `instruction_*`, `permission_saved`, `session_inbox`, `worktree` |
| Memory | SQLite per graph | `nodes`, `edges`, `vectors` |
| Standup | JSONL event streams | append-only, seq-numbered |
| Gateway | `.gateway/<workspace>/events.jsonl` | event log + replay window |
| Logs | `output/<project>/logs/run-*.log` | runlog |

### 2.3 Entry points

| Command | Result |
|---|---|
| `python -m council` | Meeting only, TUI + start form |
| `python -m council run` | Meeting → human document acceptance → sprints → `final/<run>` |
| `python -m council build` | Build from an existing meeting directory |
| `python -m council resume <dir>` | Resume an interrupted meeting |
| `python -m council revise <dir> --feedback` | Revise accepted documents |
| `python -m harness` | Standalone coding agent |
| `python -m gateway` | HTTP/SSE backend |

`pyproject.toml:28-30` exposes `engineering-council` and `coding-harness` console scripts.

---

## 3. End-to-end lifecycle

### 3.1 Kickoff and meeting

`council/pipeline.py` orchestrates the whole run:

1. Parse settings (`.env`, CLI), connect the model, load or build `MeetingInput`.
2. Optionally build a **read-only repository snapshot** (`meetings/repository.py`): bounded depth/files/bytes, secrets excluded and redacted, nothing executed.
3. Run the meeting (`meetings/meeting.py:run_meeting`) with a `Reporter` (TUI or plain).
4. Print a summary and ask the human to **accept the documents in full**; a rejection loops back into revision.
5. Hand the meeting directory to `team/`.

The meeting is a checkpointed state machine. Each stage calls `store.begin(...)`, writes one or more JSON artifacts, and `store.complete(...)`. On resume, completed stages are skipped and per-agent files are reused (`design_review/roundN-agent.json`, `conversation/round-N.json`, etc.). This is the single best durability property in the system: a crash does not force a re-run of paid model calls.

### 3.2 Document acceptance and handoff

`council/pipeline.py` prints `PRD.md`, `Technical_Approach.md`, `Design.md` and the verification report, then asks the human to accept. In the gateway, the same decision is `prd.accept` with an `artifactId`; in the CLI it is an interactive prompt. Only after acceptance does `team/` start.

### 3.3 Build

`team/engine.py` (1,026 LOC, `TeamEngine`):

1. Create or clone a **bare shared remote**; protect `main`.
2. Seed `integration/<run>` with the specification, `AGENTS.md`, `.gitignore`, and project memory.
3. Scrum master produces a **feature graph** (`PLAN_PROMPT`), validated for cycles, ownership, and readiness; fallback plan from the spec's implementation sequence if the model output is unusable (`team/plan.py`).
4. `Scheduler` launches ready features in parallel, at most one per developer (`team/scheduler.py:25-86`). A failed feature **blocks its dependents** but not independent work.
5. Each developer works in a **sandbox clone** with the full harness, executes ordered tasks, commits, pushes `feature/<id>`.
6. The integrator merges one feature at a time into `integration/<run>`. Conflicts trigger a **conversation** with the feature owner and the authors of clashing code, then an integrator resolution round.
7. Verification runs on the integration branch; failed checks become repair tasks (bounded rounds).
8. Sprint ceremonies (planning, standups, review, report, retrospective, document sync) run through `team/agile/`.
9. Memory is updated; `final/<run>` is left for the human. Publish/PR is optional.

### 3.4 Gateway and front end

The browser talks to one interface, `WorkspaceRepository`:

- `GET /workspace/{id}/snapshot` — full state.
- `POST /workspace/{id}/commands` — eight command types.
- `GET /workspace/{id}/events` — SSE, one JSON event per frame.
- `GET /memory`, `GET /memory/search` — read-only graph views.
- Standup routes under `/workspace/{id}/standup/...`.

`WorkspaceRun` owns a `Projection`, a `MeetingBridge`, a `TeamBridge`, a `Narrator`, terminal buffers, and a standup hub. Commands are translated in `gateway/commands.py` into the same public calls the terminal uses.

---

## 4. Subsystem deep dives

## 4.1 `council/` — application entry

- `council/cli.py` (28 LOC) dispatches `run`, `build`, `resume`, `revise`.
- `council/pipeline.py` (116 LOC) is intentionally thin: settings, meet, accept, build.
- `council/__main__.py` (5 LOC).

Strength: no business logic leaks into the entry point. Weakness: the pipeline has no structured run manifest linking meeting → build → memory (documented as not done, `docs/UNIFICATION_AND_LLM_LAYER.md:162-164`).

## 4.2 `meetings/` — the planning pod

### Module map

| Module | Role |
|---|---|
| `meeting.py` (524) | Orchestrator, stage persistence, resume, revision, usage accounting |
| `conversation.py` (521) | Blind thinking, skill staffing, proposals, live conversation, dispute book |
| `prompts.py` (674) | Pure prompt builders and role system prompts |
| `models.py` (528) | All Pydantic schemas and ID validators |
| `synthesis.py` | Dispute coverage, decisions, spec assembly, Python-owned fixes |
| `documents.py` | Markdown rendering of PRD/Technical/Design/minutes |
| `verification.py` | Deterministic checks and one bounded repair pass |
| `design_review.py` | Directory/architecture votes, change requests, agreement |
| `questions.py` | Dedupe, sanitise, hard cap, ask |
| `repository.py` / `exploration.py` | Read-only repo snapshot and pod exploration |
| `storage.py` | Checkpoint store, warnings, usage, backups |
| `tui.py` (578) | Textual full-screen operator view |
| `a2a_llm.py` | LLM calls routed over A2A |
| `system_prompts/*.md` | Role prompts packaged with the module |

### The ten stages

| # | Stage | Inputs | Outputs / persistence | Model calls | Python-owned invariants |
|---|---|---|---|---|---|
| 1 | Inspect | Prompt, optional repo | `input.md`, `repo_snapshot.json` | optional exploration calls | bounded read, redaction |
| 2 | Blind thinking | Problem | `blind/*.json` | one per developer | no skill, no cross-talk |
| 3 | Skill lens + proposal | Blind thoughts | `roster.json`, `proposals/*.json` | one per developer | six skills assigned deterministically on clash |
| 4 | Conversation | Proposals | `conversation/round-N.json`, `disputes.json` | scrum check-ins + speaker turns | dispute IDs, turn accounting, wrap rules |
| 5 | Questions | Conversation | `questions.json` | curation call | dedupe, sanitise, max 5 |
| 6 | Rethink | Answers | `reconsiderations/*.json` | one per developer | — |
| 7 | Decisions | Everything | `decisions.json` | scrum master | every dispute covered or explicitly `UNRESOLVED` |
| 8 | Specification | Decisions | `specification.json` | synthesis call(s) | IDs, Mermaid, directory tree |
| 9 | Design review | Spec | `design_review/*.json`, docs, `minutes.md` | one vote per developer per round | request application, max 2 rounds |
| 10 | Verify | Spec + docs | `verification_report.md` | one bounded repair | deterministic checks |

### Conversation dynamics

- Speaker selection is Python-driven (`pick_speaker`), based on who owes an answer, who has spoken least, and who the scrum master named. This is a good pattern: the model does not get to choose the agenda.
- Material objections become numbered disputes (`DSP-001`), targeted at a developer who must answer in their own turn. Critical open disputes block wrapping; minor ones flow to decisions.
- The loop is supposed to be **"no fixed rounds"**: the scrum master wraps when ready and nothing is owed. In practice it is bounded by a safety cap.

**Defect 1 — the two-turn meeting. [V]**

`meetings/config.py:27-28`:

```python
conversation_max_turns: int = 2      # cap on speaking turns (was 60)
conversation_min_turns_each: int = 2 # everyone speaks at least this often
```

`meetings/conversation.py:396-411`:

```python
while wrap is None and len(agents) >= 2:
    ...
    if seg > 1 and note.ready_to_wrap and not owed_total and not quiet:
        break
    if total_turns >= max_turns:
        rep.note(f"Reached the safety cap of {max_turns} turns; wrapping up.")
        break
```

The outer loop can only reach `seg == 2` if `total_turns < 2` after the first segment. With six developers and one turn per speaker per segment, `total_turns` is at least 6 after one segment, so the cap fires immediately. The `quiet` check (`spoken[a] < min_each`, line 406) can never be satisfied for all six. Net effect: the "real, multi-round conversation" advertised in `README.md:5-24` is one two-turn exchange, and the `min_turns_each=2` setting is dead. This also explains part of the low cost of the first real run.

**Fix:** derive the cap from the roster (`max(12, len(agents) * max(1, min_each) * 2)`) or remove it and rely on a token budget; keep a separate high hard stop. Add a test asserting every agent speaks at least `min_each` before wrap.

### Question gate

`questions.py` is a good example of deterministic containment: sanitise to at least two distinct options, snap the default to exact option text, dedupe by Jaccard/SequenceMatcher, cap in Python, then ask one at a time with Enter = default. The curation model can reorder/merge but cannot exceed the cap.

**Defect 2 — the default can be truncated away. [V]**

`meetings/questions.py:38-46`:

```python
if default and default.lower() not in {x.lower() for x in options}:
    options.append(default)
...
return q.model_copy(update={"options": options[:5], "recommended_default": default})
```

If the model produced five distinct options and a sixth distinct recommended default, the default is appended at index 5 and then sliced off. `recommended_default` still points at text absent from `options`. In non-interactive mode the answer is that orphan default (`questions.py:100-102`); in the TUI it cannot be selected as an option.

**Fix:** slice first, then ensure the default is inside the kept options (replace the last option or prepend it).

### Specification, verification, repair

- `synthesis.py` assembles the spec and applies deterministic fixes (IDs, component references, directory tree).
- `verification.py` checks identifier coverage, cross-document agreement, Mermaid validity, and that the directory tree appears in every document.
- `mermaid.py` validates structure, balances brackets/quotes, and checks edge presence.
- Repair is **bounded** (one pass), so a bad spec cannot loop forever.

**Defect 3 — fallback diagram fails its own linter. [V]**

`meetings/mermaid.py:85-86`:

```python
if len(lines) == len(components) + 1 and len(components) > 1:
    lines.append("    " + " ~~~ ".join(_id(c.name, used) for c in components))
```

`meetings/mermaid.py:36-38` accepts only `-->`, `---`, `==>`, `-.-` as edge evidence:

```python
if not re.search(r"-->|---|==>|-\.->|-\.-", body):
    problems.append("flowchart has no edges")
```

Mermaid's `~~~` is an invisible link, but the linter does not know it. A spec with components but no recorded dependencies gets a fallback that verification then flags. Depending on repair behavior, the meeting can end with a failing report or replace the diagram again with the same result.

**Fix:** emit `A --> B` (or add `~~~` to the linter and to the documented grammar).

**Defect 4 — zero-vote design approval. [V]**

`meetings/design_review.py:61-83` gathers votes with `return_exceptions=True` and `continue`s on any non-auth exception. `run_design_review` (`:92-101`) then:

```python
asks = requests_from(votes)
if not asks:
    rep.note(f"Round {rnd}: everyone who voted is happy ...")
    review.agreed = True
```

`requests_from([])` returns `[]` (`:30-35`), so a round in which **every** vote failed is recorded as agreement. The note says "everyone who voted", which is technically true but product-false: nobody voted.

**Fix:** require a quorum (`len(votes) >= min_quorum` or all agents), treat transport errors as review failure, and record `agreed=False` with the missing voters.

**Defect 5 — revision does not refresh minutes or design review. [V]**

Main run (`meetings/meeting.py:343-354`) runs design review, writes documents, then renders `minutes.md` with the design record. Revision (`:500-520`) generates a revised spec, calls `write_documents(store, new_spec)`, re-verifies, and appends `revision_log.md`. It does **not** re-render `minutes.md` and does **not** re-run design review. After a revision, the minutes and the design sign-off describe the previous architecture while the documents describe the new one. The verification report can still pass because it checks the new documents, not the minutes.

**Fix:** re-render minutes with a revision section (at minimum), and either re-run design review or mark the prior sign-off as superseded.

**Defect 6 — resume can fork the output directory. [V]**

`meetings/cli.py:233-235` sets `output_dir` to `out_dir.parent`; `meetings/meeting.py:127-128` recomputes `Path(output_dir) / slugify(project_name)`. If the directory was renamed, or the project name no longer slugifies to the folder name, resume silently creates a second directory rather than continuing the given one. The old checkpoints are then ignored.

**Fix:** pass the resolved meeting directory explicitly; only derive it on first run.

### Repository reconnaissance safety

`repository.py`/`exploration.py` are deliberately conservative: read-only, depth/file/byte limits (`config.py:34-39`), credential-like files excluded, secret-looking lines redacted, repository content delimited as untrusted data in prompts. This is one of the better-designed safety surfaces in the repo.

## 4.3 `team/` — the build engine

### Module map

| Module | Role |
|---|---|
| `engine.py` (1,026) | Orchestration: setup, plan, features, merges, verification, memory, publish, resume |
| `plan.py` (199) | `Feature`/`Task`/`Plan`, validation, cycles, readiness, owners, fallback |
| `scheduler.py` (86) | Dependency-aware parallel launch, one feature per developer |
| `repo.py` (421) | Bare remote, clones, protected branches, merge/conflict/recovery |
| `channel.py` (88) | `Channel` protocol, local channel, message types |
| `a2a_channel.py` (40) | A2A-backed channel |
| `persona.py` / `staffing.py` | Developer identities, skills, owner assignment |
| `design.py` | Design-change meetings, votes, ADRs |
| `gitbrain.py` | Diagnose/repair failed Git steps |
| `checkpoint.py` | Task/feature checkpoints |
| `build.py` | Seed `AGENTS.md`, `.gitignore`, project memory |
| `memory_tools.py` / `explore_memory.py` | `recall`/`remember` tools, repo exploration into memory |
| `tui.py` (340) / `tui_desk.py` | Operator console and human desk |
| `events.py` | Event emission |
| `agile/` | Sprint playbook, gate, desk, ceremonies, docs, metrics, reports, store |

### Git model

- A **bare shared remote** is the source of truth; each developer gets a clone ("sandbox").
- `main` is protected; only the human updates it.
- `integration/<run>` accumulates merged features; `feature/<id>` is per-feature; `final/<run>` is the handoff.
- Merges are serialized. On conflict, the integrator gets the conflicted files and text, broadcasts to the owner and the authors of the clashing lines, then resolves. The conversation is part of the audit trail.
- `gitbrain.py` diagnoses failed Git commands and proposes repairs, which is a pragmatic response to model-driven Git use.

This design is substantially stronger than a single working tree: parallel agents cannot corrupt each other's checkouts, and the merge path is explicit.

### Scheduler and concurrency

`team/scheduler.py:25-86`:

- Ready = all dependencies merged.
- At most `max_parallel` features, and at most one per developer.
- A failed feature marks dependents **blocked**, not failed.
- `done` set supports resume without re-running merged features.

The scheduler is simple and readable. Its limitation is that a blocked dependent is terminal for the run; there is no "retry the dependency later" policy beyond the engine's feature retry.

### Agile playbook

`team/agile/` implements a credible Scrum loop:

- **Work gate** (`gate.py`): freezes coding between steps during ceremonies; `desk.interrupt()` holds all workers at the next step boundary and reports late developers.
- **Day**: a task or a step budget.
- **Sprint planning** (`ceremonies.py`): backlog by capacity and measured velocity.
- **Standups**: generated from real facts (task log, Git), with impediments and resolutions.
- **Review**: verification on the integration branch, demos per developer.
- **Report**: planned vs delivered, burndown, velocity.
- **Retrospective**: actions become working agreements and a long-term lesson.
- **Document sync**: routine amendments applied and logged; "major" amendments wait for the human.
- **Human desk** (`desk.py`): approvals, directives, interrupt, notes, release.
- **Persistence**: state saved so a stopped run resumes.

The work gate is the key safety idea: a human interruption is not advisory; it stops the next tool step everywhere before the team continues.

**Defect 7 — model output trusted through loose truthiness. [V]**

`team/agile/ceremonies.py:417`:

```python
done_all = all(o == "merged" for o in outcomes.values())
goal_met = bool(data.get("goal_met")) if "goal_met" in data else done_all
```

If the model returns the JSON string `"false"`, `bool("false")` is `True`. The sprint is recorded as having met its goal despite all outcomes not being merged. The same class of bug appears at `:500`:

```python
if a.get("major") is True:
    answer = await self.desk.approval(...)
```

Only a literal JSON boolean triggers the human gate. A model that emits `"major": "true"` bypasses approval and the amendment is attributed to the scrum master as "routine". Both are exactly the failure mode that structured output is supposed to prevent.

**Fix:** validate the parsed object against a Pydantic model before use; coerce with an explicit `parse_bool` that accepts only `true/false` and rejects strings.

**Defect 8 — unguarded A2A calls can abort a run. [V]**

`team/engine.py:557` calls `await self.channel.ask(...)` for the plan with no retry or fallback. `:807-810` broadcasts for a merge conflict and then waits on an integrator prompt with `asyncio.wait_for`. A transient gRPC error, a dead agent server, or a timeout propagates out of planning/merge and ends the run rather than degrading to a local channel or a retry.

**Fix:** wrap `ask`/`broadcast` with bounded retry and a `LocalChannel` fallback; treat A2A as transport, not a correctness dependency.

**Defect 9 — stale approvals raise `KeyError`. [V]**

`team/agile/desk.py:63-66`:

```python
item = next((a for a in self.store.state.approvals if a.id == approval_id), None)
if item is None or item.status != "pending":
    raise KeyError(f"no pending approval {approval_id}")
```

After a resume, the UI may still show an approval that has already been answered or invalidated. Answering it raises `KeyError`. The gateway catches it and only logs (`gateway/runner.py:305-313`); the TUI catches and passes (`team/tui.py:280-283`); the CLI callback lets it escape (`team/cli.py:145`). In every case the human gets no explicit "this approval is stale, here is what happened" state — the answer simply disappears or tracebacks depending on the surface.

**Fix:** raise a domain `Conflict` with the approval state; add a resume reconciliation that marks pending approvals stale; surface the state in all three surfaces.

### Design-change meetings and ADRs

`team/design.py` lets any developer request a design change; the team votes, and the decision is recorded as an ADR. This is a good mechanism for keeping architecture decisions visible to the build, but it is only as reliable as the vote parsing (see truthiness above).

## 4.4 `harness/` — the coding-agent engine

### Module map

103 Python files, ~13.8k LOC.

| Area | Files | Role |
|---|---|---|
| `ai/` | types, events, errors, factory, catalog | Provider-neutral request/stream types, error taxonomy, model catalog |
| `db/` | `database.py` | SQLite schema, connection, re-entrant transactions |
| `session/` | service, run_coordinator, runner, store, recorder, history, compaction, context, instructions, inbox, revert, retry, usage, title, system_prompt, portable, stats | Session lifecycle and context |
| `tool/` | registry, schema decode/repair, truncation, builtins | Tool definitions, argument repair, output limits |
| `shell/` | tree-sitter parser, process/job service | Bash/PowerShell command parsing and execution |
| `config/`, `instructions/` | config, AGENTS.md discovery, skills | Project rules and reusable instructions |
| `agent.py` (487) | Agent registry, built-in agents, plan mode | Agent selection and permissions |
| `app.py` (289) | `Harness` facade wiring everything for a directory | Embedding API |
| `command.py` (293) | Slash commands | `/init`, `/review`, config commands |
| `cli.py` (353) | Terminal UI/REPL | Standalone agent |
| `permission.py` | Permission engine | Last matching rule wins |
| `git.py` (399) | Snapshots/worktrees | Safety and revert |

### Control flow

```text
Harness.prompt()
  → AgentRegistry selects agent/model/permissions
  → SessionService gets or creates a session
  → RunCoordinator ensures one active run per session
  → SessionRunner loops:
       Step builds context (system prompt, history, compaction, instructions)
       → provider.stream(request)
       → events: text/thought/tool-call/usage/error
       → tool registry validates & executes (permission-checked)
       → Recorder appends typed messages/parts, emits events
       → stop on final text, max steps, or error
  → SessionStore persists; Harness returns RunResult
```

Tool calls are repaired before validation (common model mistakes: wrong tool name, stringified JSON, missing required field), truncated to a limit, and guarded against stale-file writes. Subagents spawn child sessions, optionally in the background. The `question` tool blocks on a human answer. `skill` and `reference` load cached instructions/repos.

### SQLite schema (verified)

`harness/db/database.py:13-82`:

- `session(id, parent_id, directory, title, agent, model, permission, metadata, revert, cost, tokens_*, time_created, time_updated, time_idle)`
- `session_message(id, session_id, type, seq, time_created, time_updated, data)` with unique `(session_id, seq)`
- `instruction_blob(hash, value)` and `instruction_state(session_id, epoch_start, through_seq, initial_values, current_values)`
- `permission_saved(project, action, resource, effect)` — persistent "always allow/deny"
- `session_inbox(id, session_id, type, payload, delivery, enqueued_seq, time_created)`
- `worktree(project_id, directory, strategy, time_created)`

Connection: `check_same_thread=False`, `isolation_level=None`, `foreign_keys=on`, WAL for file DBs, one `RLock`, re-entrant `transaction()` using `begin immediate` only at the outermost depth. This is a competent small persistence layer; the lock is the right call because tool tasks and the runner share one connection.

### Concurrency

- Async runner; blocking IO offloaded with `asyncio.to_thread`.
- One run per session (the run coordinator rejects a second).
- Inbox supports steering, queued messages, and manual compaction.
- Background subagents are child sessions with their own runs.
- Compaction estimates tokens, splits at a ceiling, summarizes, and shrinks; a checkpoint protects the pre-compaction state.

### Compaction, memory, instructions, skills

- Compaction is the largest session module (676 LOC) and includes a nudge, ceiling, split, summary prompts, and an optional separate model.
- Instruction discovery tracks `AGENTS.md` changes with an epoch/seq state, so a mid-session edit is picked up without re-reading everything.
- Skills are markdown/instruction bundles; agents can be configured in config or markdown.
- Project memory and cross-project lessons are injected via the harness's own memory hooks, separate from `memory/`'s graph (the two are bridged in `team/`).

### Providers

`harness/ai/factory.py` + `llm/providers/` support Gemini (verified live per docs), OpenAI-compatible servers, and Ollama. Streaming events are normalized; retry classifies transient vs auth vs model errors. The harness itself stays provider-neutral.

### Known weaknesses (documented + static review)

`docs/HARNESS_HARDENING_PLAN.md` is unusually honest. Its highest-severity items:

- **F1:** unknown model window assumed 150k tokens.
- **F2:** compaction constants assume a big window.
- **F3:** no verification after a task (this is the Habitly failure).
- **F4:** no step cap or loop detection for developers.
- **F5:** developers cannot look outside their clone.
- **F6:** denials/tool errors do not tell the model what to do next.
- **F7:** one generic system prompt, no weak-model guidance.
- **F11/F14:** compaction can fail a session; one session per feature grows unbounded.
- **F17:** a stalled request is invisible.
- **F18:** no weak-model test double.

These are product-level risks, not cosmetic. F3 is the direct cause of the 6/10 outcome.

## 4.5 `llm/` — model access

- `registry.py`: provider factory; adding a vendor is one file plus `register(...)`.
- `config.py`: resolves `LLM_PROVIDER`, `LLM_MODEL`, role-specific models, keys, timeouts.
- `provider.py`: `Provider`/`Completion` protocols.
- `structured.py`: JSON-mode/schema calls, prompt fallback when schema is unsupported, validation, retry, usage/thought/chunk events.
- `throttle.py`: shared concurrency + minimum interval.
- `models`/`memory_model.py`: role-specific helpers.
- Providers: `gemini.py`, `gemini_chat.py` (419), `ollama.py`, `openai_compat.py`.

Strengths: one place for retries and quota handling; structured outputs validated with Pydantic; Gemini thought summaries surfaced; provider registry is genuinely extensible.

**Defect 10 — the throttle only wraps streaming. [V]**

`llm/throttle.py:27-49` implements `stream()` under a semaphore and optional interval. `llm/structured.py:175-179` calls `self._provider.complete(...)` directly. `ThrottledLLM.__getattr__` (`throttle.py:48-49`) forwards any other attribute, including `complete`, straight to the inner provider. So structured calls — the meeting's blind thoughts, proposals, votes, synthesis, memory extraction — **do not acquire the shared semaphore**. With `max_concurrency=2` set to protect free-tier quotas, parallel stages can burst past it. Some callers compensate locally (design review wraps votes in its own `asyncio.Semaphore(settings.max_concurrency)`, `meetings/design_review.py:39`), but that is per-stage and not a system-wide guarantee.

**Fix:** implement `complete()` on the throttle as the same guarded path (or make the provider interface uniformly `stream` and aggregate).

## 4.6 `memory/` — graph memory

### Data model (verified)

`memory/graph.py:24-33`:

```sql
nodes(id, kind, name, text, tags, owner, importance, mentions, created, updated, valid_from, valid_to, superseded_by)
edges(src, rel, dst, weight, note, owner, created, valid_to, PRIMARY KEY(src, rel, dst))
vectors(id, model, vec)
```

- Node id is deterministic from `(kind, name)` (`node_id`), so re-mention is an upsert.
- Edges are typed and temporal (`valid_to`).
- Supersession sets `valid_to` and `superseded_by` rather than deleting.
- Vectors are optional; without an embedding model, retrieval uses words + graph.

### Retrieval

`retrieval.py` implements a hybrid pipeline: query rewriting (optional), BM25, dense vectors, entity linking, reciprocal rank fusion, personalized PageRank, recency/importance boosts, optional LLM rerank, and a rendered prompt. Concrete parameters are in the module; the design is sound and testable without a network.

### Write paths

- `extract.py`: model turns an event into candidate memories, reconciles ADD/UPDATE/SUPERSEDE/NOOP, applies, and reflects.
- `learn.py`: deterministic `RunFacts → lessons` plus optional model parsing.
- `lessons.py`: cross-project promotion.
- `meeting_ingest.py`: decisions, disputes, rebuttals, human answers into the project graph.
- `project.py`: deterministic `CODEMAP.md` and compacted `MEMORY.md`.
- `team.py`: one shared `project.sqlite` plus `agents/<name>.sqlite`; `remember`/`recall`; deterministic ingestion of codemap, meeting, exploration, tasks, decisions, conflicts, features.

**Defect 11 — UPDATE concatenates instead of replacing. [V]**

`memory/extract.py:149-157` treats `update` as `graph.node(target.kind, target.name, cand.text, ...)`. `memory/graph.py:121-128` on an existing node does:

```python
merged = (f"{current.text} | {text}" if current.text and text and text not in current.text else current.text or text)[-MAX_TEXT:]
```

So an UPDATE appends the new fact to the old one. A corrected fact ("the API uses v2") and the stale fact ("the API uses v1") coexist in one node, separated by `|`. Downstream retrieval and prompt rendering then present both as current truth. `MAX_TEXT` truncation can also drop the oldest text, silently.

**Fix:** UPDATE should replace `text` and keep the prior value as a superseded node or a `revisions` edge; SUPERSEDE already has the right machinery.

**Defect 12 — "private" agent memory is not access-controlled. [V]**

`memory/team.py:59-60`:

```python
def graph_for(self, scope: str) -> MemoryGraph:
    return self.project if scope in (PROJECT, "") else self.agent(scope)
```

The gateway exposes `?scope=` directly (`gateway/app.py:160-184`). With the default `GATEWAY_TOKEN=None` (`gateway/config.py:20`), any local process can read any agent's graph; with a token, any token holder can. The per-agent graph is private by convention, not by authorisation. The UI's Memory tab makes this a feature, but the same endpoint is an exfiltration surface for private reasoning traces.

**Fix:** either declare agent graphs public (and stop calling them private), or issue per-agent scopes/tokens and restrict `?scope=` to an allow-list.

## 4.7 `standup/` — event-sourced Scrum domain

This is the most formally engineered domain in the repo.

### Contract

`standup/events.py` defines **42 event types** (`meeting_created`, `meeting_started/paused/resumed/ended/timed_out/cancelled`, participants, skills/roles, topics, statements, brainstorm/proposal/challenge/counterargument, questions/clarifications, risks/dependencies, facilitator/human/autopilot, decisions proposed/accepted/rejected/deferred, action items, documents/reviews/approvals, SME approvals, blocking, summary). Each `MeetingEvent` is frozen, versioned (`SCHEMA_VERSION=1`), seq-numbered, idempotency-keyed, and validated for required payload fields. IDs are restricted to a safe pattern because they become folder names (`events.py:107`).

### State and service

- `state.py` (434) folds events into a `MeetingState`: status machine, participants, topics, decisions, action items, documents, questions, timers, elapsed-time accounting with pause.
- `service.py` (196) publishes events, validates transitions, deduplicates by idempotency key, appends to the store, updates projections, and provides `check_timeouts`.
- `ports.py` defines clock/store/writer interfaces; `adapters/jsonl_store.py`, `memory_store.py`, `files.py`, `layout.py` implement them.
- `transcript.py` and `presentation.py` render the record.

### Persistence

Append-only JSONL per meeting, sequence-numbered. Recovery tolerates a torn tail (a partial final line) and rebuilds projections from the stream. `rebuild_projections` exists for repair. This is a real event-sourcing implementation, not a log façade.

**Defect 13 — `check_timeouts` has no caller. [V]**

`standup/service.py:170-171` says:

```python
"""Ends the meetings that ran past their time limit. Call it now and then (the gateway does, once a second)."""
```

A repository-wide search finds only the definition. The gateway heartbeat (`gateway/app.py:76+`) does not call it. Meetings with a `duration_limit_seconds` therefore never time out automatically; the `meeting_timed_out` event is effectively dead code outside tests.

**Fix:** call it from the heartbeat or a per-meeting task; add an integration test that advances a fake clock.

**Defect 14 — standup answers are not scoped to the meeting. [V]**

`gateway/standup_routes.py:184-191` loads `state = service.state(meeting_id)`, checks `question = state.questions.get(qid)`, then calls `run.questions.answer(text.strip(), qid)` — a global answer queue keyed only by question id. If a client supplies a `qid` from a different meeting, the route's state check can pass/fail inconsistently with the queue. The correct fix is to validate the question's `meeting_id` and answer through the meeting-scoped service.

## 4.8 `gateway/` — HTTP/SSE adapter

### Surface

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness |
| `GET /workspace/{id}/snapshot` | Full `WorkspaceSnapshot` |
| `POST /workspace/{id}/commands` | One of eight commands |
| `GET /workspace/{id}/events` | SSE, backlog + live |
| `GET /workspace/{id}/memory` | Graph export (`scope`, `limit`) |
| `GET /workspace/{id}/memory/search` | Hybrid retrieval (`q`, `scope`, `k`, `rerank`) |
| `GET/POST /workspace/{id}/standup/...` | Meeting list/detail/transcript/actions |
| `GET /` | Static front end when `GATEWAY_STATIC` is set |

### Model

- `Hub` owns one `WorkspaceRun` per workspace id; unknown ids are 404. The configured id is created eagerly (`app.py:40-58`).
- `Projection` is the event-sourced workspace state: `emit` validates type/phase, increments version, applies, appends JSONL, notifies listeners and subscriber queues (`projection.py:83-113`).
- `WorkspaceRun` runs the meeting or build in a task, bridges engine events into projection events, narrates, and tracks terminal buffers.
- `commands.py` maps commands to public calls (`start`, `desk.answer/say/interrupt/release`, `prd.accept`, `brief`, etc.). Refusals become `CommandResult(accepted=False, note=...)`.
- Optional bearer token middleware (`app.py:90-115`), per-workspace rate limit (120/min), CORS allow-list for localhost dev ports.
- On startup, a mid-run log is **reset** rather than resumed (`app.py:53-56`), with a user-facing note.

### Contract fidelity

`gateway/models.py` mirrors `src/domain/types.ts` and `src/domain/commands.ts`, including camelCase fields, optional `terminal`, `question` cards on messages, artifact versions, sprints, edges, metrics, and the 11 event types. The mirror is maintained by hand; `tests/gateway/test_contract.py` (22 tests) is the guard.

**Defect 15 — unsynchronised mutation. [V]**

`Projection.emit` reads `self.version`, computes `version + 1`, calls `apply`, appends to a file, then iterates listeners/subscribers. There is no lock. `Hub.get` checks `self.runs`, then creates a run, then stores it — also unlocked (`app.py:46-58`). FastAPI's event loop serialises most handlers, but the code deliberately offloads work with `asyncio.to_thread` and engine callbacks can emit from worker threads/bridges. Two concurrent emits can produce the same version, interleave JSONL writes, or deliver out-of-order events; two concurrent requests for a missing workspace can create two runs and two projections for the same id.

**Fix:** a per-projection `threading.Lock` (or an asyncio queue owned by one writer task) around version assignment + append + fan-out; a lock or `setdefault` in `Hub.get`.

**Defect 16 — `WorkspaceRun.stop` does not await background tasks. [V]**

`gateway/runner.py:333-341` cancels the main task and every background task but does not `await` them or gather results. Shutdown can return while a standup flush, terminal read, or bridge task is still unwinding, producing "Task was destroyed but it is pending" warnings and, worse, a truncated final event.

**Fix:** `await asyncio.gather(*tasks, return_exceptions=True)` with a timeout.

**Defect 17 — restart loses an in-flight run. [D/V]**

`app.py:53-56` resets the workspace if the replayed phase is not `kickoff`/`ship`. The note tells the user to resume from the terminal, but the web UI cannot. This is a deliberate limitation, yet it means the most expensive phase (a build) is not recoverable from the primary UI.

### Security posture

- Binds `127.0.0.1` by default (`config.py:15`). With `GATEWAY_HOST=0.0.0.0` and no token, the command surface is remote-controllable. The README does not warn about this combination.
- Token, when set, is a single shared bearer; no per-user or per-workspace authorization.
- CORS is a localhost allow-list, not a security boundary.
- No CSRF protection; a malicious local web page could POST to `127.0.0.1:8000` if CORS/credentials allow. With JSON content type and no cookies, the practical risk is limited, but the token-in-query option for SSE can leak via logs/referrers.
- Path handling: meeting/build output paths are derived from project names; `standup` IDs are pattern-checked. Repository paths come from user input and are used for Git operations; there is no explicit confinement check in the gateway.

## 4.9 `frontend/` — React control plane

### Stack

React 19.0.1, TypeScript ^7.0.2, Vite ^8.3.0, Tailwind 4, React Flow, Recharts, Framer Motion/Motion, lucide-react; Vitest 3 + Testing Library; Playwright 1.63. Scripts: `dev` (port 3000, host 0.0.0.0), `dev:live` (mode live), `build`, `lint` (`tsc --noEmit`), `test`, `test:e2e`, `test:e2e:live` (`package.json:6-44`).

### Architecture

- `src/domain/` — types, commands, reducers, selectors.
- `src/repositories/` — `WorkspaceRepository` interface, `MockWorkspaceRepository`, `HttpWorkspaceRepository`.
- `src/state/` — `workspaceStore`/provider; command dispatch, event application, snapshot replacement.
- `src/adapters/` — snapshot validation and adaptation from the backend shape.
- `src/app/WorkspaceShell.tsx` — shell, view registry, routing, command errors.
- `src/components/phases/` — kickoff, PRD, build, review, ship.
- `src/views/` — `control-plane`, `GenUIView`, `standup`.
- Demo mode uses a simulated event loop; live mode uses HTTP + SSE (`createRepositoryFromConfig`).

### Contract

The HTTP client validates commands, POSTs JSON, checks the response is an object, returns it as `CommandResult`. Snapshot validation checks only the top-level shape (`validateWorkspaceSnapshot.ts:7-20`): `workspaceId`, `version`, `phaseId`, and arrays for `agents`, `messages`, `artifacts`, `meets`, `processedEventIds`, plus `metrics`. It does **not** validate `skills`, `sprints`, or `edges`, although the type declares them (`types.ts:108-121`).

**Defect 18 — `accepted:false` is ignored. [V]**

`HttpWorkspaceRepository.ts:81-91` returns `data as CommandResult` without inspecting `accepted`. Callers (`WorkspaceShell`, `StandupView`, phase components) generally `await executeCommand(...)` and then assume success or rely on a later snapshot. A refused command (rate limit, stale question, conflict) is silently treated as applied, and optimistic UI diverges until the next event/snapshot.

**Fix:** throw a typed `CommandRejected` error when `accepted === false`, surface `note` in the shell, and let callers revert optimistic state.

**Defect 19 — SSE reconnect has no cursor. [V]**

`HttpWorkspaceRepository.ts:93-131` creates a new `EventSource` on every reconnect, dedupes by `eventId` in memory, and never sends `Last-Event-ID` (EventSource cannot set headers, and the server accepts no `since` query). The gateway replays only the last `replay_window=200` events (`app.py:196`, `config.py:30`). A disconnect longer than 200 events loses state permanently; the client has no snapshot resync on reconnect.

**Fix:** support `?since=<version>` (or `Last-Event-ID`) and fetch a fresh snapshot when the gap exceeds the window.

**Defect 20 — snapshot validation is too lax. [V]**

As above. A backend regression that drops `edges` or `sprints` will not be caught at the boundary; components will crash later with `undefined.map`. Given the hand-maintained Python/TS mirror, a full schema validator (zod or generated) is warranted.

**Defect 21 — kickoff submission never re-enables. [V]**

`KickoffPhase.tsx:44-57` sets `isSubmitting=true` and schedules `onStartMeet` after 450 ms, but never resets it. If the command is refused or the network fails, the start button remains disabled for the life of the component. There is no error path tied to the timer.

**Fix:** reset in a `finally`/error handler; disable only while the request is in flight and re-enable on failure.

**Defect 22 — document approval is hard-coded to the PRD. [V]**

`WorkspaceShell.tsx:81-90` and `StandupView.tsx:137-143`:

```ts
if (question?.kind === 'documents' && /^approve/i.test(text)) {
  void executeCommand({ type: 'prd.accept', workspaceId, artifactId: 'art-prd' });
}
```

Any document approval — Technical Approach, Design, or a standup document — is sent as `prd.accept` for `art-prd`. The wrong artifact is accepted, and the intended one stays in review.

**Fix:** use the question's artifact id (add it to the `Question` contract if missing) or route `documents` approvals through a dedicated command.

### Demo vs live

The docs are candid that parts of the demo are scripted: `PRDPhase` auto-signs off after a timer with hard-coded agent ids; `BuildPhase` uses fixed nodes and fires `onFinishBuild` on a timer; `GenUIView` advances phases on timers and relies on hard-coded message ids (`docs/FRONTEND_INTEGRATION_PLAN.md`). Live mode disables simulation, but several screens still contain demo choreography that can fight a real backend. This is the main front-end risk: it is not always obvious which behavior is contract-driven and which is stagecraft.

## 4.10 `council_a2a/` — agent transport

347 LOC over 4 files: agent server, client, network, audit.

- Built on the official `a2a-sdk` with gRPC.
- Token authentication between agents; audit log of messages.
- Semantics: direct ask, broadcast, and multi-party conversation.
- Used by meetings (LLM calls over A2A in some modes) and by team (planning, standups, votes, conflict talks, briefings).

Strength: real protocol rather than an in-process queue, so agents can be observed and the transport is swappable. Risk: it is a **hard dependency** for planning and conflict resolution (Defect 8), and the token/audit model is only as strong as the local process boundary.

## 4.11 `runlog/` — observability

272 LOC over 2 files. One verbose log per project run at `output/<project>/logs/run-<time>.log`, with call tracing and redaction. `COUNCIL_RUNLOG=off` disables it. This is a strong debugging asset: model requests, A2A messages, errors and timings are inspectable after a run.

Limitation: logs are per run, not queryable; there is no metrics endpoint, trace IDs across meeting → build, or cost dashboard. The gateway's narrative events are a separate stream from runlog.

---

## 5. Data models and persistence

### 5.1 Meeting artifacts

`output/<project>/` contains: `input.md`, `repo_snapshot.json`, `blind/`, `roster.json`, `proposals/`, `conversation/round-N.json`, `reconsiderations/`, `disputes.json`, `questions.json`, `decisions.json`, `specification.json`, `PRD.md`, `Technical_Approach.md`, `Design.md`, `minutes.md`, `verification_report.md`, `meeting.json`, `usage.json`, `design_review/`, and `revisions/<timestamp>/`.

The Pydantic graph (`models.py`, 528 LOC) is the contract: `Spec` with requirements, components, contracts, acceptance criteria, decisions, config vars, directory tree, diagrams; IDs are validated and Python-owned. Stage files are versioned by directory; a corrupt file fails loudly rather than being silently replaced.

### 5.2 Team artifacts

`state.json` (run id, plan, merged set), task logs, per-sprint docs under `docs/agile/` (`product_backlog.md`, `velocity.md`, `impediments.md`, `human_directives.md`, `CHANGELOG.md`, `sprint_backlog.md`, `standups/standup-NN.md`, `review.md`, `sprint_report.md`, `retrospective.md`), checkpoints, and the Git branches.

The state file is the resume contract. It is JSON, small, and rewritten atomically by the store; the engine treats a missing/mismatched run id as a fresh plan.

### 5.3 Harness, memory, standup, gateway

Covered in §4.4, §4.6, §4.7, §4.8. The important pattern is **append-only where replay matters** (standup JSONL, gateway events JSONL, runlog) and **SQLite where query/transaction matters** (harness sessions, memory graph).

### 5.4 Contract duplication

The front-end contract exists in three places: `gateway/models.py`, `src/domain/types.ts`, and (partly) `docs/backend-contract.md` / the OpenAPI stub. There is no code generation. `tests/gateway/test_contract.py` guards the Python side; the TypeScript side has adapter tests but no cross-language schema check. The duplicated contract is a structural risk (see Defects 18–20).

---

## 6. Cross-cutting concerns

### 6.1 Concurrency

| Layer | Mechanism | Assessment |
|---|---|---|
| Meetings | `asyncio.gather` with semaphores, per-agent files | Good; stage-level serialization is implicit |
| Team scheduler | asyncio tasks, one feature per developer, dependency gating | Good; blocked-dependency policy is terminal |
| Work gate | hold/release at step boundaries | Excellent safety idea |
| Harness | one run per session, SQLite RLock, `to_thread` | Good |
| Gateway | asyncio, unsynchronised projection/Hub | Weak (Defect 15) |
| Standup | single service, JSONL append | Good, but timeout task missing |

### 6.2 Persistence and recovery

Strong: staged meeting checkpoints, per-agent vote files, Git branches, task checkpoints, team `state.json`, standup replay with torn-tail tolerance, gateway event log with replay window.

Weak: gateway restart resets an in-flight run; meeting resume path re-derivation; standup timeout never fires; `WorkspaceRun.stop` cancellation not awaited; revision does not refresh derived artifacts.

### 6.3 Security and privacy

**Strong controls**

- Repository recon is read-only, bounded, excludes credentials, redacts secrets, and delimits untrusted content.
- API keys are `repr=False` and not written to logs/artifacts; runlog redacts.
- Harness permission engine: last matching rule wins, external-directory approval, persistent allow/deny, snapshots/worktrees.
- A2A token auth + audit.
- Standup events reject secret-looking payload keys and redact values; IDs are path-safe.
- Git `main` is protected; the system never pushes `main`.

**Gaps**

- Gateway auth is optional and global; `scope=` exposes private agent graphs (Defect 12).
- No authorization on memory routes beyond the shared token.
- `0.0.0.0` binding is possible with no token; not warned.
- Prompt-injection defense is delimiting + instruction, not a hard capability boundary. A developer agent with shell/edit rights can still be steered by repository content; the permission engine is the only backstop.
- The front end renders agent-produced Markdown/HTML; sanitization depends on the renderer. No explicit sanitizer was found in the reviewed path.
- `.env.live` is committed but contains only transport settings (no secret). Still, committing env files sets a bad precedent.
- No license file; `THIRD_PARTY_NOTICES.md` only. Redistribution terms are unclear.

### 6.4 Cost, latency, quotas

- `max_concurrency=2` and quota waits are designed for free-tier Gemini.
- The conversation cap (2) makes meetings cheap but shallow; fixing Defect 1 will increase cost substantially.
- Memory extraction and rerank add model calls; `llm/memory_model.py` allows a cheaper model.
- Harness compaction can use a separate model.
- Gateway autopilot/unattended mode can spend without a human in the loop (tests only, but still reachable by config).
- No hard budget cap or per-run token ceiling in the reviewed code; `usage.json` records spend but does not enforce it.

### 6.5 Observability

- Runlog is excellent for post-hoc debugging.
- TUI shows per-agent state, requests, retries, rate-limit waits, and token streams.
- Gateway has narrative events and a terminal buffer per agent.
- Missing: structured metrics, trace correlation across meeting/build/model calls, cost dashboard, stall detection (F17), and a health signal for "model call in flight but no tokens for N seconds".

### 6.6 Error handling

- Meetings: auth/model errors raise; transient errors retry; vote failures are skipped (the zero-vote bug).
- Team: planning falls back to a deterministic plan; Git failures invoke GitBrain; A2A failures do not fall back (Defect 8).
- Gateway: HTTP errors are mapped to problem responses; `KeyError` is not (Defect 9).
- Front end: command failures are often swallowed (`.catch(() => undefined)`), and `accepted:false` is ignored.

### 6.7 Configuration

`.env.example` defaults to Ollama (`LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5`) while `meetings/config.py:19` defaults the model to `gemini-3.6-flash`. `start.bat` warns about `GEMINI_API_KEY`, not Ollama. The result is three different "defaults" depending on entry point. This is confusing but not fatal; the docs do explain both paths.

`pyproject.toml:10-23` declares most dependencies, but `rich` is imported by the TUI (`meetings/tui.py:10-12`, `team/tui.py:11`, `team/tui_desk.py:10`, `meetings/clipboard.py:83`) and is **not** declared; it is currently supplied transitively by Textual. That is a packaging defect waiting for a Textual dependency change.

`httpx` was not found as a direct import in the final scan, so it is not a missing dependency. `a2a`, `grpc`, `google`, `fastapi`, `uvicorn`, `tree_sitter*`, `pydantic`, `yaml`, `dotenv`, `textual`, `pytest` are declared.

---

## 7. Testing and verification

### 7.1 Python

- **817 tests** across 9 module suites, offline by design (scripted/fake models).
- Heavy coverage in the harness (386) and team (152), which is where the dangerous logic lives.
- Meeting tests (101) cover stages, models, persistence, verification, and LLM client behavior.
- Gateway contract tests (66 incl. standup routes) check the JSON shape.
- Standup (48) covers the event contract, state machine, replay and persistence.
- Memory (34) covers graph, retrieval, extraction, lessons.
- A2A (8), runlog (5), LLM (15).
- `tests/test_architecture.py` enforces the module graph.
- `RUN_LIVE=1 pytest -k live` is an opt-in real-API smoke test.

### 7.2 Front end

- Vitest + Testing Library for units/components; Playwright for demo and live flows.
- ~39 test files / ~223 blocks.
- Coverage includes snapshot adapters, repository behavior, shell states, standup view/hooks, and a live shell test.

### 7.3 What is not proven

- **No full test run was performed in this analysis** (no project `.venv`, runtime dependencies likely absent). All claims are source-level.
- The real-model path is exercised only by one documented run (Habitly, Gemini 3.6 Flash, ~$0.08, 6/10).
- There is no test that asserts the meeting conversation actually lets every agent speak `min_turns_each` times; Defect 1 survives the suite.
- There is no test that design review fails when all votes fail; Defect 4 survives.
- There is no test for a sixth-option default; Defect 2 survives.
- There is no property test that every fallback diagram passes `lint`; Defect 3 survives.
- There is no end-to-end test of `revision` refreshing `minutes.md`; Defect 5 survives.
- Gateway concurrency (Defect 15) is not stress-tested.
- SSE gap recovery beyond the replay window is not tested.
- No acceptance/contract/quality/packaging gates exist for built projects (the Habitly lesson).

The suite is broad but **invariant-light** in exactly the places where the product makes strong claims. The best next investment is not more unit tests; it is tests for the cross-stage invariants (everyone speaks, quorum votes, defaults are selectable, fallback passes lint, revision is consistent).

---

## 8. Strengths

1. **Enforced architecture.** The import test is a real boundary. Most projects this size have a diagram; this one has a failing test.
2. **Durable meeting pipeline.** Stage checkpoints, per-agent artifacts, resume, backups, bounded repair, deterministic IDs and verification. This is the most production-minded part of the repo.
3. **Deterministic containment of model output.** Python owns IDs, caps questions, validates specs, lints Mermaid, checks cross-document consistency, and repairs once. The model proposes; Python disposes.
4. **Real Git isolation.** Bare remote, per-developer clones, protected `main`, serialized merges, conflict conversations, `final/<run>` handoff. This is the correct shape for parallel coding agents.
5. **Work gate.** A human interrupt actually stops coding at the next step boundary; approvals are real waits. This is better than most "human in the loop" implementations.
6. **Event-sourced standup.** Frozen events, schema version, seq numbers, idempotency, validation, torn-tail recovery, projections. It is replayable and testable.
7. **Provider abstraction.** One registry, one structured-output client, retries, quota handling, role-specific models, and a clean path to add a vendor.
8. **Repository recon safety.** Read-only, bounded, redacted, delimited. The threat model is explicit.
9. **Observability.** Per-run logs, TUI token streams, gateway terminals, narrative events. Debugging a run is feasible.
10. **Honest documentation.** `docs/STATUS.md` and `docs/HARNESS_HARDENING_PLAN.md` name the weaknesses and order the fixes. That is rare and valuable.

---

## 9. Defects and risks (ranked)

Severity: **S1** blocks a core claim or can corrupt state; **S2** degrades correctness/robustness; **S3** hygiene/usability.

| # | Sev | Defect | Evidence | Impact | Fix |
|---|---|---|---|---|---|
| 1 | S1 | Meeting capped at 2 turns vs `min_turns_each=2` | `meetings/config.py:27-28`; `meetings/conversation.py:396-411,416` | "Multi-round conversation" is one exchange; six developers cannot all speak twice; disputes mostly unanswered | Derive cap from roster; assert min-each; separate hard stop |
| 2 | S1 | Zero-vote design approval | `meetings/design_review.py:61-83,92-101` | Unanimous sign-off with no voters; invalid architecture passes | Quorum + treat vote failure as not agreed |
| 3 | S1 | Question default sliced from options | `meetings/questions.py:38-46` | Default answer absent from choices; non-interactive answer invalid | Slice then re-insert default |
| 4 | S1 | Mermaid fallback fails linter | `meetings/mermaid.py:36-38,85-86` | Fallback diagram triggers verification failure/repair loop | Emit `-->` or accept `~~~` |
| 5 | S1 | Revision leaves stale minutes/design | `meetings/meeting.py:348-354,509-520` | Documents and minutes contradict; sign-off stale | Re-render minutes; re-run/mark design review |
| 6 | S1 | `bool("false")` and `major is True` | `team/agile/ceremonies.py:417,500` | False goal met; major amendment bypasses human | Pydantic-validate ceremony JSON; strict bool |
| 7 | S1 | Memory UPDATE concatenates | `memory/graph.py:112-131`; `memory/extract.py:149-157` | Contradictory facts presented as current truth | Replace text; keep prior as superseded node |
| 8 | S2 | Throttle bypassed by `complete` | `llm/throttle.py:27-49`; `llm/structured.py:175-179`; per-stage semaphores e.g. `meetings/design_review.py:39` | No shared concurrency guarantee; 429s and cost surprises | Guard `complete` too |
| 9 | S2 | Gateway projection/Hub unsynchronised | `gateway/projection.py:83-113`; `gateway/app.py:46-58` | Duplicate versions, interleaved log, double runs | Lock or single writer task |
| 10 | S2 | A2A failures abort planning/merge | `team/engine.py:557,807-810` | Transient transport error ends a run | Retry + local fallback |
| 11 | S2 | Front end ignores `accepted:false` | `HttpWorkspaceRepository.ts:81-91` | Refused command looks successful; UI diverges | Throw typed rejection |
| 12 | S2 | SSE reconnect has no cursor | `HttpWorkspaceRepository.ts:93-131`; `gateway/app.py:188-223` | Events beyond 200 lost after long disconnect | `since`/`Last-Event-ID` + snapshot resync |
| 13 | S2 | Snapshot validator misses skills/sprints/edges | `validateWorkspaceSnapshot.ts:7-20` vs `types.ts:108-121` | Malformed snapshot crashes later | Full schema validation |
| 14 | S2 | `check_timeouts` never called | `standup/service.py:170-171` | Standups never time out | Call from heartbeat |
| 15 | S2 | Standup answer not meeting-scoped | `gateway/standup_routes.py:184-191` | Cross-meeting question id can answer wrong queue | Validate ownership |
| 16 | S2 | `WorkspaceRun.stop` doesn't await tasks | `gateway/runner.py:333-341` | Truncated final events; pending-task warnings | `gather` with timeout |
| 17 | S2 | Stale approval raises `KeyError` | `team/agile/desk.py:63-66`; `gateway/runner.py:305-313`; `team/cli.py:145` | Silently dropped in gateway/TUI, traceback in CLI; no stale-state feedback | Domain conflict + reconciliation |
| 18 | S2 | Resume re-derives meeting dir | `meetings/cli.py:233-235`; `meeting.py:127-128` | Silently forks output on rename/mismatch | Carry resolved dir |
| 19 | S2 | Private memory readable via `scope` | `memory/team.py:59-60`; `gateway/app.py:160-184` | Agent-private graphs exposed to any gateway client | Per-agent authorization |
| 20 | S2 | Gateway restart resets in-flight run | `gateway/app.py:53-56` | Expensive build unrecoverable from UI | Persist/resume or explicit read-only state |
| 21 | S3 | Kickoff `isSubmitting` never resets | `KickoffPhase.tsx:44-57` | Start button dead after failure | Reset on error |
| 22 | S3 | Document approval hard-coded to `art-prd` | `WorkspaceShell.tsx:81-90`; `StandupView.tsx:137-143` | Wrong artifact accepted | Use question artifact id |
| 23 | S3 | `rich` undeclared | `meetings/tui.py:10-12`; `team/tui.py:11`; `team/tui_desk.py:10`; `pyproject.toml:10-23` | TUI breaks if Textual stops pulling it | Declare `rich` |
| 24 | S3 | No LICENSE; stray nested lockfile; unrelated research docs | repo root; `frontend/.../agentic-scrum-control-plane/package-lock.json` | Legal/provenance ambiguity; confusing tree | Add license; delete stray; move `approach*.md` |
| 25 | S3 | Default provider/model inconsistency | `.env.example:2-3`; `meetings/config.py:19`; `start.bat` | Three "defaults"; setup confusion | One documented default |
| 26 | S3 | Front-end demo choreography in live screens | `docs/FRONTEND_INTEGRATION_PLAN.md`; phase components | Timers/ids can fight real backend | Gate all demo behavior behind mock mode |

### Defect interactions

- **1 + 2 + 5** compound: a shallow conversation produces a weak spec; a zero-vote design review approves it; a revision cannot repair the minutes. The product's "reviewed, consistent documents" claim is weakest exactly where review is thinnest.
- **6 + 8** compound: ceremony JSON is the least validated model output but drives goal status, human gates, and document amendments; the throttle bypass lets parallel ceremony calls flood quotas, increasing malformed/truncated output.
- **9 + 12 + 11** compound: the gateway can assign duplicate versions, the client can miss events, and it ignores refusals. State divergence is possible from three independent directions.
- **7 + 19** compound: memory is both contaminated (append-on-update) and over-exposed (scope query).

---

## 10. Incomplete and planned work

From `docs/STATUS.md` (the repository's own list), in its stated order:

1. **Acceptance step per sprint and before the final branch.** Turn the spec's "done means" into runnable checks + README check; failures become repair tasks. *Not implemented.*
2. **Contract tests when two features meet.** Integration task owned by the consumer; the integration branch cannot finalize without it. *Not implemented.*
3. **Quality gate before merge.** Linter/type checker, refuse build junk, `.gitignore`. *Not implemented.*
4. **Packaging check.** Console script / `python -m` verification. *Not implemented.*
5. **Independent review pass.** A developer who did not write the code reviews the diff. *Not implemented.*
6. **Publish prompt.** Ask at the end whether to push `final/<run>`. *Not implemented.*

From `docs/UNIFICATION_AND_LLM_LAYER.md:162-164`:

- `project.json` manifest linking meeting, build and memory.
- Meetings recalling earlier project memory.
- Writing document amendments back to `specification.json`.
- Structured dispute/rebuttal fields in the standup stream.

From `docs/HARNESS_HARDENING_PLAN.md`: F1–F21, phased from "measure first" through window/stall fixes, verification/loop control, exploration/guidance, small-model orientation, cheap memory, optional extras.

From `docs/STATUS.md:74-78`: no second real-model run; the web front end was listed as not done (it now exists in this snapshot, so the doc lags the code).

**Doc/code drift:** `docs/STATUS.md` says "a web front end" is not done, but `frontend/` is substantial; `docs/FRONTEND_INTEGRATION_PLAN.md` says 9 event types, while `gateway/models.py` defines 11. These are signs of a fast-moving snapshot, not fatal, but they reduce trust in the docs as a specification.

---

## 11. Comparison with DevOS (the sibling implementation)

Both repositories pursue the same objective — **a problem statement becomes reviewed documents, then a built project** — and both use OpenCode-derived agent machinery. They differ sharply in where they put the control boundary.

| Dimension | Engineering Council (`engineering-council-main`) | DevOS (workspace root) |
|---|---|---|
| **Harness** | Own Python port of OpenCode (`harness/`, 13.8k LOC), embedded in-process | Uses the OpenCode server/native agent; DevOS supervises it |
| **Primary interface** | CLI/TUI plus FastAPI + React control plane | Textual TUI as a pure client of `ControllerAPI` + SQLite journal |
| **Control boundary** | Multiple modules calling each other; gateway is an adapter; no single transactional boundary | `ControllerAPI` is the only module allowed to touch SQLite/controller modules; TUI imports only `controller` and `readmodel` |
| **Durability** | Stage checkpoints (meeting), `state.json` (team), SQLite (harness/memory), JSONL (standup/gateway) | Every state transition + typed journal row committed in one SQLite transaction; intent/reconcile for external work |
| **Meeting engine** | Fully implemented 10-stage pod, disputes, questions, spec, design review, verification | Meeting screens are surface-only; actions return `BLOCKED_NOT_IMPLEMENTED` until the backend lands |
| **Build engine** | Feature graph, parallel developers, Git sandboxes, merge-conflict conversations, agile ceremonies | `local_run`, one worker at a time (D1–D3), permissions, checks, accept/revise; non-isolated on Windows |
| **Multi-agent orchestration** | Parallel feature agents + A2A conversations + Scrum ceremonies | Single supervised worker at a time (current MVP) |
| **Persistence truth** | Files + Git + several SQLite DBs; no single transaction spans a stage | SQLite WAL + journal is the source of truth; Git/process results are reconciled, unknown outcomes persisted |
| **Progress honesty** | Rich optimistic narration; some doc/code drift; model-output truthiness bugs | Explicit `UNKNOWN` / `BLOCKED_NOT_IMPLEMENTED`; never invent progress or consensus |
| **UI state** | Snapshot + commands + SSE; optimistic UI; demo choreography | Stream-first snapshot + journal replay with cursor; unknown event types render generically |
| **Crash recovery** | Meeting resume strong; gateway run reset; team resume via state | Journal cursor replay, exactly-once, stale-permission handling, restart reconciliation |
| **Security model** | Redaction, permissions, optional gateway token, private-by-convention memory | Journal rejects secret keys; `readmodel.redact`; authenticated local controller IPC |
| **Scale** | 46.5k Python LOC, 16.3k TS LOC, 817 tests | Smaller, TUI/controller-focused; meeting/artifact backend still forthcoming |
| **Maturity of the "agent team"** | Much further: real sprints, standups, reviews, retros, memory | Deliberately narrower: prove the operator/control boundary first |

### What each can learn from the other

**Engineering Council should borrow from DevOS:**

1. **A single transactional boundary for operator state.** The gateway's unsynchronised projection and the team's mix of `state.json`/Git/files is exactly the problem DevOS's `ControllerAPI` + journal is designed to prevent. A journal row per accepted command, committed with the state change, would fix Defects 9/15 and make replay trustworthy.
2. **Explicit unknown/stale states.** DevOS's `UNKNOWN` / `BLOCKED_NOT_IMPLEMENTED` discipline is the antidote to `bool("false")`, zero-vote approval, and optimistic UI. Every model-derived boolean should be tri-state until validated.
3. **Cursor-based replay.** DevOS's journal cursor is the correct SSE/event model; EC's 200-event window is a lossy approximation.
4. **Stale-permission/approval semantics.** DevOS treats a second answer or an expired approval as a first-class failure; EC raises `KeyError`.

**DevOS should borrow from Engineering Council:**

1. **The meeting pipeline.** Blind thinking → skill lens → dispute book → human questions → decisions → spec → design review → deterministic verification is a complete, testable design. DevOS's meeting phase is currently a surface.
2. **Deterministic containment.** Python-owned IDs, question caps, Mermaid lint, cross-document checks, and bounded repair are directly reusable.
3. **Real Git isolation and merge-conflict conversations.** When DevOS moves beyond one worker, EC's bare-remote/sandbox/merge-queue model is the reference.
4. **Event-sourced standup.** A frozen event contract with seq/idempotency/validation/torn-tail recovery is a stronger foundation than ad-hoc meeting state.
5. **Repository recon safety.** Bounded, redacted, read-only snapshots with untrusted-content delimiting.

**The deepest difference is philosophical.** EC optimizes for **breadth and autonomy**: many agents, many ceremonies, a rich UI, and a lot of model-driven behavior. DevOS optimizes for **provable operator control**: one boundary, one journal, explicit unknowns, and a refusal to fake progress. EC's failures are mostly failures of unverified model output; DevOS's gap is that the productive engine is not built yet. A merged design would keep EC's meeting/spec/build machinery and wrap it in DevOS's transactional, evidence-first control plane.

---

## 12. Recommendations and roadmap

Ordered by risk reduction per unit of work.

### Phase A — restore the core invariants (days)

1. **Fix the meeting cap** (Defect 1). Derive from roster; add an invariant test that each agent speaks `min_turns_each` before wrap; log the actual turn count in `meeting.json`.
2. **Require design-review quorum** (Defect 2). Treat vote exceptions as "not agreed"; include missing voters in the report.
3. **Fix question sanitisation** (Defect 3). Slice then re-insert the default; property-test that `recommended_default ∈ options`.
4. **Fix the Mermaid fallback** (Defect 4). Emit `-->`; add a test that every fallback passes `lint`.
5. **Strict ceremony parsing** (Defect 6). Pydantic models for review/doc-sync payloads; explicit `parse_bool`; `major` accepts only a validated boolean.
6. **Revision consistency** (Defect 5). Re-render `minutes.md` with a revision section; mark design review superseded or re-run it.

### Phase B — make the web path trustworthy (1–2 weeks)

7. **Serialize the projection** (Defect 9). One writer task or a lock; version assignment + append + fan-out atomic; `Hub.get` locked/`setdefault`.
8. **Honor refusals** (Defect 11). Throw `CommandRejected`; surface the note; revert optimistic state.
9. **Cursor-based SSE** (Defect 12). `?since=` or `Last-Event-ID`; snapshot resync when the gap exceeds the window.
10. **Full snapshot validation** (Defect 13). zod or generated schema from `gateway/models.py`; contract test both directions.
11. **Fix approval routing** (Defect 22) and **kickoff reset** (Defect 21).
12. **Stale approval semantics** (Defect 17): typed conflict, resume reconciliation, and visible feedback in the gateway, TUI and CLI.
13. **Await shutdown** (Defect 16) and **call `check_timeouts`** (Defect 14).

### Phase C — harden the build engine (2–4 weeks)

14. **Acceptance checks from "done means"** (STATUS item 1). Run the named commands, compare output, README sections; failures become repair tasks.
15. **Contract tests on feature boundaries** (STATUS item 2).
16. **Quality and packaging gates** (STATUS items 3–4).
17. **Independent review pass** (STATUS item 5).
18. **A2A retry + local fallback** (Defect 8).
19. **Step caps and loop detection for developers** (F4), **stall detection** (F17), **weak-model test double** (F18).

### Phase D — durability and control plane (3–6 weeks)

20. **Journal/command boundary** (DevOS lesson). Every gateway command becomes an intent row committed with the state change; replay reconstructs the workspace; unknown outcomes persist.
21. **Memory correctness** (Defect 7): replace-on-update, revision history, revival of superseded facts.
22. **Memory authorization** (Defect 19): per-agent scopes or an explicit "public" declaration.
23. **Provider/model defaults** (Defect 25) and **dependency declaration** (Defect 23).
24. **Resume an in-flight build from the web** (Defect 20) or make the terminal handoff a first-class, visible state.

### Phase E — prove it (continuous)

25. **Second real-model run** (Habitly re-run) against the new gates; publish the score and the failures.
26. **A third, different-shaped project** (CLI + API + dashboard) to exercise contract tests.
27. **Load/concurrency test** for the gateway (two clients, duplicate commands, SSE gap).
28. **Cost/latency report** per stage, with a hard budget cap.

### What not to do yet

- Do not add more screens or demo choreography before Defects 11–13 are fixed; the UI currently amplifies backend uncertainty.
- Do not raise the conversation cap without a token/cost budget and a turn-level test; the current cap exists for a reason (quota), and simply removing it will produce 429 storms.
- Do not implement dynamic routing or richer agent personas before the meeting's basic invariants hold. EC's problem is not a shortage of agents; it is unverified output.

---

## 13. Method and limitations

**Method.** Read-only analysis combining:

- Full tree/LOC/AST inventory of all Python packages and the front end.
- Direct reading of the core orchestration, meeting, build, harness, memory, standup, gateway and front-end contract files.
- Six parallel read-only subsystem passes (harness, meetings, team/agile, gateway/standup/a2a, memory/llm, frontend), with their highest-impact claims re-verified against the cited lines before inclusion.
- Test inventory by directory and static test-function counts.
- Documentation review (`README.md`, `docs/STATUS.md`, `docs/HOW_IT_ALL_FITS.md`, `docs/HARNESS_HARDENING_PLAN.md`, `docs/UNIFICATION_AND_LLM_LAYER.md`, `docs/FRONTEND_INTEGRATION_PLAN.md`).

**Limitations.**

1. **No test execution.** The repository has no `.venv` in this snapshot, and running the suite would require installing the full dependency set (including gRPC, tree-sitter, FastAPI, Textual). The analysis is static; runtime-only defects (event-loop races, actual token counts, provider quirks) are not reproduced.
2. **No Git provenance.** The directory is not a Git repository; there is no history to distinguish experimental from production code, or to date the snapshot.
3. **Documentation drift.** Some docs lag the code (web front end listed as not done; event count mismatch). Where docs and code disagree, code is treated as authoritative and the drift is noted.
4. **Unverified subagent details.** Subsystem reports contained fine-grained claims beyond the lines re-read here. Those are marked **[S]** where they appear and should be treated as high-probability static findings, not reproduced behavior.
5. **No live model or gateway run.** Cost, latency, SSE behavior and real model compliance with structured output were not measured. The `bool("false")` and zero-vote scenarios are code-level proofs, but their frequency in practice is unknown.
6. **Front-end demo behavior.** The line between contract-driven and scripted behavior is not fully mapped; the front-end report is the least independently verified portion.

**Confidence summary.** The architecture, module boundaries, persistence formats, and Defects 1–5, 7, 9–16, 18–22 are high-confidence direct readings. Defects 6, 8, 17 and the harness hardening items are high-probability static findings. The DevOS comparison is based on the workspace's `MVP_v1.md` and `devos/` surface, not a full DevOS audit.

---

## Appendix A — File-level map (selected)

```text
council/            cli.py, pipeline.py, __main__.py
meetings/           meeting.py, conversation.py, prompts.py, models.py, synthesis.py,
                    documents.py, verification.py, design_review.py, questions.py,
                    repository.py, exploration.py, storage.py, tui.py, a2a_llm.py,
                    config.py, llm_client.py, system_prompts/
harness/            app.py, agent.py, command.py, cli.py, permission.py, git.py,
                    ai/, db/, session/, tool/, shell/, config/, instructions/, util/
team/               engine.py, plan.py, scheduler.py, repo.py, channel.py,
                    a2a_channel.py, persona.py, staffing.py, design.py, gitbrain.py,
                    checkpoint.py, build.py, memory_tools.py, explore_memory.py,
                    tui.py, tui_desk.py, events.py, agile/
memory/             graph.py, retrieval.py, team.py, extract.py, learn.py, lessons.py,
                    project.py, meeting_ingest.py, models.py
llm/                registry.py, config.py, provider.py, structured.py, throttle.py,
                    errors.py, memory_model.py, providers/{gemini,gemini_chat,ollama,openai_compat}.py
standup/            events.py, state.py, service.py, models.py, ports.py, transcript.py,
                    presentation.py, enums.py, errors.py, adapters/
gateway/            app.py, runner.py, projection.py, bridges.py, commands.py, models.py,
                    narrator.py, standup_hub.py, standup_routes.py, autopilot.py,
                    terminal.py, config.py, logs.py, __main__.py
council_a2a/        agent.py, client.py, network.py
runlog/             run.py
frontend/…/src/     app/, views/, components/, domain/, repositories/, state/,
                    adapters/, data/, types/
tests/              harness/ team/ meetings/ gateway/ standup/ memory/ llm/ a2a/ runlog/,
                    test_architecture.py, test_tui.py
```

## Appendix B — Key configuration values

| Setting | Default | Source |
|---|---|---|
| `max_concurrency` | 2 | `meetings/config.py:25` |
| `min_quorum` | 4 | `meetings/config.py:26` |
| `conversation_max_turns` | 2 | `meetings/config.py:27` |
| `conversation_min_turns_each` | 2 | `meetings/config.py:28` |
| `design_review_rounds` | 2 | `meetings/config.py:29` |
| `max_questions` | 5 | `meetings/config.py:32` |
| `repo_max_files` | 400 | `meetings/config.py:36` |
| `repo_total_bytes` | 90,000 | `meetings/config.py:38` |
| Gateway host/port | `127.0.0.1:8000` | `gateway/config.py:15-16` |
| Gateway token | none | `gateway/config.py:20` |
| Rate limit | 120/min | `gateway/config.py:28` |
| SSE replay window | 200 | `gateway/config.py:30` |
| Repair rounds | 2 | `gateway/config.py:27` |
| Harness DB | SQLite WAL, RLock | `harness/db/database.py` |

## Appendix C — Commands

```powershell
# Python
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env
pytest

# Meeting
python -m council
python -m council run --name "My App" --problem-file examples/problem.md --repo .\my-repo -y
python -m council resume output\my-app
python -m council revise output\my-app --feedback "Add CSV export"

# Harness
python -m harness

# Gateway + UI
python -m gateway --log-level DEBUG
cd frontend\agentic-scrum-control-plane
npm install
npm run dev:live

# One-shot launcher (Windows)
start.bat
```

---

*End of report.*
