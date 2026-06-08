# Hardware Arduino UNO Q: pan/tilt, LED, Router Bridge

Este guia complementa o [README.md](../README.md) do projecto **taubeerkennung**.

## Arquitectura (o que o exemplo “Linux Blink” já faz)

No **Arduino UNO Q**, o Linux (MPU) **não** deve enviar texto cru para `/dev/ttyHS1` enquanto o serviço **`arduino-router`** está activo: essa UART é usada pelo **Router Bridge** (RPC em MessagePack), tal como no exemplo oficial **Linux Blink with UI**:

`Browser / Python → WebSocket ou script → Bridge.call(...) → arduino-router → MCU → pinos`

Este repositório segue o **mesmo modelo**: o Python chama `Bridge.call("set_servo_angles", pan, tilt)` e `Bridge.call("detection_led_pulse", ms)`; o sketch regista esses métodos com `Bridge.provide_safe(...)`.

### O teu problema anterior (pyserial em `/dev/ttyHS1`)

Abrir `/dev/ttyHS1` com **pyserial** em paralelo com o **arduino-router** falha ou não chega ao sketch: a porta está reservada ao *bridge* ou o protocolo não são linhas `90,120\n`. Por isso o `config.yaml` usa por defeito `serial.transport: bridge`.

---

## 1. Pacote Python `arduino` (lado Linux do UNO Q)

O módulo `arduino.app_utils.Bridge` **não** está no PyPI; na UNO Q podes instalar a *wheel* publicada no repositório **app-bricks-py** (versão actual no [GitHub Releases](https://github.com/arduino/app-bricks-py/releases)), por exemplo:

```bash
cd python
source .venv/bin/activate
pip install "https://github.com/arduino/app-bricks-py/releases/download/release%2F0.8.0/arduino_app_bricks-0.8.0-py3-none-any.whl"
pip install msgpack
```

(Substitui o URL pela versão mais recente se necessário; o fórum Arduino lista também `uv add` com o mesmo URL.)

No **PC Windows** só para desenvolvimento sem UNO Q: ou `pip install` da mesma *wheel* (se compatível), ou usa `serial.transport: pyserial` e uma porta `COMn` com adaptador USB–UART 3,3 V (fluxo legado **não** suportado pelo sketch actual do repositório — o `.ino` usa só Bridge).

---

## 2. Serviço `arduino-router`

Para o modo **bridge**, o **arduino-router** deve estar **a correr** (o oposto do fluxo antigo com pyserial em `ttyHS1`). O cliente Python liga ao *socket* Unix por defeito (`unix:///var/run/arduino-router.sock` — definido na biblioteca).

---

## 3. Firmware MCU (`arduino/servo_serial/servo_serial.ino`)

- Placa: **Arduino UNO Q** (core Zephyr, FQBN típico `arduino:zephyr:unoq`).
- Biblioteca: **Arduino_RouterBridge** (como no exemplo Linux Blink).
- No `setup()`: `Bridge.begin();` e `Bridge.provide_safe` para:
  - **`set_servo_angles`** `(int pan, int tilt)` — `Servo` em **D9** / **D10**
  - **`detection_led_pulse`** `(int ms)` — impulso em **D7**
  - **`pigeon_ping`** — devolve `1` (teste de ligação ao arrancar o pipeline)

`provide_safe` corre no contexto da `loop()`, adequado a `Servo.write` e `digitalWrite`.

### Ligações (cabeçalho estilo UNO)

| Função | Pino |
|--------|------|
| Pan | **D9** |
| Tilt | **D10** |
| LED (+ resistor) | **D7** |

Servos: **5 V** de fonte externa com **GND comum**; sinais a **3,3 V** (muitos SG90 aceitam; se falharem, *level shifter*).

---

## 4. Configuração Python (`python/config.yaml`)

```yaml
serial:
  transport: bridge   # ou pyserial só para texto cru em `port` (outro sketch)
  port: /dev/ttyHS1   # usado apenas se transport=pyserial
  baud_rate: 115200
```

- **`bridge`**: não uses pyserial em `ttyHS1`; o pipeline chama `Bridge.call(...)`.
- **`pyserial`**: protocolo antigo com linhas `pan,tilt` e `D,ms` (outro firmware).

---

## 5. Teste rápido

Com o sketch carregado e o router a correr:

```bash
cd python
source .venv/bin/activate
python -m pigeon_detection.test_serial --transport bridge
```

---

## 6. Colocar o **projecto inteiro** na UNO Q (sem copiar ficheiro a ficheiro)

O código **não** “vai todo para dentro do chip” de uma pasta só: o **MPU** (Linux) guarda o repositório; o **MCU** só leva o **sketch** quando fazes *upload* no Arduino IDE / CLI. Para o lado Linux, o habitual é **uma cópia do repositório** na placa, actualizada em bloco:

### A) Repositório Git (recomendado)

1. No PC: envia o código para o **GitHub/GitLab** (ou `git bundle` num ficheiro único).
2. Na UNO Q (terminal ou SSH):

```bash
cd ~
git clone https://github.com/TEU_USER/taubeerkennung.git
cd taubeerkennung/python && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# + wheel do Bridge (secção 1)
cd ../web && npm ci && npm run build   # ou npm install
```

Depois, para actualizar **tudo de uma vez**: `cd ~/taubeerkennung && git pull`.

### B) Cópia em bloco a partir do Windows (sem Git na placa)

Com **OpenSSH** no Windows e `sshd` na UNO Q (ou IP na rede), a partir de **PowerShell** na pasta do projecto:

```powershell
scp -r C:\projects\taubeerkennung usuario@IP_DA_UNO_Q:/home/usuario/
```

Ou, com **WSL** / `rsync` (eficiente em actualizações):

```bash
rsync -avz --exclude 'python/.venv' --exclude 'web/node_modules' /mnt/c/projects/taubeerkennung/ usuario@IP_DA_UNO_Q:~/taubeerkennung/
```

Excluir `.venv` e `node_modules` evita copiar milhões de ficheiros; na UNO Q recrias com `pip install` / `npm ci`.

### C) IDE remoto

**VS Code / Cursor “Remote SSH”** ligado à UNO Q: abres a pasta remota `~/taubeerkennung` e editas directamente na placa — continua a ser um clone Git ou uma pasta `rsync`, mas **sem** cópia manual ficheiro a ficheiro no dia a dia.

### Sketch no MCU

O `.ino` continua a ser **flash** pelo Arduino IDE 2 ou `arduino-cli` apontando para `arduino:zephyr:unoq`; isso é **um binário** para o STM32, não a pasta `python/` inteira.

---

## 7. Solenóide

Igual ao guia anterior: nunca ligar a bobina directamente ao pino; MOSFET/relé, díodo de roda livre, GND comum.

---

## Resumo

| Componente | Função |
|------------|--------|
| `arduino-router` | Encaminha RPC entre Linux e MCU |
| Python `Bridge.call` | Comandos de servo e LED |
| Sketch `provide_safe` | Executa hardware no MCU |

Para **Docker** (`docker compose` na raiz do repo), vê [DOCKER.md](DOCKER.md).

Para detalhes de API web/YOLO, vê o [README.md](../README.md).
