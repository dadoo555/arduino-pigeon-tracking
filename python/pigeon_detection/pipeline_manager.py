"""Manage the active local YOLO tracking pipeline."""

from __future__ import annotations

import threading
from typing import Protocol

from .pipeline import PipelineStatus, TrackingPipeline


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
    """Thin wrapper around the local YOLO tracking pipeline."""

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
            if self._pipeline is None:
                self._pipeline = self._make_pipeline()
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
            pipeline = self._pipeline
        if pipeline is None:
            return
        pipeline.request_config_reload()

    def _make_pipeline(self) -> PipelineLike:
        return TrackingPipeline(config_path=self._config_path, use_serial=self._use_serial)
