import '@fontsource/plus-jakarta-sans/500.css'
import '@fontsource/plus-jakarta-sans/600.css'
import '@fontsource/plus-jakarta-sans/700.css'
import '@fontsource/plus-jakarta-sans/800.css'
import './index.css'

import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { queryClient } from './api/queryClient'
import App from './App.tsx'
import { FournisseurSession } from './auth/FournisseurSession'
import { initialiserAppNative } from './plateforme'

initialiserAppNative()

const racine = document.getElementById('root')
if (!racine) throw new Error('Élément #root introuvable')

createRoot(racine).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <FournisseurSession>
        <App />
      </FournisseurSession>
    </QueryClientProvider>
  </StrictMode>,
)
