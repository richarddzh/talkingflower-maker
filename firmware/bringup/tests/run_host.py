"""Compile and execute the real portable firmware logic; never open a device."""

import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--cc", nargs="+", default=["cc"], help="host C compiler, e.g. gcc or zig cc")
args = parser.parse_args()
parent = root / ".host-tests"
parent.mkdir(exist_ok=True)
with TemporaryDirectory(dir=parent) as work:
    exe = Path(work) / ("checks.exe" if os.name == "nt" else "checks")
    sources = [root / "main" / f for f in ("levels.c", "probe.c")]
    subprocess.run([*args.cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-I", root / "main", root / "tests" / "host.c", *sources,
                    "-lm", "-o", exe], cwd=root, check=True)
    subprocess.run([exe], cwd=work, check=True)
