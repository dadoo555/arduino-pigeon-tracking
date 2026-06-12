"""Send pan/tilt and detection pulse to the UNO Q MCU: Router Bridge (default) or raw pyserial."""

from __future__ import annotations

import queue
import threading
import time
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class McuOutput(Protocol):
    def send_servo(self, pan: int, tilt: int) -> None: ...

    def send_detection_pulse(self, ms: int) -> None: ...

    def close(self) -> None: ...


class PySerialMcuOutput:
    """Legacy text protocol over a serial port (e.g. USB-UART or /dev/ttyHS1 with router stopped)."""

    def __init__(self, ser: Any) -> None:
        self._ser = ser

    def send_servo(self, pan: int, tilt: int) -> None:
        self._ser.write(f"{int(pan)},{int(tilt)}\n".encode("ascii"))

    def send_detection_pulse(self, ms: int) -> None:
        self._ser.write(f"D,{int(ms)}\n".encode("ascii"))

    def close(self) -> None:
        self._ser.close()


class BridgeMcuOutput:
    """Arduino UNO Q: MessagePack RPC via arduino-router (same path as App Lab Linux Blink)."""

    _bridge_lock = threading.Lock()

    def __init__(self, bridge_mod: Any) -> None:
        self._Bridge = bridge_mod.Bridge

    def send_servo(self, pan: int, tilt: int) -> None:
        # Serialize Bridge calls: the client may not be thread-safe under concurrent use.
        with self._bridge_lock:
            self._Bridge.call("set_servo_angles", int(pan), int(tilt), timeout=3)

    def send_detection_pulse(self, ms: int) -> None:
        with self._bridge_lock:
            self._Bridge.call("detection_led_pulse", int(ms), timeout=5)

    def close(self) -> None:
        pass


class AsyncMcuOutput:
    """Asynchronous MCU sender to offload serial delays (15ms-50ms RTT) from the camera loop."""

    def __init__(self, real_mcu: McuOutput) -> None:
        self._real_mcu = real_mcu
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="mcu-async-worker", daemon=True)
        self._thread.start()

    def send_servo(self, pan: int, tilt: int) -> None:
        self._queue.put(("servo", (pan, tilt)))

    def send_detection_pulse(self, ms: int) -> None:
        self._queue.put(("pulse", ms))

    def close(self) -> None:
        self._stop.set()
        self._queue.put(("stop", None))
        self._thread.join(timeout=2.0)
        self._real_mcu.close()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                cmd_type, data = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if cmd_type == "stop":
                break

            if cmd_type == "servo":
                # Coalesce servo commands currently in queue to avoid lag.
                latest_servo = data
                temp_list: list[tuple[str, Any]] = []
                while not self._queue.empty():
                    try:
                        next_type, next_data = self._queue.get_nowait()
                        if next_type == "servo":
                            latest_servo = next_data
                        else:
                            temp_list.append((next_type, next_data))
                    except queue.Empty:
                        break
                for item in temp_list:
                    self._queue.put(item)

                try:
                    self._real_mcu.send_servo(latest_servo[0], latest_servo[1])
                except Exception:
                    pass

            elif cmd_type == "pulse":
                try:
                    self._real_mcu.send_detection_pulse(data)
                except Exception:
                    pass


def open_mcu_output(ser_cfg: dict[str, Any], *, use_serial: bool) -> McuOutput | None:
    """Open MCU output from `config['serial']` or return None if serial disabled."""
    if not use_serial:
        return None

    transport = str(ser_cfg.get("transport", "bridge")).strip().lower()
    if transport == "pyserial":
        import serial

        ser = serial.Serial(ser_cfg["port"], int(ser_cfg["baud_rate"]), timeout=0.2)
        time.sleep(2.0)
        return AsyncMcuOutput(PySerialMcuOutput(ser))

    if transport != "bridge":
        raise RuntimeError(f"Unknown serial.transport: {transport!r} (use 'bridge' or 'pyserial')")

    try:
        import arduino.app_utils as bridge_package  # type: ignore[import-untyped]
    except ImportError as e:
        raise RuntimeError(
            "serial.transport is 'bridge' but the 'arduino' package is not installed. "
            'Run: pip install "https://github.com/arduino/app-bricks-py/releases/download/release%2F0.8.0/'
            'arduino_app_bricks-0.8.0-py3-none-any.whl" '
            "(inside the venv; newer wheels: https://github.com/arduino/app-bricks-py/releases). "
            "See README.uno-q.md section 3."
        ) from e

    Bridge = bridge_package.Bridge
    try:
        ping = Bridge.call("pigeon_ping", timeout=5)
    except Exception as e:
        raise RuntimeError(
            "Bridge.call('pigeon_ping') failed — is arduino-router running, sketch flashed, "
            "and RPC methods registered? "
            f"Details: {e}"
        ) from e
    if ping != 1:
        raise RuntimeError(f"Unexpected pigeon_ping reply: {ping!r} (expected 1)")

    return AsyncMcuOutput(BridgeMcuOutput(bridge_package))
