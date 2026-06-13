"""Arduino App Bricks tracking backend.

This backend uses Arduino's VideoObjectDetection brick instead of running
Ultralytics/PyTorch in this process. It is intended for UNO Q production runs,
where the App Bricks model runner is significantly more responsive.
"""

from __future__ import annotations

import threading
import time
import socket
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from .detections import save_detection_frame
from .mcu_output import McuOutput, open_mcu_output
from .pipeline import PipelineStatus
from .settings import load_config
from .tracking_core import map_norm_to_angle


def _coerce_bbox(value: Any) -> tuple[float, float, float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        x1, y1, x2, y2 = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2, y2)


def _iter_detection_items(
    detections: dict[str, Any],
    target_labels: set[str],
) -> list[tuple[str, float, tuple[float, float, float, float]]]:
    items: list[tuple[str, float, tuple[float, float, float, float]]] = []
    for label, raw_values in detections.items():
        if target_labels and label.lower() not in target_labels:
            continue
        values = raw_values if isinstance(raw_values, list) else [raw_values]
        for value in values:
            if not isinstance(value, dict):
                continue
            bbox = _coerce_bbox(value.get("bounding_box_xyxy"))
            if bbox is None:
                continue
            try:
                confidence = float(value.get("confidence", 0.0))
            except (TypeError, ValueError):
                confidence = 0.0
            items.append((label, confidence, bbox))
    return items


def _pick_largest(
    items: list[tuple[str, float, tuple[float, float, float, float]]],
    frame_w: int,
    frame_h: int,
    min_area_ratio: float,
    max_area_ratio: float,
) -> tuple[str, float, tuple[float, float, float, float]] | None:
    frame_area = float(frame_w * frame_h)
    min_area = min_area_ratio * frame_area
    max_area = max_area_ratio * frame_area if max_area_ratio > 0.0 else None
    best: tuple[str, float, tuple[float, float, float, float]] | None = None
    best_area = 0.0
    for item in items:
        _label, _confidence, bbox = item
        x1, y1, x2, y2 = bbox
        area = (x2 - x1) * (y2 - y1)
        if area < min_area:
            continue
        if max_area is not None and area > max_area:
            continue
        if area > best_area:
            best_area = area
            best = item
    return best


@dataclass
class _RuntimeConfig:
    frame_w: int
    frame_h: int
    confidence: float
    target_labels: set[str]
    min_area_ratio: float
    max_area_ratio: float
    min_pan: float
    max_pan: float
    invert_pan: bool
    min_tilt: float
    max_tilt: float
    invert_tilt: bool
    deadband: float
    ema_alpha: float
    detect_cooldown_s: float
    servo_settle_s: float
    led_pulse_ms: int
    jpeg_quality: int
    app_bricks_host: str | None


