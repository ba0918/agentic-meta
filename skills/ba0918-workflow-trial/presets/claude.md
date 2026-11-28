# Preset: Claude Code (`claude`)

Checked against: `claude` 2.1.332 (its `--help`, read 2026-11-28), the public CLI reference and
headless-mode documentation, and one complete trial run on 2026-11-27 with a kit that used
these flags. Nothing in this preset replaces the probe run: a different version re-opens every
row.

| File | Use |
|---|---|
| `claude.developer.json` | Developer launch line for `scripts/launch_developer.py` |
| `claude.person.json` | Person role configuration for `scripts/ask_person.py install` |
| `scripts/convert_claude.py` | `run<N>.stdout` (stream-json) to `run<N>.record.json` |

Variables the kit supplies: `model`, `workdir` (the trial repository), `instructions` (the
developer's instruction file, outside the trial repository); for the person role `model`,
`repo` and `instructions` (the person-role instructions).

## Developer

| # | Capability | How it is met | Source |
|---|---|---|---|
| 1 | Runs a request to the end without interaction | `-p` with the prompt on stdin and none on the command line, so no text of the prompt is read as an option. The prompt `scripts/launch_developer.py` sends is the kit's preface, a blank line, then the request. The person role's line was used this way in the first trial run; the developer line has not been run on stdin, so the probe's ordinary run is what confirms it | `--help` (`-p` is for pipes); headless documentation (non-interactive mode reads stdin) |
| 2 | Starts without personal settings | `--setting-sources project`: personal instructions, memory and personal skills were not loaded | first trial run |
| 3 | Reads skills in the working directory and instructions given at launch | skills under `<trial repo>/.claude/skills/` (excluded from git with `.git/info/exclude`); instructions with `--append-system-prompt-file` | first trial run; CLI reference |
| 4 | Runs shell commands | the Bash tool, with `--dangerously-skip-permissions` | `--help` |
| 5 | Leaves a machine-readable session record | `--output-format stream-json --verbose` on stdout; tool calls inside subagents arrive with `parent_tool_use_id` set; `--forward-subagent-text` adds their text | `--help`; headless documentation |
| 6 | Reports cost or tokens | `total_cost_usd` and `modelUsage` on the last `result` message: running totals of the whole session, subagents included. A session woken again after ending its turn emits one `result` per continuation; each one's own `usage` falls short of the whole session's whenever a subagent ran or an earlier continuation exists | headless / SDK documentation; first trial run |

Consequences to carry into the kit:

- `--setting-sources project` also stops the working directory's `CLAUDE.md` from loading,
  which is why instructions go in through `--append-system-prompt-file`.
- Instructions appended that way reach the main session but not the subagents it starts
  (first trial run, from the subagents' own answers). Write this under "what this trial cannot
  tell" in the kit's protocol.
- `--append-system-prompt-file` does not appear in the `--help` of 2.1.332; the CLI reference
  documents it and the first trial used it.
- The converter counts a skill as read only when it is loaded through the `Skill` tool; a
  skill whose `SKILL.md` is opened with `Read` or a shell command is not in the skills list.
  Write this under "what this trial cannot tell" in the kit's protocol, from where each result
  carries it.
- The `input` field names read by the converter (`skill` for `Skill`, `subagent_type` for
  `Agent`, `command` for `Bash`) are not in the documentation; they were read from the first
  trial's records. The record check of the probe run is what confirms them.

## Person role

| # | Capability | How it is met | Source |
|---|---|---|---|
| 1 | Runs without interaction | `-p` with the message on stdin | `--help` |
| 2 | Tools limited to reading | `--tools Read,Grep,Glob` with `--restricted` | `--help` |
| 3 | Continues the previous session | first call `--session-id <assigned uuid>`, later calls `--resume <id>` | `--help`; first trial run |
| 4 | Instructions from a file | `--system-prompt-file` | CLI reference; first trial run |
| 5 | Starts without personal settings | `--safe-mode` (no CLAUDE.md, skills, plugins, hooks) with `--restricted` (ignores user, project and local settings files) | `--help`; first trial run |
