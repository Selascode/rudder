import { Navigate, Outlet, type RouteObject, useLocation } from 'react-router'
import { Gabarit } from './composants/Gabarit'
import { Connexion } from './pages/Connexion'
import { Feedbacks } from './pages/Feedbacks'
import { Journal } from './pages/Journal'
import { NouveauPilote } from './pages/NouveauPilote'
import { Parametres } from './pages/Parametres'
import { Pilotes } from './pages/Pilotes'
import { useSessionEquipe } from './session'

/** Écrans réservés à un membre connecté ; sinon connexion, puis retour à l'écran demandé. */
function RouteEquipe() {
  const { membre } = useSessionEquipe()
  const location = useLocation()
  if (!membre) return <Navigate to="/connexion" replace state={{ retour: location.pathname + location.search }} />
  return <Outlet />
}

export const routesBackoffice: RouteObject[] = [
  { path: '/connexion', element: <Connexion /> },
  {
    element: <RouteEquipe />,
    children: [
      {
        element: <Gabarit />,
        children: [
          { path: '/pilotes', element: <Pilotes /> },
          { path: '/feedbacks', element: <Feedbacks /> },
          { path: '/journal', element: <Journal /> },
          { path: '/parametres', element: <Parametres /> },
        ],
      },
      // B02 : gabarit plein écran à panneau sombre, sans barre latérale.
      { path: '/pilotes/nouveau', element: <NouveauPilote /> },
    ],
  },
  { path: '*', element: <Navigate to="/pilotes" replace /> },
]
