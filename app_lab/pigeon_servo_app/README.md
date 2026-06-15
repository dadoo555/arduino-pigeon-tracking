# Pigeon Servo App Lab App

This directory is the Git-versioned source for the Arduino App Lab application that runs the low-latency `VideoObjectDetection` pipeline and controls the UNO Q MCU via `Bridge.call`.

Use this directory as the source of truth:

1. Edit `main.py` in this repository.
2. Commit and push changes to GitHub.
3. Deploy `main.py` into the Arduino App Lab app directory on the UNO Q.
4. Run or restart the app from Arduino App Lab or via the configured command-line restart command.

Do not treat manual edits inside Arduino App Lab as the canonical source. If you test a change there, copy it back to this file before committing.

## Runtime Requirements

The app must run in the Arduino App Lab environment because `VideoObjectDetection` depends on the provisioned App Bricks runner named `ei-video-obj-detection-runner`.

The MCU sketch must expose these Router Bridge RPC methods:

- `set_servo_angles(pan, tilt)`
- `detection_led_pulse(ms)`
- `pigeon_ping()`

The current sketch is `arduino/servo_serial/servo_serial.ino`.

## Tuning Values

Edit these constants in `main.py` to match the hardware:

- `TARGET_LABELS`: detected labels to track, usually `{"bird"}`.
- `PAN_MIN`, `PAN_MAX`, `PAN_INVERT`: horizontal servo range and direction.
- `TILT_MIN`, `TILT_MAX`, `TILT_INVERT`: vertical servo range and direction.
- `FRAME_WIDTH`, `FRAME_HEIGHT`: frame size used by the App Lab detection stream.
- `EMA_ALPHA`: higher values react faster; lower values smooth more.
- `DEADBAND_DEGREES`: minimum angle change before sending another servo command.
- `DETECTION_COOLDOWN_S`, `SERVO_SETTLE_S`, `PULSE_MS`: water jet timing.

See `docs/APP_LAB_SERVO_CONTROL.md` for deployment and operation details.
