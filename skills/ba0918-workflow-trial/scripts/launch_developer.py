#!/usr/bin/env python3
"""Run one request as a fresh developer session and keep what the CLI emitted.

usage:
  launch_developer.py --config DEVELOPER_JSON --records DIR --run N
                      --preface FILE --request FILE [--var KEY=VALUE]...

The launch line is read from the kit's DEVELOPER_JSON (an isolation wrapper, when the kit
chose one, is part of that line). `{{name}}` placeholders in the line, its cwd and env, and in
the preface are filled from the file's `vars`, then `--var`, then the built-ins `prompt`,
`session` (a fresh UUID), `records` (absolute) and `run`; `--var` cannot set a built-in. A
path is given absolute: a variable whose relative value names a file or directory from the
directory this is called from, or a cwd that is not absolute, stops the launch before anything
is written. The request text is sent verbatim. A CLI that cannot be started leaves nothing of
the run behind, so the same number can be launched again.

Writes under DIR: run<N>.prompt.txt, .argv.json, .session, .start, .end, .stdout, .stderr,
.exit. The CLI's stdout is the session record; nothing is looked up anywhere else.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

PLACEHOLDER = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}")
BUILT_INS = ("prompt", "session", "records", "run")
OUTPUTS = ("prompt.txt", "argv.json", "session", "start", "end", "stdout", "stderr", "exit")


class ConfigError(Exception):
    """The kit's launch file or the arguments cannot be used as given."""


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
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(config.get("argv"), list) or not config["argv"]:
        raise ConfigError(f"{path}: 'argv' must be a non-empty list")
    config.setdefault("stdin", False)
    config.setdefault("cwd", "{{workdir}}")
    config.setdefault("env", {})
    config.setdefault("vars", {})
    return config


def compose_prompt(preface_text, request_text, variables):
    return expand(preface_text, variables).rstrip("\n") + "\n\n" + request_text


def launch(config_path, records, n, preface_path, request_path, variables,
           clock=time.time, new_id=lambda: str(uuid.uuid4()), run=subprocess.run):
    records = Path(records).resolve()
    base = records / f"run{n}"
    if Path(f"{base}.start").exists():
        raise ConfigError(f"run {n} is already recorded in {records}")
    taken = sorted(set(variables) & set(BUILT_INS))
    if taken:
        raise ConfigError(f"--var cannot set the built-in {', '.join(taken)}")
    config = load_config(config_path)
    session = new_id()
    filled = dict(config["vars"], **variables, session=session, records=str(records), run=str(n))
    prompt = compose_prompt(Path(preface_path).read_text(encoding="utf-8"),
                            Path(request_path).read_text(encoding="utf-8"), filled)
    filled["prompt"] = prompt
    argv = expand_all(config["argv"], filled)
    cwd = expand(config["cwd"], filled)
    refuse_relative_paths({k: v for k, v in filled.items() if k not in BUILT_INS}, cwd)
    extra_env = {k: expand(v, filled) for k, v in config["env"].items()}

    records.mkdir(parents=True, exist_ok=True)
    Path(f"{base}.prompt.txt").write_text(prompt, encoding="utf-8")
    Path(f"{base}.argv.json").write_text(
        json.dumps({"argv": argv, "cwd": cwd, "env": extra_env}, indent=2, ensure_ascii=False)
        + "\n", encoding="utf-8")
    Path(f"{base}.session").write_text(session + "\n", encoding="utf-8")
    start = clock()
    Path(f"{base}.start").write_text(f"{start}\n", encoding="utf-8")
    try:
        with open(f"{base}.stdout", "w", encoding="utf-8") as out, \
                open(f"{base}.stderr", "w", encoding="utf-8") as err:
            done = run(argv, cwd=cwd, env=dict(os.environ, **extra_env), stdout=out,
                       stderr=err, text=True, input=prompt if config["stdin"] else "")
    except OSError as error:
        for suffix in OUTPUTS:
            Path(f"{base}.{suffix}").unlink(missing_ok=True)
        raise ConfigError(f"cannot start {argv[0]!r}: {error.strerror}; nothing of run {n} "
                          "was kept, so the same number can be launched again")
    end = clock()
    Path(f"{base}.end").write_text(f"{end}\n", encoding="utf-8")
    Path(f"{base}.exit").write_text(f"{done.returncode}\n", encoding="utf-8")
    return {"run": n, "seconds": end - start, "exit_code": done.returncode}


def _vars(pairs):
    out = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep:
            raise ConfigError(f"--var needs KEY=VALUE, got {pair!r}")
        out[key] = value
    return out


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True)
    parser.add_argument("--records", required=True)
    parser.add_argument("--run", required=True, type=int)
    parser.add_argument("--preface", required=True)
    parser.add_argument("--request", required=True)
    parser.add_argument("--var", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        summary = launch(args.config, args.records, args.run, args.preface, args.request,
                         _vars(args.var))
    except ConfigError as error:
        sys.stderr.write(f"launch_developer: {error}\n")
        return 2
    except (OSError, ValueError) as error:
        sys.stderr.write(f"launch_developer: {error}\n")
        return 2
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
