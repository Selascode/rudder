---
name: devis-compliance
description: Vérifie la conformité métier et légale sur les modules m2_ia, m5_devis et m6_documents (zéro prix inventé par l'IA, calculs decimal.Decimal, numérotation sans trou, immuabilité, mentions légales B2B/B2C et purge RGPD).
---

# Contrôle de conformité Devis, IA & PDF (RG_01 à RG_05, RG_07)

À exécuter sur toute modification des modules `m2_ia`, `m5_devis`, `m6_documents` ou `m8_jobs`.

## Points de contrôle obligatoires

1. **Pipeline IA (`m2_ia`) — RG_02 & RGPD**
   - Le prompt LLM interdit explicitement d'inventer ou d'estimer un prix unitaire.
   - Toute ligne non rapprochée du catalogue de l'artisan (`m3_catalogue` + alias) sort avec `prix_unitaire_ht = None` et un indicateur visuel « Prix à renseigner ».
   - Le consentement RGPD (US-42) est vérifié avant toute ingestion vocale.
   - L'audio brut et la transcription sont horodatés pour la purge automatique `m8_jobs` (≤ 7 jours).

2. **Moteur financier (`m5_devis`) — RG_03**
   - Aucun type `float` utilisé dans les calculs de lignes, remises, HT, TVA multi-taux ou TTC.
   - Tous les calculs utilisent `decimal.Decimal` avec arrondi `ROUND_HALF_UP` à `Decimal("0.01")`.
   - Des tests `pytest` couvrent : TVA 0 % (auto-entrepreneur / autoliquidation), 5,5 %, 10 %, 20 %, TVA mixte sur un même devis, et quantités décimales (ex. `2.75 m²`).

3. **Cycle de vie, numérotation & immuabilité (`m5_devis`) — RG_01, RG_04, RG_05**
   - Impossible de passer un devis en statut `VALIDE` sans action explicite de l'utilisateur et sans que toutes les lignes aient un prix renseigné.
   - Attribution du numéro séquentiel uniquement à la validation, via verrouillage transactionnel par entreprise (zéro trou, zéro doublon en accès concurrent).
   - Un devis `VALIDE` ou `ENVOYE` est strictement en lecture seule ; toute modification crée une nouvelle version liée.

4. **Génération PDF & Partage (`m6_documents`) — RG_07**
   - Les mentions obligatoires B2B et B2C (SIRET, assurance décennale, durée de validité, rétractation/médiation si particulier, mention TVA) sont codées en dur dans le template HTML WeasyPrint.
   - Une fois généré à la validation, le PDF est figé dans le bucket S3 `pdfs/` cloisonné par `entreprise_id`.
   - Le lien public `/public/devis/{token}` stocke uniquement le `token_hash` en base et n'expose aucune autre donnée de l'entreprise.