"""Turns what the pod decided and argued in the meeting into the project memory, so the build (and the next meeting) can recall the reasons, not only the documents.

It reads the meeting folder's own files (decisions.json, disputes.json, questions.json, conversation/segment-N.json, minutes.md) as plain dictionaries, so it needs
no model and imports nothing from the meeting. Writing is idempotent: the graph merges a node that is already there."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from memory.graph import MemoryGraph

MEETING = "meeting"  # the agent name recorded as the author of what came from the meeting


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _short(text: Any, n: int = 300) -> str:
    return " ".join(str(text or "").split())[:n]


def ingest_meeting(graph: MemoryGraph, meeting_dir: Path) -> dict[str, int]:
    """Writes the meeting's decisions, disputes, rebuttals and human answers into `graph`. Returns how many of each were written."""
    root, done = Path(meeting_dir), {"decisions": 0, "disputes": 0, "rebuttals": 0, "answers": 0}
    decisions = (_load(root / "decisions.json") or {}).get("decisions", [])
    disputes = (_load(root / "disputes.json") or {}).get("formal", [])
    by_dispute = {d.get("dispute_id"): d for d in disputes if d.get("dispute_id")}

    for d in disputes:
        did = d.get("dispute_id")
        if not did:
            continue
        name = f"{did}: {_short(d.get('claim'), 90)}"
        text = f"{d.get('severity', '')} {d.get('category', '')} challenge by {d.get('source_agent', '?')} to {d.get('target_agent', '?')}. Claim: {_short(d.get('claim'))} Why it fails: {_short(d.get('failure_mechanism'))} Counterproposal: {_short(d.get('counterproposal'))}"
        graph.node("dispute", name, text, MEETING, ["meeting", "challenge", str(d.get("severity", "")).lower()], 8.0 if d.get("severity") == "CRITICAL" else 6.0)
        done["disputes"] += 1

    for dec in decisions:
        decision_id = dec.get("decision_id")
        if not decision_id:
            continue
        name = f"{decision_id}: {_short(dec.get('statement'), 90)}"
        rejected = "; ".join(f"{r.get('option')} ({_short(r.get('reason'), 120)})" for r in dec.get("rejected_alternatives", []))
        text = (f"{dec.get('status', 'DECIDED')}. Chose: {_short(dec.get('chosen_option'))}. Why: {_short(dec.get('rationale'), 500)}"
                + (f" Rejected: {rejected}." if rejected else "")
                + (f" Still uncertain: {'; '.join(map(str, dec.get('remaining_uncertainty', [])))}." if dec.get("remaining_uncertainty") else ""))
        graph.node("decision", name, text, MEETING, ["meeting", "decision", str(dec.get("status", "")).lower()], 9.0 if dec.get("status") == "DECIDED" else 7.0)
        done["decisions"] += 1
        for did in dec.get("dispute_ids", []):
            if did in by_dispute:
                d = by_dispute[did]
                graph.link(("dispute", f"{did}: {_short(d.get('claim'), 90)}"), "resolved_by", ("decision", name), owner=MEETING)
        for req in dec.get("requirement_ids", []):
            graph.link(("decision", name), "serves", ("requirement", str(req)), owner=MEETING)

    for seg in sorted((root / "conversation").glob("segment-*.json")) if (root / "conversation").is_dir() else []:
        for turn in (_load(seg) or {}).get("turns", []):
            who = turn.get("agent_id", "?")
            for r in turn.get("responses", []):
                did = r.get("dispute_id")
                if did not in by_dispute:
                    continue
                d = by_dispute[did]
                name = f"{did} rebuttal by {who}"
                graph.node("rebuttal", name, f"{r.get('stance', '')}: {_short(r.get('response'))} Revised position: {_short(r.get('revised_position'))}", MEETING, ["meeting", "rebuttal", str(r.get("stance", "")).lower()], 6.0)
                graph.link(("rebuttal", name), "answers", ("dispute", f"{did}: {_short(d.get('claim'), 90)}"), owner=MEETING)
                done["rebuttals"] += 1

    for a in (_load(root / "questions.json") or {}).get("answers", []):
        name = _short(a.get("question"), 120)
        if name:
            graph.node("human_answer", name, f"The human answered ({a.get('source', '')}): {_short(a.get('answer'))}", MEETING, ["meeting", "human"], 9.0)
            done["answers"] += 1

    minutes = root / "minutes.md"
    if minutes.is_file():
        graph.node("meeting_summary", "kickoff meeting minutes", minutes.read_text(encoding="utf-8")[:1500], MEETING, ["meeting"], 7.0)
    return done


def decision_digest(meeting_dir: Path, limit: int = 3000, requirement_ids: Optional[set[str]] = None) -> str:
    """A compact 'what was decided and why' for AGENTS.md and task prompts. With `requirement_ids`, decisions that serve them come first."""
    decisions = (_load(Path(meeting_dir) / "decisions.json") or {}).get("decisions", [])
    wanted = requirement_ids or set()
    ordered = sorted(decisions, key=lambda d: 0 if wanted & set(d.get("requirement_ids", [])) else 1)
    lines = []
    for d in ordered:
        rejected = ", ".join(str(r.get("option")) for r in d.get("rejected_alternatives", []))
        lines.append(f"- {d.get('decision_id')} [{d.get('status', 'DECIDED')}] {_short(d.get('chosen_option'), 120)}: {_short(d.get('rationale'), 220)}" + (f" (rejected: {_short(rejected, 160)})" if rejected else ""))
    text = "\n".join(lines)
    return text if len(text) <= limit else text[:limit].rsplit("\n", 1)[0]
