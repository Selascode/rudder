import { createBrowserRouter, Navigate, RouterProvider } from 'react-router'
import { PageErreur } from './pages/PageErreur'
import { routesApplication, routesPubliques } from './routes'

/**
 * Routeur principal de Rudder :
 * - Routes publiques vitrine (`/`, `/fonctionnalites`, `/comment-ca-marche`, `/tarifs`)
 * - Routes de l'application PWA (`/app/*` + compatibilité des liens emails backend)
 */
const routeurPrincipal = createBrowserRouter([
  {
    errorElement: <PageErreur />,
    children: [
      ...routesPubliques,
      ...routesApplication,
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])

export default function App() {
  return <RouterProvider router={routeurPrincipal} />
}
