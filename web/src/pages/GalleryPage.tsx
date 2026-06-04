import { useCallback, useEffect, useState } from 'react'
import {
  ActionIcon,
  Button,
  Card,
  Center,
  Group,
  Image,
  Loader,
  Menu,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core'
import { IconDots, IconEye, IconRefresh, IconTrash } from '@tabler/icons-react'
import { deleteDetection, fetchDetections, formatTimestamp, type DetectionItem } from '../api/client'

export function GalleryPage() {
  const [items, setItems] = useState<DetectionItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [preview, setPreview] = useState<DetectionItem | null>(null)
  const [deleting, setDeleting] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const detections = await fetchDetections()
      setItems(detections)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Fehler beim Laden der Erkennungen')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
    const id = window.setInterval(() => void load(), 5000)
    return () => window.clearInterval(id)
  }, [load])

  const handleDelete = async (item: DetectionItem) => {
    if (!window.confirm(`Erkennung vom ${formatTimestamp(item.timestamp)} löschen?`)) {
      return
    }
    setDeleting(item.filename)
    setError(null)
    try {
      await deleteDetection(item.filename)
      setItems((prev) => prev.filter((d) => d.filename !== item.filename))
      if (preview?.filename === item.filename) {
        setPreview(null)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Löschen fehlgeschlagen')
    } finally {
      setDeleting(null)
    }
  }

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>Erkennungsergebnisse</Title>
          <Text c="dimmed" mt={4}>
            Fotos gespeichert, wenn das System eine qualifizierte Erkennung auslöst.
          </Text>
        </div>
        <Group gap="sm">
          <Button
            variant="light"
            leftSection={<IconRefresh size={14} />}
            style={{ cursor: 'pointer' }}
            onClick={() => void load()}
            loading={loading}
          >
            Aktualisieren
          </Button>
        </Group>
      </Group>

      {loading && items.length === 0 && (
        <Center py="xl">
          <Loader />
        </Center>
      )}

      {error && (
        <Text c="red" size="sm">
          {error}
        </Text>
      )}

      {!loading && !error && items.length === 0 && (
        <Text c="dimmed">Noch keine Erkennungen...</Text>
      )}

      <SimpleGrid cols={{ base: 1, sm: 2, md: 3, lg: 4 }} spacing="md">
        {items.map((item) => (
          <Card key={item.filename} shadow="sm" padding="sm" radius="md" withBorder>
            <Card.Section withBorder inheritPadding py="xs">
              <Group justify="space-between" wrap="nowrap">
                <Text fw={500} truncate={true}>
                  Erkennung {formatTimestamp(item.timestamp)}
                </Text>
                <Menu withinPortal position="bottom-end" shadow="sm">
                  <Menu.Target>
                    <ActionIcon variant="subtle" color="gray">
                      <IconDots size={16} />
                    </ActionIcon>
                  </Menu.Target>

                  <Menu.Dropdown>
                    <Menu.Item
                      leftSection={<IconEye size={14} />}
                      onClick={() => setPreview(item)}
                    >
                      Ansehen
                    </Menu.Item>
                    <Menu.Item
                      leftSection={<IconTrash size={14} />}
                      color="red"
                      disabled={deleting === item.filename}
                      onClick={() => void handleDelete(item)}
                    >
                      Löschen
                    </Menu.Item>
                  </Menu.Dropdown>
                </Menu>
              </Group>
            </Card.Section>
            <Card.Section>
              <Image
                src={item.url}
                alt={item.filename}
                height={180}
                fit="cover"
                style={{ cursor: 'pointer' }}
                onClick={() => setPreview(item)}
                fallbackSrc="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='200' height='180'%3E%3Crect fill='%23eee' width='200' height='180'/%3E%3C/svg%3E"
              />
            </Card.Section>
            <Stack gap={4} mt="sm">
              <Text size="sm" fw={500}>
                {formatTimestamp(item.timestamp)}
              </Text>
              {(item.pan != null || item.tilt != null) && (
                <Text size="xs" c="dimmed">
                  pan={item.pan ?? '—'} tilt={item.tilt ?? '—'}
                </Text>
              )}
            </Stack>
          </Card>
        ))}
      </SimpleGrid>

      <Modal
        opened={preview !== null}
        onClose={() => setPreview(null)}
        title={preview ? `Erkennung ${formatTimestamp(preview.timestamp)}` : undefined}
        size="xl"
        centered
      >
        {preview && (
          <Stack gap="md">
            <Image
              src={preview.url}
              alt={preview.filename}
              fit="contain"
              mah="70vh"
              radius="sm"
            />
            <Group gap="lg">
              <Text size="sm" c="dimmed">
                {preview.filename}
              </Text>
              {(preview.pan != null || preview.tilt != null) && (
                <Text size="sm" c="dimmed">
                  pan={preview.pan ?? '—'} tilt={preview.tilt ?? '—'}
                </Text>
              )}
            </Group>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setPreview(null)}>
                Schließen
              </Button>
              <Button
                color="red"
                variant="light"
                leftSection={<IconTrash size={14} />}
                loading={deleting === preview.filename}
                onClick={() => void handleDelete(preview)}
              >
                Löschen
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  )
}
