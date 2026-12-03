import { createBrowserRouter, Navigate } from 'react-router'
import { RouteProtegee } from './auth/RouteProtegee'
import { Confidentialite } from './m1/pages/Confidentialite'
import { Connexion } from './m1/pages/Connexion'
import { ConsentementDictee } from './m1/pages/ConsentementDictee'
import { DicteeRefusee } from './m1/pages/DicteeRefusee'
import { Inscription } from './m1/pages/Inscription'
import { LienExpire } from './m1/pages/LienExpire'
import { MotDePasseOublie } from './m1/pages/MotDePasseOublie'
import { NouveauMotDePasse } from './m1/pages/NouveauMotDePasse'
import { VerificationEmail } from './m1/pages/VerificationEmail'
import { VerificationEnvoyee } from './m1/pages/VerificationEnvoyee'
import { EtapeAssurance } from './m1/onboarding/EtapeAssurance'
import { EtapeIdentite } from './m1/onboarding/EtapeIdentite'
import { EtapePaiement } from './m1/onboarding/EtapePaiement'
import { Catalogue } from './m3/pages/Catalogue'
import { FichePrestation, NouvellePrestation } from './m3/pages/FichePrestation'
import { ImportCatalogue } from './m3/pages/ImportCatalogue'
import { Prestations } from './m3/pages/Prestations'
import { Clients } from './m4/pages/Clients'
import { ModifierChantier, NouveauChantier } from './m4/pages/FicheChantier'
import { FicheClient } from './m4/pages/FicheClient'
import { ModifierClient, NouveauClient } from './m4/pages/FormulaireClient'
import { Accueil } from './pages/Accueil'
import { NouveauDevis } from './pages/NouveauDevis'
import { PageErreur } from './pages/PageErreur'

/**
 * /verification-email et /reinitialisation-mot-de-passe sont fixés par le backend (liens des emails, core/mail.py).
 * Route racine sans chemin : son errorElement (PageErreur) intercepte toute erreur de rendu des écrans.
 */
const ecrans = [
  { path: '/', element: <Navigate to="/accueil" replace /> },
  { path: '/connexion', element: <Connexion /> },
  { path: '/inscription', element: <Inscription /> },
  { path: '/verification-envoyee', element: <VerificationEnvoyee /> },
  { path: '/verification-email', element: <VerificationEmail /> },
  { path: '/lien-expire', element: <LienExpire /> },
  { path: '/mot-de-passe-oublie', element: <MotDePasseOublie /> },
  { path: '/reinitialisation-mot-de-passe', element: <NouveauMotDePasse /> },
  { path: '/accueil', element: <RouteProtegee><Accueil /></RouteProtegee> },
  { path: '/devis/nouveau', element: <RouteProtegee><NouveauDevis /></RouteProtegee> },
  { path: '/consentement-dictee', element: <RouteProtegee><ConsentementDictee /></RouteProtegee> },
  { path: '/consentement-dictee/refus', element: <RouteProtegee><DicteeRefusee /></RouteProtegee> },
  { path: '/confidentialite', element: <RouteProtegee><Confidentialite /></RouteProtegee> },
  { path: '/catalogue', element: <RouteProtegee><Catalogue /></RouteProtegee> },
  { path: '/catalogue/import', element: <RouteProtegee><ImportCatalogue /></RouteProtegee> },
  { path: '/catalogue/prestations', element: <RouteProtegee><Prestations /></RouteProtegee> },
  { path: '/catalogue/prestations/nouvelle', element: <RouteProtegee><NouvellePrestation /></RouteProtegee> },
  { path: '/catalogue/prestations/:id', element: <RouteProtegee><FichePrestation /></RouteProtegee> },
  { path: '/clients', element: <RouteProtegee><Clients /></RouteProtegee> },
  { path: '/clients/nouveau', element: <RouteProtegee><NouveauClient /></RouteProtegee> },
  { path: '/clients/:id', element: <RouteProtegee><FicheClient /></RouteProtegee> },
  { path: '/clients/:id/modifier', element: <RouteProtegee><ModifierClient /></RouteProtegee> },
  { path: '/clients/:id/chantiers/nouveau', element: <RouteProtegee><NouveauChantier /></RouteProtegee> },
  { path: '/clients/:id/chantiers/:chantierId', element: <RouteProtegee><ModifierChantier /></RouteProtegee> },
  { path: '/onboarding', element: <Navigate to="/onboarding/entreprise" replace /> },
  { path: '/onboarding/entreprise', element: <RouteProtegee><EtapeIdentite /></RouteProtegee> },
  { path: '/onboarding/assurance', element: <RouteProtegee><EtapeAssurance /></RouteProtegee> },
  { path: '/onboarding/paiement', element: <RouteProtegee><EtapePaiement /></RouteProtegee> },
  { path: '*', element: <Navigate to="/" replace /> },
]

export const routes = [{ errorElement: <PageErreur />, children: ecrans }]

export const routeur = createBrowserRouter(routes)
