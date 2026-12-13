"""Build Talking Flower's prepaid/offline WAV pack using Doubao's official TTS endpoint."""
import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.request
import uuid
import wave
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
RATE = 16000
RESOURCE = "seed-icl-2.0"
SPEAKER = "S_yOMisdm22"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError(f"TTS returned a redirect ({code}); credential not forwarded")


def synthesize(client, key, text):
    payload = {"user": {"uid": "talking-flower-pack"}, "event": 200, "req_params": {
        "text": text, "speaker": SPEAKER, "audio_params": {"format": "pcm", "sample_rate": RATE}}}
    request = urllib.request.Request(URL, json.dumps(payload, ensure_ascii=False).encode(), headers={
        "Content-Type": "application/json", "X-Api-Key": key, "X-Api-Resource-Id": RESOURCE,
        "X-Api-Connect-Id": str(uuid.uuid4())})
    try:
        response = client.open(request, timeout=40)
    except urllib.error.HTTPError as error:
        # Never dump request headers, binary audio, or an arbitrary server response.
        raw = error.read(2048).decode("utf-8", "replace")
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        detail = str(data.get("message", "")).replace(key, "[redacted]")[:180]
        raise RuntimeError(f"TTS HTTP {error.code}, {data.get('code', '-')}: {detail}") from None
    pcm = bytearray()
    complete = False
    with response:
        for line in response:
            if not line.strip():
                continue
            event = json.loads(line)
            code = event.get("code")
            if code not in (0, 20000000):
                detail = str(event.get("message", "")).replace(key, "[redacted]")[:180]
                raise RuntimeError(f"TTS event {code}: {detail}")
            if event.get("data"):
                pcm.extend(base64.b64decode(event["data"], validate=True))
            if code == 20000000:
                complete = True
                break
    if not complete or not pcm or len(pcm) % 2 or not any(pcm) or pcm.startswith(b"RIFF"):
        raise RuntimeError("Missing completion or invalid raw PCM; no WAV saved")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        w.writeframes(pcm)
    return buf.getvalue()


def verify(data):
    with wave.open(io.BytesIO(data), "rb") as w:
        n = w.getnframes()
        if (w.getframerate(), w.getsampwidth(), w.getnchannels(), w.getcomptype()) != (RATE, 2, 1, "NONE") or not n:
            raise ValueError("Unexpected WAV format")
        if len(w.readframes(n)) != n * 2:
            raise ValueError("Truncated WAV")
    return n


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"scripts/local"/SPEAKER)
    parser.add_argument("--only", metavar="/VOICE/HOUR/H07.WAV", help="Generate one exact manifest path")
    parser.add_argument("--offline", action="store_true", help="Rebuild from the selected voice cache only; never call TTS")
    args = parser.parse_args()
    key = os.environ.get("DOUBAO_TTS_API_KEY")
    if not args.offline and not key:
        parser.error("DOUBAO_TTS_API_KEY is missing from this process environment")
    with (ROOT/"firmware/voice-clock/recordings.csv").open(encoding="utf-8-sig", newline="") as src:
        rows = list(csv.DictReader(src))
    if args.only:
        rows = [r for r in rows if r["file"] == args.only]
        if len(rows) != 1:
            parser.error("--only must be a file in recordings.csv")
    cache = args.out/".cache"
    cache.mkdir(parents=True, exist_ok=True)
    client = urllib.request.build_opener(NoRedirect())
    clips = []
    for i, row in enumerate(rows, 1):
        name = row["file"]
        if not re.fullmatch(r"/VOICE/[A-Z0-9_]{1,8}/[A-Z0-9_]{1,8}\.WAV", name):
            raise ValueError(f"Invalid manifest path: {name}")
        ident = hashlib.sha256(json.dumps([URL, RESOURCE, SPEAKER, RATE, row["spoken"]],
                                           ensure_ascii=False).encode()).hexdigest()
        cached = cache/(ident+".wav")
        if not cached.exists():
            if args.offline:
                raise SystemExit(f"{name}: no verified-voice cache entry; no API call made")
            try:
                audio = synthesize(client, key, row["spoken"])
            except (OSError, ValueError, RuntimeError) as error:
                raise SystemExit(f"{name}: {error}; batch stopped, no automatic retry") from None
            verify(audio)
            cached.with_suffix(".tmp").write_bytes(audio)
            cached.with_suffix(".tmp").replace(cached)
        audio = cached.read_bytes()
        frames = verify(audio)
        dest = args.out/name.lstrip("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.with_suffix(".tmp").write_bytes(audio)
        dest.with_suffix(".tmp").replace(dest)
        clips.append({k: row[k] for k in ("file", "event", "eligible")} |
                     {"frames": frames, "sha256": hashlib.sha256(audio).hexdigest()})
        if i == 1 or i % 10 == 0 or i == len(rows):
            print(f"{i}/{len(rows)} {name} ({frames} frames)", flush=True)
    if not args.only:
        index = args.out/"VOICE/INDEX.JSN"
        index.write_text(json.dumps({"version": 1, "rate": RATE, "channels": 1, "bits": 16,
                                     "resource": RESOURCE, "speaker": SPEAKER, "clips": clips}, ensure_ascii=False), encoding="utf-8")
        sums = index.with_name("HASHES.SUM")
        sums.write_text("".join(f"{clip['sha256']}  {clip['file']}\n" for clip in clips), encoding="ascii")
        package = args.out/"flower-voice-pack.zip"
        with ZipFile(package.with_suffix(".tmp"), "w", ZIP_DEFLATED) as z:
            z.write(index, "VOICE/INDEX.JSN")
            z.write(sums, "VOICE/HASHES.SUM")
            for clip in clips:
                path = clip["file"].lstrip("/")
                z.write(args.out/path, path)
        package.with_suffix(".tmp").replace(package)
        print(f"Completed {len(clips)} clips: {package}")


if __name__ == "__main__":
    main()
