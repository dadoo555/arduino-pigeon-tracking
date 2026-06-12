# Taubeerkennung (Detecção de Pombas) — Arduino UNO Q

Este projeto é um sistema enxuto e de alta performance de detecção de pombas (YOLOv8) feito sob medida para rodar no **Arduino UNO Q**. Ele coordena uma câmera de alta velocidade para detecção, rastreia o alvo controlando dois servos em tempo real (pan/tilt) e aciona uma saída digital (LED / Solenoide) usando a nova **Arduino Router Bridge** (RPC MessagePack) em segundo plano.

---

## 🚀 Arquitetura Otimizada para o Arduino UNO Q (ARM Cortex-A53)

Para extrair o máximo de desempenho e fluidez do hardware embarcado, o pipeline foi totalmente otimizado eliminando travamentos clássicos de I/O e computação:

1. **Comunicação Assíncrona com o MCU**: Chamadas aos servos e LED (`mcu.send_servo`) rodam em segundo plano em uma thread dedicada. O pipeline nunca congela esperando confirmação serial da placa.
2. **Gravação Assíncrona no SD**: Gravações de imagens JPEG e metadados JSON das detecções ocorrem em uma thread de escrita separada, livrando o processamento em tempo real de gargalos de disco lento (cartão MicroSD).
3. **MJPEG Inteligente Sob Demanda**: A compressão de quadros de vídeo (MJPEG) só é acionada se houver de fato um cliente web assistindo à transmissão no navegador, economizando até 40% de CPU pura do processador Cortex-A53.
4. **Resolução Leve e Ajustada**: Câmera configurada por padrão em `640x480` com inferência YOLO em `320px` para máxima velocidade.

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

## 🧠 Super Otimização: Exportando YOLO para NCNN (Recomendado)

Modelos `.pt` puros do PyTorch são interpretados e pesados. Para acelerar em até 3x a taxa de quadros e reduzir o consumo de CPU pela metade, exporte o modelo para o formato **NCNN** otimizado para o conjunto de instruções ARM NEON do Cortex-A53:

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
