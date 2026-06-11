# Desenvolvimento no PC (Windows / Linux / macOS)

Guia para correr **Python + API** e **React (Vite)** na tua máquina de desenvolvimento. O firmware do MCU (UNO Q) vê [README.uno-q.md](README.uno-q.md) e [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md).

## Pré-requisitos

- **Python 3.11+** (recomendado)
- **Node.js 20+** (para a pasta `web/`)
- **Git**

## 1. Clonar o repositório

```bash
git clone https://github.com/SEU_USER/taubeerkennung.git
cd taubeerkennung
```

*(No GitHub usa PAT ou SSH — palavra-passe da conta não funciona em HTTPS.)*

## 2. Backend Python

```bash
cd python
python -m venv .venv
```

**Windows (PowerShell):** `.\.venv\Scripts\activate`  
**Linux / macOS:** `source .venv/bin/activate`

```bash
pip install -r requirements.txt
```

Se instalares manualmente a *wheel* `arduino` (cliente Bridge, ver [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md)) e `from arduino.app_utils import Bridge` falhar com `watchdog`, corre `pip install watchdog` no mesmo venv (o `requirements.txt` do repo já inclui `watchdog`).

Edita [`python/config.yaml`](python/config.yaml):

| Campo | Desenvolvimento típico no PC |
|-------|------------------------------|
| `serial.transport` | **`bridge`** só funciona com `arduino-router` na **mesma máquina** (típico na UNO Q). No PC Windows **sem** esse stack, usa **`python -m pigeon_detection serve --no-serial`** ou não dependas da série. |
| `serial.port` | Só relevante para `transport: pyserial` (não é o fluxo por defeito do MCU actual). |
| `camera.index` | `0` = primeira webcam (OpenCV). |
| `camera.device` | Opcional (Linux): caminho V4L2, p.ex. `/dev/video1`, quando `video0` não é captura — vê [README.uno-q.md](README.uno-q.md). |
| `server.mjpeg_preview_max_width` | **0** = desligado. Na UNO Q (CPU lenta) usa **640** para o `/live` actualizar entre inferências YOLO — vê [README.uno-q.md](README.uno-q.md) (*Desempenho*). |

Arranca o servidor:

```bash
python -m pigeon_detection serve
```

Só visão / API **sem** série:

```bash
python -m pigeon_detection serve --no-serial
```

API por defeito: **http://127.0.0.1:8000**

### Teste de série (se usares `pyserial`)

```bash
python -m pigeon_detection.test_serial --transport pyserial --port COM4
```

## 3. Front-end web (outro terminal)

```bash
cd web
npm install
npm run dev
```

| URL | Conteúdo |
|-----|-----------|
| [http://localhost:5173/](http://localhost:5173/) | Galeria de deteções |
| [http://localhost:5173/live](http://localhost:5173/live) | MJPEG ao vivo |
| [http://localhost:5173/settings](http://localhost:5173/settings) | Editar `config.yaml` no browser |

O Vite faz *proxy* de `/api` e `/media` para `http://127.0.0.1:8000`. Por defeito o *dev server* escuta em **todas as interfaces** (`web/vite.config.ts` → `server.host`), para acederes a partir de outro equipamento na LAN.

Noutro dispositivo na LAN: `http://IP_DO_TEU_PC:5173/live` (não uses `localhost` no telemóvel).

Na **Arduino UNO Q** em modo produção (sem terminal aberto), vê [docs/systemd/README.md](docs/systemd/README.md) e [README.uno-q.md](README.uno-q.md).

## 4. API útil (desenvolvimento)

| Método | Caminho | Descrição |
|--------|-----------|-----------|
| `GET` | `/api/config` | Ler YAML |
| `PUT` | `/api/config` | Gravar YAML |
| `GET` | `/api/status` | Estado do pipeline |
| `POST` | `/api/pipeline/start` / `stop` | Arrancar / parar tracking |
| `GET` | `/api/detections` | Lista de JPEGs |
| `GET` | `/api/stream/mjpeg` | Stream MJPEG |

Ficheiros guardados em `python/data/detections/`.

## 5. CLI extra

```bash
cd python
.venv\Scripts\activate   # ou source .venv/bin/activate
python -m pigeon_detection track              # janela OpenCV (Q = sair)
python -m pigeon_detection.test_serial --transport bridge   # só faz sentido onde exista Bridge (UNO Q)
```

## 6. Afinar YOLO

Parâmetros em `python/config.yaml` (`yolo`, `tracking`, `servo`, `detection`):

- `yolo.confidence` **0.25–0.45** para aves pequenas ao longe  
- `yolo.imgsz` **960+** — mais preciso, mais lento  
- `tracking.min_area_ratio` baixo (**~0.0002**)

Para **só pombas**: treina modelo com classe `pigeon` e ajusta `yolo.model` + `target_classes`.

## 7. Estrutura relevante para dev

```
python/
  config.yaml
  pigeon_detection/
  data/detections/
web/
docs/
```

---

[Voltar ao README principal](README.md) · [Correr tudo na Arduino UNO Q](README.uno-q.md) · [Hardware e cablagem](docs/ARDUINO_HARDWARE.md)
