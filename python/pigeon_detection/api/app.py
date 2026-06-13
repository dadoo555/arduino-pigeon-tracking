"""FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ..pipeline_manager import TrackingPipelineManager
from ..settings import DEFAULT_DETECTIONS_DIR, detections_dir
from .routes_config import router as config_router
from .routes_detections import router as detections_router
from .routes_stream import router as stream_router


def create_app(
    *,
    config_path: str | None = None,
    use_serial: bool = True,
    auto_start_pipeline: bool = True,
) -> FastAPI:
    detections_dir()
    pipeline = TrackingPipelineManager(config_path=config_path, use_serial=use_serial)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if auto_start_pipeline:
            pipeline.start()
        yield
        pipeline.stop()

    app = FastAPI(title="Pigeon Detection API", version="0.2.0", lifespan=lifespan)
    app.state.pipeline = pipeline
    app.state.config_path = config_path

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(config_router, prefix="/api")
    app.include_router(stream_router, prefix="/api")
    app.include_router(detections_router, prefix="/api")

    DEFAULT_DETECTIONS_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/media/detections", StaticFiles(directory=str(DEFAULT_DETECTIONS_DIR)), name="detections")

    return app
