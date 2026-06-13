import { useCallback, useEffect, useState } from 'react'
import {
  Accordion,
  Alert,
  Badge,
  Button,
  Group,
  Loader,
  NativeSelect,
  NumberInput,
  Stack,
  Switch,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { IconDeviceFloppy, IconPlayerPlay, IconPlayerStop, IconRefresh } from '@tabler/icons-react'
import { Link } from 'react-router-dom'
import {
  fetchConfig,
  fetchPipelineStatus,
  saveConfig,
  startPipeline,
  stopPipeline,
} from '../api/client'
import type { AppConfig, PipelineStatus } from '../types/config'
import { defaultAppConfig } from '../types/config'

function patchSection<K extends keyof AppConfig>(
  config: AppConfig,
  section: K,
  patch: Partial<AppConfig[K]>,
): AppConfig {
  return { ...config, [section]: { ...config[section], ...patch } }
}

function parseTargetClasses(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

function formatTargetClasses(classes: string[]): string {
  return classes.join('\n')
}

export function SettingsPage() {
  const [config, setConfig] = useState<AppConfig | null>(null)
  const [targetClassesText, setTargetClassesText] = useState('')
  const [status, setStatus] = useState<PipelineStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [pipelineBusy, setPipelineBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saveMessage, setSaveMessage] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [raw, st] = await Promise.all([fetchConfig(), fetchPipelineStatus()])
      const cfg = raw as AppConfig
      setConfig({
        ...cfg,
        server: { ...defaultAppConfig.server, ...cfg.server },
        tracking: { ...defaultAppConfig.tracking, ...cfg.tracking },
      })
      setTargetClassesText(formatTargetClasses(cfg.yolo.target_classes))
      setStatus(st)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Laden fehlgeschlagen')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
    const id = window.setInterval(() => {
      void fetchPipelineStatus()
        .then(setStatus)
        .catch(() => {})
    }, 3000)
    return () => window.clearInterval(id)
  }, [load])

  const handleSave = async () => {
    if (!config) return
    const classes = parseTargetClasses(targetClassesText)
    if (classes.length === 0) {
      setError('Mindestens eine YOLO-Klasse angeben (z. B. bird).')
      return
    }
    const payload: AppConfig = {
      ...config,
      yolo: { ...config.yolo, target_classes: classes },
    }
    setSaving(true)
    setError(null)
    setSaveMessage(null)
    try {
      const saved = await saveConfig(payload)
      setConfig(saved)
      setTargetClassesText(formatTargetClasses(saved.yolo.target_classes))
      setSaveMessage(
        'Konfiguration gespeichert. Der Pipeline lädt die Werte automatisch neu, wenn er läuft.',
      )
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Speichern fehlgeschlagen')
    } finally {
      setSaving(false)
    }
  }

  const handlePipeline = async (action: 'start' | 'stop') => {
    setPipelineBusy(true)
    setError(null)
    try {
      if (action === 'start') await startPipeline()
      else await stopPipeline()
      setStatus(await fetchPipelineStatus())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Pipeline-Fehler')
    } finally {
      setPipelineBusy(false)
    }
  }

  if (loading) {
    return (
      <Stack align="center" py="xl">
        <Loader />
        <Text c="dimmed">Konfiguration wird geladen…</Text>
      </Stack>
    )
  }

  if (!config) {
    return (
      <Alert color="red" title="Fehler">
        {error ?? 'Konfiguration nicht verfügbar.'}
        <Button mt="sm" variant="light" onClick={() => void load()}>
          Erneut versuchen
        </Button>
      </Alert>
    )
  }

  const cfg = config

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={1}>Einstellungen</Title>
          <Text c="dimmed" mt={4}>
            Parameter für Python-Server, Erkennung, Servos und Serial (UNO Q MCU). Pin-Belegung nur im
            Firmware-Sketch, nicht hier.
          </Text>
        </div>
        <Button component={Link} to="/" variant="subtle" size="sm">
          Zur Galerie
        </Button>
      </Group>

      {error && (
        <Alert color="red" title="Fehler" withCloseButton onClose={() => setError(null)}>
          {error}
        </Alert>
      )}
      {saveMessage && (
        <Alert color="green" title="Gespeichert" withCloseButton onClose={() => setSaveMessage(null)}>
          {saveMessage}
        </Alert>
      )}

      <Alert variant="light" title="Pipeline">
        <Group justify="space-between" wrap="wrap">
          <Group gap="xs">
            <Badge color={status?.running ? 'green' : 'gray'}>
              {status?.running ? 'Läuft' : 'Gestoppt'}
            </Badge>
            <Badge color={status?.serial_connected ? 'green' : 'gray'} variant="outline">
              Serial {status?.serial_connected ? 'verbunden' : 'getrennt'}
            </Badge>
            {status && status.camera_width > 0 && (
              <Text size="sm" c="dimmed">
                Kamera: {status.camera_width}×{status.camera_height} · {status.detections_saved}{' '}
                Fotos
              </Text>
            )}
          </Group>
          <Group>
            <Button
              leftSection={<IconPlayerPlay size={16} />}
              variant="light"
              loading={pipelineBusy}
              disabled={status?.running}
              onClick={() => void handlePipeline('start')}
            >
              Starten
            </Button>
            <Button
              leftSection={<IconPlayerStop size={16} />}
              variant="light"
              color="red"
              loading={pipelineBusy}
              disabled={!status?.running}
              onClick={() => void handlePipeline('stop')}
            >
              Stoppen
            </Button>
          </Group>
        </Group>
        {status?.last_error && (
          <Text size="sm" c="red" mt="xs">
            {status.last_error}
          </Text>
        )}
      </Alert>

      <Accordion multiple defaultValue={['detection', 'servo', 'serial']}>
        <Accordion.Item value="detection">
          <Accordion.Control>Erkennung und Wasserstrahl (LED / Magnetventil)</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <NumberInput
                label="Cooldown zwischen Erkennungen (s)"
                description="Mindestabstand zwischen Auslöse-Events."
                min={0}
                step={0.5}
                decimalScale={2}
                value={cfg.detection.cooldown_seconds}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'detection', {
                          cooldown_seconds: typeof v === 'number' ? v : 0,
                        })
                      : c,
                  )
                }
              />
              <NumberInput
                label="Servo-Einschwingzeit (ms)"
                description="Wartezeit nach Servobewegung, bevor der D-Impuls gesendet wird."
                min={0}
                step={10}
                value={cfg.detection.servo_settle_ms}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'detection', {
                          servo_settle_ms: typeof v === 'number' ? v : 0,
                        })
                      : c,
                  )
                }
              />
              <NumberInput
                label="LED-/Ventilpuls-Dauer (ms)"
                description="Wird an den Arduino als D,ms gesendet (aktuelle Firmware nötig)."
                min={1}
                max={60000}
                step={50}
                value={cfg.detection.led_pulse_ms}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'detection', {
                          led_pulse_ms: typeof v === 'number' ? v : 500,
                        })
                      : c,
                  )
                }
              />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>

        <Accordion.Item value="servo">
          <Accordion.Control>Servos (pan / tilt)</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <Group grow>
                <NumberInput
                  label="Pan min. (°)"
                  min={0}
                  max={180}
                  value={cfg.servo.min_angle}
                  onChange={(v) =>
                    setConfig((c) =>
                      c
                        ? patchSection(c, 'servo', { min_angle: typeof v === 'number' ? v : 0 })
                        : c,
                    )
                  }
                />
                <NumberInput
                  label="Pan max. (°)"
                  min={0}
                  max={180}
                  value={cfg.servo.max_angle}
                  onChange={(v) =>
                    setConfig((c) =>
                      c
                        ? patchSection(c, 'servo', { max_angle: typeof v === 'number' ? v : 180 })
                        : c,
                    )
                  }
                />
              </Group>
              <Switch
                label="Pan invertieren"
                checked={Boolean(cfg.servo.invert)}
                onChange={() =>
                  setConfig((c) =>
                    c ? patchSection(c, 'servo', { invert: !c.servo.invert }) : c,
                  )
                }
              />
              <Group grow>
                <NumberInput
                  label="Tilt min. (°)"
                  min={0}
                  max={180}
                  value={cfg.servo.tilt_min_angle}
                  onChange={(v) =>
                    setConfig((c) =>
                      c
                        ? patchSection(c, 'servo', {
                            tilt_min_angle: typeof v === 'number' ? v : 0,
                          })
                        : c,
                    )
                  }
                />
                <NumberInput
                  label="Tilt max. (°)"
                  min={0}
                  max={180}
                  value={cfg.servo.tilt_max_angle}
                  onChange={(v) =>
                    setConfig((c) =>
                      c
                        ? patchSection(c, 'servo', {
                            tilt_max_angle: typeof v === 'number' ? v : 180,
                          })
                        : c,
                    )
                  }
                />
              </Group>
              <Switch
                label="Tilt invertieren"
                checked={Boolean(cfg.servo.invert_tilt)}
                onChange={() =>
                  setConfig((c) =>
                    c ? patchSection(c, 'servo', { invert_tilt: !c.servo.invert_tilt }) : c,
                  )
                }
              />
              <NumberInput
                label="Deadband (°)"
                description="Winkel nur erneut senden, wenn die Änderung ≥ diesem Wert ist."
                min={0}
                step={0.5}
                decimalScale={2}
                value={cfg.servo.deadband_degrees}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'servo', {
                          deadband_degrees: typeof v === 'number' ? v : 0,
                        })
                      : c,
                  )
                }
              />
              <NumberInput
                label="EMA-Glättung (0–1)"
                min={0}
                max={1}
                step={0.05}
                decimalScale={2}
                value={cfg.servo.ema_alpha}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'servo', { ema_alpha: typeof v === 'number' ? v : 0.45 })
                      : c,
                  )
                }
              />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>

        <Accordion.Item value="tracking">
          <Accordion.Control>Tracking / Inferenz</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <NativeSelect
                label="Backend"
                description="App Bricks nutzt den Arduino-Lab-VideoObjectDetection-Pfad; YOLO ist der lokale Ultralytics-Fallback."
                value={cfg.tracking.backend}
                data={[
                  { value: 'app_bricks', label: 'Arduino App Bricks' },
                  { value: 'yolo', label: 'Ultralytics YOLO' },
                ]}
                onChange={(e) => {
                  const backend = e.currentTarget.value as AppConfig['tracking']['backend']
                  setConfig((c) => (c ? patchSection(c, 'tracking', { backend }) : c))
                }}
              />
              <TextInput
                label="App-Bricks-Runner-Host"
                description="Leer lassen für Arduino App Lab DNS. Für manuell freigegebenen Runner z. B. 127.0.0.1."
                value={cfg.tracking.app_bricks_host ?? ''}
                onChange={(e) => {
                  const value = e.currentTarget.value.trim()
                  setConfig((c) =>
                    c ? patchSection(c, 'tracking', { app_bricks_host: value || null }) : c,
                  )
                }}
              />
              <NumberInput
                label="Max. YOLO-Inferenzen pro Sekunde"
                description="Nur für den YOLO-Backend relevant. 0 = kein Limit."
                min={0}
                step={0.5}
                decimalScale={2}
                value={cfg.tracking.max_infer_hz}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'tracking', {
                          max_infer_hz: typeof v === 'number' ? v : 0,
                        })
                      : c,
                  )
                }
              />
              <NumberInput
                label="Mindestfläche (Verhältnis)"
                min={0}
                step={0.0001}
                decimalScale={6}
                value={cfg.tracking.min_area_ratio}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'tracking', {
                          min_area_ratio: typeof v === 'number' ? v : 0,
                        })
                      : c,
                  )
                }
              />
              <NumberInput
                label="Maximalfläche (Verhältnis)"
                description="0 = keine Obergrenze."
                min={0}
                step={0.01}
                decimalScale={4}
                value={cfg.tracking.max_area_ratio}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'tracking', {
                          max_area_ratio: typeof v === 'number' ? v : 0,
                        })
                      : c,
                  )
                }
              />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>

        <Accordion.Item value="yolo">
          <Accordion.Control>YOLO</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <TextInput
                label="Modell"
                description="Pfad oder Dateiname der .pt-Datei (Pipeline-Neustart kann nötig sein)."
                value={cfg.yolo.model}
                onChange={(e) => {
                  const model = e.currentTarget.value
                  setConfig((c) => (c ? patchSection(c, 'yolo', { model }) : c))
                }}
              />
              <Group grow>
                <NumberInput
                  label="Konfidenz"
                  min={0}
                  max={1}
                  step={0.05}
                  decimalScale={2}
                  value={cfg.yolo.confidence}
                  onChange={(v) =>
                    setConfig((c) =>
                      c
                        ? patchSection(c, 'yolo', { confidence: typeof v === 'number' ? v : 0.25 })
                        : c,
                    )
                  }
                />
                <NumberInput
                  label="imgsz"
                  min={32}
                  max={1920}
                  step={32}
                  value={cfg.yolo.imgsz}
                  onChange={(v) =>
                    setConfig((c) =>
                      c ? patchSection(c, 'yolo', { imgsz: typeof v === 'number' ? v : 640 }) : c,
                    )
                  }
                />
              </Group>
              <Group grow>
                <NumberInput
                  label="IoU"
                  min={0}
                  max={1}
                  step={0.05}
                  decimalScale={2}
                  value={cfg.yolo.iou}
                  onChange={(v) =>
                    setConfig((c) =>
                      c ? patchSection(c, 'yolo', { iou: typeof v === 'number' ? v : 0.5 }) : c,
                    )
                  }
                />
                <NumberInput
                  label="max_det"
                  min={1}
                  max={1000}
                  value={cfg.yolo.max_det}
                  onChange={(v) =>
                    setConfig((c) =>
                      c ? patchSection(c, 'yolo', { max_det: typeof v === 'number' ? v : 100 }) : c,
                    )
                  }
                />
              </Group>
              <Switch
                label="Augmentierung"
                checked={Boolean(cfg.yolo.augment)}
                onChange={() =>
                  setConfig((c) =>
                    c ? patchSection(c, 'yolo', { augment: !c.yolo.augment }) : c,
                  )
                }
              />
              <Textarea
                label="Zielklassen"
                description="Eine Klasse pro Zeile oder durch Komma getrennt."
                minRows={2}
                value={targetClassesText}
                onChange={(e) => setTargetClassesText(e.currentTarget.value)}
              />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>

        <Accordion.Item value="camera">
          <Accordion.Control>Kamera</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <Alert variant="light" color="yellow">
                Änderung von Gerätepfad, Index oder Auflösung erfordert ggf. Stopp und Neustart des
                Pipelines.
              </Alert>
              <TextInput
                label="V4L2-Gerät (optional)"
                description="z. B. /dev/video1 — leer lassen, um den Index zu nutzen. Auf Linux ist /dev/video0 oft kein Capture-Node."
                placeholder="/dev/video1"
                value={cfg.camera.device ?? ''}
                onChange={(e) => {
                  const device = e.currentTarget.value.trim() || null
                  setConfig((c) => (c ? patchSection(c, 'camera', { device }) : c))
                }}
              />
              <NumberInput
                label="Geräteindex"
                min={0}
                value={cfg.camera.index}
                onChange={(v) =>
                  setConfig((c) =>
                    c ? patchSection(c, 'camera', { index: typeof v === 'number' ? v : 0 }) : c,
                  )
                }
              />
              <Group grow>
                <NumberInput
                  label="Breite"
                  min={160}
                  step={160}
                  value={cfg.camera.width}
                  onChange={(v) =>
                    setConfig((c) =>
                      c ? patchSection(c, 'camera', { width: typeof v === 'number' ? v : 640 }) : c,
                    )
                  }
                />
                <NumberInput
                  label="Höhe"
                  min={120}
                  step={120}
                  value={cfg.camera.height}
                  onChange={(v) =>
                    setConfig((c) =>
                      c
                        ? patchSection(c, 'camera', { height: typeof v === 'number' ? v : 480 })
                        : c,
                    )
                  }
                />
              </Group>
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>

        <Accordion.Item value="serial">
          <Accordion.Control>MCU / Serial</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <Alert variant="light" color="yellow">
                Transport, Port oder Baudrate gilt erst nach Neustart des Python-Prozesses (Pipeline
                oder Server stoppen und starten).
              </Alert>
              <NativeSelect
                label="Transport"
                description="UNO Q: bridge (Router, wie Linux-Blink-Beispiel). pyserial nur für Roh-Text / USB-UART."
                data={[
                  { value: 'bridge', label: 'bridge — Router RPC (arduino-router)' },
                  { value: 'pyserial', label: 'pyserial — Textzeilen auf serieller Port' },
                ]}
                value={cfg.serial.transport ?? 'bridge'}
                onChange={(event) => {
                  const transport = event.currentTarget.value
                  setConfig((c) =>
                    c && (transport === 'bridge' || transport === 'pyserial')
                      ? patchSection(c, 'serial', { transport })
                      : c,
                  )
                }}
              />
              <TextInput
                label="Port (nur pyserial)"
                description="z. B. /dev/ttyHS1 oder COM4. Bei transport=bridge wird der Router-Socket genutzt."
                value={cfg.serial.port}
                onChange={(e) => {
                  const port = e.currentTarget.value
                  setConfig((c) => (c ? patchSection(c, 'serial', { port }) : c))
                }}
              />
              <NumberInput
                label="Baud rate (nur pyserial)"
                min={9600}
                step={9600}
                value={cfg.serial.baud_rate}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'serial', { baud_rate: typeof v === 'number' ? v : 115200 })
                      : c,
                  )
                }
              />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>

        <Accordion.Item value="server">
          <Accordion.Control>Server und Stream</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <Alert variant="light" color="yellow">
                API-Host und -Port gelten erst nach Neustart von{' '}
                <code>python -m pigeon_detection serve</code>. JPEG-Qualität wird beim Speichern mit
                laufendem Pipeline übernommen.
              </Alert>
              <TextInput
                label="Host"
                value={cfg.server.host}
                onChange={(e) => {
                  const host = e.currentTarget.value
                  setConfig((c) => (c ? patchSection(c, 'server', { host }) : c))
                }}
              />
              <Group grow>
                <NumberInput
                  label="API-Port"
                  min={1}
                  max={65535}
                  value={cfg.server.port}
                  onChange={(v) =>
                    setConfig((c) =>
                      c ? patchSection(c, 'server', { port: typeof v === 'number' ? v : 8000 }) : c,
                    )
                  }
                />
                <NumberInput
                  label="JPEG-Qualität (1–100)"
                  min={1}
                  max={100}
                  value={cfg.server.jpeg_quality}
                  onChange={(v) =>
                    setConfig((c) =>
                      c
                        ? patchSection(c, 'server', {
                            jpeg_quality: typeof v === 'number' ? v : 80,
                          })
                        : c,
                    )
                  }
                />
              </Group>
              <NumberInput
                label="MJPEG-Vorschau max. Breite (px, 0 = aus)"
                description="Vor langsamer YOLO-Inferenz kleines Bild für /live (UNO Q: z. B. 640)."
                min={0}
                max={3840}
                value={cfg.server.mjpeg_preview_max_width}
                onChange={(v) =>
                  setConfig((c) =>
                    c
                      ? patchSection(c, 'server', {
                          mjpeg_preview_max_width: typeof v === 'number' ? v : 0,
                        })
                      : c,
                  )
                }
              />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>
      </Accordion>

      <Group>
        <Button
          leftSection={<IconDeviceFloppy size={16} />}
          loading={saving}
          onClick={() => void handleSave()}
        >
          Konfiguration speichern
        </Button>
        <Button
          variant="light"
          leftSection={<IconRefresh size={16} />}
          onClick={() => void load()}
          disabled={saving}
        >
          Änderungen verwerfen
        </Button>
      </Group>
    </Stack>
  )
}
