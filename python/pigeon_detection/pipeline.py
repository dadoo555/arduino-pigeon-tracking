"""Background tracking loop: camera, YOLO, serial, MJPEG buffer, detection snapshots."""

from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass
from collections.abc import Callable
from typing import Any

import cv2
import numpy as np
from ultralytics import YOLO

from .detections import save_detection_frame
from .mcu_output import McuOutput, open_mcu_output
from .settings import load_config
from .tracking_core import (
    draw_overlay,
    map_norm_to_angle,
    norm_x_from_bbox,
    norm_y_from_bbox,
    pick_best_detection,
    resolve_class_ids,
)
from .yolo_args import build_predict_kwargs


def open_video_capture(cam_cfg: dict[str, Any]) -> cv2.VideoCapture:
    """Open the camera from config.

    Many USB cameras expose several V4L2 nodes; ``/dev/video0`` is often metadata or
    a non-capture interface. Prefer ``camera.device`` (e.g. ``/dev/video1``) when index 0 fails.

    On Linux, ``/dev/videoN`` is opened as V4L2 **by numeric index** (``N``), not as a path
    string: several OpenCV builds warn ``can't be used to capture by name`` and fail when
    using ``VideoCapture("/dev/video1", CAP_V4L2)``.
    """
    raw = cam_cfg.get("device")
    path = raw.strip() if isinstance(raw, str) else ""
    if path:
        # Linux V4L2: use device index so the backend captures by index (avoids OpenCV
        # "can't be used to capture by name" with CAP_V4L2 + path string).
        if path.startswith("/dev/video") and sys.platform == "linux":
            suffix = path.removeprefix("/dev/video")
            if suffix.isdigit():
                return cv2.VideoCapture(int(suffix), cv2.CAP_V4L2)
            return cv2.VideoCapture(path, cv2.CAP_V4L2)
        return cv2.VideoCapture(path)
    index = int(cam_cfg.get("index", 0))
    if sys.platform == "linux":
        return cv2.VideoCapture(index, cv2.CAP_V4L2)
    return cv2.VideoCapture(index)


def _store_downscaled_preview_jpeg(
    store: Callable[[bytes], None],
    frame: np.ndarray,
    *,
    max_width: int,
    jpeg_quality: int,
) -> None:
    """Encode a smaller JPEG before slow YOLO so MJPEG clients refresh on weak CPUs."""
    if max_width <= 0:
        return
    h, w = frame.shape[:2]
    if w > max_width:
        nh = max(1, int(round(h * (max_width / float(w)))))
        small = cv2.resize(frame, (max_width, nh), interpolation=cv2.INTER_AREA)
    else:
        small = frame
    pq = min(max(1, int(jpeg_quality)), 72)
    ok_enc, buf = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), pq])
    if ok_enc:
        store(buf.tobytes())


@dataclass
class PipelineStatus:
    running: bool = False
    serial_connected: bool = False
    camera_width: int = 0
    camera_height: int = 0
    last_error: str | None = None
    detections_saved: int = 0


