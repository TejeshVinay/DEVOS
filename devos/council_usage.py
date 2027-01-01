"""Meter model calls separately from project files, logs and approval history."""
from collections import defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import sqlite3


def amount(value):
    if value is None:
        return None
    try:
        number = Decimal(str(value))
        if number.is_finite() and number >= 0:
            return number
    except (InvalidOperation, ValueError):
        pass
    return None


def rates():
    """Optional USD rates per million tokens, keyed by the exact model identifier.

    DEVOS_MODEL_PRICES accepts JSON such as
    {"provider/model": {"input": 1, "output": 2, "cache_read": 0.1, "cache_write": 1}}.
    """
    try:
        config = json.loads(os.getenv("DEVOS_MODEL_PRICES", "{}"))
        return config if isinstance(config, dict) else {}
    except ValueError:
        return {}


def price(row, prices):
    value = amount(row.get("cost"))
    if value is not None and (value > 0 or row.get("source") == "api"):
        return value, "reported"
    if (row.get("model") or "").startswith("opencode/") and row["model"].endswith("-free"):
        return Decimal(0), "free"
    tariff = prices.get(row.get("model"))
    if not isinstance(tariff, dict):
        return None, "unknown"
    incoming, outgoing = row.get("input"), row.get("output")
    if incoming is None or outgoing is None or (incoming == 0 and outgoing == 0):
        return None, "unknown"
    cached, written = row.get("cached") or 0, row.get("written") or 0
    total = Decimal(0)
    for key, count in (("input", incoming - cached - written), ("output", outgoing),
                       ("cache_read", cached), ("cache_write", written)):
        if not count:
            continue
        rate = amount(tariff.get(key))
        if rate is None or count < 0:
            return None, "unknown"
        total += rate * count
    return total / 1_000_000, "estimated"


def api_rows(usage, phase):
    for item in usage:
        yield dict(source="api", phase=phase, model=item.get("model"), task=item.get("stage"),
                   input=item.get("prompt_tokens"), output=item.get("output_tokens"),
                   cached=item.get("cached_input_tokens"), reasoning=item.get("reasoning_tokens"),
                   cost=item.get("cost"), status=item.get("status", "success"), seconds=item.get("seconds"))


def worker_rows(session, domain, task, messages):
    for message in messages:
        if message.get("type") != "assistant" or not message.get("id"):
            continue
        tokens = message.get("tokens") or {}
        cache = tokens.get("cache") or {}
        model = message.get("model") or {}
        read, written = cache.get("read") or 0, cache.get("write") or 0
        reasoning = tokens.get("reasoning") or 0
        incoming, outgoing = tokens.get("input"), tokens.get("output")
        yield dict(key=session + "/" + message["id"], source="opencode",
                   phase="Integration" if domain == "Integration" else "Workers",
                   session=session, domain=domain, task=task, model=model.get("providerID", "") + "/" + model.get("id", ""),
                   input=None if incoming is None else incoming + read + written,
                   output=None if outgoing is None else outgoing + reasoning,
                   cached=read, written=written, reasoning=reasoning, cost=message.get("cost"),
                   status="failed" if message.get("error") else "success")


def record(db, meeting, rows):
    """Repeated polling updates a message in place and retains its original task."""
    with closing(sqlite3.connect(db)) as conn, conn:
        for row in rows:
            key = row["key"]
            current = conn.execute("SELECT body FROM usage WHERE meeting=? AND id=?", (str(meeting), key)).fetchone()
            if current:
                prior = json.loads(current[0])
                row["task"] = prior["task"]
                if prior == row:
                    continue
            conn.execute("INSERT OR REPLACE INTO usage(meeting,id,body) VALUES(?,?,?)",
                         (str(meeting), key, json.dumps(row)))


def save_rates(db, meeting, model, tariff):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO usage_rates(meeting,model,body) VALUES(?,?,?)",
                     (str(meeting), model, json.dumps(tariff)))


def report(db, meeting, state, *, live=None):
    rows = []
    missing = []
    prices = rates()
    project_prices = {}
    with closing(sqlite3.connect(db)) as conn:
        current = str(meeting)
        seen = set()
        while current and current not in seen:
            seen.add(current)
            for model, body in conn.execute("SELECT model,body FROM usage_rates WHERE meeting=?", (current,)):
                project_prices.setdefault(model, json.loads(body))
            entries = conn.execute("SELECT body FROM usage WHERE meeting=?", (current,))
            recorded = [json.loads(item[0]) for item in entries]
            rows.extend(recorded)
            if current != str(meeting):
                prior = conn.execute("SELECT body FROM history WHERE meeting=? ORDER BY seq DESC LIMIT 1",
                                     (current,)).fetchone()
                state = json.loads(prior[0]) if prior else {}
            try:
                meeting_usage = live if current == str(meeting) and live is not None else json.loads(
                    (Path(current) / "usage.json").read_text("utf8"))
                rows.extend(api_rows(meeting_usage, "Meeting"))
                if not meeting_usage or any("status" not in item for item in meeting_usage):
                    missing.append("Meeting attempts may be incomplete")
            except (OSError, ValueError):
                missing.append("Meeting usage unavailable")
            if state.get("plan") and not any(row["phase"] == "Planning" for row in recorded):
                missing.append("Planning usage unavailable")
            sessions = {row.get("session") for row in recorded}
            for name, worker in (state.get("execution") or {}).get("workers", {}).items():
                if worker.get("session") and worker["session"] not in sessions:
                    missing.append(name + " session usage unavailable")
            agent = state.get("agentRun") or {}
            for name, item in agent.get("usage", {}).items():
                rows.append(dict(phase="Agent Runtime", task=name, source="agent", model=agent.get("model"),
                                 input=item.get("input_tokens"), output=item.get("output_tokens"), cost=item.get("cost")))
            if agent and not agent.get("usage"):
                missing.append("Agent Runtime usage pending")
            parent = conn.execute("SELECT parent FROM usage_parents WHERE meeting=?", (current,)).fetchone()
            current = parent[0] if parent else None
    prices.update(project_prices)
    groups = defaultdict(list)
    for row in rows:
        cost, basis = price(row, prices)
        groups[row["phase"]].append(dict(row, cost=float(cost) if cost is not None else None, basis=basis))

    def totals(items):
        result = {field: sum(row.get(field) or 0 for row in items) for field in ("input", "output", "cached", "reasoning")}
        result["calls"] = len(items)
        result["unknown"] = sum(row["cost"] is None for row in items)
        result["estimated"] = any(row["basis"] == "estimated" for row in items)
        result["cost"] = round(sum(row["cost"] or 0 for row in items), 8) if result["unknown"] < len(items) else None
        result["missingTokens"] = sum(row.get("input") is None or row.get("output") is None for row in items)
        return result
    def phase_totals(name, items):
        by_task = defaultdict(list)
        for item in items:
            by_task[item.get("task") or item.get("domain") or name].append(item)
        return dict(totals(items), phase=name, entries=items,
                    tasks=[dict(totals(group), task=task) for task, group in by_task.items()])

    all_rows = [item for group in groups.values() for item in group]
    return dict(totals(all_rows), missing=list(dict.fromkeys(missing)), rates=project_prices,
                phases=[phase_totals(name, items) for name, items in groups.items()])
