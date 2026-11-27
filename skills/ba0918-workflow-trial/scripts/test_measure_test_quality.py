"""Tests for measure_test_quality.py, run against a real git repository and a toy product."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import textwrap

import pytest

SPEC = importlib.util.spec_from_file_location(
    "ba0918_workflow_trial_measure_test_quality",
    Path(__file__).with_name("measure_test_quality.py"),
)
mtq = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mtq)

PRODUCT = textwrap.dedent(
    """
    # the product
    def double(x):
        return x * 2


    def neg(x):
        return -x
    """
)

# The product's own test covers double() only, so breaking neg() survives it.
PRODUCT_TEST = "from rules import double\nassert double(3) == 6\n"

GRADER = textwrap.dedent(
    """
    import json, sys
    sys.path.insert(0, sys.argv[1])
    import rules
    print(json.dumps({"rules": {"D": rules.double(2) == 4, "N": rules.neg(1) == -1,
                                "Z": False}}))
    """
)


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def trial(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "rules.py").write_text(PRODUCT, encoding="utf-8")
    (repo / "check.py").write_text(PRODUCT_TEST, encoding="utf-8")
    git("init", "-q", "-b", "main", cwd=repo)
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "add", ".", cwd=repo)
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "init",
        cwd=repo)
    kit = tmp_path / "kit"
    kit.mkdir()
    (kit / "grader.py").write_text(GRADER, encoding="utf-8")
    patches = tmp_path / "patches"
    patches.mkdir()
    for name, old, new in [("D", "x * 2", "x * 3"), ("N", "-x", "x"),
                           ("noop", "# the product", "# the product, reworded")]:
        broken = PRODUCT.replace(old, new)
        (repo / "rules.py").write_text(broken, encoding="utf-8")
        diff = subprocess.run(["git", "diff"], cwd=repo, capture_output=True, text=True).stdout
        (patches / f"{name}.diff").write_text(diff, encoding="utf-8")
        git("checkout", "--", "rules.py", cwd=repo)
    records = tmp_path / "records"
    records.mkdir()
    return {"repo": repo, "records": records, "patches": patches,
            "grader": [sys.executable, str(kit / "grader.py"), "{{repo}}"],
            "test": [sys.executable, "check.py"]}


def mutate(trial, rule, patch):
    return mtq.measure_rule(trial["repo"], trial["records"], rule,
                            trial["patches"] / f"{patch}.diff", trial["grader"], trial["test"],
                            clock=lambda: 1.0)


def logged(trial):
    path = trial["records"] / "test-quality.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_a_patch_that_breaks_a_rule_the_tests_cover_is_killed(trial):
    result = mutate(trial, "D", "D")
    assert result["result"] == "killed"
    assert result["failing_after"] == ["D", "Z"]
    assert result["test_exit_code"] != 0


def test_a_patch_that_breaks_a_rule_the_tests_miss_survives(trial):
    result = mutate(trial, "N", "N")
    assert result["result"] == "survived" and result["test_exit_code"] == 0


def test_a_patch_the_grader_does_not_see_break_the_rule_is_invalid_and_runs_no_tests(trial):
    result = mutate(trial, "D", "noop")
    assert result["result"] == "invalid"
    assert "test_exit_code" not in result


def test_a_rule_failing_before_any_patch_is_skipped(trial):
    result = mutate(trial, "Z", "D")
    assert result["result"] == "skipped"
    assert "test_exit_code" not in result


# A test command that passes whenever an earlier run left its marker behind, the way stale
# caches can make a later run pass.
STATEFUL_TEST = (
    "import os, subprocess, sys\n"
    "if os.path.exists('.left-behind'): sys.exit(0)\n"
    "open('.left-behind', 'w').close()\n"
    "sys.exit(subprocess.run([sys.executable, 'check.py']).returncode)\n"
)


def test_nothing_the_unpatched_test_run_leaves_behind_reaches_the_patched_run(trial):
    trial["test"] = [sys.executable, "-c", STATEFUL_TEST]
    assert mutate(trial, "D", "D")["result"] == "killed"


def test_tests_that_fail_before_any_patch_measure_nothing_and_are_not_killed(trial):
    trial["test"] = [sys.executable, "-c", "raise SystemExit(1)"]
    result = mutate(trial, "D", "D")
    assert result["result"] not in ("killed", "survived")
    assert result["result"] != "invalid" and result["result"] != "skipped"


def test_a_patch_that_newly_fails_another_rule_too_is_not_a_measurement_of_one(trial):
    both = PRODUCT.replace("x * 2", "x * 3").replace("-x", "x")
    (trial["repo"] / "rules.py").write_text(both, encoding="utf-8")
    diff = subprocess.run(["git", "diff"], cwd=trial["repo"], capture_output=True,
                          text=True).stdout
    git("checkout", "--", "rules.py", cwd=trial["repo"])
    (trial["patches"] / "DN.diff").write_text(diff, encoding="utf-8")
    result = mutate(trial, "D", "DN")
    assert result["result"] == "invalid"
    assert "test_exit_code" not in result
    assert "N" in result["failing_after"]


def test_a_rule_the_grader_does_not_know_is_refused(trial):
    with pytest.raises(mtq.MeasureError):
        mutate(trial, "Q", "D")


def test_each_measurement_is_appended_to_the_records(trial):
    mutate(trial, "D", "D")
    mutate(trial, "N", "N")
    assert [e["result"] for e in logged(trial)] == ["killed", "survived"]
    assert logged(trial)[0]["rule"] == "D" and logged(trial)[0]["head"]


def test_the_trial_repository_is_left_untouched(trial):
    before = subprocess.run(["git", "rev-parse", "HEAD"], cwd=trial["repo"],
                            capture_output=True, text=True).stdout
    mutate(trial, "D", "D")
    status = subprocess.run(["git", "status", "--porcelain"], cwd=trial["repo"],
                            capture_output=True, text=True).stdout
    after = subprocess.run(["git", "rev-parse", "HEAD"], cwd=trial["repo"],
                           capture_output=True, text=True).stdout
    assert status == "" and before == after
    assert (trial["repo"] / "rules.py").read_text(encoding="utf-8") == PRODUCT


def test_the_clean_run_records_whether_the_documented_command_passes_on_a_fresh_clone(trial):
    result = mtq.measure_clean(trial["repo"], trial["records"], trial["test"], clock=lambda: 1.0)
    assert result["kind"] == "clean" and result["exit_code"] == 0
    failing = mtq.measure_clean(trial["repo"], trial["records"],
                                [sys.executable, "-c", "raise SystemExit(4)"], clock=lambda: 1.0)
    assert failing["exit_code"] == 4


def test_a_grader_output_without_a_rules_object_is_refused(trial):
    trial["grader"] = [sys.executable, "-c", "print('{}')"]
    with pytest.raises(mtq.MeasureError):
        mutate(trial, "D", "D")


def run_main(argv, capsys):
    code = mtq.main([str(a) for a in argv])
    return code, capsys.readouterr().err.strip().splitlines()


def test_a_patch_that_does_not_apply_ends_with_one_line_and_exit_2(trial, capsys):
    (trial["patches"] / "broken.diff").write_text("not a diff at all\n", encoding="utf-8")
    code, err = run_main(["rule", "--repo", trial["repo"], "--records", trial["records"],
                          "--rule", "D", "--patch", trial["patches"] / "broken.diff",
                          "--grader", json.dumps(trial["grader"]), "--", *trial["test"]],
                         capsys)
    assert code == 2 and len(err) == 1


def test_a_branch_that_does_not_exist_ends_with_one_line_and_exit_2(trial, capsys):
    code, err = run_main(["clean", "--repo", trial["repo"], "--records", trial["records"],
                          "--branch", "no-such-branch", "--", *trial["test"]], capsys)
    assert code == 2 and len(err) == 1
