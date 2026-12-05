"""Explore shorter front chords without replacing the orderable PCB."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from profile_geometry import FRONT, MOUTH, SIDE

ROOT = Path(__file__).resolve().parent
CLI = Path(sys.executable).with_name("kicad-cli.exe")


def candidates():
    # Keep USB and the carrier connectors fixed. Move the entire battery buck
    # group together to preserve the local input and switching loops.
    for front, u3, c18 in product((27.4, 27.8, 28.2, 28.6), (-1.8, -2.2), (1.2, 1.6)):
        yield dict(front=front, key_y=round(front-10.3, 2), h3=(14.4, 11.5),
                   u3_shift=u3, c18_shift=c18)


def score(candidate):
    return candidate["front"], abs(candidate["u3_shift"]) + candidate["c18_shift"]


def trial(candidate):
    with TemporaryDirectory(prefix="flower-layout-") as temp:
        work = Path(temp) / "kicad"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            "renders", "fabrication", "checks", "__pycache__", "*.kicad_prl", ".layout-trial.json"))
        (work / ".layout-trial.json").write_text(json.dumps(candidate), encoding="utf-8")
        cmd = [sys.executable, str(work / "generate.py")]
        build = subprocess.run(cmd, cwd=work, capture_output=True, text=True, errors="replace")
        if build.returncode:
            return candidate, False, (build.stderr.strip() or build.stdout.strip()).splitlines()[-1]
        report = work / "trial.rpt"
        drc = subprocess.run([str(CLI), "pcb", "drc", "--exit-code-violations", "-o",
                              str(report), str(work / "flower.kicad_pcb")],
                             cwd=work, capture_output=True, text=True, errors="replace")
        if drc.returncode not in (0, 5) or not report.is_file():
            raise RuntimeError(drc.stderr.strip() or drc.stdout.strip() or f"KiCad DRC exit {drc.returncode}")
        details = report.read_text(encoding="utf-8").splitlines()
        violations = [line for line in details if line.startswith("[") or "Found " in line]
        return candidate, drc.returncode == 0, "; ".join(violations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=8, help="maximum number of candidates to route")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    if not CLI.is_file():
        parser.error("Use KiCad 10's bundled Python")
    board = ROOT / "flower.kicad_pcb"
    original = sha256(board.read_bytes()).digest()
    with ThreadPoolExecutor(max_workers=2) as pool:
        best = None
        for candidate, valid, detail in pool.map(trial, sorted(candidates(), key=score)[:args.limit]):
            depth = candidate["front"] - MOUTH
            print(f"{2 * SIDE:.2f} x {depth:.2f} mm | {'PASS' if valid else 'FAIL'} | {candidate} | {detail}")
            if valid and best is None:
                best = candidate
    if sha256(board.read_bytes()).digest() != original:
        raise RuntimeError("The orderable board changed during the search")
    if best is None:
        sys.exit("No candidate passed in this search budget")
    print(f"Best tested front chord saves {FRONT - best['front']:.2f} mm. "
          "Still needs enclosure, tool sweep and independent electrical review; no order files were replaced.")


if __name__ == "__main__":
    main()
