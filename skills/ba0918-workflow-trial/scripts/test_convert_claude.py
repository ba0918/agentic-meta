"""Tests for convert_claude.py: Claude Code stream-json into the common record form."""

import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "ba0918_workflow_trial_convert_claude", Path(__file__).with_name("convert_claude.py")
)
convert_claude = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(convert_claude)


def tool_use(name, inp, parent=None):
    return {"type": "assistant", "parent_tool_use_id": parent,
            "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}


STREAM = [
    {"type": "system", "subtype": "init", "session_id": "s-1"},
    tool_use("Skill", {"skill": "entry-skill"}),
    {"type": "assistant", "parent_tool_use_id": None,
     "message": {"content": [{"type": "text", "text": "thinking aloud"}]}},
    tool_use("Bash", {"command": "person/ask-person 'Which month?'"}),
    tool_use("Agent", {"subagent_type": "general-purpose", "prompt": "implement"}),
    tool_use("Skill", {"skill": "implement-skill"}, parent="toolu_1"),
    tool_use("Read", {"file_path": "src/x.py"}, parent="toolu_1"),
    {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
    {"type": "result", "subtype": "success", "is_error": False, "session_id": "s-1",
     "total_cost_usd": 1.5, "result": "done", "permission_denials": [{"tool": "x"}],
     "usage": {"input_tokens": 100, "output_tokens": 20}},
]


def as_text(events):
    return "\n".join(json.dumps(e) for e in events) + "\n"


def test_calls_are_kept_in_order_and_split_between_main_session_and_subagents():
    record = convert_claude.convert(as_text(STREAM))
    assert record["calls"] == [
        {"by": "main", "kind": "skill", "name": "entry-skill", "text": "entry-skill"},
        {"by": "main", "kind": "shell", "name": "Bash", "text": "person/ask-person 'Which month?'"},
        {"by": "main", "kind": "agent", "name": "general-purpose",
         "text": json.dumps({"subagent_type": "general-purpose", "prompt": "implement"},
                            ensure_ascii=False)},
        {"by": "subagent", "kind": "skill", "name": "implement-skill", "text": "implement-skill"},
        {"by": "subagent", "kind": "tool", "name": "Read",
         "text": json.dumps({"file_path": "src/x.py"}, ensure_ascii=False)},
    ]


def test_the_final_result_gives_cost_tokens_and_how_the_session_ended():
    record = convert_claude.convert(as_text(STREAM))
    assert record["cli"] == "claude" and record["session_id"] == "s-1"
    assert record["usage"] == {"cost_usd": 1.5, "input_tokens": 100, "output_tokens": 20}
    assert record["end"] == {"status": "success", "detail": "success", "text": "done",
                             "permission_denials": 1}
    assert record["undetectable"] == []
    assert record["unrecognised_lines"] == 0


def test_a_stream_cut_before_its_result_has_no_usage_and_an_unknown_end():
    record = convert_claude.convert(as_text(STREAM[:4]))
    assert record["usage"] == {"cost_usd": None, "input_tokens": None, "output_tokens": None}
    assert record["end"]["status"] == "unknown"


def test_an_error_result_is_recorded_as_an_error_end():
    result = dict(STREAM[-1], subtype="error_max_turns", is_error=True)
    record = convert_claude.convert(as_text([STREAM[0], result]))
    assert record["end"]["status"] == "error"
    assert record["end"]["detail"] == "error_max_turns"


def test_lines_of_an_unknown_shape_are_counted_not_dropped_silently():
    record = convert_claude.convert(as_text(STREAM) + "garbage\n" + json.dumps([1]) + "\n")
    assert record["unrecognised_lines"] == 2


def test_the_command_line_writes_the_record_to_the_named_file(tmp_path):
    src = tmp_path / "run1.stdout"
    src.write_text(as_text(STREAM), encoding="utf-8")
    dst = tmp_path / "run1.record.json"
    assert convert_claude.main([str(src), str(dst)]) == 0
    assert json.loads(dst.read_text(encoding="utf-8"))["format"] == "workflow-trial-record/1"
