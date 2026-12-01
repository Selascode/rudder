import { createBrowserRouter, Navigate } from 'react-router'
import { RouteProtegee } from './auth/RouteProtegee'
import { Connexion } from './m1/pages/Connexion'
import { Inscription } from './m1/pages/Inscription'
import { LienExpire } from './m1/pages/LienExpire'
import { VerificationEmail } from './m1/pages/VerificationEmail'
import { VerificationEnvoyee } from './m1/pages/VerificationEnvoyee'
import { Accueil } from './pages/Accueil'

/** Les chemins /verification-email est fixé par le backend (lien des emails, core/mail.py). */
export const routes = [
  { path: '/', element: <Navigate to="/accueil" replace /> },
  { path: '/connexion', element: <Connexion /> },
  { path: '/inscription', element: <Inscription /> },
  { path: '/verification-envoyee', element: <VerificationEnvoyee /> },
  { path: '/verification-email', element: <VerificationEmail /> },
  { path: '/lien-expire', element: <LienExpire /> },
  { path: '/accueil', element: <RouteProtegee><Accueil /></RouteProtegee> },
  { path: '*', element: <Navigate to="/" replace /> },
]

export const routeur = createBrowserRouter(routes)
