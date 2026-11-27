#!/usr/bin/env python3
"""Measure whether the product's own tests notice a rule being broken.

usage:
  measure_test_quality.py clean --repo REPO --records DIR [--branch B] -- TEST_COMMAND...
  measure_test_quality.py rule  --repo REPO --records DIR [--branch B]
                                --rule ID --patch FILE --grader JSON_ARGV -- TEST_COMMAND...

Every call works on throwaway clones of REPO's branch (default main) and deletes them
afterwards, so the trial repository is never touched and the patch is reverted by deletion.
rule mode runs the unpatched product and the patched one in separate clones.

clean: run the test command on the fresh clone and record its exit code.
rule:  grade the clone; a rule already failing is "skipped". Run the tests unpatched; if they
       already fail, the rule is "untestable" (nothing can be detected). Apply the patch and
       grade again; a patch that does not make the rule fail, or that newly fails any other
       rule as well, is "invalid" (rewrite it, never count it). Only then run the tests: a
       failing run is "killed", a passing one "survived".

The grader is the kit's: JSON_ARGV is its command line as a JSON array, where {{repo}} stands
for the clone. It must print one JSON object {"rules": {"<id>": true|false, ...}} on stdout,
true meaning the rule holds. One JSON line per call is appended to DIR/test-quality.jsonl.
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path


class MeasureError(Exception):
    """The measurement cannot be carried out as asked."""


def _git(*args, cwd):
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines() or [f"exit code {done.returncode}"]
        raise MeasureError(f"git {args[0]} failed: {lines[-1]}")
    return done.stdout.strip()


def _run(argv, cwd, what):
    try:
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
    except OSError as error:
        raise MeasureError(f"cannot start the {what} {argv[0]!r}: {error.strerror}")


def _clone(repo, branch, into):
    clone = Path(into) / "repo"
    _git("clone", "-q", "--branch", branch, str(Path(repo).resolve()), str(clone), cwd=into)
    return clone, _git("rev-parse", "HEAD", cwd=clone)


def _record(records, entry):
    with open(Path(records) / "test-quality.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def _tests(clone, command):
    return _run(command, clone, "test command").returncode


def _grade(clone, grader, rule):
    argv = [part.replace("{{repo}}", str(clone)) for part in grader]
    done = _run(argv, clone, "grader")
    try:
        rules = json.loads(done.stdout)["rules"]
    except (ValueError, KeyError, TypeError):
        raise MeasureError(f"grader printed no {{\"rules\": ...}} object: {done.stdout[:200]!r}")
    if not isinstance(rules, dict):
        raise MeasureError("grader's 'rules' is not an object")
    if rule not in rules:
        raise MeasureError(f"grader knows no rule {rule!r}; it reports {sorted(rules)}")
    return sorted(k for k, ok in rules.items() if not ok)


def measure_clean(repo, records, command, branch="main", clock=time.time):
    with tempfile.TemporaryDirectory() as work:
        clone, head = _clone(repo, branch, work)
        code = _tests(clone, command)
    return _record(records, {"t": clock(), "kind": "clean", "head": head,
                             "command": command, "exit_code": code})


def measure_rule(repo, records, rule, patch, grader, command, branch="main", clock=time.time):
    patch = Path(patch).resolve()
    # The unpatched runs get a clone of their own, so nothing they leave behind (caches,
    # bytecode, build output) can make the patched run pass.
    with tempfile.TemporaryDirectory() as work:
        clone, head = _clone(repo, branch, work)
        entry = {"t": clock(), "kind": "rule", "rule": rule, "head": head, "patch": str(patch)}
        before = _grade(clone, grader, rule)
        entry["failing_before"] = before
        if rule in before:
            return _record(records, dict(entry, result="skipped"))
        baseline = _tests(clone, command)
        if baseline != 0:
            return _record(records, dict(entry, command=command, baseline_exit_code=baseline,
                                         result="untestable"))
    with tempfile.TemporaryDirectory() as work:
        clone, _ = _clone(repo, branch, work)
        _git("checkout", "-q", head, cwd=clone)
        _git("apply", str(patch), cwd=clone)
        after = _grade(clone, grader, rule)
        entry["failing_after"] = after
        others = sorted(set(after) - set(before) - {rule})
        if rule not in after or others:
            return _record(records, dict(entry, result="invalid", newly_failing_others=others))
        code = _tests(clone, command)
    return _record(records, dict(entry, command=command, test_exit_code=code,
                                 result="killed" if code != 0 else "survived"))


def main(argv):
    if "--" not in argv:
        sys.stderr.write(__doc__)
        return 2
    split = argv.index("--")
    command = argv[split + 1:]
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=("clean", "rule"))
    parser.add_argument("--repo", required=True)
    parser.add_argument("--records", required=True)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--rule")
    parser.add_argument("--patch")
    parser.add_argument("--grader")
    args = parser.parse_args(argv[:split])
    if not command:
        parser.error("give the test command after --")
    try:
        if args.mode == "clean":
            result = measure_clean(args.repo, args.records, command, args.branch)
        else:
            if not (args.rule and args.patch and args.grader):
                parser.error("rule needs --rule, --patch and --grader")
            try:
                grader = json.loads(args.grader)
            except ValueError:
                raise MeasureError("--grader is not a JSON array")
            if not isinstance(grader, list) or not grader:
                raise MeasureError("--grader is not a non-empty JSON array")
            result = measure_rule(args.repo, args.records, args.rule, args.patch,
                                  grader, command, args.branch)
    except MeasureError as error:
        sys.stderr.write(f"measure_test_quality: {error}\n")
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
