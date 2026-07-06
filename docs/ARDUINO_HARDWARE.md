# Hardware and Configuration on UNO Q

This guide describes the current hardware: two servos for pan/tilt and a relay that drives the water-jet solenoid. Detection runs on the Arduino UNO Q Linux side with YOLO; the MCU receives commands via Arduino Router Bridge.

## Getting started

Follow this order on first assembly or after changing cables/components:

1. **Wire the hardware** according to the [pin map](#pin-map) and [power and safety](#power-and-safety) sections. Use external power for servos and the solenoid; keep a common GND where required.
2. **Flash the MCU firmware** with the Arduino IDE (board **Arduino UNO Q**, Zephyr core, **Arduino_RouterBridge** library):
   ```text
   arduino/servo_serial/servo_serial.ino
   ```
3. **Enable the router on the board Linux** side:
   ```bash
   sudo systemctl start arduino-router
   sudo systemctl enable arduino-router
   ```
4. **Test the RPC bridge** (optional, from Python on the board):
   ```python
   from arduino.app_utils import Bridge
   Bridge.call("pigeon_ping")  # should return 1 if the correct sketch is loaded
   Bridge.call("set_servo_angles", 90, 90)
   ```
5. **Start the backend** (`python -m pigeon_detection serve`) and the web panel. Adjust camera, YOLO model, and relay pulse duration in **Settings**.

Software details, USB camera, PyTorch, and NCNN export are covered in [README.md](../README.md).

## Minimum requirements

### Hardware

| Item | Specification |
| --- | --- |
| Board | **Arduino UNO Q** (Debian MPU + Zephyr MCU) |
| Camera | V4L2-compatible USB webcam (e.g. `/dev/video2`) |
| Servos | 2× standard servos (pan D9, tilt D10), external power |
| Valve actuation | Relay module compatible with D7 logic level + valve solenoid |
| Storage | MicroSD card on the board (detection recordings) |
| Access | Local network or SSH to the board for deploy and web panel |

### On-board software (MPU)

| Component | Version / note |
| --- | --- |
| Python | 3.x with `venv` |
| Dependencies | `python/requirements.txt` (OpenCV, Ultralytics, FastAPI, msgpack, etc.) |
| PyTorch | CPU-only (`torch==2.1.2`, `torchvision==0.16.2`) — see README if SIGILL occurs |
| YOLO model | Recommended: `yolov8n_ncnn_model` exported to NCNN (`imgsz=320`) |
| Service | `arduino-router` running (`systemd`) |
| MCU firmware | `servo_serial.ino` with **Arduino_RouterBridge** |

### PC tools (development)

- Arduino IDE with **Arduino UNO Q** core and **Arduino_RouterBridge** library (firmware upload).
- Node.js/npm for the frontend (`web/`), if the panel does not run only on the board.

## Pin map

| Function | UNO Q pin | Notes |
| --- | --- | --- |
| Pan servo | D9 | Horizontal servo PWM signal. |
| Tilt servo | D10 | Vertical servo PWM signal. |
| Solenoid relay | D7 | Relay module logic input. |
| GND | Common GND | Required between UNO Q, servo supply, and relay module when inputs are not isolated. |

## Power and safety

- Power servos from a suitable external supply; do not use the board 5 V for servo current.
- Power the solenoid from the supply recommended for the valve, through the relay output.
- Confirm the relay module accepts the logic level driven by pin D7.
- Test first without pressurized water and with a short pulse, for example `500 ms`.
- Use a flyback diode or an appropriate relay module for inductive loads, depending on solenoid and driver type.

## MCU firmware

The sketch registers these RPC methods via Arduino Router Bridge:

```python
Bridge.call("set_servo_angles", pan, tilt)
Bridge.call("detection_solenoid_pulse", ms)
Bridge.call("pigeon_ping")
```

Handlers run on the MCU main thread (`Bridge.provide_safe`), which is safe for `Servo` and GPIO. Do not open `/dev/ttyHS1` manually for a text protocol — always use `arduino-router`.

## Export compiled YOLO

On the UNO Q, `.pt` models work but are heavier. For production, export the model to NCNN:

```bash
cd python
source .venv/bin/activate
yolo export model=yolov8n.pt format=ncnn imgsz=320
```

This creates a folder such as `yolov8n_ncnn_model/`. Then open the web panel under **Settings > YOLO > Modell** and set that folder name:

```text
yolov8n_ncnn_model
```

On save, the panel writes to `python/local_config.yaml`. The file `python/config.yaml` is only the template used on first run. If the pipeline is already running, stop and start it again after changing the model.

## Solenoid pulse

Relay timing is configured in **Settings > Erkennung und Wasserstrahl > Relais-/Ventilpuls-Dauer (ms)**. That value becomes `detection.solenoid_pulse_ms` in `python/local_config.yaml` and is sent to the MCU as `detection_solenoid_pulse(ms)`.
