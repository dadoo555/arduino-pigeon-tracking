# Detecção de aves (YOLO) + Arduino + galeria web

Monorepo com três partes:

| Pasta | Função |
|-------|--------|
| [`arduino/`](arduino/) | Firmware **MCU** do UNO Q (pan/tilt + LED); Python corre no **MPU** (Debian) do mesmo UNO Q ou noutro PC para testes |
| [`python/`](python/) | Deteção YOLO, serial, **API FastAPI** |
| [`web/`](web/) | UI React (galeria de fotos + link para ao vivo) |

Pipeline: **webcam → Python (YOLO) → Router Bridge (`Bridge.call`) → MCU (STM32) → servos + LED** (ver [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md)). Opcional: `serial.transport: pyserial` para texto em porta série (firmware diferente).

## Arranque rápido

### 1. Python (backend + deteção)

```bash
cd python
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Edita [`python/config.yaml`](python/config.yaml): `serial.transport` (`bridge` no UNO Q), `serial.port` (só para `pyserial`), câmara, YOLO, servos.

```bash
# API + pipeline (porta 8000 por defeito)
python -m pigeon_detection serve

# Sem Arduino (só câmara + deteções guardadas)
python -m pigeon_detection serve --no-serial
```

### Docker (opcional)

Na **raiz** do repositório: `docker compose up --build` — API na porta **8000**, UI estática com nginx na **8080**. Câmara USB, UNO Q e tamanho da imagem: [docs/DOCKER.md](docs/DOCKER.md).

```bash
docker compose up --build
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

Para ver noutro dispositivo na rede, usa o **IP** do PC ou do **Arduino UNO Q** (ex. `http://192.168.1.50:5173/live`), não `localhost`.

O Vite faz proxy de `/api` e `/media` para `http://127.0.0.1:8000`.

### 3. Firmware no MCU (Arduino UNO Q)

Carrega [`arduino/servo_serial/servo_serial.ino`](arduino/servo_serial/servo_serial.ino) com a placa **Arduino UNO Q**, biblioteca **Arduino_RouterBridge**, e mantém **`arduino-router`** activo. Instala o pacote Python `arduino` (*wheel* app-bricks-py — ver [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md)). No `config.yaml` usa `serial.transport: bridge`.

Teste: `python -m pigeon_detection.test_serial --transport bridge`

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
python -m pigeon_detection.test_serial --transport bridge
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
docs/ARDUINO_HARDWARE.md  cablagem, protocolo serial, Arduino UNO Q
```

## Correr no Arduino UNO Q (4 GB)

No MPU: `venv`, dependências, *wheel* **`arduino`** (Bridge), **`arduino-router`** a correr, sketch com RPC no MCU. Webcam USB. Arranca `python -m pigeon_detection serve` e a web. Detalhes e instalação da *wheel*: [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md).
