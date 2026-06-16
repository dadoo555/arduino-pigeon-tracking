# Taubeerkennung (Detecção de Pombas) — Arduino UNO Q

Este projeto é um sistema enxuto de detecção de pombas feito sob medida para rodar no **Arduino UNO Q**. Ele usa YOLO para detectar a ave, controla dois servos em tempo real (pan/tilt) e aciona um **relé para o solenoide** usando **Arduino Router Bridge** (RPC MessagePack) em segundo plano.

---

## 🚀 Arquitetura para o Arduino UNO Q (ARM Cortex-A53)

Para manter o loop de câmera, inferência e controle responsivo no hardware embarcado, o pipeline evita travamentos clássicos de I/O e computação:

1. **YOLO local/compilado**: o backend de detecção é Ultralytics YOLO. No UNO Q, prefira um modelo exportado/compilado, como `yolov8n_ncnn_model`.
2. **Comunicação assíncrona com o MCU**: chamadas aos servos e ao relé do solenoide rodam em segundo plano em uma thread dedicada. O pipeline não fica preso esperando confirmação da placa.
3. **Gravação Assíncrona no SD**: Gravações de imagens JPEG e metadados JSON das detecções ocorrem em uma thread de escrita separada, livrando o processamento em tempo real de gargalos de disco lento (cartão MicroSD).
4. **MJPEG sob demanda**: o `/api/stream/mjpeg` só é consumido quando há cliente web assistindo à transmissão.
5. **Configuração pelo painel**: a tela **Settings** grava em `python/local_config.yaml`. O arquivo `python/config.yaml` é o template inicial.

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
  Abra **Settings** no painel web e altere `camera.device` para o dispositivo correto (ex: `"/dev/video2"`). Essa alteração é salva em `python/local_config.yaml`.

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

## 🧠 YOLO: Exportando para NCNN

Modelos `.pt` puros do PyTorch são pesados para o UNO Q. Para reduzir uso de CPU e melhorar a taxa de quadros, exporte o modelo para **NCNN**, otimizado para ARM:

1. Na placa, execute:
  ```bash
   yolo export model=yolov8n.pt format=ncnn imgsz=320
  ```
2. Isso criará uma pasta chamada `yolov8n_ncnn_model/`.
3. Copie essa pasta para o diretório `python/` se ela tiver sido criada em outro local.
4. Abra o painel web em **Settings > YOLO > Modell** e coloque:
  ```yaml
   yolov8n_ncnn_model
  ```
5. Salve. O Settings grava a alteração em `python/local_config.yaml`. Se o pipeline já estiver rodando, pare e inicie novamente caso o modelo carregado não seja trocado automaticamente.

---

## 🏃 Como Iniciar o Projeto

### 1. Firmware do MCU (Arduino UNO Q)

- Abra o Arduino IDE no PC e configure a placa para **Arduino UNO Q** (core Zephyr).
- Certifique-se de instalar a biblioteca **Arduino_RouterBridge**.
- Faça o upload do arquivo `arduino/servo_serial/servo_serial.ino` para o MCU da placa.
- O sketch expõe `set_servo_angles`, `detection_solenoid_pulse` e `pigeon_ping` via Bridge. O relé do solenoide usa o pino D7.
- Certifique-se de que o serviço `arduino-router` está ativo no Linux da placa:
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

Na primeira execução, se `python/local_config.yaml` ainda não existir, ele é criado a partir de `python/config.yaml`. Depois disso, altere câmera, modelo YOLO, servos e pulso do relé pelo painel **Settings**.

### 3. Frontend (Painel React Web)

No seu computador ou na placa:

```bash
cd web
npm install
npm run dev
```

---

## 📋 Endpoints Principais da API (FastAPI)

- `GET /api/status`: Estado completo do pipeline e conexões.
- `POST /api/pipeline/start` / `stop`: Gerencia o rastreamento em tempo real.
- `GET /api/stream/mjpeg`: Canal de transmissão de vídeo ao vivo (MJPEG).
- `GET /api/detections`: Lista todas as imagens salvas das detecções feitas.

