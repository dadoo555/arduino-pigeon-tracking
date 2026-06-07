# Hardware Arduino: pan/tilt, LED, protocolo serial

Este guia complementa o [README.md](../README.md) do projecto **taubeerkennung**. O PC (ou Raspberry Pi) corre o backend Python (`python -m pigeon_detection serve`), que envia comandos pela USB para o **Arduino Mega** com o sketch [`arduino/servo_serial/servo_serial.ino`](../arduino/servo_serial/servo_serial.ino).

## Material sugerido

| Item | Notas |
|------|--------|
| Arduino Mega 2560 | Dois servos + um pino para LED |
| 2× servo de hobby (ex. SG90) | Pan (horizontal) e tilt (vertical); ver alimentação abaixo |
| LED verde + resistor ~220 Ω | Simula o “jato” até montares solenóide |
| Fonte **5 V** adequada (opcional mas recomendada) | Para servos; **GND comum** com o Mega |
| Cabo USB A–B (ou compatível com o teu Mega) | Dados + alimentação do microcontrolador |

## Ligações (pinos por defeito no sketch)

Podes alterar as constantes no início de [`servo_serial.ino`](../arduino/servo_serial/servo_serial.ino).

| Função | Pino Arduino Mega |
|--------|-------------------|
| Sinal servo **pan** | **9** |
| Sinal servo **tilt** | **10** |
| **LED** verde (ânodo via resistor; cátodo a GND) | **7** |

### Servos (repetir para os dois)

| Fio servo | Ligação |
|-----------|---------|
| Sinal (amarelo/laranja/branco) | Pino digital do Mega (9 ou 10) |
| **+** (vermelho) | **5 V** do Mega só para testes leves; em uso real, **5 V de fonte externa** com capacidade de corrente |
| GND (preto/marrom) | **GND** do Mega (e da fonte externa se existir) |

**GND comum:** a fonte dos servos e o Mega devem partilhar o mesmo terra.

## LED verde: perna curta vs comprida e o resistor

- **Perna mais comprida** = **ânodo (+)** — é o lado que “recebe” a corrente vinda do pino do Arduino (através do resistor).
- **Perna mais curta** = **cátodo (−)** — liga ao **GND** do Mega.

Ligação típica com o sketch actual (**`LED_PIN` = 7**, `HIGH` acende):

1. Pino **7** do Mega → uma perna do **resistor** (220 Ω está bem para LED verde a 5 V).
2. Outra perna do resistor → **perna comprida** do LED (ânodo).
3. **Perna curta** do LED (cátodo) → **GND** do Mega.

**O resistor não tem polaridade** — as duas extremidades são iguais; só importa estar **em série** com o LED para limitar a corrente.

Se o LED acender fraco ou quente demais, usa valor um pouco maior (ex. 330 Ω ou 470 Ω).

## Carregar o firmware

1. Abre `arduino/servo_serial/servo_serial.ino` no Arduino IDE.
2. Selecciona **Arduino Mega or Mega 2560** e a porta COM/USB correcta.
3. Carrega o sketch (não precisa de bibliotecas externas além de **Servo** incluída por defeito).

## Protocolo serial (115200 baud)

Cada mensagem termina com **newline** (`\n`). Carriage return (`\r`) é ignorado.

| Linha enviada pelo PC | Comportamento no Mega |
|------------------------|------------------------|
| `pan,tilt` | Dois inteiros **0–180**. Ex.: `90,120\n` move pan para 90° e tilt para 120°. |
| `D` ou `D,ms` | Evento de deteção: **LED aceso** durante `ms` (ex. `D,500\n`). Sem vírgula usa 500 ms por defeito. O `ms` vem de `detection.led_pulse_ms` no `config.yaml` (editável na web). Só é enviado depois de `cooldown_seconds` e `servo_settle_ms` (lado PC) desde o último `pan,tilt`. |

O **cooldown** e o **assentamento do servo** (`servo_settle_ms` em `python/config.yaml`) são aplicados no **Python**; o Arduino só recebe as linhas na ordem enviada.

## Testar sem câmera / sem YOLO

```bash
cd python
python -m pigeon_detection test_serial --port COM4
```

(Ajusta `--port`: Windows `COMn`, Linux `/dev/ttyUSB0` ou `/dev/ttyACM0`.)

## Afinar no `python/config.yaml`

- **`camera.width` / `height`:** por defeito **1280×720**; o pipeline imprime o que o *driver* reporta em `GET /api/status`.
- **`tracking.max_infer_hz`:** teto de inferências YOLO por segundo (ex. `3`); `0` = sem limite. Ver [README.md](../README.md).
- **`servo.invert` / tilt / `detection.cooldown_seconds` / `detection.servo_settle_ms` / `detection.led_pulse_ms`:** ver comentários no YAML, na página **Definições** da web (`/settings`) e no [README.md](../README.md).

## Substituir o LED por um solenóide (válvula de jato)

O LED consome miliamperes; uma **bobina** puxa centenas de mA e gera picos de tensão.

1. **Nunca** ligues a bobina directamente a um pino digital do Arduino.
2. Usa um **transistor N-MOSFET** ou **módulo relé**, com **GND comum** ao Mega.
3. **Diodo de roda livre** em antiparalelo com a bobina.
4. Alimenta o solenóide conforme o datasheet. O pino do Arduino só comanda a **gate** ou a entrada do módulo.
5. O mesmo **`LED_PIN`** pode ser o sinal de **500 ms** no firmware (`LED_PULSE_MS`); ajusta a duração se a válvula não permitir energização contínua.

## Migrar tudo para Raspberry Pi

### Opção A — Manter o Arduino

1. Repo no Pi, `cd python`, `venv`, `pip install -r requirements.txt`.
2. `serial.port` → `/dev/ttyUSB0` ou `/dev/ttyACM0`.
3. Webcam USB ou Pi Camera; API + galeria web como no PC (`python -m pigeon_detection serve`, `cd web && npm run dev`).
4. O **gargalo** de FPS costuma ser a inferência YOLO no Pi, não o Arduino — as mesmas notas de `imgsz` / modelo / CPU da opção B aplicam-se à visão.

### Opção B — Sem Arduino

- **Servos:** `gpiozero` ou **PCA9685** (I2C).
- **“Jato”:** GPIO + transistor/relé com o mesmo conceito de pulso.
- **Performance (YOLO na CPU):** depende do modelo de Pi, resolução da câmara e `yolo.imgsz`. Um **Pi 4/5** com `yolov8n.pt`, `imgsz` 640 e vídeo moderado pode ser **utilizável** com alguns FPS; **1280×720 + imgsz 960** fica **pesado** só em CPU. Para uso contínuo aconselha-se: baixar `imgsz`, usar modelo **nano**, eventualmente **frame skip** (inferir 1 de cada N frames) no código, ou um acelerador (**USB Coral**, Hailo, etc.). Um **Pi Zero / 3** fica rapidamente aquém para este pipeline completo.

### Resumo

| Peça | No PC actual | No Pi (opção A) | No Pi (opção B) |
|------|----------------|------------------|-----------------|
| Visão + YOLO | PC | Pi | Pi |
| Serial → Mega | USB | USB | — |
| Servos / LED | Mega | Mega | GPIO / PCA9685 |

Para detalhes de software, vê o [README.md](../README.md).
