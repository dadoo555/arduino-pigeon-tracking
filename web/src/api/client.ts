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
    throw new Error(`Failed to load detections (${res.status})`)
  }
  const data: DetectionsResponse = await res.json()
  return data.items
}

export function formatTimestamp(iso: string): string {
  try {
    return new Intl.DateTimeFormat(undefined, {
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
    throw new Error(`Failed to delete detection (${res.status})`)
  }
}

