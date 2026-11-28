#!/usr/bin/env python3
"""Count the mechanical numbers of one trial from its record directory.

usage: aggregate_records.py RECORDS_DIR [--person DIR] [--watch TEXT]...

Reads, and reads nothing but: RECORDS_DIR/run<N>.{start,end,exit,record.json} and the person
role's transcript.jsonl (RECORDS_DIR/person unless --person names the directory). A file
reached through a link that leaves its directory stops the run.

Per run it reports wall time, how the developer session ended, its cost and tokens, the
skills read in order, the agents launched, the person role's replies (counted on the person
side, never from the developer's calls), and the calls whose text contains a --watch string.
Anything the record declares undetectable is reported as unavailable (null), never as zero;
a record blind to subagent calls gives no count of agents launched by subagents, and its
skills are marked as covering the main session only;
so are the person numbers when RECORDS_DIR/person does not exist, and a run's person
numbers when its run<N>.end was never written (an interrupted launch): its replies stay
unattributed. A person-role cost or
token total that some calls did not report is listed as incomplete. A --person directory that
does not exist stops the run.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

# Importing record_form would otherwise leave a __pycache__ in the installed skill.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from record_form import add as _add  # noqa: E402


class OutsideRecords(Exception):
    """A file resolved to a location outside the directory it was read from."""


class MissingPerson(Exception):
    """The person directory named with --person does not exist."""


def _read(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    if root not in path.parents:
        raise OutsideRecords(f"{root / name} resolves outside {root}")
    return path.read_text(encoding="utf-8") if path.exists() else None


def _number(text):
    return float(text.strip()) if text is not None else None


def _person_summary(entries):
    keys = ("cost_usd", "input_tokens", "output_tokens")
    out = {"replies": 0, "calls_without_reply": 0, "cost_usd": None,
           "input_tokens": None, "output_tokens": None}
    missing = set()
    for e in entries:
        out["replies" if e.get("ok") else "calls_without_reply"] += 1
        for key in keys:
            if _add(None, e.get(key)) is None:
                missing.add(key)
            out[key] = _add(out[key], e.get(key))
    out["incomplete"] = sorted(k for k in missing if out[k] is not None)
    return out


def _developer(rec, watch, n):
    undetectable = set(rec.get("undetectable") or [])
    calls = rec.get("calls") or []
    usage = dict(rec.get("usage") or {})
    for key in ("cost_usd", "input_tokens", "output_tokens"):
        usage.setdefault(key, None)
    hits = []
    for c in calls:
        matched = [w for w in watch if w in (c.get("text") or "")]
        if matched:
            hits.append({"run": n, "by": c.get("by"), "kind": c.get("kind"),
                         "name": c.get("name"), "text": (c.get("text") or "")[:300],
                         "matched": matched})
    blind_below = "subagent_calls" in undetectable
    agents = None
    if "agents" not in undetectable:
        launched = [c for c in calls if c.get("kind") == "agent"]
        agents = {"by_main": sum(c.get("by") == "main" for c in launched),
                  "by_subagents": None if blind_below
                  else sum(c.get("by") != "main" for c in launched)}
    skills = None
    if "skills" not in undetectable:
        skills = [{"by": c.get("by"), "name": c.get("name")}
                  for c in calls if c.get("kind") == "skill"]
    return {
        "end": rec.get("end"),
        "developer": usage,
        "skills": skills,
        "skills_cover": None if skills is None
        else "main session only" if blind_below else "main session and subagents",
        "agents": agents,
        "watch_hits": hits,
        "unavailable": sorted(undetectable),
        "unrecognised_lines": rec.get("unrecognised_lines", 0),
    }


def aggregate(records, person_dir=None, watch=()):
    records = Path(records)
    if person_dir:
        if not Path(person_dir).is_dir():
            raise MissingPerson(f"person directory {person_dir} does not exist")
        present, text = True, _read(person_dir, "transcript.jsonl")
    else:
        text = _read(records, "person/transcript.jsonl")
        present = (records / "person").is_dir()
    transcript = [json.loads(line) for line in (text or "").splitlines() if line.strip()]
    summary = _person_summary if present else (lambda entries: None)

    numbers = sorted(int(m.group(1)) for p in records.iterdir()
                     if (m := re.fullmatch(r"run(\d+)\.start", p.name)))
    runs, attributed = [], set()
    for n in numbers:
        start = _number(_read(records, f"run{n}.start"))
        end = _number(_read(records, f"run{n}.end"))
        exit_text = _read(records, f"run{n}.exit")
        run = {"run": n, "seconds": end - start if end is not None else None,
               "exit_code": int(exit_text) if exit_text is not None else None}
        raw = _read(records, f"run{n}.record.json")
        if raw is None:
            run.update(end=None, developer=None, skills=None, skills_cover=None, agents=None,
                       watch_hits=[],
                       unavailable=["record"], unrecognised_lines=None)
        else:
            run.update(_developer(json.loads(raw), list(watch), n))
        mine = [i for i, e in enumerate(transcript)
                if end is not None and start <= e.get("t", -1) <= end]
        attributed.update(mine)
        run["person"] = summary(transcript[i] for i in mine) if end is not None else None
        runs.append(run)
    return {
        "runs": runs,
        "person_total": summary(transcript),
        "unattributed_person_calls": len(transcript) - len(attributed) if present else None,
    }


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("records")
    parser.add_argument("--person")
    parser.add_argument("--watch", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        result = aggregate(args.records, args.person, args.watch)
    except (OutsideRecords, MissingPerson) as error:
        sys.stderr.write(f"aggregate_records: {error}\n")
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
