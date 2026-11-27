"""Tests for launch_developer.py: one request run as a fresh developer session."""

import importlib.util
import json
from pathlib import Path
import sys
import textwrap

import pytest

SPEC = importlib.util.spec_from_file_location(
    "ba0918_workflow_trial_launch_developer", Path(__file__).with_name("launch_developer.py")
)
launch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launch)


FAKE_DEVELOPER = textwrap.dedent(
    """
    import json, os, sys
    prompt = sys.argv[-1] if "--prompt-arg" in sys.argv else sys.stdin.read()
    print(json.dumps({"argv": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(),
                      "marker": os.environ.get("TRIAL_MARKER")}))
    sys.stderr.write("some warning\\n")
    sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
    """
)


@pytest.fixture
def kit(tmp_path):
    cli = tmp_path / "fake_dev.py"
    cli.write_text(FAKE_DEVELOPER, encoding="utf-8")
    workdir = tmp_path / "repo"
    workdir.mkdir()
    config = {
        "argv": [sys.executable, str(cli), "--model", "{{model}}", "--session-id", "{{session}}"],
        "stdin": True,
        "cwd": "{{workdir}}",
        "env": {"TRIAL_MARKER": "run {{run}}"},
        "vars": {"workdir": str(workdir)},
    }
    config_path = tmp_path / "developer.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    preface = tmp_path / "preface.txt"
    preface.write_text("Ask with {{ask_person}} \"<message>\".\n", encoding="utf-8")
    request = tmp_path / "r1.txt"
    request.write_text("Build the {{thing}} as written.\n", encoding="utf-8")
    records = tmp_path / "records"
    return {"config": config_path, "preface": preface, "request": request, "records": records,
            "workdir": workdir}


def run_once(kit, n=1, variables=None, clock_values=(1000.0, 1042.0)):
    clock = iter(clock_values)
    return launch.launch(
        kit["config"], kit["records"], n, kit["preface"], kit["request"],
        variables or {"model": "m-1", "ask_person": "person/ask-person"},
        clock=lambda: next(clock), new_id=lambda: "sess-1",
    )


def test_the_prompt_is_the_expanded_preface_followed_by_the_request_verbatim(kit):
    run_once(kit)
    prompt = (kit["records"] / "run1.prompt.txt").read_text(encoding="utf-8")
    assert prompt == 'Ask with person/ask-person "<message>".\n\nBuild the {{thing}} as written.\n'
    sent = json.loads((kit["records"] / "run1.stdout").read_text(encoding="utf-8"))
    assert sent["prompt"] == prompt


def test_the_launch_line_comes_from_the_kit_file_with_variables_filled_in(kit):
    run_once(kit)
    sent = json.loads((kit["records"] / "run1.stdout").read_text(encoding="utf-8"))
    assert sent["argv"] == ["--model", "m-1", "--session-id", "sess-1"]
    assert sent["cwd"] == str(kit["workdir"])
    assert sent["marker"] == "run 1"
    recorded = json.loads((kit["records"] / "run1.argv.json").read_text(encoding="utf-8"))
    assert recorded["argv"][-3:] == ["m-1", "--session-id", "sess-1"]


def test_the_run_leaves_its_times_exit_code_stderr_and_session_in_the_records(kit):
    summary = run_once(kit)
    r = kit["records"]
    assert (r / "run1.start").read_text().strip() == "1000.0"
    assert (r / "run1.end").read_text().strip() == "1042.0"
    assert (r / "run1.exit").read_text().strip() == "0"
    assert (r / "run1.session").read_text().strip() == "sess-1"
    assert "some warning" in (r / "run1.stderr").read_text(encoding="utf-8")
    assert summary == {"run": 1, "seconds": 42.0, "exit_code": 0}


def test_the_records_placeholder_is_an_absolute_path_when_given_relative(kit, monkeypatch):
    config = json.loads(kit["config"].read_text(encoding="utf-8"))
    config["argv"] += ["--records-at", "{{records}}"]
    kit["config"].write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.chdir(kit["records"].parent)
    kit["records"] = Path(kit["records"].name)
    run_once(kit)
    sent = json.loads((kit["records"] / "run1.stdout").read_text(encoding="utf-8"))
    given = Path(sent["argv"][sent["argv"].index("--records-at") + 1])
    assert given.is_absolute() and given == kit["records"].resolve()


