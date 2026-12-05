#!/usr/bin/env bash
# Certificat HTTPS auto-signé pour essayer la PWA sur un téléphone du même Wi-Fi (DEC-050).
# Le micro n'est autorisé que sur une page sécurisée : http://<ip> ne suffit pas.
# Fichiers dans frontend/.certificats/ (ignorés par git, jamais à commiter).
#   scripts/certificat-telephone.sh            # adresse IP du Wi-Fi détectée
#   scripts/certificat-telephone.sh 10.0.0.12  # ou imposée
set -euo pipefail
cd "$(dirname "$0")/.."
ip_lan="${1:-$(ip -4 route get 1.1.1.1 | awk '{for (i = 1; i < NF; i++) if ($i == "src") print $(i + 1)}')}"
[[ -n "${ip_lan}" ]] || { echo "Adresse IP du Wi-Fi introuvable : passez-la en argument." >&2; exit 1; }
mkdir -p .certificats
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=Rudder local" \
  -keyout .certificats/telephone.key -out .certificats/telephone.crt \
  -addext "subjectAltName=IP:${ip_lan},DNS:localhost" 2>/dev/null
chmod 600 .certificats/telephone.key
echo "Certificat créé pour ${ip_lan} (30 jours). Lancez : npm run telephone"
echo "Puis, sur le téléphone : https://${ip_lan}:5174 (accepter l'avertissement une fois)."
