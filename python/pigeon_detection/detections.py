"""Persist and list detection snapshot JPEGs."""

from __future__ import annotations

import json
import queue
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .settings import detections_dir


@dataclass
class DetectionRecord:
    filename: str
    timestamp: str
    url: str
    pan: int | None = None
    tilt: int | None = None


_write_queue: queue.Queue[tuple[np.ndarray, int | None, int | None, int, datetime] | None] = queue.Queue()
_writer_thread: threading.Thread | None = None
_writer_lock = threading.Lock()


def _disk_writer_loop() -> None:
    while True:
        try:
            item = _write_queue.get()
            if item is None:
                _write_queue.task_done()
                break
            frame, pan, tilt, jpeg_quality, now = item
            stamp = now.strftime("%Y%m%d_%H%M%S_%f")[:-3]
            filename = f"{stamp}.jpg"
            out_dir = detections_dir()
            path = out_dir / filename
            
            # Slow disk write operation done asynchronously here
            cv2.imwrite(str(path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality])

            meta_path = out_dir / f"{stamp}.json"
            meta_path.write_text(
                json.dumps(
                    {
                        "filename": filename,
                        "timestamp": now.isoformat(),
                        "pan": pan,
                        "tilt": tilt,
                    }
                ),
                encoding="utf-8",
            )
            _write_queue.task_done()
        except Exception:
            try:
                _write_queue.task_done()
            except Exception:
                pass


def save_detection_frame(
    frame: np.ndarray,
    *,
    pan: int | None = None,
    tilt: int | None = None,
    jpeg_quality: int = 80,
) -> DetectionRecord:
    """Queue writing annotated frame as JPEG and JSON sidecar to disk asynchronously."""
    global _writer_thread
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d_%H%M%S_%f")[:-3]
    filename = f"{stamp}.jpg"
    
    with _writer_lock:
        if _writer_thread is None:
            _writer_thread = threading.Thread(target=_disk_writer_loop, name="disk-writer-thread", daemon=True)
            _writer_thread.start()
            
    _write_queue.put((frame, pan, tilt, jpeg_quality, now))

    return DetectionRecord(
        filename=filename,
        timestamp=now.isoformat(),
        url=f"/media/detections/{filename}",
        pan=pan,
        tilt=tilt,
    )


def list_detections(limit: int = 200) -> list[DetectionRecord]:
    """List saved detections newest first."""
    out_dir = detections_dir()
    jpgs = sorted(out_dir.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
    records: list[DetectionRecord] = []
    for path in jpgs[:limit]:
        meta_path = path.with_suffix(".json")
        pan: int | None = None
        tilt: int | None = None
        ts = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                ts = meta.get("timestamp", ts)
                pan = meta.get("pan")
                tilt = meta.get("tilt")
            except (json.JSONDecodeError, OSError):
                pass
        records.append(
            DetectionRecord(
                filename=path.name,
                timestamp=ts,
                url=f"/media/detections/{path.name}",
                pan=pan,
                tilt=tilt,
            )
        )
    return records


def safe_detection_path(filename: str) -> Path | None:
    """Resolve filename under detections dir; reject path traversal."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        return None
    base = detections_dir().resolve()
    candidate = (base / filename).resolve()
    if not str(candidate).startswith(str(base)):
        return None
    if not candidate.is_file():
        return None
    return candidate


def delete_detection(filename: str) -> bool:
    """Remove a detection JPEG and its optional JSON sidecar."""
    path = safe_detection_path(filename)
    if path is None:
        return False
    path.unlink()
    meta_path = path.with_suffix(".json")
    if meta_path.is_file():
        meta_path.unlink()
    return True
