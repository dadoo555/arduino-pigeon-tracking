"""Background tracking loop: camera, YOLO, serial, MJPEG buffer, detection snapshots."""

from __future__ import annotations

import queue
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


def _capture_opens(cap: cv2.VideoCapture) -> bool:
    if not cap.isOpened():
        return False
    # Some V4L2 nodes open but are metadata-only; a quick read filters those out.
    ok, _frame = cap.read()
    if ok:
        return True
    cap.release()
    return False


def _try_v4l2_index(index: int) -> cv2.VideoCapture | None:
    cap = cv2.VideoCapture(index, cv2.CAP_V4L2)
    if _capture_opens(cap):
        return cap
    if cap.isOpened():
        cap.release()
    return None


def _try_v4l2_path(path: str) -> cv2.VideoCapture | None:
    cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
    if _capture_opens(cap):
        return cap
    if cap.isOpened():
        cap.release()
    return None


def _probe_linux_capture_devices(skip_indices: set[int]) -> cv2.VideoCapture | None:
    """Last resort: find any /dev/videoN that delivers frames."""
    for index in range(10):
        if index in skip_indices:
            continue
        cap = _try_v4l2_index(index)
        if cap is not None:
            return cap
    return None


def open_video_capture(cam_cfg: dict[str, Any]) -> cv2.VideoCapture:
    """Open the camera from config.

    Many USB cameras expose several V4L2 nodes; ``/dev/video0`` is often metadata or
    a non-capture interface. Prefer ``camera.device`` (e.g. ``/dev/video1``) when index 0 fails.

    On Linux, try opening ``/dev/videoN`` by numeric index first, then by path, then
    ``camera.index``, then auto-probe other nodes.
    """
    raw = cam_cfg.get("device")
    path = raw.strip() if isinstance(raw, str) else ""
    index = int(cam_cfg.get("index", 0))
    tried: list[str] = []
    skip_indices: set[int] = set()

    if path.startswith("/dev/video") and sys.platform != "linux":
        # UNO Q paths in config.yaml are ignored on Windows/macOS dev machines.
        path = ""

    if path:
        if path.startswith("/dev/video") and sys.platform == "linux":
            suffix = path.removeprefix("/dev/video")
            if suffix.isdigit():
                n = int(suffix)
                skip_indices.add(n)
                tried.append(f"V4L2 index {n} ({path})")
                cap = _try_v4l2_index(n)
                if cap is not None:
                    return cap
                tried.append(f"V4L2 path {path}")
                cap = _try_v4l2_path(path)
                if cap is not None:
                    return cap
            else:
                tried.append(f"V4L2 path {path}")
                cap = _try_v4l2_path(path)
                if cap is not None:
                    return cap
        else:
            tried.append(f"device {path!r}")
            cap = cv2.VideoCapture(path)
            if _capture_opens(cap):
                return cap
            if cap.isOpened():
                cap.release()

    if sys.platform == "linux":
        skip_indices.add(index)
        tried.append(f"V4L2 index {index} (camera.index)")
        cap = _try_v4l2_index(index)
        if cap is not None:
            return cap
        tried.append("auto-probe /dev/video0..9")
        cap = _probe_linux_capture_devices(skip_indices)
        if cap is not None:
            return cap
    else:
        tried.append(f"OpenCV index {index}")
        cap = cv2.VideoCapture(index)
        if _capture_opens(cap):
            return cap
        if cap.isOpened():
            cap.release()

    hint = (
        "Could not open camera. Tried: "
        + "; ".join(tried)
        + ". On UNO Q run: v4l2-ctl --list-devices and set camera.device to the "
        "capture node for your webcam (not Qualcomm Venus). See README.uno-q.md."
    )
    raise RuntimeError(hint)


def _store_downscaled_preview_jpeg(
    store: Callable[[bytes], None],
    frame: np.ndarray,
    *,
    max_width: int,
    jpeg_quality: int,
) -> None:
    """Encode a smaller JPEG so MJPEG clients refresh while YOLO runs on a slow CPU."""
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


def _store_jpeg_for_stream(
    store: Callable[[bytes], None],
    frame: np.ndarray,
    *,
    max_width: int,
    jpeg_quality: int,
) -> None:
    """Prefer downscaled MJPEG on weak boards; full-frame encode is costly at 720p+."""
    if max_width > 0:
        _store_downscaled_preview_jpeg(
            store, frame, max_width=max_width, jpeg_quality=jpeg_quality
        )
        return
    ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality])
    if ok_enc:
        store(buf.tobytes())


