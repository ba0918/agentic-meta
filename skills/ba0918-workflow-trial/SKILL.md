---
name: ba0918-workflow-trial
description: Checks whether a development workflow for agents delivers the quality a person expects, by having a real LLM build a fixed task with that workflow from start to finish while another LLM plays the person, then reading the records and the product along four axes — friction with the person, match with intent, test quality, and cost. Builds a reusable trial kit for one workflow (phase 0, approved once) and runs trials from it. Runs only when a person explicitly asks for a workflow trial, because a trial costs LLM usage and sends the trial repository to the model provider. Use when the user says "run a workflow trial", "trial the workflow", "build a trial kit", "rerun the trial", or asks whether a workflow revision made the outcome better or worse (ワークフローの試行、一式、人の役、完走、流し直す).
license: MIT
metadata:
  contracts:
    - fixture-contract
---

# ba0918-workflow-trial

## Scope

This skill measures one development workflow by letting it build a fixed task end to end: a
developer CLI uses the workflow, a person-role CLI answers in place of the person, and the
session running this skill (the host) prepares, sends, merges, measures and writes the result.
It owns two procedures — phase 0, which builds and gets approval for a kit once per workflow,
and the run, which executes a kit as often as wanted — and the bundled scripts and presets
they use.

It does not fix the workflow it measures; it stops at the result document. It carries no task,
no hidden grader and no repository setup of its own: those belong to a kit, which lives in the
target workflow's repository. It does not drive browser screens, open pull requests, or
compare repeated runs statistically. It assumes no particular workflow.

## When it runs, and what it costs

Run only when a person asked for a trial or for a kit. Never start one as a by-product of other
work, such as being asked to revise a workflow.

The first message of phase 0 tells the person these three things, once:

- it costs LLM usage — a feature-sized request has cost 5–15 USD and 20–60 minutes;
- the trial repository's content and the request text are sent to the chosen models' provider;
- the developer runs with permission checks skipped, because a permission prompt would stop an
  unattended run; isolation is chosen in phase 0.

## What this reads, and the permission to read it

**Invoking this skill is the explicit grant the read-scope clause of
[references/vendor/fixture-contract.md](references/vendor/fixture-contract.md)
requires**, and the grant is exactly this:

- the session records of the developer and person-role CLIs this skill itself launched, as
  saved under the run's record directory, which is passed to every script as an argument
  (`.agents/trials/<kit>/<run-id>/` in the host's repository, untracked);
- the kit and the trial repository the run created.

The operator's other session history, and the CLIs' configuration and state directories under
the operator's home, are never read — not to find a session, not to check isolation. A capability
that cannot be shown without them is written 未確認. When a check or a lookup is stopped by a
safety check or a permission prompt, do not work around it: write 未確認 and go on.

What a record cannot show — for example agents launched by a CLI that does not record them —
is reported as 未集計 in the result, never estimated.

## Terms

| Term | Meaning |
|---|---|
| trial | One execution of a kit: every request sent, measured and written up |
| developer | The CLI agent that develops, using the workflow under test |
| person role | The CLI agent that answers the developer instead of the person |
| host | The session running this skill |
| kit | The directory that lets a trial be repeated under the same conditions for one workflow |
| hidden grader | A program checking, on small inputs, whether rules only the person knows reached the product; never shown to the developer |
| trial repository | The fresh repository the developer works in, created per trial outside the kit's repository |
| preset | One CLI's launch lines and record converter, checked in advance and bundled here |

## Procedure

- **Phase 0** — building a kit for a workflow that has none, or changing a kit: read
  [references/phase-0.md](references/phase-0.md) and follow it. A kit is run only after the
  person has seen its diff and approved it.
- **Run** — executing an approved kit: read [references/run.md](references/run.md) and follow it.
  An approved kit whose files outside `results/` are unchanged is rerun without asking again:
  state the estimate in one line and start.

Two reflexes hold in every step:

- While the developer works, the host does not speak to the developer or to the person role.
  Only the person role answers the developer's questions.
- The developer is never asked to push or merge. It stops after committing on a branch; the
  host merges.

## Bundled parts

| Part | Where |
|---|---|
| Developer launch | `scripts/launch_developer.py` |
| Person-role call | `scripts/ask_person.py` (installed into the person role's workspace, standalone) |
| Record conversion | `scripts/convert_claude.py`, `scripts/convert_codex.py`, `scripts/convert_opencode.py`; the common record form is described in `scripts/record_form.py` |
| Record aggregation | `scripts/aggregate_records.py` |
| Test-quality measurement | `scripts/measure_test_quality.py` |
| Presets | `presets/<cli>.md` (capabilities, sources, version), `presets/<cli>.developer.json`, `presets/<cli>.person.json` |
| Templates | [references/templates/kit-protocol.md](references/templates/kit-protocol.md), [references/templates/result.md](references/templates/result.md) |

Each script prints its usage with `--help` or without arguments. They need Python 3.10 or
later, standard library only, and `git` (`measure_test_quality.py`); `ask_person.py` needs a
POSIX system (it locks with `fcntl`). The CLIs themselves are whatever the kit selected.
