# Arduino App Lab com Servos

Este guia descreve a opção recomendada quando o objetivo é usar a detecção rápida que já funciona no Arduino App Lab e adicionar o controle dos dois servos mais o pulso do solenoide/LED.

## Resumo

O `VideoObjectDetection` do Arduino App Bricks não é apenas uma biblioteca Python. Ele depende de um runner de IA provisionado pelo Arduino App Lab, normalmente acessível pelo nome Docker `ei-video-obj-detection-runner`. Por isso, quando rodamos o nosso FastAPI diretamente no venv, esse nome pode não existir e aparece o erro:

```text
App Bricks runner host 'ei-video-obj-detection-runner' could not be resolved
```

A forma mais estável é:

1. manter o código fonte versionado neste repositório;
2. criar/editar o app no Arduino App Lab;
3. colar ou sincronizar o `main.py` abaixo no app;
4. deixar o Arduino App Lab provisionar o runner, câmera, webserver e stream;
5. usar `Bridge.call(...)` para comandar o firmware do MCU já existente em `arduino/servo_serial/servo_serial.ino`.

Em outras palavras: o repositório pode documentar e versionar o código, mas a execução desta opção deve acontecer pelo Arduino App Lab, não pelo servidor FastAPI direto.

## Pré-requisitos

No MCU da UNO Q, carregue o firmware:

```text
arduino/servo_serial/servo_serial.ino
```

Esse sketch registra os métodos esperados pelo Python:

```python
Bridge.call("set_servo_angles", pan, tilt)
Bridge.call("detection_led_pulse", ms)
Bridge.call("pigeon_ping")
```

Também confirme:

- `arduino-router` ativo no Linux da UNO Q;
- câmera conectada diretamente à UNO Q via hub USB-C/PD correto;
- exemplo de `VideoObjectDetection` do Arduino Lab funcionando antes de adicionar os servos;
- alimentação externa para os servos com GND comum com a UNO Q.

## Código do App Lab

O código do app agora fica versionado no repositório:

```text
app_lab/pigeon_servo_app/main.py
```

Esse arquivo é a fonte de verdade para o Arduino App Lab. Edite no Cursor, faça commit/push no GitHub e depois sincronize o arquivo para o app na UNO Q.

A pasta também tem um README curto:

```text
app_lab/pigeon_servo_app/README.md
```

Use o Arduino App Lab para criar o app com o brick de detecção de objetos por vídeo. Depois substitua o `main.py` do app pelo arquivo versionado acima.

## Versionando com GitHub

O fluxo recomendado é:

1. editar `app_lab/pigeon_servo_app/main.py` no repositório;
2. testar no Arduino App Lab;
3. copiar qualquer ajuste feito no App Lab de volta para o repositório;
4. fazer commit e push;
5. usar o GitHub como fonte de verdade.

Exemplo:

```bash
git add app_lab/pigeon_servo_app/main.py docs/APP_LAB_SERVO_CONTROL.md
git commit -m "Update App Lab servo control"
git push
```

Evite deixar mudanças somente dentro do Arduino App Lab. O App Lab é o runtime; o repositório é a fonte versionada.

## Deploy por linha de comando

O repositório inclui scripts para copiar o `main.py` para a UNO Q via SSH/SCP.

Você precisa descobrir uma vez qual é o diretório remoto do app criado pelo Arduino App Lab. Esse caminho pode variar conforme a versão/instalação, então os scripts recebem o diretório como parâmetro.

### PowerShell no Windows

```powershell
.\scripts\deploy_app_lab.ps1 `
  -Host arduino@192.168.1.50 `
  -RemoteDir /path/to/app-lab/app
```

Com restart opcional:

```powershell
.\scripts\deploy_app_lab.ps1 `
  -Host arduino@192.168.1.50 `
  -RemoteDir /path/to/app-lab/app `
  -RestartCommand "systemctl --user restart nome-do-app.service"
```

### Shell no Linux/macOS

```bash
UNO_Q_HOST=arduino@192.168.1.50 \
APP_LAB_REMOTE_DIR=/path/to/app-lab/app \
./scripts/deploy_app_lab.sh
```

Com restart opcional:

```bash
UNO_Q_HOST=arduino@192.168.1.50 \
APP_LAB_REMOTE_DIR=/path/to/app-lab/app \
APP_LAB_RESTART_CMD='systemctl --user restart nome-do-app.service' \
./scripts/deploy_app_lab.sh
```

Se você ainda não souber o comando de restart, rode o deploy sem `RestartCommand`/`APP_LAB_RESTART_CMD` e reinicie pelo Arduino App Lab manualmente.

## Iniciar automaticamente

Há duas formas seguras:

1. usar o próprio Arduino App Lab para iniciar/parar o app;
2. descobrir o serviço/comando que o App Lab usa na UNO Q e passar esse comando para o script de deploy.

Não há um nome de serviço fixo assumido por este repositório. Isso evita documentar um comando errado para uma instalação diferente. Quando você souber o comando correto, guarde-o no seu ambiente local, por exemplo:

```powershell
$env:APP_LAB_RESTART_CMD = "systemctl --user restart nome-do-app.service"
```

ou:

```bash
export APP_LAB_RESTART_CMD='systemctl --user restart nome-do-app.service'
```

## Ajustes importantes

### Tamanho do frame

O cálculo de centro usa:

```python
FRAME_WIDTH = 640.0
FRAME_HEIGHT = 480.0
```

Se o App Lab estiver usando outra resolução, ajuste esses valores. Se os servos apontarem para o lado errado ou parecerem deslocados, esse é um dos primeiros pontos a verificar.

### Classe detectada

Para pombas, o modelo geral normalmente usa a classe COCO:

```python
TARGET_LABELS = {"bird"}
```

Se o modelo usado no App Lab retornar outro nome, temporariamente imprima as detecções:

```python
print(detections, flush=True)
```

Depois ajuste `TARGET_LABELS`.

### Resposta do servo

Para movimento mais rápido:

```python
EMA_ALPHA = 0.8
DEADBAND_DEGREES = 1.0
```

Para movimento mais estável e menos tremido:

```python
EMA_ALPHA = 0.45
DEADBAND_DEGREES = 2.0
```

### Disparo do solenoide

O pulso só é enviado depois de:

- uma detecção válida;
- um comando recente de servo;
- `SERVO_SETTLE_S`;
- `DETECTION_COOLDOWN_S`.

Isso evita disparar antes do servo chegar perto do alvo.

## Fluxo recomendado

1. Teste o app original do Arduino Lab sem servos.
2. Carregue `arduino/servo_serial/servo_serial.ino` no MCU.
3. Teste no Linux da UNO Q se o Bridge responde com `pigeon_ping`, se tiver um script de teste disponível.
4. Substitua o Python do app por `app_lab/pigeon_servo_app/main.py`.
5. Primeiro teste com LED no lugar do solenoide.
6. Ajuste `PAN_MIN`, `PAN_MAX`, `TILT_MIN`, `TILT_MAX` e inversões.
7. Só depois conecte o solenoide/água.

## Diferença para o FastAPI deste repositório

O backend FastAPI do repositório ainda é útil para desenvolvimento, galeria e fallback YOLO. Porém, para usar o runner otimizado do Arduino App Lab com menor latência, o melhor caminho é rodar o app pelo próprio Arduino App Lab. Ele é quem cria a rede Docker, resolve `ei-video-obj-detection-runner` e conecta o `VideoObjectDetection` ao runner de IA.

