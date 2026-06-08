import { useState } from 'react'
import { Anchor, Button, Group, Paper, Stack, Text, Title } from '@mantine/core'
import { IconCheck, IconCopy, IconLink } from '@tabler/icons-react'
import { Link } from 'react-router-dom'

const MJPEG_URL = '/api/stream/mjpeg'

export function LivePage() {
  const [copied, setCopied] = useState(false)

  const copyLink = async () => {
    const url = window.location.href
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      // Fallback for non-secure contexts
      const input = document.createElement('input')
      input.value = url
      document.body.appendChild(input)
      input.select()
      document.execCommand('copy')
      document.body.removeChild(input)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    }
  }

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={1}>Live-Kamera</Title>
          <Text c="dimmed" mt={4}>
            MJPEG-Stream der am Python-Server angeschlossenen Kamera (gleiche Quelle wie YOLO).
          </Text>
        </div>
        <Anchor component={Link} to="/" size="sm">
          Zur Galerie
        </Anchor>
      </Group>

      <Paper withBorder radius="md" p="md" bg="dark.8">
        <img
          src={MJPEG_URL}
          alt="Live-Kamerastream"
          style={{
            display: 'block',
            width: '100%',
            maxHeight: '70vh',
            objectFit: 'contain',
            background: '#111',
          }}
        />
      </Paper>

      <Group>
        <Button
          leftSection={copied ? <IconCheck size={16} /> : <IconCopy size={16} />}
          variant="light"
          onClick={() => void copyLink()}
        >
          {copied ? 'Link kopiert' : 'Link kopieren'}
        </Button>
        <Text size="sm" c="dimmed">
          <IconLink size={14} style={{ verticalAlign: 'middle', marginRight: 4 }} />
          Auf einem anderen Gerät im Netzwerk diese URL mit der <strong>IP</strong> des PCs oder des Arduino UNO Q öffnen
          (z. B. <code>http://192.168.1.50:5173/live</code>), nicht <code>localhost</code>.
        </Text>
      </Group>
    </Stack>
  )
}
