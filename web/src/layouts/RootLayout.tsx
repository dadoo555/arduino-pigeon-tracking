import { AppShell, Container, Group, Anchor, Title } from '@mantine/core'
import { Link, Outlet } from 'react-router-dom'

export function RootLayout() {
  return (
    <AppShell header={{ height: 56 }} padding="md">
      <AppShell.Header>
        <Container size="lg" h="100%">
          <Group h="100%" justify="space-between">
            <Title order={4}>Taube Erkennung</Title>
            <Group gap="md">
              <Anchor component={Link} to="/" size="sm">
                Galerie
              </Anchor>
              <Anchor component={Link} to="/live" size="sm">
                Live-Kamera
              </Anchor>
              <Anchor component={Link} to="/settings" size="sm">
                Einstellungen
              </Anchor>
            </Group>
          </Group>
        </Container>
      </AppShell.Header>
      <AppShell.Main>
        <Container size="lg">
          <Outlet />
        </Container>
      </AppShell.Main>
    </AppShell>
  )
}
