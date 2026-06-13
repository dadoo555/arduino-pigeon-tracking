"""Select and manage the active tracking backend."""

from __future__ import annotations

import threading
from typing import Protocol

from .app_bricks_pipeline import AppBricksTrackingPipeline
from .pipeline import PipelineStatus, TrackingPipeline
from .settings import load_config


class PipelineLike(Protocol):
    def increment_stream_clients(self) -> None: ...

    def decrement_stream_clients(self) -> None: ...

    def get_latest_jpeg(self) -> bytes | None: ...

    def is_running(self) -> bool: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def request_config_reload(self) -> None: ...

    @property
    def status(self) -> PipelineStatus: ...


class TrackingPipelineManager:
    """Thin wrapper that can switch between App Bricks and local YOLO backends."""

    def __init__(
        self,
        config_path: str | None = None,
        *,
        use_serial: bool = True,
    ) -> None:
        self._config_path = config_path
        self._use_serial = use_serial
        self._lock = threading.Lock()
        self._pipeline: PipelineLike | None = None
        self._backend: str | None = None
        self._active_stream_clients = 0

    @property
    def status(self) -> PipelineStatus:
        with self._lock:
            pipeline = self._pipeline
        if pipeline is None:
            return PipelineStatus()
        return pipeline.status

    def increment_stream_clients(self) -> None:
        with self._lock:
            self._active_stream_clients += 1
            pipeline = self._pipeline
        if pipeline is not None:
            pipeline.increment_stream_clients()

    def decrement_stream_clients(self) -> None:
        with self._lock:
            self._active_stream_clients = max(0, self._active_stream_clients - 1)
            pipeline = self._pipeline
        if pipeline is not None:
            pipeline.decrement_stream_clients()

    def get_latest_jpeg(self) -> bytes | None:
        with self._lock:
            pipeline = self._pipeline
        return pipeline.get_latest_jpeg() if pipeline is not None else None

    def is_running(self) -> bool:
        with self._lock:
            pipeline = self._pipeline
        return pipeline.is_running() if pipeline is not None else False

    def start(self) -> None:
        with self._lock:
            backend = self._desired_backend()
            if self._pipeline is None or self._backend != backend:
                if self._pipeline is not None:
                    self._pipeline.stop()
                self._pipeline = self._make_pipeline(backend)
                self._backend = backend
                for _ in range(self._active_stream_clients):
                    self._pipeline.increment_stream_clients()
            pipeline = self._pipeline
        pipeline.start()

    def stop(self) -> None:
        with self._lock:
            pipeline = self._pipeline
        if pipeline is not None:
            pipeline.stop()

    def request_config_reload(self) -> None:
        with self._lock:
            wanted = self._desired_backend()
            pipeline = self._pipeline
            backend_changed = self._backend is not None and self._backend != wanted
        if pipeline is None:
            return
        if backend_changed:
            was_running = pipeline.is_running()
            pipeline.stop()
            with self._lock:
                self._pipeline = self._make_pipeline(wanted)
                self._backend = wanted
                for _ in range(self._active_stream_clients):
                    self._pipeline.increment_stream_clients()
                pipeline = self._pipeline
            if was_running:
                pipeline.start()
            return
        pipeline.request_config_reload()

    def _desired_backend(self) -> str:
        cfg = load_config(self._config_path)
        backend = str(cfg.get("tracking", {}).get("backend", "app_bricks")).strip().lower()
        if backend not in {"app_bricks", "yolo"}:
            return "app_bricks"
        return backend

    def _make_pipeline(self, backend: str) -> PipelineLike:
        if backend == "yolo":
            return TrackingPipeline(config_path=self._config_path, use_serial=self._use_serial)
        return AppBricksTrackingPipeline(config_path=self._config_path, use_serial=self._use_serial)
