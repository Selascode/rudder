import type { ReactNode } from 'react'
import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'
import { RouteProtegee } from './auth/RouteProtegee'
import { AccepterConditions } from './m1/pages/AccepterConditions'
import { AccepterInvitation } from './m1/pages/AccepterInvitation'
import { Confidentialite } from './m1/pages/Confidentialite'
import { Connexion } from './m1/pages/Connexion'
import { ConsentementDictee } from './m1/pages/ConsentementDictee'
import { DicteeRefusee } from './m1/pages/DicteeRefusee'
import { Equipe } from './m1/pages/Equipe'
import { Inscription } from './m1/pages/Inscription'
import { LienExpire } from './m1/pages/LienExpire'
import { MonCompte } from './m1/pages/MonCompte'
import { MotDePasseOublie } from './m1/pages/MotDePasseOublie'
import { NouveauMotDePasse } from './m1/pages/NouveauMotDePasse'
import { Parametres } from './m1/pages/Parametres'
import { VerificationEmail } from './m1/pages/VerificationEmail'
import { VerificationEnvoyee } from './m1/pages/VerificationEnvoyee'
import { EtapeAssurance } from './m1/onboarding/EtapeAssurance'
import { EtapeIdentite } from './m1/onboarding/EtapeIdentite'
import { EtapePaiement } from './m1/onboarding/EtapePaiement'
import { EditionFacture } from './m10/pages/EditionFacture'
import { ListeFactures } from './m10/pages/ListeFactures'
import { Catalogue } from './m3/pages/Catalogue'
import { FichePrestation, NouvellePrestation } from './m3/pages/FichePrestation'
import { ImportCatalogue } from './m3/pages/ImportCatalogue'
import { ImportPdfCatalogue } from './m3/pages/ImportPdfCatalogue'
import { Prestations } from './m3/pages/Prestations'
import { Clients } from './m4/pages/Clients'
import { ModifierChantier, NouveauChantier } from './m4/pages/FicheChantier'
import { FicheClient } from './m4/pages/FicheClient'
import { ModifierClient, NouveauClient } from './m4/pages/FormulaireClient'
import { ChoixPrestations } from './m5/pages/ChoixPrestations'
import { ClientDevis } from './m5/pages/ClientDevis'
import { Revision } from './m5/pages/Revision'
import { ConditionsDevis } from './m5/pages/ConditionsDevis'
import { EditionDevis } from './m5/pages/EditionDevis'
import { LigneDevis } from './m5/pages/LigneDevis'
import { ListeDevis } from './m5/pages/ListeDevis'
import { Recapitulatif } from './m5/pages/Recapitulatif'
import { RetourClient } from './m5/pages/RetourClient'
import { ApercuDevis } from './m6/pages/ApercuDevis'
import { EnvoiDevis } from './m6/pages/EnvoiDevis'
import { ReponsePublique } from './m6/pages/ReponsePublique'
import { Accueil } from './pages/Accueil'
import { Planning } from './planning/pages/Planning'
import {
  AccueilMarketing,
  PageCommentCaMarche,
  PageFonctionnalites,
  PageTarifs,
} from './pages/marketing'
import { NouveauDevis } from './pages/NouveauDevis'
import { Dictees } from './m2/pages/Dictees'
import { SuiviDictee } from './m2/pages/SuiviDictee'
import { PageErreur } from './pages/PageErreur'

/** Routes publiques du site vitrine Rudder. */
export const routesPubliques: RouteObject[] = [
  { path: '/', element: <AccueilMarketing /> },
  { path: '/fonctionnalites', element: <PageFonctionnalites /> },
  { path: '/comment-ca-marche', element: <PageCommentCaMarche /> },
  { path: '/tarifs', element: <PageTarifs /> },
  { path: '/public/devis/:jeton', element: <ReponsePublique /> },
  { path: '/invitation-collaborateur', element: <AccepterInvitation /> },
]

/**
 * Écrans protégés : montés sous `/app/*` et, à l'identique, à la racine (alias, liens
 * internes). Une seule liste pour que les deux arbres ne divergent jamais. `horsLigne` :
 * ouvert aussi sans réseau (DEC-042), sans rien lire du serveur.
 */
