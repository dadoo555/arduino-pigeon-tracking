# Arduino UNO Q — como iniciar tudo na placa (MPU + MCU)

Este guia assume **Debian no MPU** da [Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q) (teclado + ecrã ou SSH), **webcam USB**, e o sketch deste repositório no **MCU** (STM32).

**Resumo do fluxo:** MCU com firmware (Bridge) → `arduino-router` no Linux → Python (`Bridge.call`) → YOLO + FastAPI → React (Vite).

**Dois modos de arranque:**

| Modo | Quando usar | O que acontece se fechares o SSH |
|------|----------------|----------------------------------|
| **Teste** | Depuração, ver logs no terminal, mudanças frequentes | O processo em primeiro plano **termina** (a menos que uses `tmux`/`screen`). |
| **Produção** | Placa a correr como “aparelho”, sem manter terminal aberto | Serviços **`systemd`** continuam em segundo plano; **parar** com `systemctl stop`. |

Mais detalhes técnicos, cablagem e erros comuns: [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md).

---

## 0. O que corre onde

| Onde | O quê |
|------|--------|
| **MCU** (STM32) | Sketch [`arduino/servo_serial/servo_serial.ino`](arduino/servo_serial/servo_serial.ino) — servos D9/D10, LED D7, RPC `Bridge.provide_safe` |
| **MPU** (Linux) | `python -m pigeon_detection serve`, UI web (`npm run dev` ou `vite preview`), `arduino-router` |

O **App Lab** “My Apps” **não** preenche sozinho com `git clone` — vê secção no [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md). Aqui usamos **terminal + Arduino IDE** (ou `arduino-cli`).

---

## Conectar ao Linux da placa (terminal / SSH)

O que queres é uma **sessão de shell no MPU** (Debian), não o “Monitor série” do sketch (isso é o MCU).

1. Liga a UNO Q à **mesma rede** que o PC (Wi‑Fi ou Ethernet) e anota o **IP** (lista de clientes no router, ou ecrã da placa se mostrar).
2. No PC abre **PowerShell**, **Windows Terminal** ou o terminal do **Cursor**:

```bash
ssh UTILIZADOR@IP_DA_UNO_Q
```

Substitui `UTILIZADOR` pelo user Linux da imagem (muitas vezes `arduino`; na primeira configuração da placa escolheste nome e palavra-passe).

Se a tua rede suportar **mDNS**, podes tentar (exemplo; o nome exacto depende do hostname da placa):

```bash
ssh arduino@NOME_DA_PLACA.local
```

3. Na **primeira ligação** o SSH pergunta se confias no *host key* — escreve `yes`.
4. **Sem rede:** com monitor + teclado ligados à UNO Q, abre o aplicativo **Terminal** no Debian directamente na placa.

**Nota:** o USB-C ao PC serve muitas vezes para *upload* do sketch / ADB conforme o fluxo Arduino; para **comandos Linux** (`git`, `python`, `npm`) o mais estável costuma ser **SSH pela rede** ou terminal **local** com teclado.

---

## 1. Firmware no MCU (primeira vez ou após mudanças)

1. No **PC** (recomendado para o primeiro *upload*): instala no Arduino IDE 2 o pacote de placas **Arduino Zephyr** e selecciona a placa **Arduino UNO Q** (senão aparece erro `zephyr/kernel.h` — ver doc de hardware).
2. Instala a biblioteca **Arduino_RouterBridge** (Library Manager).
3. Abre `arduino/servo_serial/servo_serial.ino` e faz **Upload** com a UNO Q ligada (USB / rede conforme o teu setup).

Confirma que o serviço **`arduino-router`** está activo no Linux da placa (vem com o sistema; necessário para `Bridge.call`).

```bash
systemctl status arduino-router
```

Se estiver inactivo e quiseres o modo Bridge:

```bash
sudo systemctl start arduino-router
sudo systemctl enable arduino-router
```

> **Não** uses `serial.transport: pyserial` em `/dev/ttyHS1` com o router ligado — o Python deste projecto usa `bridge` por defeito.

---

## 2. Código no MPU (Git clone)

No utilizador Linux da placa (ex. `arduino` ou o teu user):

```bash
cd ~
git clone https://github.com/SEU_USER/taubeerkennung.git
cd taubeerkennung
```

Autenticação GitHub: **PAT** ou **SSH** (palavra-passe da conta não serve em HTTPS).

Actualizações:

```bash
cd ~/taubeerkennung && git pull
```

---

## 3. Python (venv + dependências + Bridge)

