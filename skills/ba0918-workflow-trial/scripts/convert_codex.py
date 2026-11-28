#!/usr/bin/env python3
"""Convert a Codex CLI `exec --json` stdout into a record.

usage: convert_codex.py RUN_STDOUT RECORD_JSON

Codex reports tokens but no cost, has no structured event for reading a skill, and its
documentation does not say whether subagent activity reaches this stream; those are declared
undetectable rather than estimated. A turn that reports no token count leaves no whole-run
total, so tokens are then declared undetectable rather than reported in part.
"""

import os
import sys

# Importing record_form would otherwise leave a __pycache__ in the installed skill.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import record_form as rf

UNDETECTABLE = ("skills", "agents", "subagent_calls", "cost_usd")
IGNORED_ITEMS = ("agent_message", "reasoning", "todo_list", "error")
KNOWN_EVENTS = ("thread.started", "turn.started", "item.started", "item.updated")


def _item_call(item):
    kind = item.get("type")
    if kind == "command_execution":
        return rf.call("main", "shell", kind, rf.input_text(item.get("command", "")))
    if kind == "mcp_tool_call":
        name = f"{item.get('server')}.{item.get('tool')}"
        return rf.call("main", "tool", name, rf.input_text(item.get("arguments")))
    if kind == "file_change":
        return rf.call("main", "tool", kind, rf.input_text(item.get("changes")))
    if kind == "web_search":
        return rf.call("main", "tool", kind, rf.input_text(item.get("query")))
    return None


def convert(text):
    record = rf.new_record("codex", UNDETECTABLE)
    turns, failed, last_text, missing = 0, None, None, set()
    for event in rf.json_events(text, record):
        kind = event.get("type")
        if kind == "thread.started":
            record["session_id"] = event.get("thread_id")
        elif kind == "item.completed":
            item = event.get("item") or {}
            found = _item_call(item)
            if found:
                record["calls"].append(found)
            elif item.get("type") == "agent_message":
                last_text = item.get("text")
            elif item.get("type") not in IGNORED_ITEMS:
                record["unrecognised_lines"] += 1
        elif kind == "turn.completed":
            turns += 1
            usage = event.get("usage") or {}
            if not all(rf.counted(usage.get(k)) for k in ("input_tokens", "output_tokens")):
                missing.add("tokens")
            record["usage"]["input_tokens"] = rf.add(record["usage"]["input_tokens"],
                                                     usage.get("input_tokens"))
            record["usage"]["output_tokens"] = rf.add(record["usage"]["output_tokens"],
                                                      usage.get("output_tokens"))
        elif kind in ("turn.failed", "error"):
            failed = kind
        elif kind not in KNOWN_EVENTS:
            record["unrecognised_lines"] += 1
    rf.withhold_partial(record, missing)
    if failed:
        record["end"].update(status="error", detail=failed,
                             reports=rf.last_report(last_text))
    elif turns:
        record["end"].update(status="success", detail="turn.completed",
                             reports=rf.last_report(last_text))
    return record


def main(argv):
    return rf.main(convert, argv, __doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
