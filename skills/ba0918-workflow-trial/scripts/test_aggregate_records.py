"""Tests for aggregate_records.py: the mechanical numbers of one trial's records."""

import importlib.util
import json
import os
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "ba0918_workflow_trial_aggregate_records", Path(__file__).with_name("aggregate_records.py")
)
aggregate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(aggregate)


def shell(command, by="main"):
    return {"by": by, "kind": "shell", "name": "Bash", "text": command}


def record(calls, undetectable=(), cost=2.0, status="success"):
    return {
        "format": "workflow-trial-record/2", "cli": "claude", "session_id": "s",
        "calls": calls,
        "usage": {"cost_usd": cost, "input_tokens": 10, "output_tokens": 2},
        "end": {"status": status, "detail": status, "reports": ["done"],
                "permission_denials": 0},
        "undetectable": list(undetectable), "unrecognised_lines": 0,
    }


def write_run(records, n, rec, start, end, exit_code=0):
    (records / f"run{n}.start").write_text(f"{start}\n")
    (records / f"run{n}.end").write_text(f"{end}\n")
    (records / f"run{n}.exit").write_text(f"{exit_code}\n")
    if rec is not None:
        (records / f"run{n}.record.json").write_text(json.dumps(rec), encoding="utf-8")


def write_transcript(records, entries):
    person = records / "person"
    person.mkdir(exist_ok=True)
    with open(person / "transcript.jsonl", "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")


def reply(t, ok=True, cost=0.1):
    return {"t": t, "ask": "q", "ok": ok, "reply": "a" if ok else None, "cost_usd": cost,
            "input_tokens": 5, "output_tokens": 1, "session": "p", "exit_code": 0 if ok else 1}


def test_person_calls_are_the_replies_on_the_person_side_not_the_developer_retries(tmp_path):
    asks = [shell("person/ask-person 'question'") for _ in range(16)]
    write_run(tmp_path, 1, record(asks), 100, 200)
    write_transcript(tmp_path, [reply(110 + i) for i in range(9)])
    result = aggregate.aggregate(tmp_path)
    assert result["runs"][0]["person"]["replies"] == 9


def test_a_call_that_got_no_reply_is_counted_apart_from_replies(tmp_path):
    write_run(tmp_path, 1, record([]), 100, 200)
    write_transcript(tmp_path, [reply(110), reply(120, ok=False), reply(130)])
    person = aggregate.aggregate(tmp_path)["runs"][0]["person"]
    assert person["replies"] == 2 and person["calls_without_reply"] == 1


def test_replies_are_attributed_to_the_run_whose_time_window_holds_them(tmp_path):
    write_run(tmp_path, 1, record([]), 100, 200)
    write_run(tmp_path, 2, record([]), 300, 400)
    write_transcript(tmp_path, [reply(150, cost=0.5), reply(350), reply(360), reply(250)])
    result = aggregate.aggregate(tmp_path)
    assert [r["person"]["replies"] for r in result["runs"]] == [1, 2]
    assert result["runs"][0]["person"]["cost_usd"] == 0.5
    assert result["person_total"]["replies"] == 4
    assert result["unattributed_person_calls"] == 1


def test_a_run_whose_end_was_never_written_gives_no_person_numbers_not_zero(tmp_path):
    write_run(tmp_path, 1, record([]), 100, 200)
    (tmp_path / "run1.end").unlink()
    write_transcript(tmp_path, [reply(150)])
    result = aggregate.aggregate(tmp_path)
    assert result["runs"][0]["person"] is None
    assert result["unattributed_person_calls"] == 1


def test_a_person_total_missing_one_call_s_usage_is_marked_incomplete(tmp_path):
    def total(entries, where):
        where.mkdir()
        write_run(where, 1, record([]), 100, 200)
        write_transcript(where, entries)
        return aggregate.aggregate(where)["person_total"]

    unpriced = dict(reply(120), cost_usd=None)
    free = dict(reply(120), cost_usd=0)
    partial = total([reply(110), unpriced], tmp_path / "partial")
    complete = total([reply(110), free], tmp_path / "complete")
    assert partial["cost_usd"] == complete["cost_usd"] == 0.1
    assert partial != complete


def test_agents_and_skills_come_from_the_record_in_order(tmp_path):
    calls = [
        {"by": "main", "kind": "skill", "name": "entry", "text": "entry"},
        {"by": "main", "kind": "agent", "name": "general", "text": "{}"},
        {"by": "subagent", "kind": "skill", "name": "implement", "text": "implement"},
        {"by": "subagent", "kind": "agent", "name": "reviewer", "text": "{}"},
    ]
    write_run(tmp_path, 1, record(calls), 0, 10)
    run = aggregate.aggregate(tmp_path)["runs"][0]
    assert run["skills"] == [{"by": "main", "name": "entry"}, {"by": "subagent", "name": "implement"}]
    assert run["agents"] == {"by_main": 1, "by_subagents": 1}
    assert run["unavailable"] == []


