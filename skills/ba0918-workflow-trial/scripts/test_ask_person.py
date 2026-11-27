"""Tests for ask_person.py: the person role answering the developer synchronously."""

import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import textwrap

import pytest

SPEC = importlib.util.spec_from_file_location(
    "ba0918_workflow_trial_ask_person", Path(__file__).with_name("ask_person.py")
)
ask_person = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ask_person)


FAKE_CLAUDE = textwrap.dedent(
    """
    import json, sys
    args = sys.argv[1:]
    message = sys.stdin.read()
    log = args[args.index("--log") + 1]
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"args": args, "stdin": message}) + "\\n")
    if "FAIL" in message:
        sys.stderr.write("upstream overloaded\\n")
        sys.exit(3)
    sid = args[args.index("--sid") + 1]
    print(json.dumps({"type": "result", "is_error": False, "result": "reply to " + message,
                      "session_id": sid, "total_cost_usd": 0.25,
                      "usage": {"input_tokens": 10, "output_tokens": 4}}))
    """
)


def make_config(tmp_path, parse="claude-json", script=FAKE_CLAUDE):
    cli = tmp_path / "fake_cli.py"
    cli.write_text(script, encoding="utf-8")
    log = tmp_path / "cli-log.jsonl"
    return {
        "parse": parse,
        "first": [sys.executable, str(cli), "--log", str(log), "--model", "{{model}}",
                  "--new", "--sid", "{{session}}"],
        "resume": [sys.executable, str(cli), "--log", str(log), "--model", "{{model}}",
                   "--resume", "--sid", "{{session}}"],
        "stdin": True,
        "cwd": str(tmp_path),
        "vars": {"model": "cheap-model"},
    }, log


def install(tmp_path, config):
    home = tmp_path / "person"
    preset = tmp_path / "person.json"
    preset.write_text(json.dumps(config), encoding="utf-8")
    ask_person.install(home, preset, {})
    return home


