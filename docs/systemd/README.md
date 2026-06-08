# Produção na UNO Q — `systemd` (API + web)

Este guia descreve **serviços em segundo plano** com `systemd`: sobrevivem ao fecho do terminal / SSH e podes **arrancar ou parar** com `systemctl`. Para experimentar com logs no ecrã, usa o modo **teste** em [README.uno-q.md](../../README.uno-q.md) (secção “Modo teste”).

## Antes de activar os serviços

1. **`arduino-router`** activo (necessário para `transport: bridge`):

   ```bash
   systemctl status arduino-router
   ```

2. **Repo e venv** como em [README.uno-q.md](../../README.uno-q.md) (clone, `pip install -r requirements.txt`, *wheel* `arduino`).

3. **Primeira vez na pasta `web/`** (no utilizador que vai correr os serviços):

   ```bash
   cd ~/taubeerkennung/web
   npm install
   npm run build
   ```

   O serviço de exemplo usa `vite preview` (porta **4173**). Sempre que mudares código React em produção, volta a correr `npm run build` antes de reiniciar o serviço web (ou automatiza com o teu próprio *hook* / CI).

## Unidades **user** (recomendado: mesmo utilizador que fez `git clone`)

Os ficheiros `*.service.example` usam `%h` (directório home do utilizador). Pressupõem o clone em **`~/taubeerkennung`**.

1. Copia os exemplos (ajusta o nome do ficheiro se quiseres):

   ```bash
   mkdir -p ~/.config/systemd/user
   cp ~/taubeerkennung/docs/systemd/pigeon-detection-api.service.example \
      ~/.config/systemd/user/pigeon-detection-api.service
   cp ~/taubeerkennung/docs/systemd/pigeon-detection-web.service.example \
      ~/.config/systemd/user/pigeon-detection-web.service
   ```

2. Edita os `.service` se o caminho do repo **não** for `~/taubeerkennung` ou se `npm` não estiver em `/usr/bin/npm` (`which npm`).

3. Recarrega e activa:

   ```bash
   systemctl --user daemon-reload
   systemctl --user enable --now pigeon-detection-api.service
   systemctl --user enable --now pigeon-detection-web.service
   ```

### Parar / estado / logs

```bash
systemctl --user stop pigeon-detection-web.service
systemctl --user stop pigeon-detection-api.service

systemctl --user status pigeon-detection-api.service
journalctl --user -u pigeon-detection-api.service -f
```

Ordem típica ao **parar**: primeiro a UI web, depois a API.

### Arranque ao **boot** (sessão user sem login interactivo)

Para os serviços **user** subirem após reboot **sem** abrires sessão gráfica/SSH:

```bash
sudo loginctl enable-linger "$USER"
```

(Substitui `$USER` pelo utilizador Linux da placa, ex. `arduino`.)

## Unidades **system** (alternativa)

Se preferires serviços em `/etc/systemd/system/` com `User=` explícito, copia os mesmos exemplos, define `User=` / `Group=` e caminhos absolutos (`WorkingDirectory`, `ExecStart`), e usa:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now pigeon-detection-api.service
sudo systemctl enable --now pigeon-detection-web.service
```

Garante permissões para **`/dev/video0`** (ex. utilizador no grupo `video`) e que o *socket* do `arduino-router` é acessível ao processo.

## URLs em produção (exemplo)

| Serviço | URL na LAN |
|---------|------------|
| API | `http://IP_DA_UNO_Q:8000` |
| UI (`vite preview`) | `http://IP_DA_UNO_Q:4173` |

O *preview* do Vite faz *proxy* de `/api` e `/media` para `127.0.0.1:8000` (ver `web/vite.config.ts`).

## Ficheiros de exemplo

| Ficheiro | Função |
|----------|--------|
| [pigeon-detection-api.service.example](pigeon-detection-api.service.example) | FastAPI + pipeline YOLO |
| [pigeon-detection-web.service.example](pigeon-detection-web.service.example) | `vite preview` na porta 4173 |

Comentários dentro dos `.service` estão em **inglês** (convenção do repositório).
