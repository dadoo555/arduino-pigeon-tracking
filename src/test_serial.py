"""
Minimal serial test: send a few angles to the Arduino (same line protocol as servo_serial.ino).
Usage: python -m src.test_serial --port COM3
"""

from __future__ import annotations

import argparse
import sys
import time

import serial


def main() -> int:
    parser = argparse.ArgumentParser(description="Send test angles over serial to Arduino servo sketch.")
    parser.add_argument("--port", default="COM3", help="Serial port (e.g. COM3 on Windows, /dev/ttyUSB0 on Linux)")
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()

    try:
        ser = serial.Serial(args.port, args.baud, timeout=1)
        time.sleep(2)  # allow Arduino reset after opening port
    except serial.SerialException as e:
        print(f"Could not open {args.port}: {e}", file=sys.stderr)
        return 1

    angles = [90, 45, 135, 90, 30, 150, 90]
    for a in angles:
        line = f"{int(a)}\n".encode("ascii")
        ser.write(line)
        print(f"Sent {a}")
        time.sleep(1.0)

    ser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