def transcript(home):
    lines = (home / "transcript.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def clock_from(values):
    it = iter(values)
    return lambda: next(it)


def test_install_copies_the_script_and_writes_an_executable_wrapper(tmp_path):
    config, _ = make_config(tmp_path)
    home = install(tmp_path, config)
    assert (home / "ask_person.py").read_bytes() == Path(ask_person.__file__).read_bytes()
    wrapper = home / "ask-person"
    assert wrapper.stat().st_mode & stat.S_IXUSR
    assert str(home / "ask_person.py") in wrapper.read_text(encoding="utf-8")
    assert json.loads((home / "config.json").read_text(encoding="utf-8"))["parse"] == "claude-json"


@pytest.mark.parametrize("home_name", ["person", "it's person"])
def test_the_installed_wrapper_answers_from_another_directory_with_the_message_literal(
        tmp_path, monkeypatch, home_name):
    config, _ = make_config(tmp_path)
    preset = tmp_path / "person.json"
    preset.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    wrapper = ask_person.install(Path(home_name), preset, {})
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    message = "Is $(echo expanded) or `echo this` kept?"
    done = subprocess.run([str(Path(wrapper).resolve())], cwd=elsewhere, input=message,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "reply to " + message


def test_install_merges_given_variables_over_the_preset_ones(tmp_path):
    config, _ = make_config(tmp_path)
    preset = tmp_path / "person.json"
    preset.write_text(json.dumps(config), encoding="utf-8")
    home = tmp_path / "person"
    ask_person.install(home, preset, {"model": "chosen-model", "repo": "trial/repo"})
    written = json.loads((home / "config.json").read_text(encoding="utf-8"))
    assert written["vars"] == {"model": "chosen-model", "repo": "trial/repo"}


def test_first_call_starts_a_session_and_later_calls_resume_it(tmp_path):
    config, log = make_config(tmp_path)
    home = install(tmp_path, config)
    ids = iter(["11111111-aaaa", "should-not-be-used"])
    assert ask_person.ask(home, "Q1", clock=clock_from([100.0]), new_id=lambda: next(ids)) == "reply to Q1"
    assert ask_person.ask(home, "Q2", clock=clock_from([200.0]), new_id=lambda: next(ids)) == "reply to Q2"
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert "--new" in calls[0]["args"] and "11111111-aaaa" in calls[0]["args"]
    assert "--resume" in calls[1]["args"] and "11111111-aaaa" in calls[1]["args"]
    assert "cheap-model" in calls[0]["args"]
    assert (home / "session").read_text(encoding="utf-8").strip() == "11111111-aaaa"


def test_each_reply_is_recorded_with_its_question_time_and_cost(tmp_path):
    config, _ = make_config(tmp_path)
    home = install(tmp_path, config)
    ask_person.ask(home, "Which month?", clock=clock_from([123.5]), new_id=lambda: "s1")
    [entry] = transcript(home)
    assert entry["t"] == 123.5
    assert entry["ask"] == "Which month?"
    assert entry["ok"] is True
    assert entry["reply"] == "reply to Which month?"
    assert entry["cost_usd"] == 0.25
    assert entry["input_tokens"] == 10 and entry["output_tokens"] == 4


def test_a_failed_call_is_recorded_as_no_reply_and_raises(tmp_path):
    config, _ = make_config(tmp_path)
    home = install(tmp_path, config)
    with pytest.raises(ask_person.NoReply):
        ask_person.ask(home, "FAIL please", clock=clock_from([5.0]), new_id=lambda: "s1")
    [entry] = transcript(home)
    assert entry["ok"] is False and entry["reply"] is None and entry["exit_code"] == 3
    assert not (home / "session").exists()
    assert "upstream overloaded" in (home / "stderr.log").read_text(encoding="utf-8")


def test_the_session_survives_a_failed_call_between_two_replies(tmp_path):
    config, log = make_config(tmp_path)
    home = install(tmp_path, config)
    ask_person.ask(home, "Q1", clock=clock_from([1.0]), new_id=lambda: "keep")
    with pytest.raises(ask_person.NoReply):
        ask_person.ask(home, "FAIL", clock=clock_from([2.0]), new_id=lambda: "other")
    ask_person.ask(home, "Q1 again", clock=clock_from([3.0]), new_id=lambda: "other")
    last = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert "--resume" in last["args"] and "keep" in last["args"]


def test_a_session_id_reported_by_the_cli_replaces_the_assigned_one(tmp_path):
    script = FAKE_CLAUDE.replace('sid = args[args.index("--sid") + 1]', 'sid = "cli-chosen"')
    config, _ = make_config(tmp_path, script=script)
    home = install(tmp_path, config)
    ask_person.ask(home, "Q", clock=clock_from([1.0]), new_id=lambda: "assigned")
    assert (home / "session").read_text(encoding="utf-8").strip() == "cli-chosen"


def test_an_unknown_placeholder_is_refused_before_anything_runs(tmp_path):
    config, log = make_config(tmp_path)
    config["first"].append("{{nowhere}}")
    home = install(tmp_path, config)
    with pytest.raises(ask_person.ConfigError):
        ask_person.ask(home, "Q", clock=clock_from([1.0]), new_id=lambda: "s")
    assert not log.exists()


def test_the_message_can_be_passed_as_an_argument_instead_of_stdin(tmp_path):
    config, log = make_config(tmp_path)
    config["stdin"] = False
    config["first"].append("{{message}}")
    home = install(tmp_path, config)
    ask_person.ask(home, "as arg", clock=clock_from([1.0]), new_id=lambda: "s")
    call = json.loads(log.read_text(encoding="utf-8"))
    assert call["args"][-1] == "as arg" and call["stdin"] == ""


@pytest.mark.parametrize(
    "parse, stdout, expected",
    [
        (
            "claude-json",
            json.dumps({"result": "hi", "session_id": "c1", "total_cost_usd": 0.5,
                        "is_error": False, "usage": {"input_tokens": 3, "output_tokens": 2}}),
            {"ok": True, "reply": "hi", "session": "c1", "cost_usd": 0.5,
             "input_tokens": 3, "output_tokens": 2},
        ),
        (
            "codex-jsonl",
            "\n".join(json.dumps(e) for e in [
                {"type": "thread.started", "thread_id": "t1"},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "first"}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "final"}},
                {"type": "turn.completed", "usage": {"input_tokens": 7, "output_tokens": 1}},
            ]),
            {"ok": True, "reply": "final", "session": "t1", "cost_usd": None,
             "input_tokens": 7, "output_tokens": 1},
        ),
        (
            "opencode-json",
            "\n".join(json.dumps(e) for e in [
                {"type": "text", "sessionID": "ses_1", "part": {"type": "text", "text": "a"}},
                {"type": "text", "sessionID": "ses_1", "part": {"type": "text", "text": "b"}},
                {"type": "step_finish", "sessionID": "ses_1",
                 "part": {"cost": 0.1, "tokens": {"input": 5, "output": 6}}},
            ]),
            {"ok": True, "reply": "a\nb", "session": "ses_1", "cost_usd": 0.1,
             "input_tokens": 5, "output_tokens": 6},
        ),
        (
            "text",
            "plain answer\n",
            {"ok": True, "reply": "plain answer", "session": None, "cost_usd": None,
             "input_tokens": None, "output_tokens": None},
        ),
    ],
)
def test_each_output_form_yields_the_reply_session_and_usage(parse, stdout, expected):
    assert ask_person.parse_output(parse, stdout) == expected


