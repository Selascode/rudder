# Déploiement multi-plateforme Rudder : Web (PWA), App Store (iOS) et Google Play (Android)

Une seule base de code React/TypeScript (`frontend/`) génère les **3 cibles** :

| Plateforme | Commande de build | Sortie | Distribution |
| --- | --- | --- | --- |
| **Web / PWA** | `npm run build` | `frontend/dist/` (avec Service Worker) | HTTPS + installation sur l'écran d'accueil |
| **Android** | `npm run cap:sync:android` | `frontend/android/` (Capacitor) | Google Play Store (AAB) / Firebase App Distribution |
| **iOS** | `npm run cap:sync:ios` | `frontend/ios/` (Capacitor) | App Store / Apple TestFlight |

---

## 1. Architecture technique mise en place

- **URL de l'API** : pilotée partout par `VITE_API_BASE_URL` (`frontend/src/config.ts`, y compris les liens PDF publics `/public/devis/:jeton`).
- **Cookies de session (`HttpOnly` refresh token)** : `CapacitorHttp` est activé dans `frontend/capacitor.config.ts`. Les appels réseau sur iOS/Android passent par la pile HTTP native (`URLSession` / `HttpURLConnection`), évitant les blocages ITP / CORS des WebViews tout en conservant `SameSite=Lax` côté backend (`REFRESH_COOKIE_SAMESITE`).
- **Service Worker** : activé uniquement pour le Web (`npm run build`), désactivé automatiquement pour les builds natifs (`CAPACITOR=1` dans `npm run build:mobile`).
- **Partage natif PDF** : `frontend/src/m6/partage.ts` écrit temporairement le fichier dans `Directory.Cache` via `@capacitor/filesystem` et ouvre la feuille de partage système via `@capacitor/share`.
- **Zones sûres (notch / barre de gestes)** : gérées dans `EnTeteEcran.tsx`, `EnTeteCompact.tsx` et `BarreActions.tsx`.
- **Permissions natives préconfigurées** :
  - iOS (`frontend/ios/App/App/Info.plist`) : `NSMicrophoneUsageDescription`, `NSCameraUsageDescription`, `NSPhotoLibraryUsageDescription`.
  - Android (`frontend/android/app/src/main/AndroidManifest.xml`) : `INTERNET`, `RECORD_AUDIO`, `CAMERA`, `MODIFY_AUDIO_SETTINGS`.

---

## 2. Prérequis de build production mobile

Avant de générer un binaire pour les stores, construire le bundle avec l'URL publique HTTPS de l'API :

```bash
cd frontend
VITE_API_BASE_URL=https://api.rudder.fr npm run build:mobile
npx cap sync
```

Côté backend (`.env` de production), inclure les origines Capacitor dans `CORS_ORIGINS` :

```env
CORS_ORIGINS=https://app.rudder.fr,capacitor://localhost,https://localhost
REFRESH_COOKIE_SECURE=true
REFRESH_COOKIE_SAMESITE=lax
```

---

## 3. Générer les icônes et écrans de démarrage (Assets)

Placer un logo carré `1024x1024` (`resources/icon.png`) et un splash `2732x2732` (`resources/splash.png`, fond `#17243A`) dans `frontend/resources/`, puis exécuter :

```bash
cd frontend
npx @capacitor/assets generate --iconBackgroundColor '#17243A' --splashBackgroundColor '#17243A'
```

---

## 4. Publier sur Google Play Store (Android)

Prérequis : **Android Studio** + **Java 21+** (`JAVA_HOME` configuré) + compte Google Play Console.

1. Synchroniser le build mobile :
   ```bash
   cd frontend
   VITE_API_BASE_URL=https://api.rudder.fr npm run cap:sync:android
   ```
2. Ouvrir Android Studio :
   ```bash
   npm run cap:android
   ```
3. Créer un keystore de signature (`release-keystore.jks`, **à sauvegarder hors Git**) et générer un **Android App Bundle (`.aab`)** via `Build > Generate Signed Bundle / APK` (ou `./gradlew bundleRelease` depuis `frontend/android/`).
4. Téléverser l'`.aab` dans **Google Play Console** :
   - Commencer par **Tests internes (Internal testing)** pour vos collègues (disponible en ~5 minutes, sans délai de validation publique).
   - Passer ensuite en **Tests fermés** puis **Production**.

---

## 5. Publier sur Apple App Store & TestFlight (iOS)

Prérequis : **macOS** avec **Xcode 16+**, un **Apple Developer Account** (99 $/an).

1. Synchroniser le build mobile :
   ```bash
   cd frontend
   VITE_API_BASE_URL=https://api.rudder.fr npm run cap:sync:ios
   ```
2. Ouvrir Xcode :
   ```bash
   npm run cap:ios
   ```
3. Dans **Signing & Capabilities** (`App` target) :
   - Sélectionner votre **Team** et vérifier le Bundle Identifier `fr.rudder.app`.
   - Incrémenter `Version` (`1.0.0`) et `Build` (`1`).
4. Archiver (`Product > Archive` sur cible **Any iOS Device (arm64)**) puis **Distribute App > App Store Connect**.
5. Dans **App Store Connect** :
   - Activer **TestFlight > Testeurs internes** pour partager immédiatement avec vos collègues (sans attente d'App Review Apple).
   - Remplir la fiche App Store (captures iPhone/iPad, URL politique de confidentialité `/confidentialite`, compte de démonstration pour les reviewers Apple).

> **Conformité App Store / Google Play déjà couverte dans Rudder** :
> - Suppression de compte autonome intégrée dans **Mon compte** (`POST /me/cloturer`, exigence obligatoire Apple 5.1.1(v)).
> - Politique de confidentialité et CGU accessibles dans l'app.