class AppBricksTrackingPipeline:
    """Tracking pipeline backed by Arduino App Bricks VideoObjectDetection."""

    def __init__(
        self,
        config_path: str | None = None,
        *,
        use_serial: bool = True,
    ) -> None:
        self._config_path = config_path
        self._use_serial = use_serial
        self._lock = threading.Lock()
        self._status = PipelineStatus()
        self._latest_jpeg: bytes | None = None
        self._active_stream_clients = 0
        self._runtime: _RuntimeConfig | None = None
        self._mcu: McuOutput | None = None
        self._detector: Any | None = None
        self._app: Any | None = None
        self._preview_stop = threading.Event()
        self._preview_thread: threading.Thread | None = None
        self._smoothed_pan: float | None = None
        self._smoothed_tilt: float | None = None
        self._last_sent_pan: int | None = None
        self._last_sent_tilt: int | None = None
        self._last_servo_cmd_mono: float | None = None
        self._last_detection_mono: float | None = None

    def increment_stream_clients(self) -> None:
        with self._lock:
            self._active_stream_clients += 1

    def decrement_stream_clients(self) -> None:
        with self._lock:
            self._active_stream_clients = max(0, self._active_stream_clients - 1)

    def has_active_stream_clients(self) -> bool:
        with self._lock:
            return self._active_stream_clients > 0

    @property
    def status(self) -> PipelineStatus:
        with self._lock:
            return PipelineStatus(
                running=self._status.running,
                serial_connected=self._status.serial_connected,
                camera_width=self._status.camera_width,
                camera_height=self._status.camera_height,
                last_error=self._status.last_error,
                detections_saved=self._status.detections_saved,
            )

    def get_latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._latest_jpeg

    def is_running(self) -> bool:
        with self._lock:
            return self._status.running

    def request_config_reload(self) -> None:
        runtime = self._load_runtime_config()
        with self._lock:
            self._runtime = runtime
        detector = self._detector
        if detector is not None:
            try:
                detector._confidence = runtime.confidence
                detector.override_threshold(runtime.confidence)
            except Exception:
                # The runner may not be connected yet; the next hello message applies the stored threshold.
                pass

    def start(self) -> None:
        if self.is_running():
            return
        self._set_status(running=False, last_error=None)
        try:
            runtime = self._load_runtime_config()
            cfg = load_config(self._config_path)
            camera = self._create_camera(cfg.get("camera", {}), runtime.frame_w, runtime.frame_h)
            detector, app = self._create_detector(
                camera,
                runtime.confidence,
                runtime.app_bricks_host,
            )

            def handle_detections(detections: dict[str, Any], frame: bytes | None = None) -> None:
                self._on_detect_all(detections, frame=frame)

            detector.on_detect_all(handle_detections)

            if self._use_serial:
                self._mcu = open_mcu_output(cfg["serial"], use_serial=True)
                self._set_status(serial_connected=True)
            else:
                self._set_status(serial_connected=False)

            with self._lock:
                self._runtime = runtime
                self._detector = detector
                self._app = app
                self._status.camera_width = runtime.frame_w
                self._status.camera_height = runtime.frame_h

            app.start_brick(detector)
            self._preview_stop.clear()
            self._preview_thread = threading.Thread(
                target=self._preview_loop,
                name="app-bricks-preview",
                daemon=True,
            )
            self._preview_thread.start()
            self._set_status(running=True)
        except Exception as e:
            self._set_status(last_error=f"App Bricks backend failed: {e}", running=False)
            self.stop()

    def stop(self) -> None:
        self._preview_stop.set()
        if self._preview_thread is not None:
            self._preview_thread.join(timeout=2.0)
            self._preview_thread = None
        detector = self._detector
        app = self._app
        if detector is not None and app is not None:
            try:
                app.stop_brick(detector)
            except Exception:
                pass
        if self._mcu is not None:
            self._mcu.close()
            self._mcu = None
        with self._lock:
            self._detector = None
            self._app = None
            self._runtime = None
            self._status.running = False
            self._status.serial_connected = False

    def _set_status(self, **kwargs: Any) -> None:
        with self._lock:
            for key, value in kwargs.items():
                setattr(self._status, key, value)

    def _store_jpeg(self, jpeg: bytes) -> None:
        with self._lock:
            self._latest_jpeg = jpeg

    def _load_runtime_config(self) -> _RuntimeConfig:
        cfg = load_config(self._config_path)
        cam_cfg = cfg["camera"]
        yolo_cfg = cfg["yolo"]
        servo_cfg = cfg["servo"]
        track_cfg = cfg.get("tracking", {})
        det_cfg = cfg.get("detection", {})
        server_cfg = cfg.get("server", {})
        return _RuntimeConfig(
            frame_w=int(cam_cfg.get("width", 640)),
            frame_h=int(cam_cfg.get("height", 480)),
            confidence=float(yolo_cfg.get("confidence", 0.3)),
            target_labels={str(v).lower() for v in yolo_cfg.get("target_classes", [])},
            min_area_ratio=float(track_cfg.get("min_area_ratio", 0.0)),
            max_area_ratio=float(track_cfg.get("max_area_ratio", 0.0) or 0.0),
            min_pan=float(servo_cfg["min_angle"]),
            max_pan=float(servo_cfg["max_angle"]),
            invert_pan=bool(servo_cfg.get("invert", False)),
            min_tilt=float(servo_cfg.get("tilt_min_angle", 60.0)),
            max_tilt=float(servo_cfg.get("tilt_max_angle", 120.0)),
            invert_tilt=bool(servo_cfg.get("invert_tilt", False)),
            deadband=float(servo_cfg.get("deadband_degrees", 0.0)),
            ema_alpha=max(0.0, min(1.0, float(servo_cfg.get("ema_alpha", 1.0)))),
            detect_cooldown_s=max(0.0, float(det_cfg.get("cooldown_seconds", 2.0))),
            servo_settle_s=max(0.0, float(det_cfg.get("servo_settle_ms", 0.0)) / 1000.0),
            led_pulse_ms=max(1, min(60000, int(det_cfg.get("led_pulse_ms", 500)))),
            jpeg_quality=int(server_cfg.get("jpeg_quality", 80)),
            app_bricks_host=(
                str(track_cfg.get("app_bricks_host")).strip()
                if track_cfg.get("app_bricks_host") not in (None, "")
                else None
            ),
        )

    def _create_camera(self, cam_cfg: dict[str, Any], frame_w: int, frame_h: int) -> Any:
        from arduino.app_peripherals.camera import Camera  # type: ignore[import-untyped]

        raw_device = cam_cfg.get("device")
        source: str | int | None = None
        if isinstance(raw_device, str) and raw_device.strip():
            device = raw_device.strip()
            if device.startswith("/dev/video"):
                # App Bricks prefers the physical USB camera ordinal. Direct /dev/videoN
                # nodes can fail when udev does not provide a stable by-id/by-path link.
                source = f"usb:{int(cam_cfg.get('index', 0))}"
            else:
                source = device
        elif cam_cfg.get("index") is not None:
            source = f"usb:{int(cam_cfg.get('index', 0))}"

        resolution = (frame_w, frame_h)
        if source is None:
            return Camera(resolution=resolution)
        return Camera(source, resolution=resolution)

    def _create_detector(
        self,
        camera: Any,
        confidence: float,
        app_bricks_host: str | None,
    ) -> tuple[Any, Any]:
        from arduino.app_bricks.video_objectdetection import VideoObjectDetection  # type: ignore[import-untyped]
        from arduino.app_utils import App  # type: ignore[import-untyped]

        detector = VideoObjectDetection(
            camera=camera,
            confidence=confidence,
            debounce_sec=0.0,
            camera_preview=True,
        )
        if app_bricks_host:
            detector._host = app_bricks_host
            detector._uri = f"ws://{app_bricks_host}:4912"
        try:
            socket.getaddrinfo(detector._host, 4912)
        except socket.gaierror as e:
            raise RuntimeError(
                f"App Bricks runner host {detector._host!r} could not be resolved. "
                "Run through Arduino App Lab/provisioning, or set tracking.app_bricks_host "
                "to a reachable runner host with ports 4912 and 5050 available."
            ) from e
        return detector, App

    def _preview_loop(self) -> None:
        while not self._preview_stop.is_set():
            detector = self._detector
            if detector is not None and self.has_active_stream_clients():
                try:
                    frame = detector._decode_preview_frame()
                except Exception:
                    frame = None
                if frame:
                    self._store_jpeg(frame)
            time.sleep(1.0 / 24.0)

    def _on_detect_all(self, detections: dict[str, Any], frame: bytes | None = None) -> None:
        with self._lock:
            runtime = self._runtime
        if runtime is None:
            return

        best = _pick_largest(
            _iter_detection_items(detections, runtime.target_labels),
            runtime.frame_w,
            runtime.frame_h,
            runtime.min_area_ratio,
            runtime.max_area_ratio,
        )
        if best is None:
            return

        _label, _confidence, bbox = best
        x1, y1, x2, y2 = bbox
        nx = max(0.0, min(1.0, ((x1 + x2) * 0.5) / float(runtime.frame_w)))
        ny = max(0.0, min(1.0, ((y1 + y2) * 0.5) / float(runtime.frame_h)))
        raw_pan = map_norm_to_angle(nx, runtime.min_pan, runtime.max_pan, runtime.invert_pan)
        raw_tilt = map_norm_to_angle(ny, runtime.min_tilt, runtime.max_tilt, runtime.invert_tilt)

        with self._lock:
            if self._smoothed_pan is None:
                self._smoothed_pan = raw_pan
            else:
                self._smoothed_pan = (
                    runtime.ema_alpha * raw_pan + (1.0 - runtime.ema_alpha) * self._smoothed_pan
                )
            if self._smoothed_tilt is None:
                self._smoothed_tilt = raw_tilt
            else:
                self._smoothed_tilt = (
                    runtime.ema_alpha * raw_tilt + (1.0 - runtime.ema_alpha) * self._smoothed_tilt
                )

            pan_cmd = int(round(max(0.0, min(180.0, self._smoothed_pan))))
            tilt_cmd = int(round(max(0.0, min(180.0, self._smoothed_tilt))))
            should_send = self._last_sent_pan is None or self._last_sent_tilt is None
            if not should_send:
                should_send = (
                    abs(pan_cmd - self._last_sent_pan) >= runtime.deadband
                    or abs(tilt_cmd - self._last_sent_tilt) >= runtime.deadband
                )
            if should_send and self._mcu is not None:
                self._mcu.send_servo(pan_cmd, tilt_cmd)
                self._last_sent_pan = pan_cmd
                self._last_sent_tilt = tilt_cmd
                self._last_servo_cmd_mono = time.monotonic()

            now = time.monotonic()
            cooldown_ok = (
                self._last_detection_mono is None
                or (now - self._last_detection_mono) >= runtime.detect_cooldown_s
            )
            settle_ok = (
                runtime.servo_settle_s <= 0.0
                or self._mcu is None
                or (
                    self._last_servo_cmd_mono is not None
                    and now >= self._last_servo_cmd_mono + runtime.servo_settle_s
                )
            )
            fire_detection = cooldown_ok and settle_ok
            if fire_detection:
                if self._mcu is not None:
                    self._mcu.send_detection_pulse(runtime.led_pulse_ms)
                self._last_detection_mono = now
                self._status.detections_saved += 1

        if frame:
            self._store_jpeg(frame)
            if fire_detection:
                arr = np.frombuffer(frame, dtype=np.uint8)
                decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if decoded is not None:
                    save_detection_frame(
                        decoded,
                        pan=pan_cmd,
                        tilt=tilt_cmd,
                        jpeg_quality=runtime.jpeg_quality,
                    )