def test_an_error_result_from_claude_is_not_a_reply():
    out = json.dumps({"result": "", "is_error": True, "session_id": "c1"})
    assert ask_person.parse_output("claude-json", out)["ok"] is False


def test_output_that_carries_no_reply_is_not_a_reply():
    assert ask_person.parse_output("codex-jsonl", "not json at all")["ok"] is False


def test_an_unknown_output_form_is_a_configuration_error():
    with pytest.raises(ask_person.ConfigError):
        ask_person.parse_output("telepathy", "")


def test_the_shipped_person_presets_load_and_name_only_known_placeholders():
    presets = Path(__file__).resolve().parent.parent / "presets"
    files = sorted(presets.glob("*.person.json"))
    assert [f.name for f in files] == ["claude.person.json", "codex.person.json",
                                       "opencode.person.json"]
    for f in files:
        config = ask_person.load_config(f)
        variables = dict(config["vars"], message="m", session="s", home="h")
        for key in ("model", "repo", "instructions"):
            variables.setdefault(key, "x")
        for argv in (config["first"], config["resume"]):
            ask_person.expand_all(argv, variables)
        ask_person.parse_output(config["parse"], "")


def person_main(argv, capsys):
    code = ask_person.main([str(a) for a in argv])
    return code, capsys.readouterr().err.strip().splitlines()


def test_asking_a_home_that_was_never_installed_ends_with_one_line_and_exit_2(tmp_path, capsys):
    code, err = person_main(["ask", "--home", tmp_path / "nowhere", "hello"], capsys)
    assert code == 2 and len(err) == 1


def test_asking_with_a_broken_configuration_ends_with_one_line_and_exit_2(tmp_path, capsys):
    config, _ = make_config(tmp_path)
    home = install(tmp_path, config)
    (home / "config.json").write_text("{not json", encoding="utf-8")
    code, err = person_main(["ask", "--home", home, "hello"], capsys)
    assert code == 2 and len(err) == 1


def test_a_cli_that_cannot_start_ends_with_one_line_and_exit_2(tmp_path, capsys):
    config, _ = make_config(tmp_path)
    config["first"][0] = str(tmp_path / "no-such-cli")
    home = install(tmp_path, config)
    code, err = person_main(["ask", "--home", home, "hello"], capsys)
    assert code == 2 and len(err) == 1


@pytest.mark.parametrize("extra", [["--vars", "model=x"], ["--var", "session=x"],
                                   ["--var", "novalue"]])
def test_install_refuses_a_misspelt_option_or_a_bad_var_with_one_line(tmp_path, capsys, extra):
    config, _ = make_config(tmp_path)
    preset = tmp_path / "person.json"
    preset.write_text(json.dumps(config), encoding="utf-8")
    code, err = person_main(["install", "--home", tmp_path / "p", "--config", preset, *extra],
                            capsys)
    assert code == 2 and len(err) == 1


def test_install_with_a_missing_configuration_file_ends_with_one_line(tmp_path, capsys):
    code, err = person_main(["install", "--home", tmp_path / "p", "--config",
                             tmp_path / "absent.json"], capsys)
    assert code == 2 and len(err) == 1
