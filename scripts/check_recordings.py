"""Validate the recording sheet, audition recipes and offline TF artifacts."""

import csv
import hashlib
import io
import json
import re
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "assets/voice-clock/recordings.csv"
EXTRA = SHEET.with_name("chat-extra.csv")
ORIGINAL_COUNT = 313
BASE_COUNT = ORIGINAL_COUNT + 17 + 6
EXTRA_COUNT = 120
GUIDE = ROOT / "docs/voice-clock/recording-script.md"
LINES = "VOICE/SCRIPTS/LINES.CSV"
BOOK = "VOICE/SCRIPTS/GUIDE.MD"
INDEX = "VOICE/INDEX.JSN"
SUMS = "VOICE/HASHES.SUM"
RESOURCE = "seed-icl-2.0"
SPEAKER = "S_yOMisdm22"
RATE = 16000
META = {"version": 2, "hotspot": 1, "rate": RATE, "channels": 1, "bits": 16, "resource": RESOURCE,
        "speaker": SPEAKER, "lines": "/" + LINES, "guide": "/" + BOOK}
SETUP_SYS = {
    "MENU": "setup_menu", "BTMODE": "setup_bluetooth", "BTID": "bluetooth_id", "MANUAL": "setup_manual",
    "PERIOD": "choose_period", "AM": "period_am", "PM": "period_pm", "SETHOUR": "choose_hour",
    "TENS": "choose_minute_tens", "ONES": "choose_minute_ones", "TIMEDONE": "manual_time_set",
    "NOMIC": "mic_absent", "CHATDIS": "chat_disabled", "EVE": "period_evening",
    **{f"D{n}": f"digit_{n}" for n in range(10)},
    "NOON": "period_noon", "APMODE": "setup_hotspot", "APHELP": "hotspot_help",
    "NOMUSIC": "music_missing", "RADFAIL": "radio_failed",
    **{f"{group}{i}": f"{group.lower()}_{i}" for group, count in
       (("QUIET", 5), ("ASR", 3), ("AGENT", 4), ("TTS", 2), ("MUTE", 4)) for i in range(1, count + 1)},
}
EVENING = "/VOICE/SYS/EVE.WAV"
# Sorted digest/path lines from the shipped 312-WAV v2 ZIP, before the EVE addition.
BASE_AUDIO = "611b9f0be01613e3ef5cdcd5f99fc8e06ab801e77d671db16ec9c304f6ecd0dd"
BASE_CHAT = dict(tongue="TW", joke="JK", quote="QT", science="SC", comfort="CM", snack="SN")
CHAT = dict(BASE_CHAT, classics="CL", philosophy="PH", modern="MT")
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


def sheet_bytes(expanded):
    base = SHEET.read_bytes()
    if not expanded:
        return base
    return (base.rstrip(b"\r\n") + b"\n" + EXTRA.read_bytes().split(b"\n", 1)[1]).replace(b"\r\n", b"\n")


def load_catalog(expanded=False):
    with SHEET.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        check(reader.fieldnames == ["file", "event", "eligible", "spoken", "direction"], "CSV header")
        rows = list(reader)
    check(len(rows) == BASE_COUNT, f"expected {BASE_COUNT} base clips")
    if expanded:
        with EXTRA.open(encoding="utf-8-sig", newline="") as src:
            extra = csv.DictReader(src)
            check(extra.fieldnames == reader.fieldnames, "extra CSV header")
            additions = list(extra)
        expected = [f"/VOICE/CHAT/{prefix}{i:02}.WAV"
                    for prefix, start in (("QT", 7), ("SC", 9), ("CL", 1), ("PH", 1), ("MT", 1))
                    for i in range(start, start+24)]
        check([r["file"] for r in additions] == expected, "incorrect extra chat IDs")
        rows.extend(additions)
        spoken = [r["spoken"] for r in rows if r["event"] in CHAT]
        check(len(set(spoken)) == 44 + EXTRA_COUNT, "missing or duplicate chat lines")
    guide = GUIDE.read_text(encoding="utf-8")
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
            check(spec == "half;click" and 1 <= int(stem[-2:]) <= 32, path)
        elif event == "system":
            check(folder == "SYS" and spec not in events, path)
            events.add(spec)
        elif event.startswith("click_"):
            active = stem.startswith("M") or (stem.startswith("H") and 1 <= int(stem[1:]) <= 12)
            check(folder == "TIME" and spec == ("click;manual" if active else "legacy"), path)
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
    check(set(CHAT if expanded else BASE_CHAT) <= {r["event"] for r in rows}, "missing chat category")
    system = {Path(r["file"]).stem: r["eligible"] for r in rows if r["event"] == "system"}
    check(len(system) == 62, "expected 62 system prompts")
    check(all(system.get(s) == e for s, e in SETUP_SYS.items()), "missing or mislabelled v2 prompt")
    check(clips[EVENING] == "晚上", "incorrect evening prefix")
    check({"PAIR", "SAVED", "SYNCOK"} <= system.keys(), "missing Bluetooth prompts")
    check(clips["/VOICE/SYS/BTID.WAV"] == "我的蓝牙编号是", "incorrect Bluetooth ID prefix")
    for n, digit in enumerate(DIGITS):
        check(clips[f"/VOICE/SYS/D{n}.WAV"] == digit + "。", f"incorrect D{n}")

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
    minute_examples = re.findall(r"^\| (\d\d):(\d\d) \| ((?:SYS/|TIME/)[^|]+?) \| ([^|\n]+?) \|$", guide, re.M)
    check(len(minute_examples) >= 6, "missing minute audition recipes")
    for hour, minute, recipe, spoken in minute_examples:
        h = int(hour)
        prefix = [] if h < 12 else ["SYS/NOON" if h == 12 else "SYS/PM" if h < 18 else "SYS/EVE"]
        expected = [*prefix, f"TIME/H{h % 12 or 12:02}", f"TIME/M{minute}"]
        check(recipe.split() == expected, recipe)
        check("".join(clips[f"/VOICE/{s}.WAV"].rstrip("。") for s in expected) == spoken, recipe)
    return rows


