# Taubeerkennung (Detecção de Pombas) — Arduino UNO Q

Este projeto é um sistema enxuto e de alta performance de detecção de pombas feito sob medida para rodar no **Arduino UNO Q**. Ele coordena uma câmera de alta velocidade para detecção, rastreia o alvo controlando dois servos em tempo real (pan/tilt) e aciona uma saída digital (LED / Solenoide) usando a nova **Arduino Router Bridge** (RPC MessagePack) em segundo plano.

---

## 🚀 Arquitetura Otimizada para o Arduino UNO Q (ARM Cortex-A53)

Para extrair o máximo de desempenho e fluidez do hardware embarcado, o pipeline foi totalmente otimizado eliminando travamentos clássicos de I/O e computação:

1. **Backend Arduino App Bricks por padrão**: `tracking.backend: app_bricks` usa o mesmo caminho do Arduino Lab (`VideoObjectDetection`) para detecção, aproveitando o runner otimizado que já entrega vídeo e inferência com baixa latência no UNO Q.
2. **Comunicação Assíncrona com o MCU**: Chamadas aos servos e LED (`mcu.send_servo`) rodam em segundo plano em uma thread dedicada. O pipeline nunca congela esperando confirmação serial da placa.
3. **Gravação Assíncrona no SD**: Gravações de imagens JPEG e metadados JSON das detecções ocorrem em uma thread de escrita separada, livrando o processamento em tempo real de gargalos de disco lento (cartão MicroSD).
4. **MJPEG Sob Demanda**: O `/api/stream/mjpeg` só é consumido quando há cliente web assistindo à transmissão. No backend App Bricks, os frames vêm do `camera_preview` do runner.
5. **Fallback YOLO local**: `tracking.backend: yolo` mantém o pipeline Ultralytics/PyTorch para desenvolvimento ou comparação, mas não é o caminho mais leve no UNO Q.

Para o caminho mais estável com o runner do Arduino App Lab, veja `docs/APP_LAB_SERVO_CONTROL.md`. O app versionado fica em `app_lab/pigeon_servo_app/`, com deploy por linha de comando em `scripts/deploy_app_lab.ps1` e `scripts/deploy_app_lab.sh`.

---

## 🛠️ Configurando a Câmera USB no Arduino UNO Q

Em algumas placas ou sistemas, as câmeras USB podem criar vários nós V4L2. A webcam por padrão foi mapeada para `/dev/video2`.

Se você receber erros de câmera, siga estes passos diretamente na placa via SSH:

1. **Listar dispositivos de vídeo**:
   ```bash
   v4l2-ctl --list-devices
   ```
   *Identifique o nó numérico associado à sua webcam USB real (evite os nós chamados "Qualcomm Venus", que são codecs de hardware do SoC).*

2. **Verificar novos dispositivos USB (se necessário)**:
   ```bash
   dmesg | tail -n 50
   lsusb
   ```

3. **Configurar o caminho**:
   Edite o arquivo `python/config.yaml` e altere a chave `camera.device` com o caminho correto do seu dispositivo de captura (ex: `"/dev/video2"`).

---

## ⚡ Solucionando o Erro "Illegal Instruction" (SIGILL) do PyTorch

Se ao iniciar o servidor você receber a mensagem `Illegal Instruction` ou `SIGILL`, significa que uma biblioteca PyTorch/Torchvision incorreta (ex: compilada com instruções CUDA de desktop ou ARMv8.1 LSE que a CPU da UNO Q não suporta) foi instalada.

Para resolver, ative o ambiente virtual e force a reinstalação de compilações exclusivas para CPU:

```bash
cd python
source .venv/bin/activate
pip uninstall -y torch torchvision
pip install "torch==2.1.2" "torchvision==0.16.2" --index-url https://download.pytorch.org/whl/cpu --no-cache-dir
```

---

## 🧠 Fallback YOLO: Exportando para NCNN

Esta seção só se aplica quando `python/config.yaml` estiver com `tracking.backend: yolo`. Modelos `.pt` puros do PyTorch são interpretados e pesados. Para acelerar em até 3x a taxa de quadros e reduzir o consumo de CPU pela metade, exporte o modelo para o formato **NCNN** otimizado para o conjunto de instruções ARM NEON do Cortex-A53:

1. Na placa, execute:
   ```bash
   yolo export model=yolov8n.pt format=ncnn imgsz=320
   ```
2. Isso criará uma pasta chamada `yolov8n_ncnn_model/`.
3. Altere o arquivo `python/config.yaml` de:
   ```yaml
   yolo:
     model: yolov8n.pt
   ```
   Para:
   ```yaml
   yolo:
     model: yolov8n_ncnn_model
   ```

---

## 🏃 Como Iniciar o Projeto

### 1. Firmware do MCU (Arduino UNO Q)
* Abra o Arduino IDE no PC e configure a placa para **Arduino UNO Q** (core Zephyr).
* Certifique-se de instalar a biblioteca **Arduino_RouterBridge**.
* Faça o upload do arquivo `arduino/servo_serial/servo_serial.ino` para o MCU da placa.
* Certifique-se de que o serviço `arduino-router` está ativo no Linux da placa:
  ```bash
  sudo systemctl start arduino-router
  sudo systemctl enable arduino-router
  ```

### 2. Backend (Servidor Python)
No Linux do MPU (Debian):
```bash
cd python
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pigeon_detection serve --host 0.0.0.0
```

Para usar o backend padrão `app_bricks`, instale também o Arduino App Bricks no ambiente virtual da placa. Use a versão `0.9.0` ou mais nova, porque o projeto usa `VideoObjectDetection(camera_preview=True)`. Se você já estava usando uma versão release candidate mais nova, mantenha-a com `--pre`:

```bash
pip install --upgrade --pre arduino-app-bricks
pip install -r requirements.txt
```

O backend `app_bricks` também precisa que o runner de IA do Arduino App Bricks esteja provisionado e acessível. Quando executado pelo Arduino App Lab, o nome Docker `ei-video-obj-detection-runner` é resolvido automaticamente. Se você rodar este FastAPI diretamente no venv, precisa iniciar o runner separadamente e garantir acesso às portas `4912` e `5050`; nesse caso, configure `tracking.app_bricks_host` para o host do runner, por exemplo `127.0.0.1`.

### 3. Frontend (Painel React Web)
No seu computador ou na placa:
```bash
cd web
npm install
npm run dev
```

---

## 📋 Endpoints Principais da API (FastAPI)

* `GET /api/status`: Estado completo do pipeline e conexões.
* `POST /api/pipeline/start` / `stop`: Gerencia o rastreamento em tempo real.
* `GET /api/stream/mjpeg`: Canal de transmissão de vídeo ao vivo (MJPEG).
* `GET /api/detections`: Lista todas as imagens salvas das detecções feitas.
