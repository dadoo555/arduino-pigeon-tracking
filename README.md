# Detecção de aves (YOLO) + pan com servo no Arduino Mega

Pipeline: **webcam no PC → Python (OpenCV + Ultralytics YOLO) → porta serial USB → Arduino Mega → servo**.

O modelo padrão (`yolov8n.pt`, dataset COCO) expõe a classe genérica **`bird`**, não **“pomba”** como categoria separada. Afinas a **sensibilidade** em `src/config.yaml` (limiar de confiança, IoU, tamanho da caixa). Para **só pombas**, precisas de um **modelo treinado** com essa classe (ver secção abaixo).

## Sensibilidade (`src/config.yaml`)

| Parâmetro | Secção | Efeito prático |
|-----------|--------|----------------|
| `yolo.confidence` | `yolo` | **Muito alto (ex. 0.7–0.9)** corta quase tudo que é **pequeno ou ao longe** (scores baixos). Para isso usa **0.25–0.45** e sobe só se houver falsos positivos. |
| `yolo.imgsz` | `yolo` | Tamanho da inferência (ex. **960** ou **1280**). **Maior** = melhor em objectos **minúsculos**, mais lento. |
| `yolo.augment` | `yolo` | `true` = augmentação no teste (TTA), um pouco melhor em casos difíceis, **~2× mais lento**. |
| `yolo.iou` | `yolo` | Limiar NMS para caixas sobrepostas; valores mais **baixos** fundem mais duplicados. |
| `yolo.max_det` | `yolo` | Teto de deteções brutas por frame (podes subir se houver muitas aves pequenas). |
| `tracking.min_area_ratio` | `tracking` | **Demasiado alto** remove aves **pequenas no quadro**. Desce (ex. `0.0002`–`0.0005`) se estiveres a perder alvos ao longe. |
| `tracking.max_area_ratio` | `tracking` | Se **> 0** (ex. `0.9`), ignora caixas gigantes (útil contra artefactos quase a ecrã inteiro). `0` = desligado. |
| `servo.deadband_degrees` / `ema_alpha` | `servo` | Afetam **só o movimento** do servo (tremor / suavidade), não a deteção. |

Ajusta sobretudo **`confidence`**, **`imgsz`** e **`min_area_ratio`** até o comportamento na tua cena ficar estável.

### Objectos pequenos ou ao longe

1. **Baixa `yolo.confidence`** (ex. `0.3`); evita valores altos tipo `0.8` se queres ver aves pequenas.
2. **Sobe `yolo.imgsz`** para `960` ou `1280` (se o PC aguentar).
3. **Baixa `tracking.min_area_ratio`** para não descartar caixas minúsculas.
4. Opcional: `yolo.augment: true` se ainda faltar recall e o FPS não for crítico.
5. Modelo maior (`yolov8s.pt` / `m.pt`) costuma ajudar em deteção fina, com mais custo.

## Só pombas (não “qualquer ave”)

Com **COCO + `yolov8n.pt`** não há classe `pigeon`. O que podes fazer:

1. **Dataset próprio** (fotos/vídeo de pombas na tua varanda, Roboflow, etc.), rotular como uma classe (ex. `pigeon`).
2. **Treinar** com Ultralytics (`yolo detect train ...`) ou export do Roboflow.
3. No `config.yaml`, apontar o peso resultante e o nome da classe **exactamente** como no treino, por exemplo:

```yaml
yolo:
  model: "runs/detect/train/weights/best.pt"   # caminho para o teu .pt
  confidence: 0.45
  target_classes:
    - "pigeon"
```

Sem modelo dedicado, **`bird`** continua a ser o melhor substituto genérico no pré-treinado COCO.

## Requisitos

- Python 3.10+ recomendado
- Arduino Mega com sketch em `arduino/servo_serial/servo_serial.ino`
- Servo no pino **9** (alterável no `.ino` em `SERVO_PIN`)
- Cabo USB entre PC e Mega

### Ligação dos fios (preto, vermelho, amarelo)

Na maior parte dos servos de hobby (ex. SG90), a convenção é:

| Fio | Função | Liga no Arduino Mega |
|-----|--------|----------------------|
| **Vermelho** | Alimentação **+** (típico **5 V** ou o que o servo pedir no datasheet) | **5 V** do Mega *só* para servos muito pequenos e testes; com servo maior usa **fonte 5 V externa** ao **+** do servo |
| **Preto** | **GND** (terra) | **GND** (qualquer pin `GND` do Mega) — **obrigatório** GND comum se usares fonte externa |
| **Amarelo** (ou laranja/branco) | **Sinal** PWM | Pino digital **9** (é o `SERVO_PIN` no sketch [`servo_serial.ino`](arduino/servo_serial/servo_serial.ino); podes mudar no `.ino` se ligares a outro pino) |

