"""MJPEG live stream from the tracking pipeline."""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

router = APIRouter(tags=["stream"])

BOUNDARY = b"frame"
# MJPEG poll interval; keep modest to limit bandwidth on the LAN / MCU boards
STREAM_INTERVAL_S = 1.0 / 24.0


async def _mjpeg_generator(request: Request):
    pipeline = request.app.state.pipeline
    pipeline.increment_stream_clients()
    try:
        while True:
            if await request.is_disconnected():
                break
            jpeg = pipeline.get_latest_jpeg()
            if jpeg:
                yield (
                    b"--" + BOUNDARY + b"\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Content-Length: " + str(len(jpeg)).encode() + b"\r\n\r\n"
                    + jpeg
                    + b"\r\n"
                )
            await asyncio.sleep(STREAM_INTERVAL_S)
    finally:
        pipeline.decrement_stream_clients()


@router.get("/stream/mjpeg")
async def stream_mjpeg(request: Request) -> StreamingResponse:
    return StreamingResponse(
        _mjpeg_generator(request),
        media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY.decode()}",
    )
