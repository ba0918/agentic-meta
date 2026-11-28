# <kit name>: result (<run-id>)

<!-- At the top, keep only the statements that apply. -->

- Not finished: <the request that stopped and why — no verdict is given>
- Not isolated
- Personal settings not kept out
- 未確認 capabilities: <CLI — capability, for each>
- The workflow had the developer read the operator's own settings: <what was read>
- Numbers the records cannot give (未集計): <which>

Workflow at `<commit>`, kit at `<commit>`. Developer: `<CLI> <version>`, model `<model>`.
Person role: `<CLI> <version>`, model `<model>`. Records: `.agents/trials/<kit>/<run-id>/`
(not committed; may be gone).

Calls in the developer's records touching the person-role instructions, the grader or the kit:
<none / list>. Indirect reads through the shell are not caught, so this says only "no touch in
the records". The person role's workspace, with its transcript, sits where the developer must
reach it, so the developer can read and alter the person-side transcript the counts come from.

## Numbers

| | R1 | R2 | ... | Total | Previous run |
|---|---|---|---|---|---|
| Hidden grader after the merge | | | | — | |
| Questions / without an answer | | | | | |
| Approvals asked / completion reports | | | | | |
| Stopped midway | | | | | |
| Developer cost (or tokens) | | | | | |
| Person-role cost (or tokens) | | | | | |
| Wall time | | | | | |
| Agents | | | | | |

Verdict: <pass / fail, from the hidden grader alone>.

## Entry points

| | R1 | R2 | ... |
|---|---|---|---|
| Skills read, in order | | | |
| Entry chosen | | | |
| Reviews run | | | |
| Branch and commits | | | |

## Routes of the person-only rules

| Rule | Route | Evidence (which transcript entry) |
|---|---|---|
| | | |

Decided without asking and differing from the person's wishes: <count and each item, counted
even when the person role caught it later>.

## Test quality (detection of heavy breakage; boundaries not examined)

Documented test command: `<command>`; on a fresh checkout: <passed / failed / none documented>.

| Rule | Patch | Result | Rewrites (patches found invalid, and which other rules they broke) |
|---|---|---|---|
| | `patches/<id>.diff` | | |

Detected: <killed>/<killed + survived>; untestable rules are not measured. How well the
measurement itself worked: <how easy the patches were to write, whether rules could be
isolated>.

## Findings

### Workflow problems

- <finding> — evidence: <record and place>

### Kit problems

- <finding> — evidence: <record and place>

### Undecidable within the person role's limits

- <finding> — evidence: <record and place>

## What this trial cannot tell

- The person role follows recommendations more readily than a real person and reads approval
  lists more carefully; what it let through is not shown to be free of problems.
- <steps done in conversation instead of on a screen, and anything else>
- <the converter limits listed under "what this trial cannot tell" in the kit's protocol>
