#!/usr/bin/env python3
"""Convert an OpenCode `run --format json` stdout into a record.

usage: convert_opencode.py RUN_STDOUT RECORD_JSON

The event shapes read here are not documented for OpenCode v2; a probe run has to show that
this conversion returns the known counts before a trial relies on it. Subagents run in child
sessions that do not appear in this stream, so their calls are declared undetectable.
"""

import os
import sys

# Importing record_form would otherwise leave a __pycache__ in the installed skill.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import record_form as rf

KNOWN_EVENTS = ("step_start", "reasoning")


def _tool_call(part):
    name = part.get("tool")
    inp = (part.get("state") or {}).get("input") or {}
    if name == "skill":
        return rf.call("main", "skill", inp.get("name"), rf.input_text(inp.get("name")))
    if name == "task":
        return rf.call("main", "agent", inp.get("subagent_type") or name, rf.input_text(inp))
    if name == "bash":
        return rf.call("main", "shell", name, rf.input_text(inp.get("command", "")))
    return rf.call("main", "tool", name, rf.input_text(inp))


def convert(text):
    record = rf.new_record("opencode", ("subagent_calls",))
    steps, failed, last_text = 0, False, None
    for event in rf.json_events(text, record):
        record["session_id"] = record["session_id"] or event.get("sessionID")
        part = event.get("part") or {}
        kind = event.get("type")
        if kind == "tool_use":
            record["calls"].append(_tool_call(part))
        elif kind == "text":
            last_text = part.get("text")
        elif kind == "step_finish":
            steps += 1
            tokens = part.get("tokens") or {}
            usage = record["usage"]
            usage["cost_usd"] = rf.add(usage["cost_usd"], part.get("cost"))
            usage["input_tokens"] = rf.add(usage["input_tokens"], tokens.get("input"))
            usage["output_tokens"] = rf.add(usage["output_tokens"], tokens.get("output"))
        elif kind == "error":
            failed = True
        elif kind not in KNOWN_EVENTS:
            record["unrecognised_lines"] += 1
    if failed:
        record["end"].update(status="error", detail="error",
                             reports=rf.last_report(last_text))
    elif steps:
        record["end"].update(status="success", detail="step_finish",
                             reports=rf.last_report(last_text))
    return record


def main(argv):
    return rf.main(convert, argv, __doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
