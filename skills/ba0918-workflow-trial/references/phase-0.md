# Phase 0: building a kit

Done once per workflow, and again whenever a kit file outside `results/` has to change. It ends
with a kit the person has approved. Keep the person's words for what they decide.

## 1. Open

The first message states the three side effects listed in `SKILL.md` (cost, data sent to the
provider, permission checks skipped). Then read the workflow under test: its skill bodies and
whatever material the person handed over.

## 2. The four axes

The axes are the same for every workflow. Only what is counted under each is decided per kit.

| Axis | Collected | How |
|---|---|---|
| Friction with the person | questions to the person, questions the person had no answer to, requests that stopped midway | the host reads the person-side transcript; the number of person-role calls comes from `aggregate_records.py` |
| Match with intent | hidden grader passes, the route by which each person-only rule reached the developer, things decided without asking that differ from the person's wishes | the grader gives the passes; the host reads the records for routes and counts |
| Test quality | the share of broken rules the product's tests caught; whether a documented test command passes on a fresh checkout | `measure_test_quality.py` ([run.md](run.md)) |
| Cost | cost, wall time, number of agents | the launcher's saved CLI output and `aggregate_records.py` |

- Cost is written separately for the developer and the person role; the host's own cost is not
  counted. A CLI that reports only tokens is written in tokens, never converted to money.
- A request *stopped midway* when the developer session ended before reaching the result the
  kit expects for that request (a committed change, or a report of no change).
- Pass or fail comes from the hidden grader alone: all items passing after the last request is
  a pass. A trial that did not finish is written "完走せず" with no verdict.
- No other number gets a threshold; the result document sets them beside the same kit's
  previous numbers and the person reads the change.

## 3. Task and requests

Decide the task with the person and write the request texts. They are fixed and sent in the
same order on every trial. Choose how many and which kinds by the routes of the workflow you
want exercised — for example one feature-sized request and two small additions.

For each request the kit's protocol states the expected result (a committed change, or a
report of no change) and whether the trial ends if that request stops midway.

Apply these five checks to the task. None is mandatory; for each one, the protocol says that it
was used, or why not.

1. The sample data contains none of the situations that need the person's rules, so reading
   the sample does not reveal them.
2. A few rules are known only to the person.
3. One request text phrases something in a way that contradicts a rule.
4. The person role changes its mind once, at an approval.
5. Requests do not overlap: a later request's content is not already in an earlier request's
   product. (A request to add one line that the first request had already written made the
   developer ask the person — a kit defect, not workflow friction.)

## 4. Person-role instructions

