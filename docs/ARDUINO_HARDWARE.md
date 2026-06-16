# Hardware e Configuração no UNO Q

Este guia descreve o hardware atual: dois servos para pan/tilt e um relé que aciona o solenoide do jato de água. A detecção roda no Linux do Arduino UNO Q com YOLO; o MCU recebe comandos via Arduino Router Bridge.

## Mapa de pinos

| Função | Pino UNO Q | Observações |
| --- | --- | --- |
| Servo pan | D9 | Sinal PWM do servo horizontal. |
| Servo tilt | D10 | Sinal PWM do servo vertical. |
| Relé do solenoide | D7 | Entrada lógica do módulo de relé. |
| GND | GND comum | Necessário entre UNO Q, fonte dos servos e módulo de relé quando as entradas não forem isoladas. |

## Energia e segurança

- Alimente os servos por uma fonte externa adequada; não use o 5 V da placa para corrente de servo.
- Alimente o solenoide pela fonte recomendada para a válvula, passando pela saída do relé.
- Confirme se o módulo de relé aceita o nível lógico entregue pelo pino D7.
- Teste primeiro sem água pressurizada e com tempo de pulso baixo, por exemplo `500 ms`.
- Use diodo flyback ou módulo de relé apropriado para carga indutiva, conforme o tipo de solenoide e driver.

## Firmware do MCU

Carregue este sketch no MCU do UNO Q:

```text
arduino/servo_serial/servo_serial.ino
```

Ele registra estes métodos RPC via Arduino Router Bridge:

```python
Bridge.call("set_servo_angles", pan, tilt)
Bridge.call("detection_solenoid_pulse", ms)
Bridge.call("pigeon_ping")
```

No Linux da placa, mantenha o router ativo:

```bash
sudo systemctl start arduino-router
sudo systemctl enable arduino-router
```

## Exportar YOLO compilado

No UNO Q, modelos `.pt` rodam, mas são mais pesados. Para produção, exporte o modelo para NCNN:

```bash
cd python
source .venv/bin/activate
yolo export model=yolov8n.pt format=ncnn imgsz=320
```

Isso cria uma pasta como `yolov8n_ncnn_model/`. Depois abra o painel web em **Settings > YOLO > Modell** e informe esse nome de pasta:

```text
yolov8n_ncnn_model
```

Ao salvar, o painel escreve em `python/local_config.yaml`. O arquivo `python/config.yaml` é apenas o template usado na primeira execução. Se o pipeline já estiver rodando, pare e inicie novamente depois de trocar o modelo.

## Pulso do solenoide

O tempo do relé é configurado em **Settings > Erkennung und Wasserstrahl > Relais-/Ventilpuls-Dauer (ms)**. Esse valor vira `detection.solenoid_pulse_ms` em `python/local_config.yaml` e é enviado ao MCU como `detection_solenoid_pulse(ms)`.
