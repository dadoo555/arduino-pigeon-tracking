"""
Webcam -> YOLO (target classes) -> pan angle -> USB serial to Arduino (servo_serial.ino).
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


def _map_norm_to_angle(norm_x: float, min_angle: float, max_angle: float, invert: bool) -> float:
    x = 1.0 - norm_x if invert else norm_x
    return min_angle + x * (max_angle - min_angle)


def main() -> int:
    parser = argparse.ArgumentParser(description="YOLO tracking + Arduino pan servo over serial.")
    parser.add_argument("--config", type=str, default=None, help="Path to config YAML")
    parser.add_argument("--no-serial", action="store_true", help="Preview only; do not open serial port.")
    args = parser.parse_args()

    cfg: dict[str, Any] = load_config(args.config)
    cam_cfg = cfg["camera"]
    yolo_cfg = cfg["yolo"]
    servo_cfg = cfg["servo"]
    track_cfg = cfg.get("tracking", {})
    ser_cfg = cfg["serial"]

    cap = cv2.VideoCapture(cam_cfg["index"])
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam_cfg["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam_cfg["height"])
    if not cap.isOpened():
        print("Could not open camera.", file=sys.stderr)
        return 1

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
    min_a = float(servo_cfg["min_angle"])
    max_a = float(servo_cfg["max_angle"])
    invert = bool(servo_cfg.get("invert", False))
    deadband = float(servo_cfg.get("deadband_degrees", 0.0))
    ema_alpha = max(0.0, min(1.0, float(servo_cfg.get("ema_alpha", 1.0))))

    smoothed: float | None = None
    last_sent: int | None = None

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]

            results = model.predict(source=frame, **predict_kw)[0]
            boxes = results.boxes
            target_xyxy = None
            if boxes is not None and len(boxes):
                target_xyxy = _pick_best_detection(
                    boxes, class_ids, w, h, min_area_ratio, max_area_ratio
                )

            if target_xyxy is not None:
                nx = _norm_x_from_bbox(target_xyxy, w)
                raw_angle = _map_norm_to_angle(nx, min_a, max_a, invert)
                if smoothed is None:
                    smoothed = raw_angle
                else:
                    smoothed = ema_alpha * raw_angle + (1.0 - ema_alpha) * smoothed

                x1, y1, x2, y2 = map(int, target_xyxy)
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2
                cv2.circle(frame, (cx, cy), 6, (0, 0, 255), -1)

            cmd: int | None = None
            if smoothed is not None:
                cmd = int(round(max(0.0, min(180.0, smoothed))))
                if last_sent is None or abs(cmd - last_sent) >= deadband:
                    if ser is not None:
                        ser.write(f"{cmd}\n".encode("ascii"))
                    last_sent = cmd

            if cmd is not None:
                cv2.putText(
                    frame,
                    f"angle={cmd}",
                    (10, 24),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 0),
                    2,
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