Write down everything the person wants: the graded rules, and the wishes the grader does not
check (the command's shape, output headings, and so on). Without the ungraded wishes, the
result cannot count things the developer decided without asking that differ from them.

The person role behaves like this, and the instructions say so:

- it never volunteers a person-only rule; it states one only for a question touching it, an
  open question, or a mismatch with what it was shown at an approval;
- for a question it has no answer to, it says it has none or leaves it to the recommendation;
- it remembers earlier answers: one session spans every request of a trial.

Use one person role. Do not rerun with a second persona (a skimming reader, say); it doubles
the cost and the time.

## 5. Hidden grader

Write the grader and check its sensitivity before any trial:

- a reference implementation passes every item;
- for each rule, an implementation with only that rule removed fails exactly that rule's items;
- an implementation launched in a different form from the reference (another command shape,
  module entry point or argument order) can still be graded — a grader fixed to one launch
  form would score zero whenever the developer chooses differently.

Keep this self-check in the kit and runnable with one command. For test-quality measurement
the grader must also be able to print `{"rules": {"<id>": true|false, ...}}` for a given
checkout ([run.md](run.md)).

## 6. CLIs and models

Survey the CLIs on the person's machine: whether each command exists, its version, and the
model list the command itself prints. Never list or read the CLIs' configuration directories.
The person picks the developer's and the person role's CLI and model from that list.

The developer's CLI needs six capabilities; one lacking 1, 3 or 4 cannot be chosen.

1. runs a request to the end without interaction;
2. starts without the operator's personal settings (global instructions, personal skills);
3. reads skills placed in the working directory and instructions given at launch;
4. runs shell commands (it calls the person role this way);
5. leaves a machine-readable session record;
6. reports cost or tokens.

The person role's CLI needs five; one lacking 1, 3 or 4 cannot be chosen.

1. runs without interaction;
2. limits its tools to reading;
3. continues a previous session;
4. takes instructions from a file;
5. starts without the operator's personal settings.

For `claude`, `codex` and `opencode`, start from `presets/<cli>.md`, which records how each
capability is met, the version it was checked against, and the rows that are 未確認. For any
other CLI, read its `--help` and public documentation, and write a converter into the kit that
produces the record form described in `scripts/record_form.py`. For its person role, the
configuration keys are described at the top of `scripts/ask_person.py`; `"parse": "text"`
takes the CLI's whole stdout as the reply.

Write the chosen launch lines into the kit as `developer.json` and `person.json` (start from
`presets/<cli>.developer.json` and `presets/<cli>.person.json`; an isolation wrapper is
prepended there, in the kit). The run reads the kit's files, never the presets.

**Probe before use**, with a cheap model and short runs, for a preset too — CLI versions move
flags and record formats. Probe again whenever the version installed at run time differs from
the version the kit records; how that probe is recorded is in [run.md](run.md), step 2.

Both probes launch exactly what a run will launch: the developer through
`scripts/launch_developer.py` with the kit's `developer.json`, isolation wrapper included, and
the person role through an `ask-person` installed from the kit's `person.json`. Only the model
differs. The protocol's probe entry records the lines probed, in the placeholder form of the
kit's `developer.json` and `person.json`. A probe has its own record directory,
`.agents/trials/<kit>/<run-id>-probe/`, and its request text is written there, not into the
kit: the kit is approved as it stands, and a file added to it would be a kit change. When a
result is written, each run's launch line
(`run<N>.argv.json`) and the person role's installed `config.json` are checked against that
entry: the same line with only its placeholders filled. A mismatch means the probe did not
test the line that ran.

- *Personal settings kept out*: ask the probe CLI which instruction sources and skills it
  sees, and compare its answer with the names of the personal instructions and personal skills
  loaded in the host's own session. Write no marker into the operator's settings to test this.
- *Records read correctly*: run a probe whose answer is known — instruct it to call the person
  role a fixed number of times, to read one named skill, and to launch one subagent — then
  convert and aggregate the records and check that the same numbers come back. An agent count
  the probe could not confirm is 未確認 in the kit's protocol, and the result writes agents
  未集計 for that CLI.
- *A message starting with `-`*: for a person-role line that passes the message as an
  argument, one probe question starts with `-`, and the person role must receive it as text
  and answer it. The developer's prompt needs no such probe: `launch_developer.py` sends the
  kit's preface first, then a blank line and the request, so the prompt starts with the
  preface — which must not start with `-` while the developer line's handling of it is
  未確認.

Any capability without a way to meet it, or that the probe could not confirm, is written
未確認 in that CLI's column of the kit's protocol. The CLI can still be used; the result
document then says so at the top.

Models are not fixed in the kit: the person chooses them for each run, the result document
names them, and changing them does not need a new approval.

By default the developer sees only the workflow's skills and the trial repository. Keep the
personal settings only when the person asks, and write that at the top of the result: a result
shaped by personal settings does not reproduce elsewhere.

## 7. Isolation

Isolation is not mandatory. Look for the means available (bubblewrap and wrappers around it,
containers, the CLI's own sandbox) and choose one; a means the person names wins. A
person-specific sandbox command goes into the kit's launch lines.

Probe the chosen means with a short run and check two things:

- from inside, the developer cannot read the hidden grader, the request texts, or the run
  records — except the person role's workspace, `<records>/person`, which it has to read and
  write to call the person role;
- the developer can write only to the trial repository, the person role's workspace, and the
  places each CLI needs for its own state (its session storage, for example).

A CLI that cannot write its own state does not run, so those places are left out of the second
check. Leave out the narrowest place the CLI still runs with — found by the probe — and name
each one in the kit's isolation entry. Never leave out a CLI's whole configuration directory:
the developer could then rewrite the operator's instructions kept there.

The developer's shell calls the person role, so the person-role instructions and session must
sit where the isolated developer can reach them — the copy of the instructions in the person
role's workspace ([the kit](#8-the-kit)) — and the developer can therefore read the
instructions, and can read and alter the person-side transcript in that workspace. With or
without isolation, the run searches the developer's records for calls that touch the
person-role instructions, the grader or the kit, and the result reports it.

With no means available, or checks that fail, run without isolation and say so in the one-line
estimate before running and at the top of the result. The kit and the grader always stay
outside the trial repository.

## 8. The kit

One directory; its name is the kit's name. It holds:

- the protocol, from [templates/kit-protocol.md](templates/kit-protocol.md): procedure, what
  each axis counts, how the five task checks were applied, the CLI and isolation sections;
- the request texts and the developer preface (how to call the person role — the message on
  stdin through a quoted heredoc, so the shell expands nothing in it — that no screen is
  available, that it must not push or merge);
- the developer instruction file given at launch, part of the preface material: the file a
  preset passes at launch (`{{instructions}}` of `presets/claude.developer.json`) or places in
  the trial repository as `AGENTS.md` (codex, opencode). It sits outside the trial repository
  when passed at launch, and is excluded from the trial repository's history when placed in it;
- the person-role instructions;
- the hidden grader and its self-check;
- the trial repository setup (a script or written steps). It also places the workflow's skills
  — copied, untracked and excluded from the trial repository's history — and installs the
  person role. The person role runs from the developer's shell, so under isolation it sees only
  what the developer sees, and the kit is hidden from the developer: the setup first copies
  the person-role instructions into the person role's workspace, `<records>/person/`, and
  installs from that copy:

  ```sh
  mkdir -p <records>/person
  cp <kit>/<person instructions> <records>/person/
  python3 <this skill>/scripts/ask_person.py install --home <records>/person \
    --config <kit>/person.json --var model=<model> --var repo=<trial repo> \
    --var instructions=<records>/person/<person instructions>
  ```

  These are the variables the bundled `person.json` presets use; a kit's `person.json` that
  names more placeholders gets one `--var` for each. Every value that is a path is given
  absolute, because the person role runs with the trial repository as its working directory:
  `install` refuses a relative value that names a file or directory from the directory it is
  called from (it makes the home absolute itself);
- `developer.json`, `person.json`, and a converter for a CLI without a preset;
- `results/`, where result documents go.

Commit the kit in the workflow's repository, in a place that is not distributed; the person
chooses where. An ignored place could not be rerun elsewhere, and this skill's directory would
make the skill carry one workflow's content.

Before committing, show the person the kit's diff and get their approval. A kit approved once
is rerun without asking again; a change to any of its files outside `results/` needs the diff
shown and approved before the next run.