Ordem física no conector do servo costuma ser: **sinal – + – GND** ou **GND – + – sinal** — confirma no **datasheet** ou gravação na carcaça do servo; **nunca** ligues o vermelho ao pino de sinal.

### Alimentação do servo

Servos médios ou grandes podem puxar picos de corrente que reiniciam o Mega se alimentados só pelo USB. Use **fonte 5 V adequada** para o servo e **GND comum** entre fonte, Mega e servo. O fio de sinal do servo vai ao pino definido no sketch.

## Instalação (Windows / Linux)

```bash
cd c:\projects\taubeerkennung
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Se o `pip install` falhar com rede (ex.: `ConnectionResetError` / WinError 10054)

Isto significa que a **ligação ao servidor de pacotes (PyPI) foi cortada** a meio do download — firewall, proxy, Wi‑Fi instável ou o servidor remoto a fechar a sessão. Não é um erro do código deste repositório.

1. **Repetir** (muitas vezes basta): `pip install -r requirements.txt`
2. **Aumentar o tempo de espera** e desativar downloads em paralelo (às vezes ajuda em redes lentas):

   ```bash
   pip install -r requirements.txt --default-timeout=120 --retries 10 --no-cache-dir
   ```

3. **Outra rede** (telefone em hotspot, outro Wi‑Fi) ou desligar **VPN** temporariamente.
4. **Antivírus / inspeção TLS**: em ambientes corporativos, o proxy pode cortar downloads grandes (ex. `torch`); peça exceção para `pypi.org` e `files.pythonhosted.org` ou use um **mirror** interno, se existir.
5. **Versão do Python:** estás em **Python 3.14**; o ecossistema (sobretudo **PyTorch** puxado pelo `ultralytics`) pode ainda ter suporte limitado. Se após resolver a rede a instalação falhar por falta de *wheels*, usa um venv com **Python 3.11 ou 3.12** (recomendado para este projeto).

Edite `src/config.yaml`: **`serial.port`** (no Windows algo como `COM3`; no Linux `/dev/ttyUSB0` ou `/dev/ttyACM0`), limites do servo (`servo.min_angle` / `max_angle`), câmera (`camera.index`).

## Carregar o firmware

1. Abra `arduino/servo_serial/servo_serial.ino` no Arduino IDE.
2. Selecione placa **Arduino Mega** e a porta COM correta.
3. Carregue o sketch.

**Protocolo serial:** uma linha por comando, só o número inteiro do ângulo **0–180** e quebra de linha, por exemplo `90\n` (115200 baud).

## Testar a serial (sem câmera)

Com o Mega ligado e o sketch carregado:

```bash
python -m src.test_serial --port COM3
```

(Ajuste `--port` conforme o Gerenciador de Dispositivos no Windows.)

## Só visão (sem Arduino)

```bash
python -m src.yolo_preview
```

Tecla **Q** para sair.

## Rastreamento + servo

```bash
python -m src.track_servo
```

Para testar detecção sem abrir a porta serial:

```bash
python -m src.track_servo --no-serial
```

O script escolhe a **maior** detecção válida entre as classes em `yolo.target_classes`, mapeia o **centro horizontal** da caixa para o intervalo `servo.min_angle`–`max_angle`, aplica **EMA** (`servo.ema_alpha`) e **deadband** (`servo.deadband_degrees`) antes de enviar ao Mega.

## Migrar para Raspberry Pi

1. Copie o repositório para o Pi, crie o venv e `pip install -r requirements.txt` (no ARM pode demorar; considere `yolov8n.pt` ou modelo menor).
2. **Câmera:** troque a captura por Pi Camera (`picamera2` + conversão para `numpy`/`cv2`) ou use webcam USB; o restante do pipeline permanece igual.
3. **Serial:** mantenha o Mega em USB no Pi e ajuste `serial.port` para `/dev/ttyUSB0` (ou o dispositivo real).
4. **Sem Arduino:** opcionalmente comande o servo por GPIO no Pi (`gpiozero`) ou PCA9685 — substitua apenas a camada de escrita (`ser.write`) por PWM; a lógica de ângulo continua a mesma.

## Estrutura

- `arduino/servo_serial/` — firmware Mega
- `src/config.yaml` — parâmetros
- `src/settings.py` — leitura do YAML
- `src/test_serial.py` — teste de ângulos
- `src/yolo_args.py` — argumentos do `model.predict()` a partir do YAML
- `src/yolo_preview.py` — só detecção + overlay
- `src/track_servo.py` — detecção + serial para o servo
