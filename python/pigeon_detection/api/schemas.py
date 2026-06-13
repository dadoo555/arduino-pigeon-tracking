"""Pydantic models mirroring config.yaml sections."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SerialConfig(BaseModel):
    """transport=bridge: UNO Q arduino-router + sketch RPC (default). transport=pyserial: legacy text lines."""

    transport: Literal["bridge", "pyserial"] = "bridge"
    port: str = "/dev/ttyHS1"
    baud_rate: int = 115200


class CameraConfig(BaseModel):
    """``device`` overrides ``index`` when set (non-empty), e.g. ``/dev/video1`` on Linux."""

    index: int = 0
    device: str | None = None
    width: int = 640
    height: int = 480


class YoloConfig(BaseModel):
    model: str = "yolov8n.pt"
    confidence: float = Field(default=0.25, ge=0.0, le=1.0)
    imgsz: int = 320
    iou: float = Field(default=0.5, ge=0.0, le=1.0)
    max_det: int = 100
    augment: bool = False
    target_classes: list[str] = Field(default_factory=lambda: ["bird"])


class ServoConfig(BaseModel):
    min_angle: float = 30
    max_angle: float = 150
    invert: bool = True
    tilt_min_angle: float = 60
    tilt_max_angle: float = 120
    invert_tilt: bool = False
    deadband_degrees: float = 2.0
    ema_alpha: float = Field(default=0.45, ge=0.0, le=1.0)


class DetectionConfig(BaseModel):
    cooldown_seconds: float = Field(default=2.0, ge=0.0)
    servo_settle_ms: float = Field(default=100.0, ge=0.0)
    led_pulse_ms: int = Field(default=500, ge=1, le=60000)


class TrackingConfig(BaseModel):
    backend: Literal["app_bricks", "yolo"] = "app_bricks"
    app_bricks_host: str | None = None
    max_infer_hz: float = Field(default=5.0, ge=0.0)
    min_area_ratio: float = Field(default=0.0002, ge=0.0)
    max_area_ratio: float = Field(default=0.0, ge=0.0)


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000
    jpeg_quality: int = Field(default=80, ge=1, le=100)
    # Downscaled JPEG pushed before each throttled YOLO run so MJPEG updates on slow CPUs (0 = off).
    mjpeg_preview_max_width: int = Field(default=640, ge=0, le=3840)


class AppConfig(BaseModel):
    serial: SerialConfig = Field(default_factory=SerialConfig)
    camera: CameraConfig = Field(default_factory=CameraConfig)
    yolo: YoloConfig = Field(default_factory=YoloConfig)
    servo: ServoConfig = Field(default_factory=ServoConfig)
    detection: DetectionConfig = Field(default_factory=DetectionConfig)
    tracking: TrackingConfig = Field(default_factory=TrackingConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)


class PipelineStatusResponse(BaseModel):
    running: bool
    serial_connected: bool
    camera_width: int
    camera_height: int
    last_error: str | None
    detections_saved: int


class DetectionItem(BaseModel):
    filename: str
    timestamp: str
    url: str
    pan: int | None = None
    tilt: int | None = None


class DetectionsListResponse(BaseModel):
    items: list[DetectionItem]