def card_guide():
    # Keep the complete guide readable on a disconnected card, without broken repository links.
    links = {f"../../assets/voice-clock/{name}": "LINES.CSV" for name in ("recordings.csv", "chat-extra.csv")}
    def offline_link(match):
        label, target = match.groups()
        return f"[{label}]({links[target]})" if target in links else label
    return re.sub(r"\[([^]\n]+)\]\(([^)\n]+)\)", offline_link, GUIDE.read_text(encoding="utf-8")).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hash_list(digests):
    return "".join(f"{sha}  /{path}\n" for path, sha in sorted(digests.items())).encode("ascii")


def verify_original_audio(digests):
    check(digests.get(EVENING[1:]) == "82ab0971cfc30296404855950383a7e5c02304d6147bfd597f531d074f4842d6",
          "original evening prompt does not match the shipped fixed-voice pack")
    original = {path: sha for path, sha in digests.items() if "/" + path != EVENING}
    lines = sorted(hash_list(original).splitlines(keepends=True))
    check(len(original) == 312 and digest(b"".join(lines)) == BASE_AUDIO,
          "original 312 audio hashes do not match the shipped fixed-voice pack")


def frames(data):
    check(data[:4] == b"RIFF" and int.from_bytes(data[4:8], "little") == len(data) - 8,
          "invalid RIFF size")
    with wave.open(io.BytesIO(data), "rb") as wav:
        n = wav.getnframes()
        check((wav.getframerate(), wav.getsampwidth(), wav.getnchannels(), wav.getcomptype()) ==
              (RATE, 2, 1, "NONE") and n > 0, "expected mono PCM16 16000 Hz WAV")
        samples = wav.readframes(n)
        check(len(samples) == n * 2 and any(samples), "truncated or silent WAV")
    return n


def verify_pack(z, rows):
    """Check all bytes against the trusted catalog before copying any ZIP member."""
    names = {r["file"][1:] for r in rows} | {INDEX, SUMS, LINES, BOOK}
    entries = z.infolist()
    check(len(entries) == len(names) and {e.filename for e in entries} == names,
          "unexpected, missing or duplicate ZIP members")
    check(all(0 < e.file_size <= 2 * 1024 * 1024 for e in entries), "invalid member size")
    lines, guide, index = z.read(LINES), z.read(BOOK), z.read(INDEX)
    # Git may have checked out the trusted sheet with different line endings on this computer.
    expanded = len(rows) == BASE_COUNT + EXTRA_COUNT
    check(lines.replace(b"\r\n", b"\n") == sheet_bytes(expanded).replace(b"\r\n", b"\n") and
          guide == card_guide(), "card scripts differ from sources")
    check(b'"clips"' in index[:511], "clips key outside device bootstrap window")
    meta = json.loads(index)
    check(isinstance(meta, dict) and isinstance(meta.get("clips"), list), "invalid index")
    clips = meta.pop("clips")
    expected_meta = {**META, "chat_extra": EXTRA_COUNT} if expanded else META
    check(meta == expected_meta and len(clips) == len(rows), "incorrect voice pack version, format or size")
    sums = {}
    for clip, row in zip(clips, rows):
        path = row["file"][1:]
        audio = z.read(path)
        sha = digest(audio)
        check(clip == {**row, "frames": frames(audio), "sha256": sha}, f"index mismatch: {path}")
        check(not path.startswith("VOICE/FIX/") or len(audio) <= 256 * 1024, f"FIX too large: {path}")
        sums[path] = sha
    verify_original_audio({r["file"][1:]: sums[r["file"][1:]] for r in rows[:ORIGINAL_COUNT]})
    sums.update({LINES: digest(lines), BOOK: digest(guide), INDEX: digest(index)})
    hashes = z.read(SUMS)
    check(hashes == hash_list(sums), "HASHES.SUM mismatch")
    sums[SUMS] = digest(hashes)
    return sums


if __name__ == "__main__":
    print(f"{len(load_catalog())} base / {len(load_catalog(True))} expanded unique 8.3 WAV paths; v2 menu, hourly pools, click vocabulary "
          "and guide examples OK")
