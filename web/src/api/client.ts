import type { AppConfig, PipelineStatus } from '../types/config'

export interface DetectionItem {
  filename: string
  timestamp: string
  url: string
  pan: number | null
  tilt: number | null
}

export interface DetectionsResponse {
  items: DetectionItem[]
}

export async function fetchDetections(limit = 200): Promise<DetectionItem[]> {
  const res = await fetch(`/api/detections?limit=${limit}`)
  if (!res.ok) {
    throw new Error(`Erkennungen konnten nicht geladen werden (${res.status})`)
  }
  const data: DetectionsResponse = await res.json()
  return data.items
}

export function formatTimestamp(iso: string): string {
  try {
    return new Intl.DateTimeFormat('de-DE', {
      dateStyle: 'medium',
      timeStyle: 'medium',
    }).format(new Date(iso))
  } catch {
    return iso
  }
}

export async function deleteDetection(filename: string): Promise<void> {
  const res = await fetch(`/api/detections/${encodeURIComponent(filename)}`, {
    method: 'DELETE',
  })
  if (!res.ok) {
    throw new Error(`Erkennung konnte nicht gelöscht werden (${res.status})`)
  }
}

export async function fetchConfig(): Promise<AppConfig> {
  const res = await fetch('/api/config')
  if (!res.ok) {
    throw new Error(`Konfiguration konnte nicht geladen werden (${res.status})`)
  }
  return res.json() as Promise<AppConfig>
}

export async function saveConfig(config: AppConfig): Promise<AppConfig> {
  const res = await fetch('/api/config', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  })
  if (!res.ok) {
    const detail = await res.text().catch(() => '')
    throw new Error(
      detail
        ? `Konfiguration konnte nicht gespeichert werden (${res.status}): ${detail}`
        : `Speichern fehlgeschlagen (${res.status})`,
    )
  }
  return res.json() as Promise<AppConfig>
}

export async function fetchPipelineStatus(): Promise<PipelineStatus> {
  const res = await fetch('/api/status')
  if (!res.ok) {
    throw new Error(`Status konnte nicht geladen werden (${res.status})`)
  }
  return res.json() as Promise<PipelineStatus>
}

export async function startPipeline(): Promise<void> {
  const res = await fetch('/api/pipeline/start', { method: 'POST' })
  if (!res.ok) {
    throw new Error(`Pipeline konnte nicht gestartet werden (${res.status})`)
  }
}

export async function stopPipeline(): Promise<void> {
  const res = await fetch('/api/pipeline/stop', { method: 'POST' })
  if (!res.ok) {
    throw new Error(`Pipeline konnte nicht gestoppt werden (${res.status})`)
  }
}

