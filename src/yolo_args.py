"""Build keyword arguments for Ultralytics YOLO predict() from config."""

from __future__ import annotations

from typing import Any


def build_predict_kwargs(yolo_cfg: dict[str, Any]) -> dict[str, Any]:
    """Map YAML yolo section to model.predict(..., **kwargs)."""
    out: dict[str, Any] = {
        "conf": float(yolo_cfg.get("confidence", 0.25)),
        "verbose": False,
    }
    if yolo_cfg.get("iou") is not None:
        out["iou"] = float(yolo_cfg["iou"])
    if yolo_cfg.get("max_det") is not None:
        out["max_det"] = int(yolo_cfg["max_det"])
    # Larger imgsz helps small/distant objects (slower). Typical 640 default; try 960 or 1280.
    if yolo_cfg.get("imgsz") is not None:
        out["imgsz"] = int(yolo_cfg["imgsz"])
    # Test-time augmentation: slightly better recall on hard/small objects, ~2x slower.
    if yolo_cfg.get("augment"):
        out["augment"] = True
    return out
