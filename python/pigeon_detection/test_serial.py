"""
Test MCU output: same commands as the tracking pipeline.

Bridge (UNO Q default): uses arduino-router + RPC methods from servo_serial.ino.
Pyserial: legacy text lines on a serial port (router must be stopped if using /dev/ttyHS1).

Examples:
  python -m pigeon_detection.test_serial --transport bridge
  python -m pigeon_detection.test_serial --transport pyserial --port COM4
"""

from __future__ import annotations

import argparse
import sys
import time


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send pan/tilt and D-style events (bridge or pyserial)."
    )
    parser.add_argument(
        "--transport",
        choices=("bridge", "pyserial"),
        default="bridge",
        help="bridge = UNO Q Router RPC; pyserial = raw text protocol",
    )
    parser.add_argument(
        "--port",
        default="/dev/ttyHS1",
        help="Serial port (only for --transport pyserial)",
    )
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()

    if args.transport == "bridge":
        try:
            from arduino.app_utils import Bridge
        except ImportError:
            print(
                "Missing Python package 'arduino' (Bridge client). With your venv activated, run:\n\n"
                '  pip install "https://github.com/arduino/app-bricks-py/releases/download/release%2F0.8.0/'
                'arduino_app_bricks-0.8.0-py3-none-any.whl"\n\n'
                "Newer releases (e.g. 0.9.0): https://github.com/arduino/app-bricks-py/releases\n"
                "Then verify: python -c \"from arduino.app_utils import Bridge; print('ok')\"\n"
                "See README.uno-q.md (section 3) and docs/ARDUINO_HARDWARE.md.",
                file=sys.stderr,
            )
            return 1
        try:
            ping = Bridge.call("pigeon_ping", timeout=5)
            if ping != 1:
                print(f"Unexpected pigeon_ping: {ping!r}", file=sys.stderr)
                return 1
            print("pigeon_ping OK")
        except Exception as e:
            print(f"Bridge ping failed: {e}", file=sys.stderr)
            return 1

        pairs = [(90, 90), (45, 100), (135, 80), (90, 90)]
        for pan, tilt in pairs:
            Bridge.call("set_servo_angles", int(pan), int(tilt), timeout=5)
            print(f"Bridge set_servo_angles {pan},{tilt}")
            time.sleep(1.0)

        for i in range(3):
            Bridge.call("detection_led_pulse", 500, timeout=5)
            print(f"Bridge detection_led_pulse ({i + 1}/3)")
            time.sleep(2.5)

        return 0

    import serial

    try:
        ser = serial.Serial(args.port, args.baud, timeout=1)
        time.sleep(2.0)
    except serial.SerialException as e:
        print(f"Could not open {args.port}: {e}", file=sys.stderr)
        return 1

    pairs = [(90, 90), (45, 100), (135, 80), (90, 90)]
    for pan, tilt in pairs:
        ser.write(f"{int(pan)},{int(tilt)}\n".encode("ascii"))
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
