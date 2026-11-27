# Preset: OpenCode (`opencode`)

Checked against: `opencode` v2.4.2 (`--help`, `run --help` and `session --help`, read
2026-11-28) and the public V2 documentation (CLI, config, agents, skills, rules and permissions
pages). No `opencode run` was executed to write it. Every row is confirmed, or turned into
未確認, by the probe run.

| File | Use |
|---|---|
| `opencode.developer.json` | Developer launch line for `scripts/launch_developer.py` |
| `opencode.person.json` | Person role configuration for `scripts/ask_person.py install` |
| `scripts/convert_opencode.py` | `run<N>.stdout` (`--format json` events) to `run<N>.record.json` |

Variables the kit supplies: `model` (`provider/model`), `workdir`; for the person role `model`,
`repo` and `instructions`.

Both lines pass `--standalone`: without it, `opencode run` talks to a background service that
was started earlier with whatever environment and configuration it had, so nothing set for one
launch is sure to apply.

## Developer

| # | Capability | How it is met | Source |
|---|---|---|---|
| 1 | Runs a request to the end without interaction | `opencode run --auto "<prompt>"`, the prompt as the last argument. 未確認: neither `run --help` nor the CLI page documents stdin or an option terminator (`--`), so a prompt starting with `-` may be read as an option. The prompt `scripts/launch_developer.py` sends begins with the kit's preface (then a blank line and the request), so while this row is 未確認 the kit's preface must not start with `-`; no developer-side probe for it is needed | `run --help`; CLI page |
| 2 | Starts without personal settings | 未確認. `OPENCODE_DISABLE_CLAUDE_CODE=1` skips every `CLAUDE.md` and the `.claude` skills, but no documented switch skips the global configuration, the global `AGENTS.md`, or the personal skill directories under the operator's home | rules page; skills page |
| 3 | Reads skills in the working directory and instructions given at launch | skills under `<trial repo>/.opencode/skills/` (not `.claude/skills/`, which the variable above disables); instructions as an `AGENTS.md` in the trial repository, both excluded from git | skills page; rules page |
| 4 | Runs shell commands | the shell tool, approved by `--auto` | `run --help` |
| 5 | Leaves a machine-readable session record | `--format json` writes events to stdout | `run --help` |
| 6 | Reports cost or tokens | 未確認. The V2 documentation does not describe the event fields; the converter reads `cost` and `tokens` from `step_finish` events, the shape of earlier versions | — |

The whole conversion is 未確認: no V2 event schema is documented, and the converter was written
against the event shape of earlier versions (`tool_use`, `text`, `step_finish`, `error`, with
`part.tool` and `part.state.input`). Passing its unit tests shows only that it reads that shape.
Subagents run in child sessions that do not appear in the stream, so the converter declares
subagent calls undetectable.

## Person role

| # | Capability | How it is met | Source |
|---|---|---|---|
| 1 | Runs without interaction | `opencode run "<message>"`, the message as the last argument. 未確認, for the same reason as developer row 1: the probe sends a message starting with `-` | `run --help`; CLI page |
| 2 | Tools limited to reading | 未確認. V2 limits tools through an agent's `permissions`, defined in a configuration or agent file; the preset defines none, and the built-in `plan` agent still allows shell commands under permission control | agents page; permissions page |
| 3 | Continues the previous session | `--session <id>`, the id taken from `sessionID` in the first call's events | `run --help` |
| 4 | Instructions from a file | `--file <instructions>` on the first call attaches the file to the first message (it is not a system prompt) | `run --help` |
| 5 | Starts without personal settings | 未確認, for the same reason as developer row 2 | — |