```bash
cd ~/taubeerkennung/python
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

Instala o pacote **`arduino`** (cliente Bridge — **não** está no PyPI). **Sem isto, o comando da secção 4 (`test_serial`) falha.**

Usa a *wheel* dos [Releases do app-bricks-py](https://github.com/arduino/app-bricks-py/releases). Exemplo estável (Python 3.11–3.12 na maioria das imagens Debian da placa):

```bash
pip install "https://github.com/arduino/app-bricks-py/releases/download/release%2F0.8.0/arduino_app_bricks-0.8.0-py3-none-any.whl"
```

Se o passo seguinte falhar com `ModuleNotFoundError: No module named 'watchdog'`, instala no mesmo venv: `pip install watchdog` (também está em `requirements.txt` — faz `pip install -r requirements.txt` de novo se precisares).

Se tiveres **Python 3.13+**, vê na página de *Releases* uma versão mais recente (ex. **0.9.0**) e instala o `.whl` correspondente.

**Confirma que instalou:**

```bash
python -c "from arduino.app_utils import Bridge; print('arduino ok')"
```

*(Substitui o URL pela versão actual se precisares de dependências mais novas.)*

### «Illegal instruction» ao arrancar `python -m pigeon_detection serve`

O MPU da UNO Q usa **Cortex-A53** (ARMv8.0‑A), **sem GPU NVIDIA**. Duas causas frequentes de **SIGILL** com PyTorch:

1. **Wheel com sufixo `+cu…` (CUDA)** — instalada por engano a partir do *index* predefinido ou de outro ambiente. Não é adequada à placa; o `import torch` pode até imprimir a versão, mas a **primeira inferência** do YOLO (thread do *pipeline*) rebenta com *Illegal instruction*.
2. **Wheel CPU `aarch64` demasiado recente** — binários com instruções **ARMv8.1 (LSE)** que o A53 não suporta (vê [PyTorch #174344](https://github.com/pytorch/pytorch/issues/174344)).

**Ver a variante instalada:**

```bash
source .venv/bin/activate
python -c "import torch; print(torch.__version__)"
```

Se aparecer **`+cu`** (ex. `2.12.0+cu130`), **remove e reinstala só CPU** a partir do *index* oficial CPU (nunca mistures com o *default* PyPI só para `torch`):

```bash
pip uninstall -y torch torchvision
pip install "torch==2.8.0" "torchvision==0.23.0" --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

Se o segundo comando (`import torch`) **já** rebentar, ou após CPU ainda houver SIGILL, experimenta outro par **2.6.x** / **torchvision** correspondente no mesmo *index* `cpu`, ou *wheel* comunitária para **armv8‑a** sem LSE.

**Sanidade antes de `serve`:**

```bash
python -c "import numpy, cv2; print('numpy+opencv ok')"
python -c "import torch; print('torch', torch.__version__)"
python -c "from ultralytics import YOLO; YOLO('yolov8n.pt'); print('yolo load ok')"
```

A versão impressa deve ser **CPU** (sem `+cu`). Só então `python -m pigeon_detection serve`.

### Configuração `config.yaml`

Garante pelo menos:

```yaml
serial:
  transport: bridge
  port: /dev/ttyHS1   # ignorado no modo bridge; deixa o valor por defeito
  baud_rate: 115200
camera:
  device: null       # opcional: caminho V4L2 real, p.ex. /dev/video1 (vê secção «Câmera» abaixo)
  index: 0           # usado se device estiver vazio
```

### Câmera: «Not a video capture device» / índice 0 falha

Muitas webcams USB criam **vários** nós `/dev/videoN`: o **primeiro** pode ser só metadados ou controlo, **não** captura. O OpenCV com `index: 0` abre `/dev/video0` e falha com a mensagem que vês.

#### Só aparecem «Qualcomm Venus» (encoder / decoder)?

Se `v4l2-ctl --list-devices` mostra **apenas** linhas como *Qualcomm Venus video decoder* e *… encoder* em `/dev/video0` / `/dev/video1`, isso são **interfaces do codec de hardware da SoC**, **não** uma webcam UVC. **Não** configures `camera.device` para esses nós: o pipeline não tem de onde capturar até existir uma entrada UVC (ou outro dispositivo de *video capture* real) na lista. Um aviso do OpenCV do tipo «can't be used to capture by name» ao usar `video1` também podia aparecer ao abrir o caminho em texto com o backend V4L2 — o código do projecto passa a abrir `/dev/videoN` pelo **índice numérico** `N` em Linux para evitar isso; mesmo assim, Venus **não** substitui uma webcam. Se só vês Venus, o problema continua a ser **a câmara física ainda não exposta como captura V4L2** (ou outra pilha, p.ex. *libcamera*, consoante a imagem Debian da placa).

