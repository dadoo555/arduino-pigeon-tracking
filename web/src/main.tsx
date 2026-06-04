import { createRoot } from 'react-dom/client'
import { MantineProvider } from '@mantine/core'
import { RouterProvider } from 'react-router-dom'
import '@mantine/core/styles.css'
import './index.css'
import { router } from './routes.tsx'

createRoot(document.getElementById('root')!).render(
  <MantineProvider defaultColorScheme="auto">
    <RouterProvider router={router} />
  </MantineProvider>
)
