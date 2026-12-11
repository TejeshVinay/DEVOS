# Make DevOS start in the TUI

## Scope
Save the project folder and description from the TUI. Give the operator separate views for candidates, session activity, and permissions. Preserve CLI experiments and review bindings.

## Audit
devos/tui.py Dashboard polls status and renders every event and patch together. devos/store.py owns SQLite startup. devos/local_run.py snapshot omits the worker path and the CLI turn aborts on permission events. The CLI offers no live decision channel.

## Implementation and verification
| Step | Work | Verification | Done |
|---|---|---|---|
| 1 | Project setup and persistence | Open, save, reopen | [x] |
| 2 | Session selection and views | Inspect prior run, review exact SHA | [x] |
| 3 | Display permission transport status | Current CLI shows unavailable | [x] |
| 4 | Integrate OpenCode permission events and replies | Validate request IDs, allow once, deny, reconnect | [ ] |
| 5 | Run meetings and dispatch from saved brief | Generate artifacts and review before dispatch | [ ] |

The first increment covers steps 1–3. Steps 4–5 require the OpenCode integration phase. Use the configured DeepSeek V4.1 Flash Free model for future model calls. The UI should never simulate an approval or a running meeting.

Validation: 12 tests passed. The saved session was found using the installed OpenCode session list command in its original checkout.
