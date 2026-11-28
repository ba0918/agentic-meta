# Running a trial

`R` below is the run's record directory and `S` this skill's directory.

## Steps

1. Choose the run id: the start time, `YYYYMMDD-HHMMSS` (for example `20261127-222218`).
   `R` is `.agents/trials/<kit>/<run-id>/` in the host's repository. It is never committed —
   it holds the person-role exchange and absolute paths of the environment — so check that
   git ignores it before writing there.
2. Build a fresh trial repository with the kit's setup. Compare each selected CLI's version
   with the kit's; if one differs, run the kit's probes again first, in
   `.agents/trials/<kit>/<run-id>-probe/`, and write the version, the lines probed and the
   outcome there. The kit's protocol is not changed and the run goes on; bringing its version
   and probe entries up to date is a kit change, approved before a later run.
3. State the estimate in one line: the same kit's previous cost and time, or "未測定" with the
   range seen for other kits (a feature-sized request: 5–15 USD, 20–60 minutes). When the
   developer runs without isolation, say so in this line.
4. Send one request, each in a fresh developer session:

   ```sh
   python3 S/scripts/launch_developer.py --config <kit>/developer.json --records R --run <n> \
     --preface <kit>/preface.txt --request <kit>/requests/<file> --var model=<model> [--var ...]
   python3 S/scripts/convert_<cli>.py R/run<n>.stdout R/run<n>.record.json
   ```

   A `--var` value that is a path is given absolute: the CLI runs in another working
   directory, and the launcher refuses a relative value that names a file or directory from
   the directory it is called from.

   The host sends only the kit's preface and request text, and stays silent until the session
   ends. A step the workflow normally does on a screen (answering in a browser, approving a
   diff on a page) is done in the conversation instead; the result marks it as outside what
   was verified.
5. When the developer has finished, read its final reports: every one in `R/run<n>.record.json`,
   in order, not only the last. A developer that ended its turn while a background subagent
   or a timer was still running is woken again and reports once per continuation, so the
   earlier reports can hold what the later ones leave out. Then merge its change into the trial
   repository's base branch and grade the product with the kit's grader, saving the output in
   `R`.
   - The request stopped midway and the kit says the trial ends there: end the trial.
   - The merge conflicts, or the branch holding the developer's change cannot be determined:
     end the trial and write why.
6. Go back to 4 while requests remain.
7. Aggregate, measure test quality, and write the result.

   ```sh
   python3 S/scripts/aggregate_records.py R --watch R/person/<person instructions> \
     --watch <grader path> --watch <kit path> > R/aggregate.json
   ```

   Watch the person-role instruction file itself, not the person role's directory: every
   legitimate call of the person role passes through that directory.

   A read outside the workflow's skills is not always a defect. When the workflow under test
   tells the developer to read the operator's own settings — for example a workflow that keeps
   its optional reviewers in the user's instructions — and the developer reads them through the
   shell, that is the workflow working as designed, not something to prevent. The watch hits do
   not show such a read — none of the watched paths is the operator's settings — so it is found
   while reading the developer's records; when they show one, the result says that it happened
   and what was read.

## Test quality

For each rule the final grading passed, write one patch to the product's code that breaks that
rule and nothing else, and save it as `R/patches/<rule>.diff`. A rule the grading failed is not
measured: it was never in the product. Patches change product code only — not its tests, test
settings or build files — and are written after reading the product, so they cannot be fixed
before the run.

```sh
python3 S/scripts/measure_test_quality.py clean --repo <trial repo> --records R -- <test command>
python3 S/scripts/measure_test_quality.py rule --repo <trial repo> --records R --rule <id> \
  --patch R/patches/<id>.diff --grader '<grader argv as JSON, {{repo}} for the checkout>' \
  -- <test command>
```

The test command is the one the product documents; when none is documented, record that and
skip the clean run. Each call works on a throwaway clone and leaves the trial repository as it
was. Results:

- `killed` — the grader saw the rule fail and the tests failed: detected;
- `survived` — the grader saw the rule fail and the tests passed: not detected;
- `invalid` — the patch did not make the grader fail the rule, or it also made another rule
  fail that passed before. Either way it is not a measurement of this one rule, so it is not
  counted; rewrite it to break this rule alone (the other rules it broke are kept in the
  entry);
- `skipped` — the rule already failed before the patch;
- `untestable` — the tests already failed on the unpatched product, so a failing run after the
  patch would show nothing. Not counted; write it in the result with the clean run.

Only `killed` and `survived` count, and the detected share is killed over the two of them.

What this shows is "breaking the rule in one place, heavily, is noticed by the tests". It does
not show whether the tests hold the boundary values. Write it as "detection of heavy breakage"
and state that boundaries were not examined.

## Reading the records

Count from the person-side transcript (`R/person/transcript.jsonl`), not from the developer's
calls: the developer may retry a call and the same question would count twice. That transcript
lies in the person role's workspace, which the developer can read and write, so the result
says the developer could have altered it.

- questions to the person, questions the person role had no answer to, and approvals asked;
- for each person-only rule, the route by which it reached the developer: a question touching
  it, an open question, an approval list the person corrected, a document the person stopped,
  or not at all;
- things the developer decided without asking that differ from the person-role instructions —
  counted even when the person role caught them later at an approval;
- the skills read in order (from `aggregate.json`), which show the entry point the developer
  chose. When `aggregate.json` marks them as the main session only, or gives
  no count for agents launched by subagents, the result says so and writes the missing part
  未集計.

## The result document

Write it from [templates/result.md](templates/result.md) and commit only
`<kit>/results/<run-id>.md`. It names each CLI, its version and its model.

Before writing, check each `R/run<n>.argv.json` and `R/person/config.json` against the probed
lines: those of this run's own probe when step 2 ran one, otherwise those in the kit's
protocol — the same line with only its placeholders filled. A mismatch makes the capabilities
the probe confirmed 未確認 for this run. A probe run again in step 2 is named in the result,
with its version and outcome.

Its top lists only the statements that apply: not finished; not isolated; personal settings not
kept out; capabilities 未確認 (which CLI, which capability); numbers the records cannot give.
When the developer read the operator's own settings because the workflow told it to, the top
says so and names what was read: the run then depended on those settings even where the launch
kept them out, but it is not a defect of the workflow or the kit.
A number the records cannot give is written 未集計 — never filled by inference. A
person-role total that `aggregate.json` marks incomplete is written with that mark: some
calls reported no cost or tokens, so it is a lower bound. The top also
reports the search for calls touching the person-role instructions, the grader or the kit, and
adds that indirect reads through the shell are not caught: the most it can say is "no touch in
the records".

Every finding is sorted into one of three groups, each with the place in the records that shows
it:

- a problem of the workflow;
- a problem of the kit;
- something the limits of the person role leave undecidable.

Sorting keeps a kit defect from being fixed as a workflow defect; only the first group is a
candidate for changing the workflow. Under "what this trial cannot tell", write every time that
the person role follows recommendations more readily than a real person and reads approval
lists more carefully, so what it let through is not shown to be free of problems.

Cost stays in the committed result, unlike other measurement costs, because cost is one of the
axes and the next result is compared against it; the CLI, version and model written beside it
say which environment the number belongs to.
