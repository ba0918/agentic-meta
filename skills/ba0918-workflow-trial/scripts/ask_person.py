#!/usr/bin/env python3
"""Call the person role and print its reply.

usage:
  ask_person.py install --home DIR --config PERSON_JSON [--var KEY=VALUE]...
  ask_person.py ask --home DIR [MESSAGE...]      (the message is read from stdin when absent)

`install` copies this file into DIR together with the merged configuration and an executable
`DIR/ask-person` wrapper, so the developer can reach the person role even where the skill
directory is hidden from it. `ask` keeps one person-role session per DIR: the first call starts
it, later calls resume it. Every call that returns, answered or not, is appended to
DIR/transcript.jsonl (a call killed mid-flight leaves no line); the number of replies is
counted from that file and nowhere else.

DIR/config.json keys: "parse" (claude-json, codex-jsonl, opencode-json, or text: stdout is the
reply), "first" and "resume" (argv), "stdin" (send the message on stdin), "cwd", "env",
"vars". Placeholders are {{name}}; built-ins are message, session and home (absolute). A path
is given absolute: `install` refuses a variable whose relative value names a file or directory
from the directory it is called from, and a cwd that is not absolute, before writing anything.

This file is deliberately standalone (standard library only): it is copied, not imported.
"""

import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

PLACEHOLDER = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}")
PARSERS = ("claude-json", "codex-jsonl", "opencode-json", "text")
BUILT_INS = ("message", "session", "home")


class ConfigError(Exception):
    """The configuration cannot be used as written."""


class NoReply(Exception):
    """The person role returned no reply for this call."""


def expand(text, variables):
    def sub(match):
        name = match.group(1)
        if name not in variables:
            raise ConfigError(f"unknown placeholder {{{{{name}}}}} in {text!r}")
        return str(variables[name])

    return PLACEHOLDER.sub(sub, text)


def expand_all(items, variables):
    return [expand(item, variables) for item in items]


def refuse_relative_paths(variables, cwd):
    """A path the CLI receives must not depend on the directory this script was called from.

    The CLI runs in another working directory, so a relative value that names a file or
    directory here would name something else, or nothing, there. Values that name nothing here
    (a model name, a path meant from the CLI's own directory) are passed as given.
    """
    for name, value in variables.items():
        value = str(value)
        if value and not Path(value).is_absolute() and Path(value).exists():
            raise ConfigError(f"{name}={value} is relative to the directory this was called "
                              f"from; give it as an absolute path ({Path(value).resolve()})")
    if not Path(cwd).is_absolute():
        raise ConfigError(f"the working directory (cwd) {cwd!r} is not an absolute path")


def load_config(path):
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"{path} does not exist")
    except ValueError as error:
        raise ConfigError(f"{path} is not JSON: {error}")
    if not isinstance(config, dict):
        raise ConfigError(f"{path} is not a JSON object")
    for key in ("parse", "first", "resume"):
        if key not in config:
            raise ConfigError(f"{path}: missing {key!r}")
    if config["parse"] not in PARSERS:
        raise ConfigError(f"{path}: unknown parse {config['parse']!r}")
    config.setdefault("vars", {})
    config.setdefault("env", {})
    config.setdefault("stdin", False)
    return config


