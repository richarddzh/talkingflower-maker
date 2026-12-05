"""On an explicitly selected native USB port, check the board reply and read one TF sector."""

import argparse
import re
import sys
import time

import serial


def command(port, text, timeout):
    port.write(text.encode("ascii") + b"\r")
    deadline = time.monotonic() + timeout
    data = b""
    while time.monotonic() < deadline and len(data) < 32768:
        data += port.read(max(1, min(port.in_waiting, 1024)))
        # Ignore an old boot banner or prompt that arrived before our command echo.
        _, echo, reply = data.replace(b"\r", b"").partition(text.encode("ascii") + b"\n")
        if echo and reply.endswith(b"flower> "):
            return reply.decode(errors="replace")
    raise RuntimeError(f"{text}: missing echo/prompt (busy, wrong firmware or disconnected)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="confirmed ESP32-C3 native port, e.g. COM5")
    args = parser.parse_args()
    with serial.Serial(port=None, baudrate=115200, timeout=0.1, write_timeout=1) as usb:
        usb.port, usb.dtr, usb.rts = args.port, False, False
        usb.open()
        info = command(usb, "info", 5)
        print(info)
        if not all(re.search(s, info) for s in (
            r"BOARD \(expected\): Talking Flower .*target=esp32c3", r"CHIP: ESP32-C3 ",
            r"FLASH: detected bytes=[1-9]\d*", r"ESP32-C3 native USB Serial/JTAG",
        )):
            raise RuntimeError("unexpected board response; no SD command sent")
        result = command(usb, "sdread", 15)
        print(result)
        if "SD READ: sector 0 (contents not printed): ESP_OK" not in result:
            raise RuntimeError("card init/sector read not demonstrated")
        print("Observed native USB reply and SD sector read only; no audio or file write requested.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError) as exc:
        sys.exit(str(exc))
