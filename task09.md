# Milestone A — Reviewable planning

DevOS retains its three seats, SQLite journal, exact-scope D1 handoff, and operator approval. This slice makes the opening round independent, generates traceable acceptance criteria, and exports verified planning artifacts.

| Step | Scope | Status |
|---|---|---|
| Live baseline | Disposable Full Cycle with Groq | Resolved Cloudflare 1010 by identifying DevOS in the User-Agent header. Live run recorded seven turns before Groq returned HTTP 429. |
| Independent opening | Hide earlier responses and decisions from opening seats, reveal them for discussion | Implemented and tested |
| Repository context | Bound provider excerpts by file and total bytes. Exclude sensitive paths and redact likely secrets. | Implemented and tested |
| Content verification | Assign requirement/check IDs, reject missing coverage, and attempt one bounded repair | Implemented and tested |
| Artifact review/export | Show verification results and export verified documents, spec, report, and minutes | Implemented and tested |

Later milestones add runtime acceptance evidence, serial dependency planning, serialized integration, and then concurrent workers.
