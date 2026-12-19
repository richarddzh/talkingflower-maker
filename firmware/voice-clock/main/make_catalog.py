"""Compile selection metadata only. Never embed Chinese text, WAVs or cloud credentials."""
import hashlib
import json
import sys
from pathlib import Path

manifest, output, pack = map(Path, sys.argv[1:])
sys.path.insert(0, str(manifest.resolve().parents[2] / "scripts"))
from check_recordings import BASE_COUNT, CHAT, EXTRA_COUNT, load_catalog

rows = load_catalog(expanded=True)
index = json.loads((pack/"VOICE/INDEX.JSN").read_bytes())
if index.get("version") != 2 or index.get("hotspot") != 1:
    raise ValueError("Use the hotspot v2 card pack with the spoken Flower setup menu")
if (index["speaker"], index["resource"], index["rate"], index["channels"], index["bits"]) != (
        "S_yOMisdm22", "seed-icl-2.0", 16000, 1, 16):
    raise ValueError("Wrong audio pack: Minibox voice S_yOMisdm22 / seed-icl-2.0 is required")
fields = ("file", "event", "eligible")
if "chat_extra" in index and index["chat_extra"] != EXTRA_COUNT:
    raise ValueError("Unknown chat expansion")
pack_rows = rows if index.get("chat_extra") else rows[:BASE_COUNT]
if [tuple(r[k] for k in fields) for r in pack_rows] != [tuple(c[k] for k in fields) for c in index["clips"]]:
    raise ValueError("Audio pack and compiled voice selection sheet disagree")
card_error, = [c for c in index["clips"] if c["file"] == "/VOICE/SYS/CARDERR.WAV"]
if hashlib.sha256((pack/card_error["file"][1:]).read_bytes()).hexdigest() != card_error["sha256"]:
    raise ValueError("Embedded card fault audio differs from the selected pack")
lines = ["static const clip_t clips[] = {"]
base, full = dict.fromkeys(CHAT, 0), dict.fromkeys(CHAT, 0)
for i, row in enumerate(rows):
    event, path = row["event"], row["file"]
    stem = Path(path).stem
    if event in CHAT:
        bit = 1 << (int(stem[-2:])-1)
        full[event] |= bit
        if i < BASE_COUNT:
            base[event] |= bit
    if event not in ("opening", "hour_tail"):
        continue
    mask = 0
    hours, _, gate = row["eligible"].partition("@")
    for token in hours.split(";"):
        ends = list(map(int, token.split("-")))
        for h in range(ends[0], ends[-1] + 1):
            mask |= 1 << h
    required = int(gate[1:]) if gate else 0
    number = int(stem[-2:])
    kind = "OPEN" if event == "opening" else "TAIL"
    lines.append(f"{{{kind},{number},{required},0x{mask:x}u,{json.dumps('/tf'+path)}}},")
lines += ["};", "static const chat_pool_t pools[] = {"]
for event, prefix in CHAT.items():
    lines.append(f'{{"{prefix}",0x{base[event]:x}u,0x{full[event]:x}u}},')
lines.append("};")
output.write_text("\n".join(lines)+"\n", encoding="ascii")