def test_a_failing_developer_is_recorded_rather_than_raised(kit, monkeypatch):
    monkeypatch.setenv("FAKE_EXIT", "7")
    summary = run_once(kit)
    assert summary["exit_code"] == 7
    assert (kit["records"] / "run1.exit").read_text().strip() == "7"


def test_a_run_number_already_recorded_is_refused(kit):
    run_once(kit)
    with pytest.raises(launch.ConfigError):
        run_once(kit)


def test_the_prompt_can_be_passed_as_the_last_argument(kit):
    config = json.loads(kit["config"].read_text(encoding="utf-8"))
    config["stdin"] = False
    config["argv"] += ["--prompt-arg", "{{prompt}}"]
    kit["config"].write_text(json.dumps(config), encoding="utf-8")
    run_once(kit)
    sent = json.loads((kit["records"] / "run1.stdout").read_text(encoding="utf-8"))
    assert sent["prompt"].endswith("Build the {{thing}} as written.\n")


def test_a_placeholder_no_variable_fills_stops_the_launch_before_it_starts(kit):
    with pytest.raises(launch.ConfigError):
        run_once(kit, variables={"ask_person": "person/ask-person"})
    assert not (kit["records"] / "run1.start").exists()


def test_the_shipped_developer_presets_load_through_the_launch_loader():
    presets = Path(__file__).resolve().parent.parent / "presets"
    files = sorted(presets.glob("*.developer.json"))
    assert [f.name for f in files] == ["claude.developer.json", "codex.developer.json",
                                       "opencode.developer.json"]
    for f in files:
        config = launch.load_config(f)
        variables = dict(config["vars"], prompt="p", session="s", records="r", run="1")
        for key in ("model", "workdir", "instructions"):
            variables.setdefault(key, "x")
        launch.expand_all(config["argv"], variables)
        launch.expand(config["cwd"], variables)


# OpenCode documents neither stdin nor an option terminator for `run`; its presets keep the
# text positional and its preset page marks that 未確認 for the probe run to establish.
POSITIONAL_UNCONFIRMED = {"opencode"}


@pytest.mark.parametrize("cli", ["claude", "codex", "opencode"])
def test_no_shipped_preset_puts_the_text_where_a_leading_dash_reads_as_an_option(cli):
    presets = Path(__file__).resolve().parent.parent / "presets"
    developer = json.loads((presets / f"{cli}.developer.json").read_text(encoding="utf-8"))
    person = json.loads((presets / f"{cli}.person.json").read_text(encoding="utf-8"))
    lines = [(developer["argv"], developer.get("stdin"), "{{prompt}}"),
             (person["first"], person.get("stdin"), "{{message}}"),
             (person["resume"], person.get("stdin"), "{{message}}")]
    for argv, stdin, text in lines:
        if text not in argv:
            assert stdin, f"{cli}: the text is sent neither on stdin nor as an argument"
            continue
        guarded = "--" in argv[:argv.index(text)]
        assert guarded or cli in POSITIONAL_UNCONFIRMED, f"{cli}: {text} in option position"


def launch_main(kit, extra, capsys):
    code = launch.main(["--config", str(kit["config"]), "--records", str(kit["records"]),
                        "--run", "1", "--preface", str(kit["preface"]),
                        "--request", str(kit["request"]), "--var", "model=m",
                        "--var", "ask_person=p", *extra])
    return code, capsys.readouterr().err.strip().splitlines()


def test_a_cli_that_cannot_start_ends_with_one_line_and_leaves_the_run_number_free(kit, capsys):
    config = json.loads(kit["config"].read_text(encoding="utf-8"))
    good = list(config["argv"])
    config["argv"][0] = str(kit["workdir"] / "no-such-cli")
    kit["config"].write_text(json.dumps(config), encoding="utf-8")
    code, err = launch_main(kit, [], capsys)
    assert code == 2 and len(err) == 1
    config["argv"] = good
    kit["config"].write_text(json.dumps(config), encoding="utf-8")
    code, err = launch_main(kit, [], capsys)
    assert code == 0, err


def test_a_var_naming_a_built_in_ends_with_one_line_and_exit_2(kit, capsys):
    code, err = launch_main(kit, ["--var", "session=mine"], capsys)
    assert code == 2 and len(err) == 1
    assert not (kit["records"] / "run1.start").exists()