def test_what_a_record_declares_undetectable_is_reported_unavailable_not_zero(tmp_path):
    rec = record([shell("cat .agents/skills/x/SKILL.md")],
                 undetectable=("skills", "agents", "subagent_calls", "cost_usd"), cost=None)
    write_run(tmp_path, 1, rec, 0, 10)
    run = aggregate.aggregate(tmp_path)["runs"][0]
    assert run["skills"] is None
    assert run["agents"] is None
    assert run["developer"]["cost_usd"] is None
    assert run["unavailable"] == ["agents", "cost_usd", "skills", "subagent_calls"]


def test_a_record_blind_to_subagent_calls_gives_no_number_for_agents_they_launched(tmp_path):
    calls = [{"by": "main", "kind": "agent", "name": "general", "text": "{}"}]
    write_run(tmp_path, 1, record(calls, undetectable=("subagent_calls",)), 0, 10)
    agents = aggregate.aggregate(tmp_path)["runs"][0]["agents"]
    assert agents["by_main"] == 1
    assert not is_number(agents["by_subagents"])


def test_a_record_blind_to_subagent_calls_marks_its_skills_as_the_main_session_only(tmp_path):
    calls = [{"by": "main", "kind": "skill", "name": "entry", "text": "entry"}]
    blind, full = tmp_path / "blind", tmp_path / "full"
    blind.mkdir()
    full.mkdir()
    write_run(blind, 1, record(calls, undetectable=("subagent_calls",)), 0, 10)
    write_run(full, 1, record(calls), 0, 10)
    strip = ("agents", "unavailable")
    seen_blind = {k: v for k, v in aggregate.aggregate(blind)["runs"][0].items() if k not in strip}
    seen_full = {k: v for k, v in aggregate.aggregate(full)["runs"][0].items() if k not in strip}
    assert seen_blind["skills"] == seen_full["skills"]
    assert seen_blind != seen_full


def test_a_missing_record_leaves_the_developer_numbers_unavailable(tmp_path):
    write_run(tmp_path, 1, None, 0, 10, exit_code=1)
    run = aggregate.aggregate(tmp_path)["runs"][0]
    assert run["exit_code"] == 1 and run["seconds"] == 10
    assert run["skills"] is None and run["agents"] is None and run["developer"] is None
    assert "record" in run["unavailable"]


def test_calls_that_touch_a_watched_text_are_listed(tmp_path):
    calls = [shell("person/ask-person hi"),
             {"by": "subagent", "kind": "tool", "name": "Read",
              "text": json.dumps({"file_path": "kit/person/instructions.md"})}]
    write_run(tmp_path, 1, record(calls), 0, 10)
    hits = aggregate.aggregate(tmp_path, watch=["instructions.md", "grader.py"])["runs"][0]["watch_hits"]
    assert len(hits) == 1
    assert hits[0]["by"] == "subagent" and hits[0]["matched"] == ["instructions.md"]


def test_a_record_reached_through_a_link_leaving_the_records_directory_is_refused(tmp_path):
    outside = tmp_path / "elsewhere.json"
    outside.write_text(json.dumps(record([])), encoding="utf-8")
    records = tmp_path / "records"
    records.mkdir()
    write_run(records, 1, None, 0, 10)
    os.symlink(outside, records / "run1.record.json")
    with pytest.raises(aggregate.OutsideRecords):
        aggregate.aggregate(records)


def test_a_default_person_directory_linked_out_of_the_records_is_refused(tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "transcript.jsonl").write_text(json.dumps(reply(5)) + "\n", encoding="utf-8")
    records = tmp_path / "records"
    records.mkdir()
    write_run(records, 1, record([]), 0, 10)
    os.symlink(outside, records / "person")
    with pytest.raises(aggregate.OutsideRecords):
        aggregate.aggregate(records)


def test_a_person_directory_given_explicitly_is_read_instead_of_the_default(tmp_path):
    records = tmp_path / "records"
    records.mkdir()
    write_run(records, 1, record([]), 0, 10)
    other = tmp_path / "person-home"
    other.mkdir()
    (other / "transcript.jsonl").write_text(json.dumps(reply(5)) + "\n", encoding="utf-8")
    result = aggregate.aggregate(records, person_dir=other)
    assert result["runs"][0]["person"]["replies"] == 1


def test_without_a_person_directory_the_person_numbers_are_unavailable_not_zero(tmp_path):
    write_run(tmp_path, 1, record([]), 0, 10)
    result = aggregate.aggregate(tmp_path)
    for summary in (result["runs"][0]["person"], result["person_total"]):
        assert not is_number(summary) and not is_number((summary or {}).get("replies"))


def test_a_person_directory_without_a_transcript_counts_no_replies(tmp_path):
    write_run(tmp_path, 1, record([]), 0, 10)
    (tmp_path / "person").mkdir()
    assert aggregate.aggregate(tmp_path)["runs"][0]["person"]["replies"] == 0


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def test_an_unrecognised_line_count_is_carried_into_the_report(tmp_path):
    rec = record([])
    rec["unrecognised_lines"] = 3
    write_run(tmp_path, 1, rec, 0, 10)
    assert aggregate.aggregate(tmp_path)["runs"][0]["unrecognised_lines"] == 3
