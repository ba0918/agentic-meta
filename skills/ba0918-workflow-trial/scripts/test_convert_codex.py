"""Tests for convert_codex.py: Codex CLI `exec --json` events into the common record form."""

import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "ba0918_workflow_trial_convert_codex", Path(__file__).with_name("convert_codex.py")
)
convert_codex = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(convert_codex)

STREAM = [
    {"type": "thread.started", "thread_id": "th-1"},
    {"type": "turn.started"},
    {"type": "item.started", "item": {"id": "i0", "type": "command_execution", "command": "ls"}},
    {"type": "item.completed", "item": {"id": "i0", "type": "command_execution",
                                        "command": "ls", "exit_code": 0}},
    {"type": "item.completed", "item": {"id": "i1", "type": "mcp_tool_call", "server": "docs",
                                        "tool": "search", "arguments": {"q": "x"}}},
    {"type": "item.completed", "item": {"id": "i2", "type": "reasoning", "text": "hmm"}},
    {"type": "item.completed", "item": {"id": "i3", "type": "agent_message", "text": "all done"}},
    {"type": "turn.completed", "usage": {"input_tokens": 50, "cached_input_tokens": 10,
                                         "output_tokens": 5}},
    {"type": "turn.completed", "usage": {"input_tokens": 30, "output_tokens": 2}},
]


def as_text(events):
    return "\n".join(json.dumps(e) for e in events) + "\n"


def test_completed_commands_and_tool_calls_become_calls_of_the_main_session():
    record = convert_codex.convert(as_text(STREAM))
    assert record["calls"] == [
        {"by": "main", "kind": "shell", "name": "command_execution", "text": "ls"},
        {"by": "main", "kind": "tool", "name": "docs.search",
         "text": json.dumps({"q": "x"}, ensure_ascii=False)},
    ]


def test_tokens_are_summed_over_turns_and_cost_is_declared_undetectable():
    record = convert_codex.convert(as_text(STREAM))
    assert record["session_id"] == "th-1"
    assert record["usage"] == {"cost_usd": None, "input_tokens": 80, "output_tokens": 7}
    assert record["end"]["status"] == "success"
    assert record["end"]["reports"] == ["all done"]
    assert record["end"]["permission_denials"] is None
    assert set(record["undetectable"]) == {"skills", "agents", "subagent_calls", "cost_usd"}
    assert record["unrecognised_lines"] == 0


def test_a_failed_turn_ends_the_record_as_an_error():
    record = convert_codex.convert(as_text(STREAM[:4] + [{"type": "turn.failed",
                                                          "error": {"message": "quota"}}]))
    assert record["end"]["status"] == "error"


def test_events_of_an_unknown_type_are_counted():
    record = convert_codex.convert(as_text(STREAM + [{"type": "brand.new"}]) + "x\n")
    assert record["unrecognised_lines"] == 2


def test_a_turn_without_a_token_count_gives_no_partial_total_and_tokens_are_undetectable():
    stream = STREAM[:-1] + [{"type": "turn.completed", "usage": {"input_tokens": 30}}]
    record = convert_codex.convert(as_text(stream))
    assert record["usage"]["input_tokens"] is None
    assert record["usage"]["output_tokens"] is None
    assert "tokens" in record["undetectable"]
