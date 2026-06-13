/** Mirrors python/pigeon_detection/api/schemas.py AppConfig */

export interface SerialConfig {
  transport?: 'bridge' | 'pyserial'
  port: string
  baud_rate: number
}

export interface CameraConfig {
  index: number
  width: number
  height: number
  /** V4L2 path (e.g. /dev/video1); when set, overrides index for capture. */
  device?: string | null
}

export interface YoloConfig {
  model: string
  confidence: number
  imgsz: number
  iou: number
  max_det: number
  augment: boolean
  target_classes: string[]
}

export interface ServoConfig {
  min_angle: number
  max_angle: number
  invert: boolean
  tilt_min_angle: number
  tilt_max_angle: number
  invert_tilt: boolean
  deadband_degrees: number
  ema_alpha: number
}

export interface DetectionConfig {
  cooldown_seconds: number
  servo_settle_ms: number
  led_pulse_ms: number
}

export interface TrackingConfig {
  backend: 'app_bricks' | 'yolo'
  app_bricks_host?: string | null
  max_infer_hz: number
  min_area_ratio: number
  max_area_ratio: number
}

export interface ServerConfig {
  host: string
  port: number
  jpeg_quality: number
  mjpeg_preview_max_width: number
}

export interface AppConfig {
  serial: SerialConfig
  camera: CameraConfig
  yolo: YoloConfig
  server: ServerConfig
  servo: ServoConfig
  detection: DetectionConfig
  tracking: TrackingConfig
}

export interface PipelineStatus {
  running: boolean
  serial_connected: boolean
  camera_width: number
  camera_height: number
  last_error: string | null
  detections_saved: number
}

export const defaultAppConfig: AppConfig = {
  serial: { transport: 'bridge', port: '/dev/ttyHS1', baud_rate: 115200 },
  camera: { index: 0, width: 640, height: 480, device: null },
  yolo: {
    model: 'yolov8n.pt',
    confidence: 0.25,
    imgsz: 320,
    iou: 0.5,
    max_det: 100,
    augment: false,
    target_classes: ['bird'],
  },
  servo: {
    min_angle: 30,
    max_angle: 150,
    invert: true,
    tilt_min_angle: 60,
    tilt_max_angle: 120,
    invert_tilt: false,
    deadband_degrees: 2,
    ema_alpha: 0.45,
  },
  detection: {
    cooldown_seconds: 2,
    servo_settle_ms: 100,
    led_pulse_ms: 500,
  },
  tracking: {
    backend: 'app_bricks',
    app_bricks_host: null,
    max_infer_hz: 5,
    min_area_ratio: 0.0002,
    max_area_ratio: 0,
  },
  server: {
    host: '0.0.0.0',
    port: 8000,
    jpeg_quality: 80,
    mjpeg_preview_max_width: 640,
  },
}