Passos úteis na UNO Q (SSH):

```bash
lsusb
dmesg | tail -80
ls -l /dev/video*
```

- Com **webcam USB**: em `lsusb` deves ver algo como *UVC Camera*, *Logitech*, etc.; ao ligar, `dmesg` costuma mencionar `uvcvideo` e novos `/dev/video*`.
- Se **nada** de câmera UVC aparece: cabo/porta USB, alimentação, ou imagem/kernel sem driver para esse sensor — consulta a documentação da placa para câmera **MIPI / CSI** (pode não ser `/dev/video` simples como num PC).

#### UNO Q: VIN, `usb_vbus: disabling` e `lsusb` só com *root hubs*

Com **alimentação por VIN**, o **USB-C da placa não fornece 5 V** aos periféricos (mensagem típica `usb_vbus: disabling` no `dmesg`). Um **hub com fonte própria** resolve a alimentação da **webcam** e das portas *downstream*, mas o **uplink USB-C (dados)** para a UNO Q ainda precisa do controlador em modo **host**; sem isso, `lsusb` fica só com *root hubs*.

**Receita comum (ex.: robótica com 12 V no VIN):** manténs a placa no **VIN**; ligas um **hub USB-C com *Power Delivery* pass-through** — o cabo integrado do hub vai ao USB-C da UNO Q, um **carregador PD** entra na porta **PD IN** do hub, e a **webcam** (ou outro USB) fica nas portas *downstream* do hub. Assim tens **dados** para a SoC e **5 V** para os dispositivos sem depender do VBUS que a placa não fornece com VIN.