class TrackingPipeline:
    """Runs capture + inference in a daemon thread; exposes latest JPEG for MJPEG."""

    def __init__(
        self,
        config_path: str | None = None,
        *,
        use_serial: bool = True,
        on_detection_saved: Callable[[], None] | None = None,
    ) -> None:
        self._config_path = config_path
        self._use_serial = use_serial
        self._on_detection_saved = on_detection_saved
        self._stop = threading.Event()
        self._config_reload = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._latest_jpeg: bytes | None = None
        self._status = PipelineStatus()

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

    def request_config_reload(self) -> None:
        self._config_reload.set()

    def get_latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._latest_jpeg

    def is_running(self) -> bool:
        with self._lock:
            return self._status.running

    def start(self) -> None:
        if self.is_running():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="tracking-pipeline", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10.0)
            self._thread = None

    def _set_status(self, **kwargs: Any) -> None:
        with self._lock:
            for k, v in kwargs.items():
                setattr(self._status, k, v)

    def _store_jpeg(self, jpeg: bytes) -> None:
        with self._lock:
            self._latest_jpeg = jpeg

    def _run(self) -> None:
        self._set_status(running=True, last_error=None)
        cap: cv2.VideoCapture | None = None
        mcu: McuOutput | None = None
        model: YOLO | None = None

        try:
            cfg = load_config(self._config_path)
            cam_cfg = cfg["camera"]
            yolo_cfg = cfg["yolo"]
            servo_cfg = cfg["servo"]
            track_cfg = cfg.get("tracking", {})
            ser_cfg = cfg["serial"]
            det_cfg = cfg.get("detection", {})
            server_cfg = cfg.get("server", {})
            jpeg_quality = int(server_cfg.get("jpeg_quality", 80))
            mjpeg_preview_max_width = int(server_cfg.get("mjpeg_preview_max_width", 0) or 0)

            cap = open_video_capture(cam_cfg)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam_cfg["width"])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam_cfg["height"])
            if not cap.isOpened():
                raise RuntimeError("Could not open camera.")

            aw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            ah = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self._set_status(camera_width=aw, camera_height=ah)

            model = YOLO(yolo_cfg["model"])
            class_ids = resolve_class_ids(model.names, yolo_cfg["target_classes"])
            if not class_ids:
                raise RuntimeError("No matching YOLO classes for target_classes.")

            if self._use_serial:
                try:
                    mcu = open_mcu_output(ser_cfg, use_serial=True)
                    time.sleep(0.5)
                    self._set_status(serial_connected=True)
                except Exception as e:
                    raise RuntimeError(f"MCU / serial init failed: {e}") from e
            else:
                self._set_status(serial_connected=False)

            predict_kw = build_predict_kwargs(yolo_cfg)
            min_area_ratio = float(track_cfg.get("min_area_ratio", 0.0))
            max_area_ratio = float(track_cfg.get("max_area_ratio", 0.0) or 0.0)
            max_infer_hz = max(0.0, float(track_cfg.get("max_infer_hz", 0.0)))
            infer_min_interval_s = (1.0 / max_infer_hz) if max_infer_hz > 0.0 else 0.0

            min_pan = float(servo_cfg["min_angle"])
            max_pan = float(servo_cfg["max_angle"])
            invert_pan = bool(servo_cfg.get("invert", False))
            min_tilt = float(servo_cfg.get("tilt_min_angle", 60.0))
            max_tilt = float(servo_cfg.get("tilt_max_angle", 120.0))
            invert_tilt = bool(servo_cfg.get("invert_tilt", False))
            deadband = float(servo_cfg.get("deadband_degrees", 0.0))
            ema_alpha = max(0.0, min(1.0, float(servo_cfg.get("ema_alpha", 1.0))))
            detect_cooldown_s = max(0.0, float(det_cfg.get("cooldown_seconds", 2.0)))
            servo_settle_s = max(0.0, float(det_cfg.get("servo_settle_ms", 0.0)) / 1000.0)
            led_pulse_ms = max(1, min(60000, int(det_cfg.get("led_pulse_ms", 500))))

            smoothed_pan: float | None = None
            smoothed_tilt: float | None = None
            last_sent_pan: int | None = None
            last_sent_tilt: int | None = None
            last_servo_cmd_mono: float | None = None
            last_detection_mono: float | None = None
            last_infer_mono: float | None = None
            cached_target_xyxy: tuple[float, float, float, float] | None = None

            while not self._stop.is_set():
                if self._config_reload.is_set():
                    self._config_reload.clear()
                    cfg = load_config(self._config_path)
                    cam_cfg = cfg["camera"]
                    yolo_cfg = cfg["yolo"]
                    servo_cfg = cfg["servo"]
                    track_cfg = cfg.get("tracking", {})
                    ser_cfg = cfg["serial"]
                    det_cfg = cfg.get("detection", {})
                    server_cfg = cfg.get("server", {})
                    jpeg_quality = int(server_cfg.get("jpeg_quality", 80))
                    mjpeg_preview_max_width = int(server_cfg.get("mjpeg_preview_max_width", 0) or 0)
                    predict_kw = build_predict_kwargs(yolo_cfg)
                    min_area_ratio = float(track_cfg.get("min_area_ratio", 0.0))
                    max_area_ratio = float(track_cfg.get("max_area_ratio", 0.0) or 0.0)
                    max_infer_hz = max(0.0, float(track_cfg.get("max_infer_hz", 0.0)))
                    infer_min_interval_s = (1.0 / max_infer_hz) if max_infer_hz > 0.0 else 0.0
                    min_pan = float(servo_cfg["min_angle"])
                    max_pan = float(servo_cfg["max_angle"])
                    invert_pan = bool(servo_cfg.get("invert", False))
                    min_tilt = float(servo_cfg.get("tilt_min_angle", 60.0))
                    max_tilt = float(servo_cfg.get("tilt_max_angle", 120.0))
                    invert_tilt = bool(servo_cfg.get("invert_tilt", False))
                    deadband = float(servo_cfg.get("deadband_degrees", 0.0))
                    ema_alpha = max(0.0, min(1.0, float(servo_cfg.get("ema_alpha", 1.0))))
                    detect_cooldown_s = max(0.0, float(det_cfg.get("cooldown_seconds", 2.0)))
                    servo_settle_s = max(0.0, float(det_cfg.get("servo_settle_ms", 0.0)) / 1000.0)
                    led_pulse_ms = max(1, min(60000, int(det_cfg.get("led_pulse_ms", 500))))
                    class_ids = resolve_class_ids(model.names, yolo_cfg["target_classes"])

                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.05)
                    continue

                h, w = frame.shape[:2]
                now_loop = time.monotonic()
                run_infer = (
                    infer_min_interval_s <= 0.0
                    or last_infer_mono is None
                    or (now_loop - last_infer_mono) >= infer_min_interval_s
                )
                if (
                    mjpeg_preview_max_width > 0
                    and run_infer
                    and infer_min_interval_s > 0.0
                ):
                    _store_downscaled_preview_jpeg(
                        self._store_jpeg,
                        frame,
                        max_width=mjpeg_preview_max_width,
                        jpeg_quality=jpeg_quality,
                    )
                if run_infer:
                    results = model.predict(source=frame, **predict_kw)[0]
                    last_infer_mono = now_loop
                    boxes = results.boxes
                    target_xyxy = None
                    if boxes is not None and len(boxes):
                        target_xyxy = pick_best_detection(
                            boxes, class_ids, w, h, min_area_ratio, max_area_ratio
                        )
                    cached_target_xyxy = target_xyxy
                else:
                    target_xyxy = cached_target_xyxy

                if target_xyxy is not None:
                    nx = norm_x_from_bbox(target_xyxy, w)
                    ny = norm_y_from_bbox(target_xyxy, h)
                    raw_pan = map_norm_to_angle(nx, min_pan, max_pan, invert_pan)
                    raw_tilt = map_norm_to_angle(ny, min_tilt, max_tilt, invert_tilt)
                    if smoothed_pan is None:
                        smoothed_pan = raw_pan
                    else:
                        smoothed_pan = ema_alpha * raw_pan + (1.0 - ema_alpha) * smoothed_pan
                    if smoothed_tilt is None:
                        smoothed_tilt = raw_tilt
                    else:
                        smoothed_tilt = ema_alpha * raw_tilt + (1.0 - ema_alpha) * smoothed_tilt

                pan_cmd: int | None = None
                tilt_cmd: int | None = None
                if smoothed_pan is not None and smoothed_tilt is not None:
                    pan_cmd = int(round(max(0.0, min(180.0, smoothed_pan))))
                    tilt_cmd = int(round(max(0.0, min(180.0, smoothed_tilt))))
                    should_send = last_sent_pan is None or last_sent_tilt is None
                    if not should_send:
                        should_send = (
                            abs(pan_cmd - last_sent_pan) >= deadband
                            or abs(tilt_cmd - last_sent_tilt) >= deadband
                        )
                    if should_send and mcu is not None:
                        mcu.send_servo(pan_cmd, tilt_cmd)
                        last_sent_pan = pan_cmd
                        last_sent_tilt = tilt_cmd
                        last_servo_cmd_mono = time.monotonic()

                detection_fired = False
                if target_xyxy is not None and detect_cooldown_s >= 0.0:
                    now = time.monotonic()
                    if last_detection_mono is None or (now - last_detection_mono) >= detect_cooldown_s:
                        if servo_settle_s <= 0.0 or mcu is None:
                            settle_ok = True
                        else:
                            settle_ok = last_servo_cmd_mono is not None and now >= (
                                last_servo_cmd_mono + servo_settle_s
                            )
                        if settle_ok:
                            if mcu is not None:
                                mcu.send_detection_pulse(led_pulse_ms)
                            last_detection_mono = now
                            detection_fired = True

                draw_overlay(frame, target_xyxy, pan_cmd, tilt_cmd, max_infer_hz)

                if detection_fired:
                    save_detection_frame(frame.copy(), pan=pan_cmd, tilt=tilt_cmd, jpeg_quality=jpeg_quality)
                    with self._lock:
                        self._status.detections_saved += 1
                    if self._on_detection_saved is not None:
                        self._on_detection_saved()

                ok_enc, buf = cv2.imencode(
                    ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
                )
                if ok_enc:
                    self._store_jpeg(buf.tobytes())

                # Throttle loop slightly when not inferring every frame
                if infer_min_interval_s > 0.0:
                    time.sleep(0.001)

        except Exception as e:
            self._set_status(last_error=str(e))
        finally:
            if cap is not None:
                cap.release()
            if mcu is not None:
                mcu.close()
            self._set_status(running=False, serial_connected=False)
