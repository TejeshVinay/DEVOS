# Phase 0 feasibility and bootstrap agenda

2026-12-02 · D1-B and D2 · Scope authorized by the start prompt covers disposable `spikes/opencode/` code, tests and Phase 0 records. This agenda records proposals pending the human-facilitated bootstrap standup.

## Offline fixture evidence

| Probe | Reproduction | Expected and observed result |
|---|---|---|
| F0-01 Session and event replay | `python -B spikes/opencode/probe.py` | PASS, exit 0. The 13 synthetic lines produced 12 accepted events. `fake-d1` replayed e01/e03/e05/e06/e07/e08/e12, resumed for a second turn and ended idle. `fake-d2` replayed e02/e04/e09/e10/e11 and ended stopped. Evidence SHA-256 of `events.jsonl`: `c125c42c68b8b33bc1f488402efc600cd2a18ebfc19b41fdb40c4546ab03a732`. |
| F0-02 Workspace independence | `python -B -m unittest discover -s spikes/opencode -v` | PASS, exit 0. Each temporary Git repository held two small modules and a shared contract at base `dabda092aca2ae4e99750dacb93d85a1dfa2fef6`. Editing one repository produced a Git diff there and left the second clean. This verifies fixture independence. Host and sibling access controls need a true sandbox probe. |
| F0-03 Fail-closed replay and usage | Same test suite | PASS. Malformed, conflicting duplicate and invalid lifecycle events were rejected. Omitting e11 kept the cancellation pending. Duplicate e06 was counted once and reported synthetic deltas of 12 input and 3 output tokens. Missing fixture usage reported UNKNOWN. |
| F0-04 Live gate | `python -B spikes/opencode/probe.py --live` | PASS, expected exit 2. Dispatch rejected before process launch. |

Fixture provider calls: 0. Synthetic events and token counts describe the test data. The fake stream has a private format for testing and captures no native session IDs, native usage, charges or model output.

## Real OpenCode evidence

| Probe | Reproduction | Expected and observed result |
|---|---|---|
| R0-01 CLI metadata | `python -B spikes/opencode/probe.py --real-metadata <absolute-native-binary>` | PASS, overall exit 0. The pinned v2.1.4 binary returned 0 for each of `--version`, `--help`, `run --help`, `serve --help` and `session --help`. Help advertised `run --standalone`, `--session`, `--format json`, an ACP command and a V2 server. No server, session or provider request was started. |
| R0-02 Prompt, events, recovery | Await approved isolated environment and pinned transport | UNKNOWN for native session create, independent sessions, prompt/resume, event schema, reconnect and status reconciliation. |
| R0-03 Execution controls | Await approved sandbox and bounded run | UNKNOWN for native read/edit/test, skill load, subagent denial, file protection, independent runtime state, usage observation, stop and descendant cleanup. |
| R0-04 Candidate and context | Await approved sandbox and bounded run | UNKNOWN for actual agent-produced candidate capture and refreshed context delivery. |
| R0-05 Budget enforcement | Await a selected provider/model, limits and verified route | UNKNOWN for provider accounting and hard cap. No real billable run or usage observation occurred. |

`--real-metadata` accepts only a local executable and passes a fixed list of version/help arguments. `--live` is a gate stub. Provider-backed probing stays blocked until the authorized sandbox, native child denial, process/descendant supervision, egress and budget configuration can be validated. D-01, D-02 and AC-07 remain UNKNOWN for their live requirements. The offline observations provide partial evidence for AC-08, AC-10 and AC-14 and do not satisfy those criteria.

## S0-M0 decision cards

