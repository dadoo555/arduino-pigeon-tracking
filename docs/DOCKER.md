# Docker e este projecto

## Vale a pena?

**Sim, para alguns cenários** — sobretudo **reprodutibilidade** (“funciona na minha máquina” → mesma imagem em qualquer host Linux com Docker) e **um comando** para subir API + interface (`docker compose up`).

**Não é mágica:**

| Tópico | Notas |
|--------|--------|
| **MCU / sketch** | Continua fora do container: *upload* com Arduino IDE / `arduino-cli` para o STM32. |
| **Router Bridge (UNO Q)** | O Python precisa de ver o *socket* `arduino-router` no **host** — monta-se no container (ver `docker-compose.yml`). |
| **Webcam** | Em Linux costuma ser `--device /dev/video0` (ou equivalente no Compose). No **Docker Desktop (Windows)** passar a câmara USB para o container é **incómodo ou limitado**; muita gente corre o **API no Linux da UNO Q** ou no WSL2 com dispositivo exposto. |
| **Tamanho da imagem** | YOLO + PyTorch + OpenCV → imagens **grandes** (vários GB possíveis na primeira construção). |
| **RAM (UNO Q 4 GB)** | Docker + modelo + stream pode apertar; monitoriza com `docker stats`. |

Conclusão: **Docker ajuda muito** em servidor Linux / UNO Q com Git + `compose`, desde que configures **volumes** para `config.yaml`, `data/`, *socket* do router e **dispositivo de vídeo** quando precisares.

## Uso rápido

Na raiz do repositório:

```bash
docker compose build
docker compose up
```

- API: `http://localhost:8000`
- UI (nginx + build estático): `http://localhost:8080`

Edita `python/config.yaml` no host (está montado no container); reinicia o serviço `api` para aplicar tudo o que não for recarregável pela API.

## Pacote `arduino` (Bridge) dentro da imagem

Por defeito a imagem **não** instala a *wheel* `arduino` (não está no PyPI). Na UNO Q podes construir com *build-arg* (URL da release [app-bricks-py](https://github.com/arduino/app-bricks-py/releases)):

```bash
docker compose build --build-arg ARDUINO_BRICKS_WHEEL="https://github.com/arduino/app-bricks-py/releases/download/release%2F0.8.0/arduino_app_bricks-0.8.0-py3-none-any.whl" api
```

## Git continua a ser a base

Docker **empacota** o que já tens no Git; o fluxo típico continua a ser `git clone` / `git pull` na máquina ou na UNO Q, e **aí** `docker compose build && docker compose up`. Não substitui o repositório — complementa-o.

Para colocar o projecto na placa sem copiar ficheiro a ficheiro, vê também [ARDUINO_HARDWARE.md](ARDUINO_HARDWARE.md) (secção sobre Git / `scp` / `rsync`).
