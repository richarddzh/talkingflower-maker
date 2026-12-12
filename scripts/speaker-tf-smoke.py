"""Exercise the selected ESP32-C3's speaker and TF diagnostics over native USB."""
import argparse
import re
import sys
import time

import serial


CASES = (
    ("led off", r"LED OFF: ESP_OK"),
    ("wav", r"MEDIA FLASH WAV: OK \([1-9]\d* PCM frames\)"),
    ("mp3", r"MEDIA FLASH MP3: OK \([1-9]\d* PCM frames\)"),
    ("sdread", r"SD READ: sector 0 \(contents not printed\): ESP_OK"),
    ("sdwrite", r"SD WRITE: probe=OK, unmount=ESP_OK"),
    ("tf wav", r"MEDIA TF WAV: OK \([1-9]\d* PCM frames\).*SD MEDIA: OK; unmount=ESP_OK"),
    ("tf mp3", r"MEDIA TF MP3: OK \([1-9]\d* PCM frames\).*SD MEDIA: OK; unmount=ESP_OK"),
)
TRACES = tuple((name, r"SD READ: sector 0 \(contents not printed\): ESP_OK")
               for name in ("sdtrace", "sdtrace legacy"))


def command(port, text, timeout):
    print(f"\n> {text}", flush=True)
    port.write((text + "\n").encode("ascii"))
    port.flush()
    deadline = time.monotonic() + timeout
    data = b""
    while time.monotonic() < deadline:
        chunk = port.read(port.in_waiting or 1)
        if not chunk:
            continue
        data += chunk
        print(chunk.decode("utf-8", errors="replace"), end="", flush=True)
        if b"flower> " in data:
            return data.decode("utf-8", errors="replace")
    raise TimeoutError(f"{text}: no diagnostic prompt after {timeout} seconds")


def record_replay(port):
    for text, expected in CASES:
        if text in ("wav", "sdread", "sdwrite", "tf wav"):
            result = command(port, text, 22)
            if not re.search(expected, result, re.S) or "FAILED" in result:
                raise RuntimeError(f"{text}: prerequisite failed; stopping before further card operations")
    print("\nRecording in 3 seconds. Speak a short word near the microphone.", flush=True)
    time.sleep(3)
    result = command(port, "tf record", 22)
    match = re.search(r"SD RECORD verified: /tf/(RC[0-9A-F]{6}\.WAV) \(32044 bytes\)", result)
    if not match or "SD MEDIA: OK; unmount=ESP_OK" not in result or "FAILED" in result:
        raise RuntimeError("Recording not verified and unmounted; no playback attempted")
    name = match[1]
    result = command(port, f"tf play {name}", 22)
    if (f"SD PLAY opened: /tf/{name}" not in result
            or "MEDIA TF WAV: OK (16000 PCM frames)" not in result
            or "SD MEDIA: OK; unmount=ESP_OK" not in result or "FAILED" in result):
        raise RuntimeError(f"Recorded file {name}: replay failed")
    print(f"\nData path PASS; recording retained as {name}. Audibility and speech are not verified.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="Verified native USB serial port, e.g. COM4")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--only", action="append", choices=[name for name, _ in CASES + TRACES])
    mode.add_argument("--record-replay", action="store_true",
                      help="Test speaker, TF read/write and WAV, then save and replay a new one-second microphone WAV")
    parser.add_argument("--gain", choices=("9", "12"), help="Select and verify a hardware gain mode before testing")
    args = parser.parse_args()
    failures = []
    with serial.Serial(args.port, 115200, timeout=.2, write_timeout=2) as port:
        port.reset_input_buffer()
        info = command(port, "info", 8)
        if (
            "CHIP: ESP32-C3" not in info
            or "Carrier GPIO: amp SD=1 GAIN=2 DIN=6, TF CS=8 MOSI=21 MISO=20" not in info
        ):
            raise RuntimeError("Unexpected device or diagnostic firmware; no further commands sent")
        if args.gain:
            response = command(port, f"gain {args.gain}", 8)
            if f"({args.gain} dB)" not in response:
                raise RuntimeError("Device did not acknowledge the requested gain mode")
        if args.record_replay:
            record_replay(port)
            return 0
        cases = CASES + TRACES if args.only else CASES
        for text, expected in cases:
            if args.only and text not in args.only:
                continue
            result = command(port, text, 22)
            if not re.search(expected, result, re.S):
                failures.append(text)
            if text.endswith(("wav", "mp3")):
                time.sleep(.65)
    print("\nSerial checks:", f"FAILED ({', '.join(failures)})" if failures else "PASS")
    print("Audio output and LED appearance need a physical observer; serial output is not proof of either.")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
