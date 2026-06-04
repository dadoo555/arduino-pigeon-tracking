"""Pure tracking helpers: class filter, bbox pick, angle mapping."""

from __future__ import annotations

from typing import Any


def resolve_class_ids(model_names: dict[int, str], target_names: list[str]) -> set[int]:
    want = {n.lower() for n in target_names}
    return {i for i, name in model_names.items() if name.lower() in want}


def pick_best_detection(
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


def norm_x_from_bbox(xyxy: tuple[float, float, float, float], frame_w: int) -> float:
    x1, _y1, x2, _y2 = xyxy
    cx = (x1 + x2) * 0.5
    return max(0.0, min(1.0, cx / float(frame_w)))


def norm_y_from_bbox(xyxy: tuple[float, float, float, float], frame_h: int) -> float:
    _x1, y1, _x2, y2 = xyxy
    cy = (y1 + y2) * 0.5
    return max(0.0, min(1.0, cy / float(frame_h)))


def map_norm_to_angle(norm: float, min_angle: float, max_angle: float, invert: bool) -> float:
    u = 1.0 - norm if invert else norm
    return min_angle + u * (max_angle - min_angle)


def draw_overlay(
    frame: Any,
    target_xyxy: tuple[float, float, float, float] | None,
    pan_cmd: int | None,
    tilt_cmd: int | None,
    max_infer_hz: float,
) -> None:
    """Draw detection box, center, and HUD on frame (in-place)."""
    import cv2

    h, w = frame.shape[:2]
    if target_xyxy is not None:
        x1, y1, x2, y2 = map(int, target_xyxy)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cx = (x1 + x2) // 2
        cy = (y1 + y2) // 2
        cv2.circle(frame, (cx, cy), 6, (0, 0, 255), -1)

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
