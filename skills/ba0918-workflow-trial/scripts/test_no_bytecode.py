"""The scripts that import record_form leave no bytecode in the directory they run from."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

HERE = Path(__file__).resolve().parent


@pytest.mark.parametrize("script, args", [
    ("convert_claude.py", ["in.txt", "out.json"]),
    ("convert_codex.py", ["in.txt", "out.json"]),
    ("convert_opencode.py", ["in.txt", "out.json"]),
    ("aggregate_records.py", ["records"]),
])
def test_running_a_script_writes_no_pycache_beside_it(tmp_path, script, args):
    copy = tmp_path / "skill" / "scripts"
    copy.mkdir(parents=True)
    for name in (script, "record_form.py"):
        shutil.copyfile(HERE / name, copy / name)
    work = tmp_path / "work"
    (work / "records").mkdir(parents=True)
    (work / "in.txt").write_text("", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    done = subprocess.run([sys.executable, str(copy / script), *args], cwd=work, env=env,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert not (copy / "__pycache__").exists()
