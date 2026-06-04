"""
Webcam + YOLO preview: draw boxes and centers for configured target classes (e.g. bird on COCO).
No serial / servo. Press Q to quit.

Usage from repo root:
  python -m src.yolo_preview
  python -m src.yolo_preview --config src/config.yaml
"""

from __future__ import annotations

import argparse
import sys

import cv2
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


def main() -> int:
    parser = argparse.ArgumentParser(description="YOLO + webcam preview (no Arduino).")
    parser.add_argument("--config", type=str, default=None, help="Path to config YAML")
    args = parser.parse_args()

    cfg = load_config(args.config)
    cam_cfg = cfg["camera"]
    yolo_cfg = cfg["yolo"]

    cap = cv2.VideoCapture(cam_cfg["index"])
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam_cfg["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam_cfg["height"])
    if not cap.isOpened():
        print("Could not open camera.", file=sys.stderr)
        return 1

    model = YOLO(yolo_cfg["model"])
    class_ids = _resolve_class_ids(model.names, yolo_cfg["target_classes"])
    if not class_ids:
        print(
            f"No matching classes in model for {yolo_cfg['target_classes']}. "
            f"Model has: {list(model.names.values())[:20]}...",
            file=sys.stderr,
        )
        return 1

    predict_kw = build_predict_kwargs(yolo_cfg)
    min_area_ratio = float(cfg.get("tracking", {}).get("min_area_ratio", 0.0))
    max_area_ratio = float(cfg.get("tracking", {}).get("max_area_ratio", 0.0) or 0.0)

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        h, w = frame.shape[:2]
        frame_area = float(w * h)
        min_area = min_area_ratio * frame_area
        max_area = max_area_ratio * frame_area if max_area_ratio > 0.0 else None

        results = model.predict(source=frame, **predict_kw)[0]
        boxes = results.boxes

        if boxes is not None and len(boxes):
            for b in boxes:
                cls_id = int(b.cls[0])
                if cls_id not in class_ids:
                    continue
                xyxy = b.xyxy[0].tolist()
                x1, y1, x2, y2 = map(int, xyxy)
                score = float(b.conf[0])
                area = (x2 - x1) * (y2 - y1)
                if area < min_area:
                    continue
                if max_area is not None and area > max_area:
                    continue
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2
                label = f"{model.names[cls_id]} {score:.2f}"
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.circle(frame, (cx, cy), 6, (0, 0, 255), -1)
                cv2.putText(
                    frame,
                    label,
                    (x1, max(0, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 0),
                    1,
                    cv2.LINE_AA,
                )

        cv2.imshow("yolo_preview", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
