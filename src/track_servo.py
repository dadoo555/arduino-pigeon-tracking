"""
Webcam -> YOLO (target classes) -> pan/tilt angles -> USB serial to Arduino (servo_serial.ino).
Also sends a ``D`` line (plus newline) on qualified detections: after ``detection.cooldown_seconds`` and
``detection.servo_settle_ms`` after the last ``pan,tilt`` write (so the mount can move before the LED pulse).
Press Q to quit.

Usage from repo root:
  python -m src.track_servo
  python -m src.track_servo --config src/config.yaml
  python -m src.track_servo --no-serial
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Any

import cv2
import serial
from ultralytics import YOLO

try:
    from .settings import load_config
    from .yolo_args import build_predict_kwargs
except ImportError:
    from settings import load_config
    from yolo_args import build_predict_kwargs


def _resolve_class_ids(model_names: dict[int, str], target_names: list[str]) -> set[int]:
    want = {n.lower() for n in target_names}
    return {i for i, name in model_names.items() if name.lower() in want}


def _pick_best_detection(
    boxes: Any,
    class_ids: set[int],
    frame_w: int,
    frame_h: int,
    min_area_ratio: float,
    max_area_ratio: float,
) -> tuple[float, float, float, float] | None:
    """Return (x1, y1, x2, y2) of the largest valid box, or None."""
    frame_area = float(frame_w * frame_h)
    min_area = min_area_ratio * frame_area
    max_area = max_area_ratio * frame_area if max_area_ratio > 0.0 else None
    best_area = 0.0
    best: tuple[float, float, float, float] | None = None
    for b in boxes:
        cls_id = int(b.cls[0])
        if cls_id not in class_ids:
            continue
        x1, y1, x2, y2 = b.xyxy[0].tolist()
        area = (x2 - x1) * (y2 - y1)
        if area < min_area:
            continue
        if max_area is not None and area > max_area:
            continue
        if area > best_area:
            best_area = area
            best = (x1, y1, x2, y2)
    return best


def _norm_x_from_bbox(xyxy: tuple[float, float, float, float], frame_w: int) -> float:
    x1, _y1, x2, _y2 = xyxy
    cx = (x1 + x2) * 0.5
    return max(0.0, min(1.0, cx / float(frame_w)))


def _norm_y_from_bbox(xyxy: tuple[float, float, float, float], frame_h: int) -> float:
    _x1, y1, _x2, y2 = xyxy
    cy = (y1 + y2) * 0.5
    return max(0.0, min(1.0, cy / float(frame_h)))


def _map_norm_to_angle(norm: float, min_angle: float, max_angle: float, invert: bool) -> float:
    u = 1.0 - norm if invert else norm
    return min_angle + u * (max_angle - min_angle)


def main() -> int:
    parser = argparse.ArgumentParser(description="YOLO tracking + Arduino pan/tilt servos over serial.")
    parser.add_argument("--config", type=str, default=None, help="Path to config YAML")
    parser.add_argument("--no-serial", action="store_true", help="Preview only; do not open serial port.")
    args = parser.parse_args()

    cfg: dict[str, Any] = load_config(args.config)
    cam_cfg = cfg["camera"]
    yolo_cfg = cfg["yolo"]
    servo_cfg = cfg["servo"]
    track_cfg = cfg.get("tracking", {})
    ser_cfg = cfg["serial"]
    det_cfg = cfg.get("detection", {})

    cap = cv2.VideoCapture(cam_cfg["index"])
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam_cfg["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam_cfg["height"])
    if not cap.isOpened():
        print("Could not open camera.", file=sys.stderr)
        return 1

    aw = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    ah = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    print(
        f"Camera requested {cam_cfg['width']}x{cam_cfg['height']}; "
        f"driver reports {int(aw)}x{int(ah)}."
    )

    model = YOLO(yolo_cfg["model"])
    class_ids = _resolve_class_ids(model.names, yolo_cfg["target_classes"])
    if not class_ids:
        print("No matching YOLO classes for target_classes.", file=sys.stderr)
        return 1

    ser: serial.Serial | None = None
    if not args.no_serial:
        try:
            ser = serial.Serial(ser_cfg["port"], int(ser_cfg["baud_rate"]), timeout=0.2)
            time.sleep(2.0)  # USB reset grace for Mega bootloader
        except serial.SerialException as e:
            print(f"Serial open failed ({e}). Try --no-serial or fix serial.port in config.", file=sys.stderr)
            return 1

    predict_kw = build_predict_kwargs(yolo_cfg)
    min_area_ratio = float(track_cfg.get("min_area_ratio", 0.0))
    max_area_ratio = float(track_cfg.get("max_area_ratio", 0.0) or 0.0)
    max_infer_hz = max(0.0, float(track_cfg.get("max_infer_hz", 0.0)))
    infer_min_interval_s = (1.0 / max_infer_hz) if max_infer_hz > 0.0 else 0.0
    if max_infer_hz > 0.0:
        print(f"YOLO inference capped at ~{max_infer_hz:g} Hz (tracking.max_infer_hz).")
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

    smoothed_pan: float | None = None
    smoothed_tilt: float | None = None
    last_sent_pan: int | None = None
    last_sent_tilt: int | None = None
    last_servo_cmd_mono: float | None = None
    last_detection_mono: float | None = None
    last_infer_mono: float | None = None
    cached_target_xyxy: tuple[float, float, float, float] | None = None

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]

            now_loop = time.monotonic()
            run_infer = (
                infer_min_interval_s <= 0.0
                or last_infer_mono is None
                or (now_loop - last_infer_mono) >= infer_min_interval_s
            )
            if run_infer:
                results = model.predict(source=frame, **predict_kw)[0]
                last_infer_mono = now_loop
                boxes = results.boxes
                target_xyxy = None
                if boxes is not None and len(boxes):
                    target_xyxy = _pick_best_detection(
                        boxes, class_ids, w, h, min_area_ratio, max_area_ratio
                    )
                cached_target_xyxy = target_xyxy
            else:
                target_xyxy = cached_target_xyxy

            if target_xyxy is not None:
                nx = _norm_x_from_bbox(target_xyxy, w)
                ny = _norm_y_from_bbox(target_xyxy, h)
                raw_pan = _map_norm_to_angle(nx, min_pan, max_pan, invert_pan)
                raw_tilt = _map_norm_to_angle(ny, min_tilt, max_tilt, invert_tilt)
                if smoothed_pan is None:
                    smoothed_pan = raw_pan
                else:
                    smoothed_pan = ema_alpha * raw_pan + (1.0 - ema_alpha) * smoothed_pan
                if smoothed_tilt is None:
                    smoothed_tilt = raw_tilt
                else:
                    smoothed_tilt = ema_alpha * raw_tilt + (1.0 - ema_alpha) * smoothed_tilt

                x1, y1, x2, y2 = map(int, target_xyxy)
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2
                cv2.circle(frame, (cx, cy), 6, (0, 0, 255), -1)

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
                if should_send and ser is not None:
                    ser.write(f"{pan_cmd},{tilt_cmd}\n".encode("ascii"))
                    last_sent_pan = pan_cmd
                    last_sent_tilt = tilt_cmd
                    last_servo_cmd_mono = time.monotonic()

            if target_xyxy is not None and ser is not None and detect_cooldown_s >= 0.0:
                now = time.monotonic()
                if last_detection_mono is None or (now - last_detection_mono) >= detect_cooldown_s:
                    if servo_settle_s <= 0.0:
                        settle_ok = True
                    else:
                        settle_ok = last_servo_cmd_mono is not None and now >= (
                            last_servo_cmd_mono + servo_settle_s
                        )
                    if settle_ok:
                        ser.write(b"D\n")
                        last_detection_mono = now

            if pan_cmd is not None and tilt_cmd is not None:
                cv2.putText(
                    frame,
                    f"pan={pan_cmd} tilt={tilt_cmd}",
                    (10, 24),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 0),
                    2,
                    cv2.LINE_AA,
                )

            if max_infer_hz > 0.0:
                cv2.putText(
                    frame,
                    f"YOLO max {max_infer_hz:g} Hz",
                    (10, h - 12),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (180, 180, 180),
                    1,
                    cv2.LINE_AA,
                )

            cv2.imshow("track_servo", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        if ser is not None:
            ser.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
