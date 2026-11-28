"""The common record form every converter produces, and the parts converters share.

A record is one JSON object per developer run:

  format              "workflow-trial-record/2"
  cli                 which CLI produced the session record
  session_id          the session's id as the CLI reported it, or null
  calls               every tool call in order: {by, kind, name, text}
                        by    "main" or "subagent"
                        kind  "skill" (name = the skill), "agent" (a subagent launched),
                              "shell" (text = the command), or "tool" (anything else)
  usage               {cost_usd, input_tokens, output_tokens}; null where not reported
  end                 {status: success|error|unknown, detail, reports, permission_denials}
                        reports  every final report the developer gave, in order: a session
                                 woken again after ending its turn (a background subagent or a
                                 timer finishing) reports once per continuation
  undetectable        what this CLI's record cannot show: any of skills, agents,
                      subagent_calls, cost_usd, tokens
  unrecognised_lines  lines the converter could not read; non-zero means the CLI's format moved
"""

import json
import sys
from pathlib import Path

FORMAT = "workflow-trial-record/2"
DETECTABLE = ("skills", "agents", "subagent_calls", "cost_usd", "tokens")


def new_record(cli, undetectable=()):
    unknown = set(undetectable) - set(DETECTABLE)
    if unknown:
        raise ValueError(f"unknown capability names: {sorted(unknown)}")
    return {
        "format": FORMAT,
        "cli": cli,
        "session_id": None,
        "calls": [],
        "usage": {"cost_usd": None, "input_tokens": None, "output_tokens": None},
        "end": {"status": "unknown", "detail": None, "reports": [], "permission_denials": None},
        "undetectable": list(undetectable),
        "unrecognised_lines": 0,
    }


def withhold_partial(record, missing):
    """Null the usage totals some step did not report and declare them undetectable."""
    fields = {"cost_usd": ("cost_usd",), "tokens": ("input_tokens", "output_tokens")}
    for name in sorted(missing):
        for field in fields[name]:
            record["usage"][field] = None
        if name not in record["undetectable"]:
            record["undetectable"].append(name)


def counted(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def call(by, kind, name, text):
    return {"by": by, "kind": kind, "name": name, "text": text}


def last_report(text):
    """The reports of a CLI whose session ends once: its last message, when it gave one."""
    return [] if text is None else [text]


def input_text(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def json_events(text, record):
    """Yield each line that is a JSON object; count every other non-blank line."""
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            event = None
        if isinstance(event, dict):
            yield event
        else:
            record["unrecognised_lines"] += 1


def add(total, value):
    if not counted(value):
        return total
    return (total or 0) + value


def main(convert, argv, usage):
    if len(argv) != 2:
        sys.stderr.write(usage)
        return 2
    record = convert(Path(argv[0]).read_text(encoding="utf-8"))
    Path(argv[1]).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")
    return 0
