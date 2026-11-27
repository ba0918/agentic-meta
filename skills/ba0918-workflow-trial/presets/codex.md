# Preset: Codex CLI (`codex`)

Written from the public documentation only, read 2026-11-28 (the non-interactive mode guide,
the command reference, the configuration reference, the AGENTS.md, skills, subagents and
sandboxing pages); the latest release at that date was `rust-v0.172.0`. No `codex` binary was
run to write it, so no row has been seen working. Every row is confirmed, or turned into
未確認, by the probe run.

| File | Use |
|---|---|
| `codex.developer.json` | Developer launch line for `scripts/launch_developer.py` |
| `codex.person.json` | Person role configuration for `scripts/ask_person.py install` |
| `scripts/convert_codex.py` | `run<N>.stdout` (`--json` events) to `run<N>.record.json` |

Variables the kit supplies: `model`, `workdir`; for the person role `model`, `repo` and
`instructions`.

## Developer

| # | Capability | How it is met | Source |
|---|---|---|---|
| 1 | Runs a request to the end without interaction | `codex exec -` with the prompt on stdin | non-interactive guide |
| 2 | Starts without personal settings | 未確認. `--ignore-user-config` skips `config.toml` under the Codex home, but no documented switch skips the global `AGENTS.md` in the Codex home or the personal skills under the operator's home (`.agents/skills`) | command reference; AGENTS.md and skills pages |
| 3 | Reads skills in the working directory and instructions given at launch | skills under `<trial repo>/.agents/skills/`; instructions as an `AGENTS.md` in the trial repository, both excluded from git with `.git/info/exclude`. No documented flag reads launch instructions from a file | skills page; AGENTS.md page |
| 4 | Runs shell commands | command executions, with `--dangerously-bypass-approvals-and-sandbox` | command reference |
| 5 | Leaves a machine-readable session record | `--json` writes JSONL events to stdout | non-interactive guide |
| 6 | Reports cost or tokens | tokens only: `usage` on `turn.completed`; no cost field is documented, so cost is written as tokens | non-interactive guide |

Limits the converter declares (they reach the result document as 未集計):

- skills read: Codex has no structured event for reading a skill;
- agents launched and subagent calls: the documentation does not say whether subagent
  activity reaches the `--json` stream;
- cost in money.

The event names (`thread.started`, `item.completed`, `turn.completed`, `turn.failed`,
`error`) are documented; the item field names the converter reads (`command`, `server`,
`tool`, `arguments`, `text`) were available only in summarised form, so the record check of
the probe run decides whether the conversion holds.

## Person role

| # | Capability | How it is met | Source |
|---|---|---|---|
| 1 | Runs without interaction | `codex exec -` with the message on stdin, so a message starting with `-` is never read as an option | non-interactive guide; command reference (`PROMPT`: `-` reads stdin) |
| 2 | Tools limited to reading | `--sandbox read-only`. How `exec` handles a command that would need approval in this mode is not documented | sandboxing page |
| 3 | Continues the previous session | `codex exec resume <thread_id> -` with the message on stdin (the command reference lists `-` for the resume prompt too), the id taken from `thread.started`. Where the other flags go relative to `resume` is not documented; the preset puts them before it | non-interactive guide |
| 4 | Instructions from a file | `-c model_instructions_file=<path>` (a documented configuration key, replacing the built-in instructions) | configuration reference |
| 5 | Starts without personal settings | 未確認, for the same reason as developer row 2 | — |

An operator who starts `codex` only through a sandbox wrapper of their own puts that wrapper
in the kit's launch line, not in this preset.