const ecransProteges: Array<{ path: string; element: ReactNode; horsLigne?: boolean; sansPorte?: boolean }> = [
  { path: 'conditions', element: <AccepterConditions />, sansPorte: true },
  { path: 'accueil', element: <Accueil />, horsLigne: true },
  { path: 'devis', element: <ListeDevis />, horsLigne: true },
  { path: 'devis/nouveau', element: <NouveauDevis />, horsLigne: true },
  { path: 'devis/catalogue', element: <ChoixPrestations /> },
  { path: 'devis/dictees', element: <Dictees />, horsLigne: true },
  { path: 'devis/dictees/:id', element: <SuiviDictee /> },
  { path: 'devis/:id', element: <EditionDevis />, horsLigne: true },
  { path: 'devis/:id/client', element: <ClientDevis /> },
  { path: 'devis/:id/revision', element: <Revision /> },
  { path: 'devis/:id/revision/:etape', element: <Revision /> },
  { path: 'devis/:id/catalogue', element: <ChoixPrestations /> },
  { path: 'devis/:id/lignes/nouvelle', element: <LigneDevis /> },
  { path: 'devis/:id/lignes/:ligneId', element: <LigneDevis /> },
  { path: 'devis/:id/recapitulatif', element: <Recapitulatif /> },
  { path: 'devis/:id/conditions', element: <ConditionsDevis /> },
  { path: 'devis/:id/retour', element: <RetourClient /> },
  { path: 'devis/:id/apercu', element: <ApercuDevis /> },
  { path: 'devis/:id/envoyer', element: <EnvoiDevis /> },
  { path: 'factures', element: <ListeFactures /> },
  { path: 'factures/nouvelle', element: <EditionFacture /> },
  { path: 'factures/:id', element: <EditionFacture /> },
  { path: 'consentement-dictee', element: <ConsentementDictee /> },
  { path: 'consentement-dictee/refus', element: <DicteeRefusee /> },
  { path: 'confidentialite', element: <Confidentialite /> },
  { path: 'mon-compte', element: <MonCompte /> },
  { path: 'parametres', element: <Parametres /> },
  { path: 'parametres/equipe', element: <Equipe /> },
  { path: 'planning', element: <Planning /> },
  { path: 'catalogue', element: <Catalogue />, horsLigne: true },
  { path: 'catalogue/import', element: <ImportCatalogue /> },
  { path: 'catalogue/import-pdf', element: <ImportPdfCatalogue /> },
  { path: 'catalogue/prestations', element: <Prestations />, horsLigne: true },
  { path: 'catalogue/prestations/nouvelle', element: <NouvellePrestation /> },
  { path: 'catalogue/prestations/:id', element: <FichePrestation /> },
  { path: 'clients', element: <Clients />, horsLigne: true },
  { path: 'clients/nouveau', element: <NouveauClient /> },
  { path: 'clients/:id', element: <FicheClient />, horsLigne: true },
  { path: 'clients/:id/modifier', element: <ModifierClient /> },
  { path: 'clients/:id/chantiers/nouveau', element: <NouveauChantier /> },
  { path: 'clients/:id/chantiers/:chantierId', element: <ModifierChantier /> },
  { path: 'onboarding/entreprise', element: <EtapeIdentite /> },
  { path: 'onboarding/assurance', element: <EtapeAssurance /> },
  { path: 'onboarding/paiement', element: <EtapePaiement /> },
]

const proteger = (prefixe: string) =>
  ecransProteges.map(({ path, element, horsLigne, sansPorte }) => ({
    path: `${prefixe}${path}`,
    element: (
      <RouteProtegee horsLigne={horsLigne} sansPorte={sansPorte}>
        {element}
      </RouteProtegee>
    ),
  }))

/** Écrans internes de l'application PWA (montés sous `/app/*`). */
const ecransPwa: RouteObject[] = [
  { index: true, element: <Navigate to="/app/accueil" replace /> },
  { path: 'connexion', element: <Connexion /> },
  { path: 'inscription', element: <Inscription /> },
  { path: 'verification-envoyee', element: <VerificationEnvoyee /> },
  { path: 'verification-email', element: <VerificationEmail /> },
  { path: 'lien-expire', element: <LienExpire /> },
  { path: 'mot-de-passe-oublie', element: <MotDePasseOublie /> },
  { path: 'reinitialisation-mot-de-passe', element: <NouveauMotDePasse /> },
  ...proteger(''),
  { path: 'onboarding', element: <Navigate to="/app/onboarding/entreprise" replace /> },
  { path: '*', element: <Navigate to="/app/accueil" replace /> },
]

/**
 * Routes de l'application PWA :
 * - Espace principal sous `/app/*`
 * - Alias historiques à la racine pour les liens d'emails backend (`/verification-email`,
 *   `/reinitialisation-mot-de-passe`) et la compatibilité ascendante des écrans PWA existants.
 */
export const routesApplication: RouteObject[] = [
  { path: '/app', children: ecransPwa },
  { path: '/connexion', element: <Connexion /> },
  { path: '/inscription', element: <Inscription /> },
  { path: '/verification-envoyee', element: <VerificationEnvoyee /> },
  { path: '/verification-email', element: <VerificationEmail /> },
  { path: '/lien-expire', element: <LienExpire /> },
  { path: '/mot-de-passe-oublie', element: <MotDePasseOublie /> },
  { path: '/reinitialisation-mot-de-passe', element: <NouveauMotDePasse /> },
  ...proteger('/'),
  { path: '/onboarding', element: <Navigate to="/onboarding/entreprise" replace /> },
]

/**
 * Route racine sans chemin : son errorElement (PageErreur) intercepte toute erreur de rendu.
 */
export const routes: RouteObject[] = [
  {
    errorElement: <PageErreur />,
    children: [
      ...routesPubliques,
      ...routesApplication,
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
]

export const routeur = createBrowserRouter(routes)
