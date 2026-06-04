"""
Serial test for servo_serial.ino: pan/tilt pairs and detection "D" lines.
Usage: python -m src.test_serial --port COM3
"""

from __future__ import annotations

import argparse
import sys
import time

import serial


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send pan,tilt lines and D events over serial (same protocol as track_servo)."
    )
    parser.add_argument("--port", default="COM3", help="Serial port (e.g. COM3 on Windows, /dev/ttyUSB0 on Linux)")
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()

    try:
        ser = serial.Serial(args.port, args.baud, timeout=1)
        time.sleep(2)  # allow Arduino reset after opening port
    except serial.SerialException as e:
        print(f"Could not open {args.port}: {e}", file=sys.stderr)
        return 1

    pairs = [(90, 90), (45, 100), (135, 80), (90, 90)]
    for pan, tilt in pairs:
        line = f"{int(pan)},{int(tilt)}\n".encode("ascii")
        ser.write(line)
        print(f"Sent {pan},{tilt}")
        time.sleep(1.0)

    for i in range(3):
        ser.write(b"D\n")
        print(f"Sent D ({i + 1}/3)")
        time.sleep(2.5)

    ser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
