# Partager Rudder à vos collègues et centraliser leurs feedbacks

Trois canaux complémentaires sont prêts selon votre besoin : du test immédiat en 2 minutes depuis votre poste jusqu'aux bêtas mobiles sur iPhone et Android.

---

## Option 1 — Partage immédiat (2 min, 0 €) : lien HTTPS éphémère (`cloudflared`)

Idéal pour une démo ou une session de test en direct avec des collègues sur leur **téléphone** ou **PC**. Comme Cloudflare fournit un certificat **HTTPS** valide, le microphone (dictée vocale) et l'installation en PWA fonctionnent même sur iPhone/Android sans rien configurer.

1. Démarrer l'infrastructure et l'API :
   ```bash
   docker compose up -d
   # Optionnel : créer / réinitialiser les comptes testeurs de l'équipe en local
   cd backend && uv run python -m scripts.creer_comptes_test && cd ..
   ```
2. Démarrer le serveur frontend dans un terminal :
   ```bash
   cd frontend && npm run dev
   ```
3. Lancer le tunnel HTTPS dans un second terminal :
   ```bash
   ./scripts/partager_demo.sh
   ```
4. Copier l'URL `https://<sous-domaine>.trycloudflare.com` affichée et l'envoyer par Slack/Teams/WhatsApp.

> **Bon à savoir** : Vite proxie déjà `/api/*` vers le backend local et réécrit les cookies de session. L'URL reste active tant que votre terminal reste ouvert (`Ctrl+C` pour couper).

---

## Option 2 — Accès permanent 24/7 : environnement de recette HTTPS (PWA)

Pour laisser vos collègues tester librement toute la semaine :

- Déployer la stack (`docker-compose.yml` + reverse proxy Caddy/Traefik/Nginx en HTTPS sur un sous-domaine du type `recette.rudder.fr`).
- Laisser le bouton **Avis bêta** actif (actif par défaut, désactivable plus tard avec `VITE_FEEDBACK_BETA=false`).
- Vos collègues peuvent ajouter l'application sur l'écran d'accueil (Chrome Android → *Installer l'application*, Safari iOS → *Partager > Sur l'écran d'accueil*).

---

## Option 3 — Versions mobiles natives installables (iOS & Android)

Voir [docs/DEPLOIEMENT_MOBILE_STORES.md](./DEPLOIEMENT_MOBILE_STORES.md) pour la génération via Capacitor :

- **iPhone / iPad (App Store → TestFlight)** :
  - Utiliser **Testeurs internes** dans App Store Connect (jusqu'à 100 collègues, disponible immédiatement sans attendre de validation Apple).
  - Bonus TestFlight : vos collègues peuvent secouer le téléphone ou faire une capture d'écran pour envoyer directement une capture annotée + logs système.
- **Android (Google Play → Tests internes, ou Firebase App Distribution)** :
  - **Google Play Console > Tests internes** : jusqu'à 100 testeurs par lien d'invitation (disponible en quelques minutes sans délai de review).
  - **Firebase App Distribution** : idéal pour distribuer directement un `.apk`/`.aab` par email avant même d'ouvrir la fiche Play Store publique.

---

## Comment les collègues envoient leurs feedbacks (intégré dans l'app)

Une fois connectés sur Rudder, vos collègues voient un bouton flottant **`Avis bêta`** en bas à droite de chaque écran (Web, PWA, iOS et Android) :

1. Ils choisissent le type : **Bug**, **Ergonomie / UX**, **Idée** ou **Autre**.
2. Ils mettent éventuellement une note de **1 à 5** et écrivent leur remarque.
3. L'application joint automatiquement : l'**écran exact** (`/devis/nouveau`, `/factures`, etc.), la **plateforme** (`web` / `ios` / `android`) et la **taille d'écran** (`390x844`, `1440x900`…).

### Où consulter tous les retours ?

Connectez-vous au **back-office équipe** (`frontend/backoffice.html` / `npm run dev:backoffice`) puis ouvrez l'onglet **`Retours bêta`** (`/feedbacks`) : tous les retours y sont regroupés, filtrables par catégorie et recherchables par mot-clé, page ou testeur.

---

## Scénario de test suggéré à envoyer aux collègues (5 min)

> « Merci de tester Rudder ! Crée ton compte (ou connecte-toi avec l'accès pilote fourni), puis essaie ces 4 étapes :
> 1. Complète rapidement l'entreprise (essaie l'auto-remplissage par SIRET).
> 2. Crée un devis à la **voix** ou au **clavier** depuis l'accueil.
> 3. Vérifie le devis généré, clique sur **Aperçu / Envoyer** puis ouvre le **lien public client** pour tester la **signature tactile + code OTP**.
> 4. Dès qu'un écran te semble confus, lent ou qu'un bug apparaît, clique sur **Avis bêta** en bas à droite ! »
