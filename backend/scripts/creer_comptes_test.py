"""Crée (ou réinitialise) les comptes de test de l'équipe en local / recette.

Usage :
    cd backend && uv run python -m scripts.creer_comptes_test

Sécurité : refuse de s'exécuter lorsque `APP_ENV=production`.
Les comptes créés sont immédiatement vérifiés (sans passer par l'email de confirmation),
disposent des consentements CGU / confidentialité / dictée IA et d'un profil entreprise
complet pour tester tout le parcours (dictée, devis, PDF, signature, facturation).
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import (
    auth_transaction,
    dispose_engines,
    tenant_transaction,
)
from app.core.security import generate_token, hash_ip, hash_password, sha256_hex
from app.modules.m1_auth import repository as repo
from app.modules.m1_auth.constants import (
    CGU_VERSION,
    JETON_REINITIALISATION_MDP,
    JETON_VERIFICATION_EMAIL,
    POLITIQUE_CONFIDENTIALITE_VERSION,
)

TRAITEMENT_VOCAL_VERSION = POLITIQUE_CONFIDENTIALITE_VERSION


@dataclass(frozen=True, slots=True)
class CompteTest:
    prenom: str
    nom: str
    email: str
    mot_de_passe: str
    entreprise: str
    siret_13: str  # 13 premiers chiffres ; la clé Luhn est calculée automatiquement


COMPTES_EQUIPE: tuple[CompteTest, ...] = (
    CompteTest(
        prenom="Mathis",
        nom="Test",
        email="Mathis@exemple.fr",
        mot_de_passe="MathisTestRudder",
        entreprise="Atelier Mathis BTP",
        siret_13="8123456780001",
    ),
    CompteTest(
        prenom="Eliem",
        nom="Test",
        email="Eliem@exemple.fr",
        mot_de_passe="EliemTestRudder",
        entreprise="Atelier Eliem BTP",
        siret_13="8123456780002",
    ),
    CompteTest(
        prenom="Adrien",
        nom="Test",
        email="Adrien@exemple.fr",
        mot_de_passe="AdrienTestRudder",
        entreprise="Atelier Adrien BTP",
        siret_13="8123456780003",
    ),
    CompteTest(
        prenom="Selasi",
        nom="Test",
        email="Selasi@exemple.fr",
        mot_de_passe="SelasiTestRudder",
        entreprise="Atelier Selasi BTP",
        siret_13="8123456780004",
    ),
)


def _completer_luhn(prefixe_13: str) -> str:
    """Calcule le 14e chiffre (clé de Luhn) pour obtenir un SIRET syntaxiquement valide."""
    for cle in range(10):
        candidat = f"{prefixe_13}{cle}"
        total = 0
        for idx, ch in enumerate(reversed(candidat)):
            val = int(ch)
            if idx % 2 == 1:
                val *= 2
                if val > 9:
                    val -= 9
            total += val
        if total % 10 == 0:
            return candidat
    raise RuntimeError(f"Impossible de calculer la clé Luhn pour {prefixe_13}")


async def _creer_ou_maj_compte(compte: CompteTest) -> str:
    password_hash = await hash_password(compte.mot_de_passe)

    async with auth_transaction() as s:
        existant = await repo.utilisateur_par_email(s, compte.email)

    if existant is None:
        async with auth_transaction() as s:
            entreprise_id, utilisateur_id = await repo.creer_compte(
                s, compte.email, password_hash, compte.nom, compte.prenom
            )
            jeton_brut = generate_token()
            await repo.creer_jeton_auth(
                s,
                utilisateur_id,
                JETON_VERIFICATION_EMAIL,
                sha256_hex(jeton_brut),
                timedelta(hours=1),
            )
            await repo.consommer_jeton_auth(s, sha256_hex(jeton_brut), JETON_VERIFICATION_EMAIL)
        statut = "créé"
    else:
        entreprise_id = UUID(str(existant["entreprise_id"]))
        utilisateur_id = UUID(str(existant["id"]))
        async with auth_transaction() as s:
            if not bool(existant["email_verifie"]):
                jeton_verif = generate_token()
                await repo.creer_jeton_auth(
                    s,
                    utilisateur_id,
                    JETON_VERIFICATION_EMAIL,
                    sha256_hex(jeton_verif),
                    timedelta(hours=1),
                )
                await repo.consommer_jeton_auth(
                    s, sha256_hex(jeton_verif), JETON_VERIFICATION_EMAIL
                )
            jeton_reset = generate_token()
            await repo.creer_jeton_auth(
                s,
                utilisateur_id,
                JETON_REINITIALISATION_MDP,
                sha256_hex(jeton_reset),
                timedelta(hours=1),
            )
            await repo.consommer_jeton_auth(
                s, sha256_hex(jeton_reset), JETON_REINITIALISATION_MDP, password_hash
            )
        statut = "mis à jour"

    siret = _completer_luhn(compte.siret_13)
    ip_hash = hash_ip("127.0.0.1")

    async with tenant_transaction(entreprise_id, utilisateur_id) as s:
        actifs = {
            str(r["type_consentement"])
            for r in (
                await s.execute(
                    text(
                        "SELECT type_consentement FROM consentement_utilisateur "
                        "WHERE utilisateur_id = :uid AND revoque_le IS NULL"
                    ),
                    {"uid": utilisateur_id},
                )
            )
            .mappings()
            .all()
        }
        for type_c, version in (
            ("CGU", CGU_VERSION),
            ("POLITIQUE_CONFIDENTIALITE", POLITIQUE_CONFIDENTIALITE_VERSION),
            ("TRAITEMENT_VOCAL_IA", TRAITEMENT_VOCAL_VERSION),
        ):
            if type_c not in actifs:
                await repo.inserer_consentement(
                    s,
                    entreprise_id,
                    utilisateur_id,
                    type_c,
                    version,
                    ip_hash,
                    "seed-comptes-test",
                )

        profil_complet = bool(
            (
                await s.execute(
                    text("SELECT profil_complet FROM entreprise WHERE id = :eid"),
                    {"eid": entreprise_id},
                )
            ).scalar_one()
        )
        if not profil_complet:
            await repo.modifier_entreprise(
                s,
                entreprise_id,
                {
                    "nom_commercial": compte.entreprise,
                    "forme_juridique": "SASU",
                    "capital_social": "5000.00",
                    "siret": siret,
                    "immatriculation_registre": f"RCS Lyon {siret[:9]}",
                    "code_ape": "4322A",
                    "adresse_siege": "12 rue des Lilas, 69003 Lyon",
                    "email_contact": compte.email.lower(),
                    "telephone_contact": "06 12 34 56 78",
                    "iban_rib": "FR7630006000011234567890189",
                    "soumis_decennale": False,
                    "regime_tva": "ASSUJETTI",
                    "taux_tva_defaut": "20.00",
                    "numero_tva_intracom": f"FR32{siret[:9]}",
                    "conditions_paiement_defaut": "Paiement à 30 jours date de facture",
                    "penalites_retard_defaut": (
                        "Pénalités de retard : 3 fois le taux d'intérêt légal + "
                        "indemnité forfaitaire de recouvrement de 40 € (professionnels)."
                    ),
                },
            )

    return f"{compte.email} ({statut}, SIRET {siret})"


async def main() -> int:
    env = get_settings().APP_ENV.lower()
    if env == "production":
        print("Refus : ce script ne doit jamais tourner en APP_ENV=production.", file=sys.stderr)
        return 1

    try:
        for compte in COMPTES_EQUIPE:
            resume = await _creer_ou_maj_compte(compte)
            print(f"[OK] {resume}")
    finally:
        await dispose_engines()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
