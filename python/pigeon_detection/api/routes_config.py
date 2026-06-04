"""Config and pipeline control routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from ..settings import load_config, save_config
from .schemas import AppConfig, PipelineStatusResponse

router = APIRouter(tags=["config"])


@router.get("/config")
def get_config(request: Request) -> dict[str, Any]:
    path = request.app.state.config_path
    return load_config(path)


@router.put("/config")
def put_config(body: AppConfig, request: Request) -> dict[str, Any]:
    path = request.app.state.config_path
    data = body.model_dump()
    save_config(data, path)
    pipeline = request.app.state.pipeline
    if pipeline.is_running():
        pipeline.request_config_reload()
    return data


@router.get("/status", response_model=PipelineStatusResponse)
def get_status(request: Request) -> PipelineStatusResponse:
    s = request.app.state.pipeline.status
    return PipelineStatusResponse(
        running=s.running,
        serial_connected=s.serial_connected,
        camera_width=s.camera_width,
        camera_height=s.camera_height,
        last_error=s.last_error,
        detections_saved=s.detections_saved,
    )


@router.post("/pipeline/start")
def pipeline_start(request: Request) -> dict[str, str]:
    pipeline = request.app.state.pipeline
    if pipeline.is_running():
        return {"status": "already_running"}
    pipeline.start()
    return {"status": "started"}


@router.post("/pipeline/stop")
def pipeline_stop(request: Request) -> dict[str, str]:
    pipeline = request.app.state.pipeline
    if not pipeline.is_running():
        return {"status": "already_stopped"}
    pipeline.stop()
    return {"status": "stopped"}
