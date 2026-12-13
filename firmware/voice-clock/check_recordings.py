"""Statically check the recording sheet and the playable recipes in the guide."""

import csv
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CHAT = dict(tongue="TW", joke="JK", quote="QT", science="SC", comfort="CM", snack="SN")
SCHEDULED = range(7, 24)
DIGITS = "零一二三四五六七八九"


def number(n):
    tens, units = divmod(n, 10)
    if not tens:
        return DIGITS[units]
    return ("" if tens == 1 else DIGITS[tens]) + "十" + (DIGITS[units] if units else "")


def hour_word(n):
    return ("两" if n == 2 else number(n)) + "点"


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def hours(spec):
    values = set()
    for part in spec.split(";"):
        check(re.fullmatch(r"\d\d(?:-\d\d)?", part), spec)
        ends = list(map(int, part.split("-")))
        check(7 <= ends[0] <= ends[-1] <= 23, spec)
        values.update(range(ends[0], ends[-1] + 1))
    return values


def main():
    with (ROOT / "recordings.csv").open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        check(reader.fieldnames == ["file", "event", "eligible", "spoken", "direction"], "CSV header")
        rows = list(reader)
    guide = (ROOT / "recording-script.md").read_text(encoding="utf-8")
    clips, eligible, gates, events = {}, {}, {}, set()
    for row in rows:
        path, event, spec, text, direction = (row[k] for k in reader.fieldnames)
        check(None not in row and all((text, direction, spec)), path)
        check(re.fullmatch(r"/VOICE/[A-Z0-9]{1,8}/[A-Z0-9]{1,8}\.WAV", path), path)
        check(path not in clips, f"duplicate: {path}")
        clips[path] = text
        _, _, folder, name = path.split("/")
        stem = name[:-4]
        if event in CHAT:
            check(folder == "CHAT" and re.fullmatch(CHAT[event] + r"\d\d", stem), path)
            check(spec == "half;click", path)
        elif event == "system":
            check(folder == "SYS" and spec not in events, path)
            events.add(spec)
        elif event.startswith("click_"):
            check(folder == "TIME" and spec == "click", path)
            kind = {"INTRO": "intro", "H": "hour", "M": "minute", "S": "second"}
            check(event == "click_" + kind[stem if stem == "INTRO" else stem[0]], path)
        else:
            slots = {"opening": ("OPEN", r"O\d\d"), "hour_core": ("HOUR", r"H\d\d"),
                     "hour_fix": ("FIX", r"F\d\d"), "hour_tail": ("TAIL", r"T\d{4}")}
            directory, pattern = slots[event]
            check(folder == directory and re.fullmatch(pattern, stem), path)
            span, _, gate = spec.partition("@")
            eligible[stem] = hours(span)
            gates[stem] = gate
            check(not gate or (folder == "TAIL" and gate.startswith("O")), path)
            if folder == "HOUR":
                h = int(stem[1:])
                check(eligible[stem] == {n for n in SCHEDULED if (n - 1) % 12 + 1 == h}, path)
                check(text == (hour_word(h) + "！") * 2, path)
            elif folder == "FIX":
                h = int(stem[1:])
                check(10 <= h <= 16 and eligible[stem] == {h}, path)
                check(text.startswith(hour_word(h % 12 + 1) + "！"), path)
                check(text.endswith((hour_word((h - 1) % 12 + 1) + "！") * 2), path)
            elif folder == "TAIL":
                check(eligible[stem] == {int(stem[1:3])}, path)

    time = {"/VOICE/TIME/INTRO.WAV": "现在是"}
    for prefix, total, unit in (("H", 24, "点"), ("M", 60, "分"), ("S", 60, "秒。")):
        for n in range(total):
            time[f"/VOICE/TIME/{prefix}{n:02}.WAV"] = hour_word(n) if prefix == "H" else number(n) + unit
    check(time == {p: t for p, t in clips.items() if "/TIME/" in p}, "incorrect click vocabulary")
    check(set(CHAT) <= {r["event"] for r in rows}, "missing chat category")

    def id_path(stem):
        directory = {"O": "OPEN", "H": "HOUR", "F": "FIX", "T": "TAIL"}[stem[0]]
        return f"/VOICE/{directory}/{stem}.WAV"

    for h in SCHEDULED:
        check(h in eligible[f"H{(h - 1) % 12 + 1:02}"], f"no core at {h}")
        fixes = {s for s, hrs in eligible.items() if s.startswith("F") and h in hrs}
        check(fixes == ({f"F{h}"} if 10 <= h <= 16 else set()), f"wrong correction pool at {h}")
        tails = [s for s in eligible if s.startswith("T") and h in eligible[s]]
        check(any(not gates[t] for t in tails), f"no standalone tail at {h}")
        check(all(not gates[t] or h in eligible[gates[t]] for t in tails), f"unreachable tail at {h}")

    samples = re.findall(r"^\| (\d\d):00 \| ([OHFT0-9 ]+) \| ([^|\n]+?) \|$", guide, re.M)
    check(len(samples) >= 18, "missing hourly audition recipes")
    for hour, recipe, spoken in samples:
        ids = recipe.split()
        check(re.fullmatch(r"O?[HF]T", "".join(s[0] for s in ids)), recipe)
        check(all(int(hour) in eligible[s] for s in ids), recipe)
        check(not gates[ids[-1]] or gates[ids[-1]] == ids[0], recipe)
        check("".join(clips[id_path(s)] for s in ids) == spoken, recipe)
    for name in ("SC01", "TW01", "CM01", "CM02", "SN01"):
        check(clips[f"/VOICE/CHAT/{name}.WAV"] in guide, name)
    print(f"{len(clips)} unique 8.3 paths; 17 hourly pools, 7 atomic correction scripts, "
          f"{len(time)} exact-time clips, {len(samples)} hourly and 5 chat examples OK")


if __name__ == "__main__":
    main()
