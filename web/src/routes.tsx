import type { RouteObject } from 'react-router-dom'
import { createBrowserRouter } from 'react-router-dom'
import { RootLayout } from './layouts/RootLayout'
import { GalleryPage } from './pages/GalleryPage'
import { LivePage } from './pages/LivePage'
import { SettingsPage } from './pages/SettingsPage'

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <RootLayout />,
    children: [
      { index: true, element: <GalleryPage /> },
      { path: 'live', element: <LivePage /> },
      { path: 'settings', element: <SettingsPage /> },
    ],
  },
]

export const router = createBrowserRouter(routes)
