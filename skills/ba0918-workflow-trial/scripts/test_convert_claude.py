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
     "usage": {"input_tokens": 100, "output_tokens": 20},
     "modelUsage": {"model-a": {"inputTokens": 130, "outputTokens": 45, "costUSD": 1.5}}},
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
    assert record["usage"] == {"cost_usd": 1.5, "input_tokens": 130, "output_tokens": 45}
    assert record["end"]["status"] == "success" and record["end"]["detail"] == "success"
    assert record["end"]["reports"] == ["done"]
    assert record["end"]["permission_denials"] == 1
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


def result(text, cost, since, denials=0, subtype="success"):
    """A result line; `since` is this continuation's share of the whole run's usage."""
    return {"type": "result", "subtype": subtype, "is_error": subtype != "success",
            "session_id": "s-2", "result": text, "total_cost_usd": cost,
            "permission_denials": [{"tool_name": "Bash"}] * denials,
            "usage": {"input_tokens": 1, "output_tokens": 1}, "since": since}


def cumulative(results):
    """Give each result the running total of usage per model, as the CLI reports it."""
    total, out = {}, []
    for r in results:
        for model, (i, o) in r.pop("since").items():
            ti, to = total.get(model, (0, 0))
            total[model] = (ti + i, to + o)
        r["modelUsage"] = {m: {"inputTokens": i, "outputTokens": o, "costUSD": 0.0}
                           for m, (i, o) in total.items()}
        out.append(r)
    return out


def woken_again_stream():
    """A developer that ended its turn with a background subagent running and was woken twice."""
    results = cumulative([
        result("waiting for the reviewer", 1.0, {"model-a": (50, 400), "model-b": (30, 300)}),
        result("reviewer reported; fixing", 1.4, {"model-a": (10, 80)}, denials=1),
        result("all requests done", 1.6, {"model-a": (5, 20)}),
    ])
    return [STREAM[0], tool_use("Agent", {"subagent_type": "general-purpose"}), results[0],
            {"type": "user", "message": {"content": []}}, results[1],
            tool_use("Bash", {"command": "git commit"}), results[2]]


def test_every_final_report_of_a_woken_again_session_is_kept_in_order():
    record = convert_claude.convert(as_text(woken_again_stream()))
    assert record["end"]["reports"] == ["waiting for the reviewer",
                                        "reviewer reported; fixing", "all requests done"]
    assert record["end"]["status"] == "success"


def test_tokens_and_cost_cover_the_whole_run_across_continuations_and_models():
    record = convert_claude.convert(as_text(woken_again_stream()))
    assert record["usage"]["cost_usd"] == 1.6
    assert record["usage"]["input_tokens"] == 95
    assert record["usage"]["output_tokens"] == 800
    assert "tokens" not in record["undetectable"]


def test_permission_denials_are_counted_over_every_continuation():
    record = convert_claude.convert(as_text(woken_again_stream()))
    assert record["end"]["permission_denials"] == 1


def test_tokens_are_undetectable_when_the_result_gives_no_whole_run_total():
    stream = [dict(e) for e in woken_again_stream()]
    del stream[-1]["modelUsage"]
    record = convert_claude.convert(as_text(stream))
    assert record["usage"]["input_tokens"] is None and record["usage"]["output_tokens"] is None
    assert "tokens" in record["undetectable"]
    assert record["usage"]["cost_usd"] == 1.6


def test_tokens_are_undetectable_when_one_model_of_the_total_lacks_its_count():
    stream = woken_again_stream()
    del stream[-1]["modelUsage"]["model-b"]["outputTokens"]
    record = convert_claude.convert(as_text(stream))
    assert record["usage"]["input_tokens"] is None and record["usage"]["output_tokens"] is None
    assert "tokens" in record["undetectable"]


def test_lines_of_an_unknown_shape_are_counted_not_dropped_silently():
    record = convert_claude.convert(as_text(STREAM) + "garbage\n" + json.dumps([1]) + "\n")
    assert record["unrecognised_lines"] == 2


def test_rate_limit_progress_and_wakeup_events_are_not_counted_as_unrecognised():
    noise = [{"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}},
             {"type": "tool_progress", "tool_name": "Agent", "heartbeat": True},
             {"type": "command_lifecycle", "state": "started", "wakeup_source": "loop_wakeup"},
             {"type": "command_lifecycle", "state": "completed"}]
    record = convert_claude.convert(as_text(STREAM[:1] + noise + STREAM[1:]))
    assert record["unrecognised_lines"] == 0
    assert len(record["calls"]) == 5


def test_an_event_type_never_seen_before_is_still_counted():
    record = convert_claude.convert(as_text(STREAM + [{"type": "brand_new_event"}]))
    assert record["unrecognised_lines"] == 1


def test_the_command_line_writes_the_record_to_the_named_file(tmp_path):
    src = tmp_path / "run1.stdout"
    src.write_text(as_text(STREAM), encoding="utf-8")
    dst = tmp_path / "run1.record.json"
    assert convert_claude.main([str(src), str(dst)]) == 0
    assert json.loads(dst.read_text(encoding="utf-8"))["format"] == "workflow-trial-record/2"