1. Montar *debugfs* (se ainda não existir): `sudo mount -t debugfs none /sys/kernel/debug`
2. Forçar *host*: `sudo sh -c 'echo host > /sys/kernel/debug/usb/4e00000.usb/mode'`
3. Confirmar: `sudo cat /sys/kernel/debug/usb/4e00000.usb/mode` → deve mostrar `host`.
4. **Ciclo físico**: desliga o **USB-C** entre a placa e o hub, espera uns segundos, volta a ligar; noutro terminal `sudo dmesg -w` — deves ver tentativas de enumeração; depois `lsusb` / `lsusb -t`.
5. **Arranque sem nada no USB-C** costuma ser mais fiável: arranca sem cabo, corre o passo 2 (ou um serviço `systemd` no arranque), **só depois** liga o hub (**USB-C ↔ USB-C** no *uplink*). Vê [Connecting USB Camera to Uno Q](https://forum.arduino.cc/t/connecting-usb-camera-to-uno-q/1412062) e [Webcam present but not detected](https://forum.arduino.cc/t/webcam-present-but-not-detected/1430972); para automatizar o `echo host`, [arduino-uno-q-usb-fix](https://github.com/Psalmustrack/arduino-uno-q-usb-fix). Actualiza a imagem Debian com a ferramenta oficial da Arduino se o comportamento persistir.

Só depois de existir uma entrada **com o nome do fabricante da câmera** (webcam) em `v4l2-ctl --list-devices` faz sentido definir `camera.device` para o `/dev/videoN` dessa entrada.

Na placa (SSH), lista completa:

```bash
v4l2-ctl --list-devices
```

Procura a tua câmera (nome do dispositivo) e experimenta o nó marcado como captura (por vezes `…: /dev/video1` ou `video2`). No `python/config.yaml` define:

```yaml
camera:
  device: "/dev/video1"
  index: 0
```

Reinicia o pipeline (ou o serviço `systemd`). A partir deste repositório, `device` tem prioridade sobre `index` quando está preenchido.

Edita com `nano python/config.yaml` ou pela UI web depois de o servidor estar de pé.

#### Desempenho: `/live` (MJPEG) só actualiza a cada muitos segundos

O *pipeline* corre **YOLO** no mesmo ciclo que gera o JPEG do *stream*. Num **Cortex-A53** uma única inferência em frame grande (`camera.width` × `height`, `yolo.imgsz` alto) pode levar **vários segundos** — durante esse tempo o MJPEG **não** muda.

1. **`server.mjpeg_preview_max_width`** (ex. `640`): antes de cada inferência **throttled** (`tracking.max_infer_hz` > 0), o servidor envia um JPEG **redimensionado** para o *buffer* do `/api/stream/mjpeg`, para a pré-visualização acompanhar a câmara; depois da inferência volta a enviar o frame completo com *overlay*. Com `max_infer_hz: 0` (inferir **todos** os frames) esta pré-visualização fica **desligada** para não duplicar `imencode` em cada frame.
2. **`yolo.imgsz`**: valores como **320** ou **416** reduzem muito o custo da rede em CPU; **960** é pesado na UNO Q.
3. **`camera.width` / `height`**: **640×480** (ou similar) alivia captura + pré-processamento.
4. **`tracking.max_infer_hz`**: já limita quantas inferências por segundo; não acelera cada uma, mas evita fila constante a 100% CPU.

---

## 4. Teste rápido MCU ↔ Python

**Pré-requisito:** secção 3 completa — em especial o `pip install ...arduino_app_bricks...whl` e o `python -c "from arduino.app_utils import Bridge..."` a imprimir `arduino ok`.

Com o sketch já na placa e `arduino-router` a correr:

```bash
cd ~/taubeerkennung/python
source .venv/bin/activate
python -m pigeon_detection.test_serial --transport bridge
```

Deves ver movimento de servos / impulsos de LED. Se falhar com erro de `Bridge` ou `pigeon_ping`, vê [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md) (router, sketch actualizado).

---

## 5. Modo **teste** — API + web em primeiro plano (terminais)

Usa isto para **desenvolver ou inspeccionar logs**. Ao fechares a sessão SSH ou o terminal, o processo em primeiro plano **para** (comportamento normal do shell).

**Terminal 1 — API + pipeline**

```bash
cd ~/taubeerkennung/python
source .venv/bin/activate
python -m pigeon_detection serve --host 0.0.0.0
```

Porta por defeito **8000** (configurável em `config.yaml` → `server`).

**Terminal 2 — interface web (Vite *dev*)**

```bash
cd ~/taubeerkennung/web
npm install
npm run dev
```

O Vite está configurado para escutar em **todas as interfaces** (LAN), como `npm run dev -- --host 0.0.0.0` — vê `web/vite.config.ts` (`server.host`). Porta por defeito **5173**.

### Abrir noutro dispositivo

- Substitui `localhost` pelo **IP da UNO Q** na Wi‑Fi (ex. `http://192.168.1.50:5173/live`).

---

## 6. Modo **produção** — `systemd` (start / stop sem terminal)

Para a API e a UI **continuarem** depois de fechares o SSH e, se quiseres, **subirem ao boot**, usa unidades `systemd`.

- **Guia completo** (copiar unidades, `enable`, `stop`, *linger*, portas): [docs/systemd/README.md](docs/systemd/README.md).
- **Resumo de comandos** (unidades **user**, nomes como no guia):

```bash
systemctl --user start pigeon-detection-api.service
systemctl --user start pigeon-detection-web.service

systemctl --user stop pigeon-detection-web.service
systemctl --user stop pigeon-detection-api.service

systemctl --user status pigeon-detection-api.service
```

Em produção a UI de exemplo corre com **`vite preview`** na porta **4173** (requer `npm run build` na pasta `web/` — vê o guia `systemd`).

---

## 7. Checklists de arranque

### Modo teste

1. Alimentação / hub USB com webcam.  
2. **MCU**: sketch carregado (passo 1).  
3. **`arduino-router`**: activo (`systemctl status`).  
4. **`git pull`** (se já tinhas clone).  
5. **`source .venv`** + **`pip install`** se mudaste dependências.  
6. **`python -m pigeon_detection serve --host 0.0.0.0`** (terminal 1).  
7. **`npm run dev`** na pasta `web/` (terminal 2; exposto na LAN via `vite.config.ts`).

### Modo produção

1. Mesmos pontos 1–5 (com venv e *wheel* prontos).  
2. **`npm install`** e **`npm run build`** em `web/` quando mudares o front-end.  
3. Unidades `systemd` instaladas e **`systemctl --user enable --now`** (ou equivalente *system*).  
4. Se quiseres serviços **user** ao boot sem login: `sudo loginctl enable-linger …` (detalhe em [docs/systemd/README.md](docs/systemd/README.md)).

---

## 8. Onde está o quê

| Documento | Conteúdo |
|-----------|----------|
| [README.md](README.md) | Índice do monorepo |
| [README.dev.md](README.dev.md) | Desenvolvimento no PC |
| **Este ficheiro** | Arranque na UNO Q (teste vs produção) |
| [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md) | Cablagem, Bridge, erros `zephyr`, App Lab |
| [docs/systemd/README.md](docs/systemd/README.md) | Unidades `systemd`, *linger*, portas 8000 / 4173 |

---

[Voltar ao README principal](README.md) · [Desenvolvimento no PC](README.dev.md)
