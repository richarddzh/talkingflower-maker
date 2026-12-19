"""Build Talking Flower's prepaid/offline WAV pack using Doubao's official TTS endpoint."""
import argparse
import base64
import io
import json
import os
from pathlib import Path
import urllib.error
import urllib.request
import uuid
import wave
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from check_recordings import (ORIGINAL_COUNT, BOOK, EXTRA_COUNT, INDEX, LINES, META, RATE, RESOURCE, ROOT, sheet_bytes,
                              SPEAKER, SUMS, card_guide, digest, frames, hash_list, load_catalog,
                              verify_pack, verify_original_audio)

URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"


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
        error.close()
        raise RuntimeError(f"TTS HTTP {error.code}") from None
    pcm = bytearray()
    complete = False
    with response:
        for line in response:
            if not line.strip():
                continue
            event = json.loads(line)
            code = event.get("code")
            if code not in (0, 20000000):
                raise RuntimeError(f"TTS event {code}" if isinstance(code, int) else "Invalid TTS event")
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


def api_key():
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as env:
                return winreg.QueryValueEx(env, "DOUBAO_TTS_API_KEY")[0]
        except FileNotFoundError:
            return None
    return os.environ.get("DOUBAO_TTS_API_KEY")


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"scripts/local"/SPEAKER)
    parser.add_argument("--only", metavar="/VOICE/HOUR/H07.WAV", help="Generate one exact manifest path")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Use the local cache only (default)")
    parser.add_argument("--expanded", action="store_true", help="Build the expanded pack in expanded/ from the same cache")
    mode.add_argument("--synthesize-new", action="store_true", help="Allow paid TTS for missing new clips only")
    args = parser.parse_args()
    rows = load_catalog(args.expanded)
    cache = args.out/".cache"
    if args.expanded:
        args.out /= "expanded"
    cached_paths = {row["file"]: cache/(digest(json.dumps([URL, RESOURCE, SPEAKER, RATE, row["spoken"]],
                         ensure_ascii=False).encode())+".wav") for row in rows}
    old = {}
    for row in rows[:ORIGINAL_COUNT]:
        path = row["file"]
        cached = cached_paths[path]
        if not cached.is_file():
            parser.error(f"{path}: missing original cache entry; no API call made")
        old[path[1:]] = digest(cached.read_bytes())
    verify_original_audio(old)
    if args.only:
        rows = [r for r in rows if r["file"] == args.only]
        if len(rows) != 1:
            parser.error("--only must be a file in the selected catalog")
    if not args.synthesize_new:
        missing = [r["file"] for r in rows if not cached_paths[r["file"]].is_file()]
        if missing:
            parser.error(f"{len(missing)} uncached clips starting at {missing[0]}; no output or API call")
    client = key = None
    clips = []
    made = 0
    for i, row in enumerate(rows, 1):
        name = row["file"]
        cached = cached_paths[name]
        if not cached.exists():
            if not args.synthesize_new or name[1:] in old:
                raise SystemExit(f"{name}: no verified-voice cache entry; no API call made")
            if client is None:
                key = api_key()
                if not key:
                    parser.error("DOUBAO_TTS_API_KEY missing; no API call made")
                client = urllib.request.build_opener(NoRedirect())
            try:
                audio = synthesize(client, key, row["spoken"])
                frames(audio)
            except (OSError, ValueError, RuntimeError, wave.Error) as error:
                raise SystemExit(f"{name}: {error}; batch stopped, no automatic retry") from None
            write_atomic(cached, audio)
            made += 1
            print(f"TTS complete: {name}", flush=True)
        audio = cached.read_bytes()
        n = frames(audio)
        write_atomic(args.out/name[1:], audio)
        clips.append({**row, "frames": n, "sha256": digest(audio)})
        if i == 1 or i % 10 == 0 or i == len(rows):
            print(f"{i}/{len(rows)} {name} ({n} frames)", flush=True)
    if not args.only:
        checksums = {clip["file"][1:]: clip["sha256"] for clip in clips}
        meta = {**META, "chat_extra": EXTRA_COUNT} if args.expanded else META
        for path, data in ((LINES, sheet_bytes(args.expanded)), (BOOK, card_guide()),
                           (INDEX, json.dumps({**meta, "clips": clips}, ensure_ascii=False).encode())):
            write_atomic(args.out/path, data)
            checksums[path] = digest(data)
        write_atomic(args.out/SUMS, hash_list(checksums))
        package = args.out/"flower-voice-pack.zip"
        with ZipFile(package.with_suffix(".tmp"), "w", ZIP_DEFLATED) as z:
            for path in [*checksums, SUMS]:
                z.writestr(ZipInfo(path), (args.out/path).read_bytes(), compress_type=ZIP_DEFLATED)
        with ZipFile(package.with_suffix(".tmp")) as z:
            verify_pack(z, rows)
        package.with_suffix(".tmp").replace(package)
        print(f"Verified {len(clips)} clips ({made} newly synthesized, {len(clips)-made} cached): {package}")


if __name__ == "__main__":
    main()
