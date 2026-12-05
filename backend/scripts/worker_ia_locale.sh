#!/usr/bin/env bash
# Worker IA avec une IA 100 % locale (DEC-048), lancé hors Docker depuis backend/ :
#   - transcription : whisper.cpp, service compose `whisper` (profil ia-local), 127.0.0.1:8090 ;
#   - extraction    : Ollama installé sur la machine (127.0.0.1:11434), modèle qwen2.5:7b.
# L'audio et le texte ne quittent pas la machine. Base, S3 : ceux du .env (comme pytest).
#
#   docker compose --profile ia-local up -d whisper    # une fois (modèle téléchargé au 1er lancement)
#   ollama pull qwen2.5:7b                              # une fois
#   scripts/worker_ia_locale.sh --verifier              # contrôle seul, ne traite rien
#   scripts/worker_ia_locale.sh                         # traite la file de la base du .env
#
# ATTENTION : sans --verifier, le worker réclame TOUTES les demandes en attente de la base
# désignée par DATABASE_URL_APP (la base de développement en local). Arrêter d'abord le
# conteneur `worker` (profil ia) : deux workers se partageraient la file.
# Réglages modifiables par l'environnement : AI_LLM_MODEL, AI_STT_BASE_URL, AI_LLM_BASE_URL,
# AI_TIMEOUT_SECONDS, AI_MAX_TENTATIVES, WORKER_BAIL_MINUTES.
set -euo pipefail
cd "$(dirname "$0")/.."

export AI_STT_PROVIDER=whisper_cpp
export AI_STT_BASE_URL="${AI_STT_BASE_URL:-http://127.0.0.1:${WHISPER_PORT:-8090}}"
export AI_LLM_PROVIDER=compatible_openai
export AI_LLM_BASE_URL="${AI_LLM_BASE_URL:-http://127.0.0.1:11434/v1}"
export AI_LLM_MODEL="${AI_LLM_MODEL:-qwen2.5:7b}"
export AI_LLM_LOCALISATION=local
export AI_LLM_SORTIE="${AI_LLM_SORTIE:-json_schema}"
# Sur processeur seul, une extraction prend 30 à 90 s : délai large, bail allongé en
# conséquence (le registre exige un traitement complet plus court que le bail).
export AI_TIMEOUT_SECONDS="${AI_TIMEOUT_SECONDS:-240}"
export AI_MAX_TENTATIVES="${AI_MAX_TENTATIVES:-2}"
export WORKER_BAIL_MINUTES="${WORKER_BAIL_MINUTES:-20}"

echec() { echo "IA locale : $1" >&2; exit 1; }

curl -sf -o /dev/null --max-time 5 "${AI_STT_BASE_URL}/" \
  || echec "whisper.cpp injoignable sur ${AI_STT_BASE_URL} (docker compose --profile ia-local up -d whisper ; premier lancement : téléchargement du modèle)."
racine_ollama="${AI_LLM_BASE_URL%/v1}"
modeles="$(curl -sf --max-time 5 "${racine_ollama}/api/tags")" \
  || echec "Ollama injoignable sur ${racine_ollama} (systemctl status ollama)."
grep -q "\"${AI_LLM_MODEL}\"" <<<"${modeles}" \
  || echec "modèle ${AI_LLM_MODEL} absent d'Ollama (ollama pull ${AI_LLM_MODEL})."

# Configuration contrôlée par le registre (mêmes règles que le conteneur worker, DEC-044).
.venv/bin/python -c "from app.modules.m2_ia.fournisseurs import fournisseurs; fournisseurs()" \
  || echec "configuration refusée (voir le message ci-dessus)."
echo "IA locale prête : whisper.cpp (${AI_STT_BASE_URL}) + ${AI_LLM_MODEL} (${racine_ollama})."

if [[ "${1:-}" == "--verifier" ]]; then
  exit 0
fi

# Modèle gardé en mémoire (DEC-050) : sans cela, Ollama le décharge après 5 min d'inactivité
# et la dictée suivante attend son rechargement (jusqu'à 2 min sur processeur). Préchargé au
# démarrage, puis rafraîchi toutes les 4 min tant que le worker tourne.
garder_au_chaud() {
  curl -sf -o /dev/null --max-time 300 "${racine_ollama}/api/generate" \
    -d "{\"model\": \"${AI_LLM_MODEL}\", \"keep_alive\": \"10m\"}" || true
}
echo "Chargement du modèle ${AI_LLM_MODEL} en mémoire…"
garder_au_chaud
( while sleep 240; do garder_au_chaud; done ) &
maintien=$!
trap 'kill "${maintien}" 2>/dev/null || true' EXIT
.venv/bin/python -m app.modules.m2_ia.worker
