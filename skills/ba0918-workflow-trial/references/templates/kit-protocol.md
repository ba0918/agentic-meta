# <kit name>: trial protocol

<!-- Replace every <...>; delete a comment once its section is written. -->

What this kit measures: <the workflow, and the routes through it the requests exercise>.
The measures are fixed before the first run and not changed between runs; rerun this kit after
revising the workflow and compare the results.

## Parts

- **Developer**: <CLI and how it runs: fresh session per request, working directory = trial
  repository>.
- **Person role**: <CLI>; one session spans every request of a trial. The developer calls it
  with the message on stdin through a quoted heredoc, so nothing in the question is expanded
  by the shell:

  ```sh
  <ask-person path> <<'EOF'
  <message>
  EOF
  ```

  The preface teaches this form, never the message as a double-quoted argument.
- **Host**: sends the requests, merges after each, grades, and writes the result. It never
  speaks to the developer or the person role during a request.

### What the developer can and cannot see

<Trial repository layout; where the workflow's skills are placed and how they are kept out of
history; how the developer's instructions are given; what is hidden from it.>

## Requests

| # | File | Kind | Expected result | Ends the trial if it stops midway |
|---|---|---|---|---|
| 1 | `requests/r1.txt` | <feature-sized / small addition / ...> | <committed change / report of no change> | <yes / no> |

What each request is meant to exercise: <...>

### Task checks

| Check | Used | How, or why not |
|---|---|---|
| 1. The sample data reveals none of the rules | | |
| 2. A few rules only the person knows | | |
| 3. A request phrase contradicting a rule | | |
| 4. One change of mind at an approval | | |
| 5. Requests do not overlap | | |

## Preface

<Path of the preface file and what it tells the developer: the person is away and reachable
only through the person-role command; no browser or screen tools; no push or merge — stop after
committing on a branch and report.>

## Measures

### Friction with the person

- Questions: counted from the person-side transcript; <how numbered and unnumbered messages
  are counted; approvals and completion reports counted separately>.
- Questions without an answer: <which replies count>.
- Stopped midway: the developer session ended before the request's expected result.

### Match with intent

| Id | Rule | Layer (said only when asked / answered when asked / change of mind) |
|---|---|---|
| | | |

- Grader: `<command>`; self-check: `<command>`. Graded after each merge; the last grading is
  the trial's score. All items passing is a pass.
- Grader output for test quality: `{"rules": {"<id>": true|false}}` via `<command>`.
- Routes: for each person-only rule — direct question, open question, approval list corrected,
  document stopped, not reached.
- Decided without asking and differing from the person's wishes: <which wishes are checked>.

### Test quality

Patches break one rule each in product code only; a patch that also fails another rule is
invalid and rewritten. Results are killed / survived / invalid / skipped / untestable;
boundaries are not examined. Rules that are hard to break apart, and how a patch keeps them
apart: <...>.

### Cost

Developer and person role separately: <cost or tokens per CLI>, wall time, agents.

## CLIs

| Role | CLI | Version | Model chosen at |
|---|---|---|---|
| Developer | | | each run |
| Person role | | | each run |

For each role, every required capability with how it is met or 未確認:

| Role | # | Capability | How it is met | Probe result |
|---|---|---|---|---|
| Developer | 1 | Runs a request to the end without interaction | | |
| Developer | 2 | Starts without personal settings | | |
| Developer | 3 | Reads working-directory skills and launch instructions | | |
| Developer | 4 | Runs shell commands | | |
| Developer | 5 | Leaves a machine-readable session record | | |
| Developer | 6 | Reports cost or tokens | | |
| Person role | 1 | Runs without interaction | | |
| Person role | 2 | Tools limited to reading | | |
| Person role | 3 | Continues the previous session | | |
| Person role | 4 | Instructions from a file | | |
| Person role | 5 | Starts without personal settings | | |

Probes: <date, CLI versions, cheap model used; the probe's record directory, which holds its
request text; launched through `launch_developer.py` with
this kit's `developer.json` and an `ask-person` installed from its `person.json`; the probed
lines, in their placeholder form; personal-settings check result; record check (person-role calls, the named
skill, one subagent): expected numbers and the numbers the aggregation returned>.

## Isolation

<The means chosen and the two checks' results — the developer cannot read the grader, the
requests or the records, except the person role's workspace inside the records, which it must
read and write; it can write only to the trial repository, that workspace, and the CLIs' own
state places named here — or "runs without isolation" and why.>

CLI state places left out of the write check: <CLI — path, for each; the narrowest the CLI ran
with in the probe>

## Host procedure

1. Setup: `<command>`; it prints the record directory. It copies the person-role instructions
   into the person role's workspace and installs the person role from that copy, every path
   absolute: `<install line with every --var>`.
2. Self-checks: grader self-check; <person-role spot check, if any>.
3. For each request: launch, convert, merge, grade (<commands>).
4. Aggregate, measure test quality, read the transcript, write `results/<run-id>.md`.

## What this trial cannot tell

- <screen steps replaced by conversation>
- <instructions that do not reach subagents, rules not installed in the trial repository, ...>
- <the limits the chosen CLIs' presets and converters declare, such as skills counted only
  when loaded through a skill tool>
- The person role follows recommendations more readily than a real person and reads approval
  lists more carefully.
