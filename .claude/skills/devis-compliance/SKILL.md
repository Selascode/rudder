---
name: devis-compliance
description: Vérifie la conformité métier et légale sur les modules m2_ia, m5_devis, m6_documents et m10_facturation (zéro prix inventé par l'IA, calculs decimal.Decimal, numérotation sans trou, immuabilité, mentions légales B2B/B2C et purge RGPD).
---

# Contrôle de conformité Devis, Factures, IA & PDF (RG_01 à RG_05, RG_07)

À exécuter sur toute modification des modules `m2_ia`, `m5_devis`, `m6_documents`, `m8_jobs` ou `m10_facturation`.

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

5. **Factures & avoirs (`m10_facturation`) — RG_01, RG_03, RG_04, RG_05, RG_07**
   - **Émission explicite** : une facture n'est jamais émise automatiquement ; abonnement `ACTIF` ou `ESSAI`, profil complet, client avec adresse de facturation et au moins une ligne sont exigés, côté service **et** dans `emettre_facture()`.
   - **Calculs** : `decimal.Decimal` et `ROUND_HALF_UP` partout (acompte, TVA par taux, règlements, reste à payer), en réutilisant le moteur de `m5_devis` ; les montants du XML Factur-X sont identiques à ceux du PDF et de la base.
   - **Numérotation** : numéro attribué uniquement par `emettre_facture()` via `compteur_numerotation`, séries `F-AAAA-NNN` et `AV-AAAA-NNN` distinctes, continues par entreprise et par année ; un brouillon n'a pas de numéro.
   - **Immuabilité** : une facture émise ne se modifie ni ne se supprime (`trg_facture_immuable`, `trg_ligne_facture_fige`, `trg_tva_facture_fige`) ; toute correction passe par un avoir lié à la facture d'origine. Toute nouvelle colonne à valeur comptable ou légale est ajoutée à `trg_facture_immuable`.
   - **Règlements** : uniquement sur une facture émise, montant positif ; `app_user` n'a pas le droit `DELETE` sur `reglement_facture`.
   - **Mentions légales** codées en dur dans `gabarits/facture.html` et figées dans `snapshot_legal` : SIRET, TVA intracommunautaire ou art. 293 B, échéance, escompte, pénalités de retard, indemnité de 40 € (client professionnel), médiateur (client particulier), assurance décennale si l'entreprise y est soumise.
   - **Documents** : PDF avec `factur-x.xml` embarqué (profil EN 16931) et XML stockés sur S3 sous `pdfs/{entreprise_id}/factures/` ; une fois stockés, ils sont relus et jamais régénérés.
   - **Tests `pytest`** : montants, numéros `F-` et `AV-` successifs, refus de modifier une facture émise, contenu du XML, isolation entre 2 entreprises.
