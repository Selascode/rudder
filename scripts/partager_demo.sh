#!/usr/bin/env bash
# Expose l'instance locale de Rudder (frontend Vite + proxy /api) via un tunnel HTTPS Cloudflare
# afin de partager l'application à vos collègues sur PC et mobile (micro + PWA actifs).

set -euo pipefail

PORT_FRONTEND="${PORT_FRONTEND:-5173}"
PORT_API="${PORT_API:-8000}"

if ! command -v cloudflared >/dev/null 2>&1; then
  echo "Erreur : 'cloudflared' est introuvable dans le PATH." >&2
  echo "Installez Cloudflare Tunnel : https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/" >&2
  exit 1
fi

if ! curl -fsS "http://127.0.0.1:${PORT_API}/health" >/dev/null 2>&1; then
  echo "Attention : l'API backend ne répond pas encore sur http://127.0.0.1:${PORT_API}/health." >&2
  echo "Démarrez-la d'abord (ex. docker compose up -d api postgres s3 mail)." >&2
  exit 1
fi

if ! curl -fsS "http://127.0.0.1:${PORT_FRONTEND}/" >/dev/null 2>&1; then
  echo "Attention : le serveur Vite ne répond pas sur http://127.0.0.1:${PORT_FRONTEND}." >&2
  echo "Démarrez-le dans un autre terminal : cd frontend && npm run dev" >&2
  exit 1
fi

echo "=== Rudder — Tunnel de partage collègue (HTTPS) ==="
echo "API locale détectée  : http://127.0.0.1:${PORT_API}"
echo "Frontend détecté     : http://127.0.0.1:${PORT_FRONTEND}"
echo ""
echo "Une URL publique https://*.trycloudflare.com va s'afficher ci-dessous."
echo "Partagez-la à vos collègues : le micro, la PWA et le bouton « Avis bêta » fonctionnent directement."
echo "Appuyez sur Ctrl+C pour fermer le tunnel lorsque le test est terminé."
echo ""

exec cloudflared tunnel --url "http://127.0.0.1:${PORT_FRONTEND}"