def install(home, preset_path, variables):
    home = Path(home).resolve()
    config = load_config(preset_path)
    taken = sorted((set(variables) | set(config["vars"])) & set(BUILT_INS))
    if taken:
        raise ConfigError(f"a variable cannot be named after the built-in {', '.join(taken)}")
    config["vars"] = dict(config["vars"], **variables)
    placeholders = dict(config["vars"], message="message", session="session", home=str(home))
    refuse_relative_paths(config["vars"], expand(config.get("cwd", str(home)), placeholders))
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8")
    script = home / "ask_person.py"
    shutil.copyfile(__file__, script)
    wrapper = home / "ask-person"
    wrapper.write_text(
        "#!/bin/sh\n"
        f"exec python3 -I {shlex.quote(str(script))} ask --home {shlex.quote(str(home))}"
        " \"$@\"\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    return wrapper


def _int(value):
    return value if isinstance(value, int) else None


def _json_lines(stdout):
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def _empty():
    return {"ok": False, "reply": None, "session": None, "cost_usd": None,
            "input_tokens": None, "output_tokens": None}


def _parse_claude(stdout):
    out = _empty()
    try:
        result = json.loads(stdout)
    except ValueError:
        return out
    if not isinstance(result, dict):
        return out
    usage = result.get("usage") or {}
    out.update(session=result.get("session_id"), cost_usd=result.get("total_cost_usd"),
               input_tokens=_int(usage.get("input_tokens")),
               output_tokens=_int(usage.get("output_tokens")))
    if isinstance(result.get("result"), str) and not result.get("is_error"):
        out.update(ok=True, reply=result["result"])
    return out


def _add(total, value):
    if not isinstance(value, int):
        return total
    return (total or 0) + value


def _parse_codex(stdout):
    out = _empty()
    failed = False
    for event in _json_lines(stdout):
        kind = event.get("type")
        if kind == "thread.started":
            out["session"] = event.get("thread_id")
        elif kind == "item.completed":
            item = event.get("item") or {}
            if item.get("type") == "agent_message" and isinstance(item.get("text"), str):
                out["reply"] = item["text"]
        elif kind == "turn.completed":
            usage = event.get("usage") or {}
            out["input_tokens"] = _add(out["input_tokens"], usage.get("input_tokens"))
            out["output_tokens"] = _add(out["output_tokens"], usage.get("output_tokens"))
        elif kind in ("turn.failed", "error"):
            failed = True
    out["ok"] = out["reply"] is not None and not failed
    return out


def _parse_opencode(stdout):
    out = _empty()
    texts = []
    failed = False
    for event in _json_lines(stdout):
        out["session"] = out["session"] or event.get("sessionID")
        part = event.get("part") or {}
        kind = event.get("type")
        if kind == "text" and isinstance(part.get("text"), str):
            texts.append(part["text"])
        elif kind == "step_finish":
            if isinstance(part.get("cost"), (int, float)):
                out["cost_usd"] = (out["cost_usd"] or 0) + part["cost"]
            tokens = part.get("tokens") or {}
            out["input_tokens"] = _add(out["input_tokens"], tokens.get("input"))
            out["output_tokens"] = _add(out["output_tokens"], tokens.get("output"))
        elif kind == "error":
            failed = True
    if texts and not failed:
        out.update(ok=True, reply="\n".join(texts))
    return out


def _parse_text(stdout):
    out = _empty()
    if stdout.strip():
        out.update(ok=True, reply=stdout.strip())
    return out


def parse_output(parse, stdout):
    parsers = {"claude-json": _parse_claude, "codex-jsonl": _parse_codex,
               "opencode-json": _parse_opencode, "text": _parse_text}
    if parse not in parsers:
        raise ConfigError(f"unknown parse {parse!r}")
    return parsers[parse](stdout)


def _append(path, record):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def ask(home, message, clock=time.time, new_id=lambda: str(uuid.uuid4()), run=subprocess.run):
    home = Path(home).resolve()
    if not (home / "config.json").exists():
        raise ConfigError(f"{home} has no config.json; run install first")
    config = load_config(home / "config.json")
    with open(home / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        session_file = home / "session"
        if session_file.exists():
            session, template = session_file.read_text(encoding="utf-8").strip(), config["resume"]
        else:
            session, template = new_id(), config["first"]
        variables = dict(config["vars"], message=message, session=session, home=str(home))
        argv = expand_all(template, variables)
        cwd = expand(config.get("cwd", str(home)), variables)
        env = dict(os.environ, **{k: expand(v, variables) for k, v in config["env"].items()})
        try:
            done = run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                       input=message if config["stdin"] else "")
        except OSError as error:
            raise ConfigError(f"cannot start {argv[0]!r}: {error.strerror}")
        with open(home / "stderr.log", "a", encoding="utf-8") as f:
            f.write(done.stderr)
        parsed = parse_output(config["parse"], done.stdout)
        ok = done.returncode == 0 and parsed["ok"]
        session = parsed["session"] or session
        _append(home / "transcript.jsonl", {
            "t": clock(), "ask": message, "ok": ok, "reply": parsed["reply"] if ok else None,
            "session": session, "cost_usd": parsed["cost_usd"],
            "input_tokens": parsed["input_tokens"], "output_tokens": parsed["output_tokens"],
            "exit_code": done.returncode,
        })
        if not ok:
            raise NoReply(f"exit code {done.returncode}")
        if not session_file.exists():
            session_file.write_text(session + "\n", encoding="utf-8")
        return parsed["reply"]


def _vars(pairs):
    out = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep:
            raise ConfigError(f"--var needs KEY=VALUE, got {pair!r}")
        out[key] = value
    return out


def _install_args(rest):
    config, pairs = None, []
    for i in range(0, len(rest), 2):
        option, value = rest[i], rest[i + 1] if i + 1 < len(rest) else None
        if option not in ("--config", "--var") or value is None:
            raise ConfigError(f"install takes --config FILE and --var KEY=VALUE, got {option!r}")
        if option == "--config":
            config = value
        else:
            pairs.append(value)
    if config is None:
        raise ConfigError("install needs --config FILE")
    return config, _vars(pairs)


def main(argv):
    if len(argv) < 3 or argv[0] not in ("install", "ask") or argv[1] != "--home":
        sys.stderr.write(__doc__)
        return 2
    command, home, rest = argv[0], argv[2], argv[3:]
    try:
        if command == "install":
            print(install(home, *_install_args(rest)))
            return 0
        message = " ".join(rest) if rest else sys.stdin.read()
        print(ask(home, message))
    except NoReply:
        sys.stderr.write("ask-person: no reply was received. Wait a moment and send it again.\n")
        return 1
    except (ConfigError, OSError) as error:
        sys.stderr.write(f"ask-person: {error}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
