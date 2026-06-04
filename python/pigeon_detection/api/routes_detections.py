"""Detection gallery API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..detections import delete_detection, list_detections
from .schemas import DetectionItem, DetectionsListResponse

router = APIRouter(tags=["detections"])


@router.get("/detections", response_model=DetectionsListResponse)
def get_detections(limit: int = Query(default=200, ge=1, le=500)) -> DetectionsListResponse:
    items = [
        DetectionItem(
            filename=r.filename,
            timestamp=r.timestamp,
            url=r.url,
            pan=r.pan,
            tilt=r.tilt,
        )
        for r in list_detections(limit=limit)
    ]
    return DetectionsListResponse(items=items)


@router.delete("/detections/{filename}", status_code=204)
def remove_detection(filename: str) -> None:
    if not delete_detection(filename):
        raise HTTPException(status_code=404, detail="Detection not found")
