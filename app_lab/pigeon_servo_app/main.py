# SPDX-FileCopyrightText: Copyright (C) Arduino s.r.l. and/or its affiliated companies
#
# SPDX-License-Identifier: MPL-2.0

from arduino.app_utils import App, Bridge
from arduino.app_bricks.web_ui import WebUI
from arduino.app_bricks.video_objectdetection import VideoObjectDetection
from datetime import UTC, datetime
import time


ui = WebUI()
detection_stream = VideoObjectDetection(confidence=0.5, debounce_sec=0.0)


# Tune these values to match the physical mount.
TARGET_LABELS = {"bird"}
PAN_MIN = 30.0
PAN_MAX = 150.0
PAN_INVERT = True
TILT_MIN = 60.0
TILT_MAX = 120.0
TILT_INVERT = False

DEADBAND_DEGREES = 1.0
EMA_ALPHA = 0.8
DETECTION_COOLDOWN_S = 2.0
SERVO_SETTLE_S = 0.10
PULSE_MS = 500

FRAME_WIDTH = 640.0
FRAME_HEIGHT = 480.0

smoothed_pan = None
smoothed_tilt = None
last_sent_pan = None
last_sent_tilt = None
last_servo_command_time = None
last_detection_time = None


def map_norm_to_angle(norm, min_angle, max_angle, invert):
    u = 1.0 - norm if invert else norm
    return min_angle + u * (max_angle - min_angle)


def clamp_servo_angle(value):
    return int(round(max(0.0, min(180.0, value))))


def bbox_area(bbox):
    x1, y1, x2, y2 = bbox
    return max(0.0, x2 - x1) * max(0.0, y2 - y1)


def normalize_bbox(raw_bbox):
    if not raw_bbox or len(raw_bbox) != 4:
        return None
    x1, y1, x2, y2 = [float(v) for v in raw_bbox]
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2, y2)


def pick_best_detection(detections):
    best = None
    best_area = 0.0

    for label, values in detections.items():
        if TARGET_LABELS and label.lower() not in TARGET_LABELS:
            continue

        # Newer App Bricks versions provide a list of detection dictionaries per label.
        if not isinstance(values, list):
            values = [values]

        for value in values:
            if not isinstance(value, dict):
                continue
            bbox = normalize_bbox(value.get("bounding_box_xyxy"))
            if bbox is None:
                continue
            area = bbox_area(bbox)
            if area > best_area:
                best_area = area
                best = (label, value, bbox)

    return best


def send_servo_if_needed(pan, tilt):
    global last_sent_pan, last_sent_tilt, last_servo_command_time

    should_send = last_sent_pan is None or last_sent_tilt is None
    if not should_send:
        should_send = (
            abs(pan - last_sent_pan) >= DEADBAND_DEGREES
            or abs(tilt - last_sent_tilt) >= DEADBAND_DEGREES
        )

    if should_send:
        Bridge.call("set_servo_angles", pan, tilt, timeout=3)
        last_sent_pan = pan
        last_sent_tilt = tilt
        last_servo_command_time = time.monotonic()


def maybe_fire_detection_pulse():
    global last_detection_time

    now = time.monotonic()
    cooldown_ok = (
        last_detection_time is None
        or (now - last_detection_time) >= DETECTION_COOLDOWN_S
    )
    settle_ok = (
        last_servo_command_time is not None
        and now >= last_servo_command_time + SERVO_SETTLE_S
    )

    if cooldown_ok and settle_ok:
        Bridge.call("detection_led_pulse", PULSE_MS, timeout=5)
        last_detection_time = now


def handle_all_detections(detections: dict):
    global smoothed_pan, smoothed_tilt

    best = pick_best_detection(detections)
    if best is None:
        return

    label, value, bbox = best
    x1, y1, x2, y2 = bbox
    center_x = (x1 + x2) * 0.5
    center_y = (y1 + y2) * 0.5

    nx = max(0.0, min(1.0, center_x / FRAME_WIDTH))
    ny = max(0.0, min(1.0, center_y / FRAME_HEIGHT))

    raw_pan = map_norm_to_angle(nx, PAN_MIN, PAN_MAX, PAN_INVERT)
    raw_tilt = map_norm_to_angle(ny, TILT_MIN, TILT_MAX, TILT_INVERT)

    if smoothed_pan is None:
        smoothed_pan = raw_pan
    else:
        smoothed_pan = EMA_ALPHA * raw_pan + (1.0 - EMA_ALPHA) * smoothed_pan

    if smoothed_tilt is None:
        smoothed_tilt = raw_tilt
    else:
        smoothed_tilt = EMA_ALPHA * raw_tilt + (1.0 - EMA_ALPHA) * smoothed_tilt

    pan = clamp_servo_angle(smoothed_pan)
    tilt = clamp_servo_angle(smoothed_tilt)

    send_servo_if_needed(pan, tilt)
    maybe_fire_detection_pulse()

    entry = {
        "content": label,
        "confidence": value.get("confidence"),
        "pan": pan,
        "tilt": tilt,
        "bbox": value.get("bounding_box_xyxy"),
        "timestamp": datetime.now(UTC).isoformat(),
    }
    ui.send_message("detection", message=entry)


def override_threshold(_sid, threshold):
    detection_stream.override_threshold(threshold)


ui.on_message("override_th", override_threshold)
detection_stream.on_detect_all(handle_all_detections)

App.run()
