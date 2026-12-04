import '@fontsource/plus-jakarta-sans/500.css'
import '@fontsource/plus-jakarta-sans/600.css'
import '@fontsource/plus-jakarta-sans/700.css'
import '@fontsource/plus-jakarta-sans/800.css'
import './backoffice.css'

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { routesBackoffice } from './routes'
import { FournisseurEquipe } from './session'

/**
 * Back-office de l'équipe Rudder (DEC-046, DEC-047) : application distincte de la PWA
 * artisan (config Vite séparée, sans service worker), servie à part et jamais publiée avec elle.
 */
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
    mutations: { retry: 0 },
  },
})
const routeur = createBrowserRouter(routesBackoffice)

const racine = document.getElementById('root')
if (!racine) throw new Error('Élément #root introuvable')

createRoot(racine).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <FournisseurEquipe>
        <RouterProvider router={routeur} />
      </FournisseurEquipe>
    </QueryClientProvider>
  </StrictMode>,
)
