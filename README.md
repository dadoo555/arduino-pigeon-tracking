# Detecção de aves (YOLO) + Arduino UNO Q + galeria web

Monorepo: **Python** (YOLO, FastAPI, Router Bridge), **React** (Vite), **sketch** (MCU Zephyr).

**Pipeline:** webcam → Python (YOLO) → `Bridge.call` → MCU (servos + LED). Opcional: `serial.transport: pyserial` (outro firmware).

---

## Guias por contexto

| Guia | Quando usar |
|------|----------------|
| **[README.dev.md](README.dev.md)** | Desenvolvimento no **PC** (Windows/Linux): venv, `npm run dev`, API, `--no-serial`. |
| **[README.uno-q.md](README.uno-q.md)** | Correr **tudo na Arduino UNO Q** (Linux MPU + MCU): clone, `pip`, sketch, `arduino-router`, modo **teste** (terminais) vs **produção** (`systemd`). |
| **[docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md)** | Cablagem D9/D10/D7, pacote `arduino` (*wheel*), erros `zephyr`, App Lab vs Git. |
| **[docs/systemd/README.md](docs/systemd/README.md)** | Serviços `systemd` na placa (API + `vite preview`). |

---

## Pastas do repositório

| Pasta | Função |
|-------|--------|
| [`arduino/`](arduino/) | Sketch MCU — [`servo_serial.ino`](arduino/servo_serial/servo_serial.ino) |
| [`python/`](python/) | `pigeon_detection`, [`config.yaml`](python/config.yaml), `data/detections/` |
| [`web/`](web/) | UI React + Vite |
| [`docs/`](docs/) | Hardware, arranque `systemd` |

---

## Arranque ultra-rápido

**No PC (dev):** vê [README.dev.md](README.dev.md).

**Na UNO Q:** vê [README.uno-q.md](README.uno-q.md). Se, após instalar a *wheel* `arduino`, o import `Bridge` falhar com `No module named 'watchdog'`, instala `watchdog` no venv (`pip install watchdog`); o ficheiro [`python/requirements.txt`](python/requirements.txt) já lista esta dependência.

---

## API (referência rápida)

| Endpoint | Descrição |
|----------|-----------|
| `GET /api/config` | Configuração YAML |
| `PUT /api/config` | Atualizar config |
| `GET /api/status` | Estado do pipeline |
| `POST /api/pipeline/start` \| `stop` | Controlar tracking |
| `GET /api/detections` | Lista de fotos |
| `GET /api/stream/mjpeg` | MJPEG ao vivo |
| `GET /media/detections/{file}` | JPEG |

---

## Estrutura

```
arduino/servo_serial/     firmware MCU (UNO Q + RouterBridge)
python/
  config.yaml
  pigeon_detection/
  data/detections/
web/
docs/
README.dev.md             desenvolvimento PC
README.uno-q.md           arranque na Arduino UNO Q
```
