# Detecção de aves (YOLO) + Arduino + galeria web

Monorepo com três partes:

| Pasta | Função |
|-------|--------|
| [`arduino/`](arduino/) | Firmware Mega (pan/tilt + LED) |
| [`python/`](python/) | Deteção YOLO, serial, **API FastAPI** |
| [`web/`](web/) | UI React (galeria de fotos + link para ao vivo) |

Pipeline: **webcam → Python (OpenCV + YOLO) → serial USB → Arduino Mega → servos + LED** (ver [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md)).

## Arranque rápido

### 1. Python (backend + deteção)

```bash
cd python
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Edita [`python/config.yaml`](python/config.yaml): `serial.port`, câmara, YOLO, servos.

```bash
# API + pipeline (porta 8000 por defeito)
python -m pigeon_detection serve

# Sem Arduino (só câmara + deteções guardadas)
python -m pigeon_detection serve --no-serial
```

### 2. Web (galeria + ao vivo)

Noutro terminal:

```bash
cd web
npm install
npm run dev
```

- **Galeria:** [http://localhost:5173/](http://localhost:5173/) — fotos de deteções com timestamp  
- **Ao vivo:** [http://localhost:5173/live](http://localhost:5173/live) — stream MJPEG da câmara do servidor; botão **Copiar link** para partilhar na LAN  
- **Einstellungen:** [http://localhost:5173/settings](http://localhost:5173/settings) — `config.yaml` im Browser bearbeiten (Delays, Servos, YOLO, Serial; Arduino-Pins nur im Firmware)  

Para ver noutro dispositivo na rede, usa o **IP** do PC/Pi (ex. `http://192.168.1.50:5173/live`), não `localhost`.

O Vite faz proxy de `/api` e `/media` para `http://127.0.0.1:8000`.

### 3. Arduino

Carrega [`arduino/servo_serial/servo_serial.ino`](arduino/servo_serial/servo_serial.ino) no Mega. Protocolo: linha `pan,tilt` e linha `D` ou `D,ms` — ver [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md).

## API (Python)

| Endpoint | Descrição |
|----------|-----------|
| `GET /api/config` | Configuração YAML |
| `PUT /api/config` | Atualizar config (recarrega no pipeline) |
| `GET /api/status` | Estado do pipeline |
| `POST /api/pipeline/start` / `stop` | Controlar tracking |
| `GET /api/detections` | Lista de fotos guardadas |
| `GET /api/stream/mjpeg` | Vídeo ao vivo (MJPEG) |
| `GET /media/detections/{file}` | Ficheiro JPEG |

Fotos guardadas em `python/data/detections/` quando ocorre uma deteção qualificada (mesmo critério que o envio `D` ao Arduino).

## CLI adicional

```bash
cd python
python -m pigeon_detection track              # janela OpenCV local (Q para sair)
python -m pigeon_detection test_serial --port COM4
```

## Sensibilidade YOLO

Parâmetros em [`python/config.yaml`](python/config.yaml) — secções `yolo`, `tracking`, `servo`, `detection`. Ver tabela detalhada na documentação anterior; regras principais:

- `yolo.confidence` **0.25–0.45** para aves pequenas ao longe  
- `yolo.imgsz` **960+** melhora objectos pequenos (mais lento)  
- `tracking.min_area_ratio` baixo (**~0.0002**) para não descartar caixas minúsculas  

Para **só pombas**, treina um modelo com classe `pigeon` e aponta `yolo.model` + `target_classes` no YAML.

## Estrutura

```
arduino/servo_serial/     firmware
python/
  config.yaml
  pigeon_detection/       pacote (pipeline, API, CLI)
  data/detections/        fotos JPEG
web/                      React + Vite + Mantine
docs/ARDUINO_HARDWARE.md  cablagem e Raspberry Pi
```

## Migrar para Raspberry Pi

Mesmo layout: `python -m pigeon_detection serve`, `serial.port` em `/dev/ttyUSB0` ou `/dev/ttyACM0`, web com `npm run dev` ou `npm run build` + servir estáticos. Ver [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md).
