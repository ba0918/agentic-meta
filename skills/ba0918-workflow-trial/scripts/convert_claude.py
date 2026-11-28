#!/usr/bin/env python3
"""Convert a Claude Code `-p --output-format stream-json --verbose` stdout into a record.

usage: convert_claude.py RUN_STDOUT RECORD_JSON

Messages whose parent_tool_use_id is set come from a subagent (or a forked skill).

A session that ends its turn while a background subagent or a timer is still running is woken
again and emits one `result` per continuation. Every result's report is kept. Cost and tokens
come from the last result, whose `total_cost_usd` and `modelUsage` are running totals of the
whole session, subagents included (each result's own `usage` is smaller whenever a subagent ran
or an earlier continuation exists, so it is never used). A last result without `modelUsage`,
or with a model missing a count, gives no whole-run token total, and tokens are declared
undetectable rather than reported in part.

Limit: a skill counts as read only when it is loaded through the Skill tool. A skill whose
SKILL.md is opened with Read or a shell command is recorded as that tool call, not as a
skill, so the skills list can miss it.
"""

import os
import sys

# Importing record_form would otherwise leave a __pycache__ in the installed skill.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import record_form as rf

SUBAGENT_TOOLS = ("Agent", "Task")
# Read for nothing: tool results, partial messages, the account's rate-limit status, heartbeats
# of a tool still running (its call is already in the assistant message), and the start and end
# of a scheduled wakeup (the continuation it starts shows in its own messages and result).
IGNORED_EVENTS = ("user", "stream_event", "rate_limit_event", "tool_progress",
                  "command_lifecycle")


def _call(block, by):
    name = block.get("name")
    inp = block.get("input") or {}
    if name == "Skill":
        return rf.call(by, "skill", inp.get("skill"), rf.input_text(inp.get("skill")))
    if name in SUBAGENT_TOOLS:
        return rf.call(by, "agent", inp.get("subagent_type") or name, rf.input_text(inp))
    if name == "Bash":
        return rf.call(by, "shell", name, rf.input_text(inp.get("command", "")))
    return rf.call(by, "tool", name, rf.input_text(inp))


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _whole_run_tokens(model_usage):
    """Sum the running per-model totals; None unless every model reports both counts."""
    if not isinstance(model_usage, dict) or not model_usage:
        return None
    totals = {"input_tokens": 0, "output_tokens": 0}
    for usage in model_usage.values():
        usage = usage if isinstance(usage, dict) else {}
        counts = (_count(usage.get("inputTokens")), _count(usage.get("outputTokens")))
        if None in counts:
            return None
        totals["input_tokens"] += counts[0]
        totals["output_tokens"] += counts[1]
    return totals


def convert(text):
    record = rf.new_record("claude")
    tokens = None
    for event in rf.json_events(text, record):
        kind = event.get("type")
        if kind == "system":
            record["session_id"] = record["session_id"] or event.get("session_id")
        elif kind == "assistant":
            by = "main" if event.get("parent_tool_use_id") is None else "subagent"
            content = (event.get("message") or {}).get("content") or []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    record["calls"].append(_call(block, by))
        elif kind == "result":
            record["session_id"] = event.get("session_id") or record["session_id"]
            record["usage"]["cost_usd"] = event.get("total_cost_usd")
            tokens = _whole_run_tokens(event.get("modelUsage"))
            ok = event.get("subtype") == "success" and not event.get("is_error")
            denials = len(event.get("permission_denials") or [])
            record["end"] = {"status": "success" if ok else "error",
                             "detail": event.get("subtype"),
                             "reports": record["end"]["reports"] + [event.get("result")],
                             "permission_denials": (record["end"]["permission_denials"] or 0)
                             + denials}
        elif kind in IGNORED_EVENTS:
            continue
        else:
            record["unrecognised_lines"] += 1
    if tokens is not None:
        record["usage"].update(tokens)
    elif record["end"]["status"] != "unknown":
        record["undetectable"].append("tokens")
    return record


def main(argv):
    return rf.main(convert, argv, __doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