class _AsyncYoloWorker:
    """Run model.predict off the capture loop so camera/MJPEG/servos stay responsive."""

    def __init__(self, stop: threading.Event) -> None:
        self._stop = stop
        self._queue: queue.Queue[tuple[np.ndarray, int, int]] = queue.Queue(maxsize=1)
        self._lock = threading.Lock()
        self._target_xyxy: tuple[float, float, float, float] | None = None
        self._last_infer_mono: float | None = None
        self._thread: threading.Thread | None = None
        self._model: YOLO | None = None
        self._predict_kw: dict[str, Any] = {}
        self._class_ids: set[int] = set()
        self._min_area_ratio = 0.0
        self._max_area_ratio = 0.0

    def start(
        self,
        model: YOLO,
        predict_kw: dict[str, Any],
        class_ids: set[int],
        *,
        min_area_ratio: float,
        max_area_ratio: float,
    ) -> None:
        self._model = model
        self.update_config(
            predict_kw, class_ids, min_area_ratio=min_area_ratio, max_area_ratio=max_area_ratio
        )
        self._thread = threading.Thread(target=self._loop, name="yolo-worker", daemon=True)
        self._thread.start()

    def update_config(
        self,
        predict_kw: dict[str, Any],
        class_ids: set[int],
        *,
        min_area_ratio: float,
        max_area_ratio: float,
    ) -> None:
        with self._lock:
            self._predict_kw = dict(predict_kw)
            self._class_ids = set(class_ids)
            self._min_area_ratio = min_area_ratio
            self._max_area_ratio = max_area_ratio

    def submit(self, frame: np.ndarray, frame_w: int, frame_h: int) -> None:
        item = (frame.copy(), frame_w, frame_h)
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            self._queue.put_nowait(item)

    def get_target(self) -> tuple[float, float, float, float] | None:
        with self._lock:
            return self._target_xyxy

    def get_last_infer_mono(self) -> float | None:
        with self._lock:
            return self._last_infer_mono

    def join(self, timeout: float = 5.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _loop(self) -> None:
        model = self._model
        if model is None:
            return
        # First predict loads weights; keep it off the hot capture path.
        try:
            warm = np.zeros((320, 320, 3), dtype=np.uint8)
            model.predict(source=warm, verbose=False, imgsz=320)
        except Exception:
            pass
        while not self._stop.is_set():
            try:
                frame, frame_w, frame_h = self._queue.get(timeout=0.05)
            except queue.Empty:
                continue
            with self._lock:
                predict_kw = dict(self._predict_kw)
                class_ids = set(self._class_ids)
                min_area_ratio = self._min_area_ratio
                max_area_ratio = self._max_area_ratio
            try:
                results = model.predict(source=frame, **predict_kw)[0]
                target_xyxy = None
                boxes = results.boxes
                if boxes is not None and len(boxes):
                    target_xyxy = pick_best_detection(
                        boxes,
                        class_ids,
                        frame_w,
                        frame_h,
                        min_area_ratio,
                        max_area_ratio,
                    )
                with self._lock:
                    self._target_xyxy = target_xyxy
                    self._last_infer_mono = time.monotonic()
            except Exception:
                continue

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
        self._active_stream_clients = 0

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
        yolo_worker: _AsyncYoloWorker | None = None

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

            yolo_worker = _AsyncYoloWorker(self._stop)
            yolo_worker.start(
                model,
                predict_kw,
                class_ids,
                min_area_ratio=min_area_ratio,
                max_area_ratio=max_area_ratio,
            )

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
            solenoid_pulse_ms = max(
                1,
                min(60000, int(det_cfg.get("solenoid_pulse_ms", 500))),
            )

            smoothed_pan: float | None = None
            smoothed_tilt: float | None = None
            last_sent_pan: int | None = None
            last_sent_tilt: int | None = None
            last_servo_cmd_mono: float | None = None
            last_detection_mono: float | None = None
            last_submit_mono: float | None = None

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
                    solenoid_pulse_ms = max(
                        1,
                        min(60000, int(det_cfg.get("solenoid_pulse_ms", 500))),
                    )
                    class_ids = resolve_class_ids(model.names, yolo_cfg["target_classes"])
                    yolo_worker.update_config(
                        predict_kw,
                        class_ids,
                        min_area_ratio=min_area_ratio,
                        max_area_ratio=max_area_ratio,
                    )

                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.05)
                    continue

                h, w = frame.shape[:2]
                now_loop = time.monotonic()
                should_submit = (
                    infer_min_interval_s <= 0.0
                    or last_submit_mono is None
                    or (now_loop - last_submit_mono) >= infer_min_interval_s
                )
                if should_submit:
                    yolo_worker.submit(frame, w, h)
                    last_submit_mono = now_loop

                target_xyxy = yolo_worker.get_target()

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
                                mcu.send_detection_pulse(solenoid_pulse_ms)
                            last_detection_mono = now
                            detection_fired = True

                draw_overlay(frame, target_xyxy, pan_cmd, tilt_cmd, max_infer_hz)

                if detection_fired:
                    save_detection_frame(frame.copy(), pan=pan_cmd, tilt=tilt_cmd, jpeg_quality=jpeg_quality)
                    with self._lock:
                        self._status.detections_saved += 1
                    if self._on_detection_saved is not None:
                        self._on_detection_saved()

                if self.has_active_stream_clients():
                    _store_jpeg_for_stream(
                        self._store_jpeg,
                        frame,
                        max_width=mjpeg_preview_max_width,
                        jpeg_quality=jpeg_quality,
                    )

                # Yield briefly so the YOLO worker thread gets CPU on single-core loads.
                time.sleep(0.001)

        except Exception as e:
            self._set_status(last_error=str(e))
        finally:
            if yolo_worker is not None:
                yolo_worker.join(timeout=5.0)
            if cap is not None:
                cap.release()
            if mcu is not None:
                mcu.close()
            self._set_status(running=False, serial_connected=False)
