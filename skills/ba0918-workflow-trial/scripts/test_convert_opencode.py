"""Tests for convert_opencode.py: OpenCode `run --format json` events into the record form."""

import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "ba0918_workflow_trial_convert_opencode", Path(__file__).with_name("convert_opencode.py")
)
convert_opencode = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(convert_opencode)


def tool(name, inp):
    return {"type": "tool_use", "sessionID": "ses_1",
            "part": {"type": "tool", "tool": name, "state": {"status": "completed", "input": inp}}}


STREAM = [
    {"type": "step_start", "sessionID": "ses_1", "part": {}},
    tool("skill", {"name": "entry-skill"}),
    tool("bash", {"command": "person/ask-person hi"}),
    tool("task", {"subagent_type": "general", "prompt": "do it"}),
    tool("read", {"filePath": "a.py"}),
    {"type": "text", "sessionID": "ses_1", "part": {"type": "text", "text": "finished"}},
    {"type": "step_finish", "sessionID": "ses_1",
     "part": {"cost": 0.2, "tokens": {"input": 40, "output": 4}}},
    {"type": "step_finish", "sessionID": "ses_1",
     "part": {"cost": 0.1, "tokens": {"input": 10, "output": 1}}},
]


def as_text(events):
    return "\n".join(json.dumps(e) for e in events) + "\n"


def test_tool_parts_become_calls_with_skills_agents_and_shell_told_apart():
    record = convert_opencode.convert(as_text(STREAM))
    assert record["calls"] == [
        {"by": "main", "kind": "skill", "name": "entry-skill", "text": "entry-skill"},
        {"by": "main", "kind": "shell", "name": "bash", "text": "person/ask-person hi"},
        {"by": "main", "kind": "agent", "name": "general",
         "text": json.dumps({"subagent_type": "general", "prompt": "do it"}, ensure_ascii=False)},
        {"by": "main", "kind": "tool", "name": "read",
         "text": json.dumps({"filePath": "a.py"}, ensure_ascii=False)},
    ]


def test_cost_and_tokens_are_summed_over_steps_and_subagent_calls_are_undetectable():
    record = convert_opencode.convert(as_text(STREAM))
    assert record["session_id"] == "ses_1"
    assert record["usage"] == {"cost_usd": 0.30000000000000004, "input_tokens": 50,
                               "output_tokens": 5}
    assert record["end"]["status"] == "success" and record["end"]["reports"] == ["finished"]
    assert record["undetectable"] == ["subagent_calls"]


def test_an_error_event_ends_the_record_as_an_error():
    record = convert_opencode.convert(as_text(STREAM + [{"type": "error", "error": {}}]))
    assert record["end"]["status"] == "error"


def test_events_of_an_unknown_type_are_counted():
    record = convert_opencode.convert(as_text(STREAM + [{"type": "mystery"}]))
    assert record["unrecognised_lines"] == 1


def test_a_step_without_cost_or_tokens_gives_no_partial_total_and_declares_them_undetectable():
    stream = STREAM[:-1] + [{"type": "step_finish", "sessionID": "ses_1",
                             "part": {"tokens": {"input": 10}}}]
    record = convert_opencode.convert(as_text(stream))
    assert record["usage"] == {"cost_usd": None, "input_tokens": None, "output_tokens": None}
    assert {"cost_usd", "tokens"} <= set(record["undetectable"])
