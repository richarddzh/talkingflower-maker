"""Compile selection metadata only. Never embed Chinese text, WAVs or cloud credentials."""
import csv
import hashlib
import json
import sys
from pathlib import Path

manifest, output, pack = map(Path, sys.argv[1:])
with manifest.open(encoding="utf-8-sig", newline="") as src:
    rows = list(csv.DictReader(src))
index = json.loads((pack/"VOICE/INDEX.JSN").read_bytes())
if index.get("version") != 2:
    raise ValueError("Use the v2 card pack with the spoken offline setup menu")
if (index["speaker"], index["resource"], index["rate"], index["channels"], index["bits"]) != (
        "S_yOMisdm22", "seed-icl-2.0", 16000, 1, 16):
    raise ValueError("Wrong audio pack: Minibox voice S_yOMisdm22 / seed-icl-2.0 is required")
fields = ("file", "event", "eligible")
if [tuple(r[k] for k in fields) for r in rows] != [tuple(c[k] for k in fields) for c in index["clips"]]:
    raise ValueError("Audio pack and compiled voice selection sheet disagree")
card_error, = [c for c in index["clips"] if c["file"] == "/VOICE/SYS/CARDERR.WAV"]
if hashlib.sha256((pack/card_error["file"][1:]).read_bytes()).hexdigest() != card_error["sha256"]:
    raise ValueError("Embedded card fault audio differs from the selected pack")
groups = {"tongue": 0, "joke": 1, "quote": 2, "science": 3, "comfort": 4, "snack": 5}
lines = []
for row in rows:
    event, path = row["event"], row["file"]
    stem = Path(path).stem
    gid = groups.get(event, -1)
    if event not in ("opening", "hour_tail") and gid == -1:
        continue
    mask = 0
    required = 0
    if gid == -1:
        hours, _, gate = row["eligible"].partition("@")
        for token in hours.split(";"):
            ends = list(map(int, token.split("-")))
            for h in range(ends[0], ends[-1] + 1):
                mask |= 1 << h
        required = int(gate[1:]) if gate else 0
    number = int(stem[-2:])
    kind = "OPEN" if event == "opening" else "TAIL" if event == "hour_tail" else "CHAT"
    lines.append(f"{{{kind},{gid},{number},{required},0x{mask:x}u,{json.dumps('/tf'+path)}}},")
output.write_text("\n".join(lines)+"\n", encoding="ascii")
