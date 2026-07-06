# Pigeon Detection — Arduino UNO Q

This project is a lean pigeon detection system built to run on the **Arduino UNO Q**. It uses YOLO to detect the bird, controls two servos in real time (pan/tilt), and triggers a **relay for the solenoid** via **Arduino Router Bridge** (RPC MessagePack) in the background.

---

## 🚀 Architecture on Arduino UNO Q (ARM Cortex-A53)

To keep the camera, inference, and control loop responsive on embedded hardware, the pipeline avoids classic I/O and compute blocking:

1. **Local/compiled YOLO**: the detection backend is Ultralytics YOLO. On the UNO Q, prefer an exported/compiled model such as `yolov8n_ncnn_model`.
2. **Asynchronous MCU communication**: servo and solenoid relay calls run in the background on a dedicated thread. The pipeline does not block waiting for board confirmation.
3. **Asynchronous SD recording**: JPEG images and JSON metadata from detections are written on a separate writer thread, keeping real-time processing free of slow MicroSD bottlenecks.
4. **On-demand MJPEG**: `/api/stream/mjpeg` is only consumed when a web client is watching the stream.
5. **Panel configuration**: the **Settings** screen writes to `python/local_config.yaml`. The file `python/config.yaml` is the initial template.

---

## 🛠️ Configuring the USB Camera on Arduino UNO Q

On some boards or systems, USB cameras may create multiple V4L2 nodes. The default webcam is mapped to `/dev/video2`.

If you get camera errors, follow these steps on the board via SSH:

1. **List video devices**:
  ```bash
   v4l2-ctl --list-devices
  ```
   *Identify the numeric node for your actual USB webcam (avoid nodes named "Qualcomm Venus", which are SoC hardware codecs).*
2. **Check new USB devices (if needed)**:
  ```bash
   dmesg | tail -n 50
   lsusb
  ```
3. **Set the device path**:
  Open **Settings** in the web panel and change `camera.device` to the correct device (e.g. `"/dev/video2"`). The change is saved in `python/local_config.yaml`.

---

## ⚡ Fixing PyTorch "Illegal Instruction" (SIGILL)

If you see `Illegal Instruction` or `SIGILL` when starting the server, an incorrect PyTorch/Torchvision build was installed (e.g. compiled with desktop CUDA or ARMv8.1 LSE instructions that the UNO Q CPU does not support).

To fix it, activate the virtual environment and force a CPU-only reinstall:

```bash
cd python
source .venv/bin/activate
pip uninstall -y torch torchvision
pip install "torch==2.1.2" "torchvision==0.16.2" --index-url https://download.pytorch.org/whl/cpu --no-cache-dir
```

---

## 🧠 YOLO: Exporting to NCNN

Plain PyTorch `.pt` models are heavy on the UNO Q. To reduce CPU usage and improve frame rate, export the model to **NCNN**, optimized for ARM:

1. On the board, run:
  ```bash
   yolo export model=yolov8n.pt format=ncnn imgsz=320
  ```
2. This creates a folder named `yolov8n_ncnn_model/`.
3. Copy that folder into `python/` if it was created elsewhere.
4. Open the web panel under **Settings > YOLO > Modell** and set:
  ```yaml
   yolov8n_ncnn_model
  ```
5. Save. Settings writes the change to `python/local_config.yaml`. If the pipeline is already running, stop and start it again if the loaded model is not swapped automatically.

---

## 🏃 Getting Started

### 1. MCU firmware (Arduino UNO Q)

- Open the Arduino IDE on your PC and set the board to **Arduino UNO Q** (Zephyr core).
- Install the **Arduino_RouterBridge** library.
- Upload `arduino/servo_serial/servo_serial.ino` to the board MCU.
- The sketch exposes `set_servo_angles`, `detection_solenoid_pulse`, and `pigeon_ping` via Bridge. The solenoid relay uses pin D7.
- Ensure the `arduino-router` service is active on the board Linux side:
  ```bash
  sudo systemctl start arduino-router
  sudo systemctl enable arduino-router
  ```

For wiring, power, and pin map, see [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md).

### 2. Backend (Python server)

On the MPU Linux (Debian):

```bash
cd python
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pigeon_detection serve --host 0.0.0.0
```

On first run, if `python/local_config.yaml` does not exist yet, it is created from `python/config.yaml`. After that, change camera, YOLO model, servos, and relay pulse from the **Settings** panel.

### 3. Frontend (React web panel)

On your PC or on the board:

```bash
cd web
npm install
npm run dev
```

---

## 📋 Main API Endpoints (FastAPI)

- `GET /api/status`: Full pipeline and connection state.
- `POST /api/pipeline/start` / `stop`: Start or stop real-time tracking.
- `GET /api/stream/mjpeg`: Live video stream (MJPEG).
- `GET /api/detections`: List all saved detection images.