| ID | Recommendation | Alternatives, evidence and risk | Acceptance test |
|---|---|---|---|
| B0-01 · OpenCode version and transport | Evaluate the owner's installed V2 v2.1.4 via its noninteractive CLI in a private supervised worker. | Compare CLI JSON and session/stop behavior with the official V2 HTTP API or ACP if CLI conformance is insufficient. Use one explicitly selected configured provider/model and verify what the isolated runtime can resolve through approved credential handling. | Record binary/schema hashes and test real session create/prompt/resume, event mapping, disconnect reconciliation and confirmed cancellation. |
| B0-02 · Sandbox | Use an available Linux environment with an unprivileged worker per attempt, private writable checkout and denied egress except an approved provider route. | A dedicated Linux VM or a validated rootless container host are candidates. This Windows host exposes neither a working WSL installation nor a container runtime on PATH. Risk: protected data exposure, provider bypass or surviving descendants. | Use synthetic data to verify controller, host and sibling paths are inaccessible; verify resource limits, egress, child denial and teardown before allowing dispatch. |
| B0-03 · Repository origin | Build a separate DevOS controller with selective reuse from `scrum-master-agent-main/`. Start with the Textual widgets and smoke-test patterns. | Use the SQLite store and event bus as references. Existing model orchestration, verification and workspace supervision need replacement under DevOS rules. See [discovery findings](discovery.md#legacy-source-and-host-follow-up). | Review source provenance and run isolated TUI smoke tests and journal restart tests before adoption. |
| B0-04 · Controller runtime and interface | Use Python 3.12, SQLite and a Textual TUI in the first version, with plain commands such as `doctor --json` for diagnostics and automation. | The owner requested a first-version TUI. The legacy project already uses Python, SQLite and Textual. SQLite lets the controller commit state and an audit event together and reopen them after restart without a database service. | K-01 offline doctor and TUI shell smoke, followed by K-02 transaction/restart tests and K-03 fake lifecycle conformance. |
| B0-05 · Provider and budget | Keep OFFLINE for the next package. Decide the provider separately once an environment is identified. | Controlled research needs a specific model, credentials supplied by trusted configuration, time and step limits and an explicit best-effort cost ceiling. Strict mode needs a proven pre-request cap. Risk: usage gaps, retries or provider bypass. | Offline path launches no provider. Later compare usage and retries against the authorized provider/gateway, verify termination limits and prove rejection before forwarding if claiming a hard cap. |
| B0-06 · Review and demo | Carry forward the proposed non-author review for high-risk changes and use a small local issue tracker as the demo workload. | Earlier peer review for all candidates costs more turns. A smaller CLI issue tracker may be enough if the owner approves. No production review threshold, app interface or protected test authority is ratified yet. | Prove independent review of the actual diff and protected tests; demonstrate two verified iterations after a requirement change. |

Owner input recorded for the bootstrap agenda: first-version TUI, legacy source supplied, and an existing configured OpenCode installation. The proposed runtime, reuse boundaries, transport and budget remain pending ratification. Record the actual decision with its date and proposal digest.
# Session-first offline extension evidence

The installed OpenCode executable reports **v2.1.4** and SHA-256 **B12B0613E9B4A491E5B12D90A5E9BBAE6D261FE9688C82BF73125A036963D399**. Only `--version` and local hashing were used for this inspection; neither proves native session or sandbox behavior.

| Capability | Evidence | Status |
|---|---|---|
| Public context replay and selective freshness | `tests/test_context.py`, `tests/test_contracts.py` | PASS offline |
| Global pool and compatible resource reservation | `tests/test_roster.py`, `tests/test_scheduler.py` against an explicitly shared owner database | PASS offline; live default not configured |
| Ambiguous admission does not resend a prompt | `tests/test_executor.py` | PASS injected transport |
| Native request/response binding | `tests/test_opencode_executor.py` | PASS schema fixture; live conformance UNKNOWN |
| Separate worktrees and dirty resume | `tests/test_workspaces.py` | PASS local Git; security isolation UNKNOWN |
| Two-cycle meeting/memory/Scrum path | `tests/test_cycle_pilot.py` | PASS scripted sessions; no live coding |
| Combined-candidate failure blocks publication | `tests/test_integration.py` | PASS protected fixture callback |
| TUI host plugin and composer ownership | Not exercised against installed runtime | UNKNOWN; Textual retained |
| Read-only native meeting, worker sandbox and descendant stop | No new authorized live probe | UNKNOWN; unattended/native pool disabled |

Earlier sections below describe historical probes. Do not infer that their scope covers new native orchestration. See `docs/DEMO_REPORT.md` for remaining release gates and the explicit no-direct-provider-fallback behavior.
