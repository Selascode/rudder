"""Analyse d'une grille tarifaire PDF en propositions de prestations (US-28, RG_01, RG_02, RG_03).

Aucun accès à la base, aucune écriture : ce module extrait des propositions de lignes depuis le
texte d'un PDF pour les présenter à l'artisan sur un écran de validation explicite (« Rudder lit
les prix, vous validez »). Un tarif absent ou illisible reste `None` (jamais inventé, RG_02) et
tout montant extrait est un `Decimal` exact (jamais de flottant, RG_03).
"""

import io
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, cast

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.modules.m3_catalogue.import_csv import (
    _TYPES,
    _UNITES,
    LONGUEUR_DESIGNATION,
    _cle,
    lire_prix,
)
from app.modules.m3_catalogue.schemas import TypeLigne, Unite

TAILLE_MAX_PDF_OCTETS = 5_000_000  # 5 Mo au plus
PAGES_MAX_PDF = 30
LIGNES_MAX_PDF = 500
_SIGNATURE_PDF = b"%PDF-"

ConfianceImportPdf = Literal["HAUTE", "A_VERIFIER"]


class PdfTropVolumineux(ValueError):
    """Le PDF dépasse 5 Mo (413)."""


class PdfFormatInvalide(ValueError):
    """Le fichier n'a pas la signature d'un PDF (415)."""


class PdfIllisible(ValueError):
    """Le PDF est corrompu, chiffré, trop long, scanné sans texte ou sans tarif (422)."""


@dataclass(frozen=True)
class PropositionPdf:
    designation: str
    type_ligne: TypeLigne
    unite: Unite
    prix_unitaire_ht: Decimal | None
    confiance: ConfianceImportPdf
    ligne_source: str


@dataclass(frozen=True)
class AnalysePdf:
    nb_pages: int
    lignes: list[PropositionPdf]
    avertissements: list[str]


# Lignes administratives, en-têtes ou totaux à ignorer lors de la lecture.
_MOTIFS_BAVARDAGE = re.compile(
    r"^\s*(?:"
    r"total(?:\s+(?:ht|ttc|tva|net|g[ée]n[ée]ral))?"
    r"|sous[-\s]?total"
    r"|tva(?:\s+[0-9,\.]+\s*%)?"
    r"|remise(?:\s+globale)?"
    r"|acompte"
    r"|net\s+[àa]\s+payer"
    r"|page\s+[0-9]+(?:\s*/\s*[0-9]+)?"
    r"|siret|siren|rcs|ape|naf|iban|bic|t[ée]l(?:[ée]phone)?|mail|e-mail|email|www\.|https?://"
    r"|conditions?\s+de\s+(?:paiement|r[èe]glement)|validit[ée]|p[ée]nalit[ée]s?"
    r"|devis\s+n[°o]|facture\s+n[°o]|date\s*:|client\s*:|chantier\s*:|objet\s*:"
    r"|grille\s+tarifaire|tarifs?\s+(?:ht|20[0-9]{2})"
    r")\b",
    re.IGNORECASE,
)

# Séparateurs d'une ligne tabulaire (pipe, point-virgule, tabulation ou au moins 2 espaces).
_SEPARATEUR_COLONNES = re.compile(r"\s*[|;\t]\s*|\s{2,}")

# Montant en euros en fin de ligne, avec unité optionnelle (« 45,50 € / m² », « 65 €/h »).
_PRIX_FIN_LIGNE = re.compile(
    r"(?:(?P<prix>[0-9]{1,3}(?:[\s\u00a0\u202f][0-9]{3})*(?:[.,][0-9]{1,2})?"
    r"|[0-9]{1,8}(?:[.,][0-9]{1,2})?)\s*(?:€|eur(?:os?)?)(?:\s*ht)?(?:\s*/\s*(?P<unite_slash>[a-zA-Zéèêëàâîïôùûç²³\.]+))?"
    r"|(?P<prix_ht>[0-9]{1,3}(?:[\s\u00a0\u202f][0-9]{3})*(?:[.,][0-9]{1,2})?"
    r"|[0-9]{1,8}(?:[.,][0-9]{1,2})?)\s+ht(?:\s*/\s*(?P<unite_ht>[a-zA-Zéèêëàâîïôùûç²³\.]+))?)"
    r"\s*$",
    re.IGNORECASE,
)

# Mention explicite d'absence de prix (RG_02 : conservé à None).
_SUR_DEVIS = re.compile(
    r"(?:sur\s+devis|[àa]\s+(?:renseigner|d[ée]finir|confirmer)|nc|n/c)\s*$",
    re.IGNORECASE,
)

# Unité entre parenthèses ou après tiret/deux-points en fin de désignation.
_UNITE_PARENTHESES = re.compile(r"\(([^()]{1,20})\)\s*$")
_PUCE_DEBUT = re.compile(r"^\s*(?:[-•●▪◦*]|\d{1,3}(?:\.\d{1,3})?[.)]?)\s+")
_PONCTUATION_BORD = re.compile(r"[\s:;,\-–—/]+$")

_MOTS_FORFAIT = (
    "forfait",
    "deplacement",
    "evacuation",
    "enlevement",
    "mise en service",
    "nettoyage de fin",
    "protection de chantier",
    "remplacement complet",
)
_MOTS_FOURNITURE = (
    "fourniture",
    "colle",
    "joint",
    "peinture acrylique",
    "carrelage",
    "faience",
    "robinet",
    "mitigeur",
    "radiateur",
    "chauffe eau",
    "tableau electrique",
    "disjoncteur",
    "cable",
    "tube",
    "plaque de platre",
    "isolant",
    "laine de verre",
    "enduit",
)
_MOTS_MAIN_OEUVRE = (
    "pose",
    "depose",
    "main doeuvre",
    "main oeuvre",
    "preparation",
    "ragreage",
    "poncage",
    "application",
    "installation",
    "raccordement",
    "demolition",
    "entretien",
    "reparation",
    "depannage",
)


def _extraire_texte_pdf(contenu: bytes) -> tuple[int, list[str]]:
    if len(contenu) > TAILLE_MAX_PDF_OCTETS:
        raise PdfTropVolumineux("PDF trop volumineux : 5 Mo au plus.")
    if not contenu.startswith(_SIGNATURE_PDF):
        raise PdfFormatInvalide("Format non pris en charge : envoyez un fichier PDF (.pdf).")
    try:
        lecteur = PdfReader(io.BytesIO(contenu))
    except (PdfReadError, ValueError, OSError, KeyError, IndexError):
        raise PdfIllisible("Fichier PDF illisible ou corrompu.") from None
    if lecteur.is_encrypted:
        raise PdfIllisible(
            "Ce PDF est protégé par un mot de passe : exportez-le sans protection avant l'import."
        )
    nb_pages = len(lecteur.pages)
    if nb_pages == 0:
        raise PdfIllisible("Ce PDF ne contient aucune page.")
    if nb_pages > PAGES_MAX_PDF:
        raise PdfIllisible(f"PDF trop long : {PAGES_MAX_PDF} pages au plus.")

    lignes_texte: list[str] = []
    for page in lecteur.pages:
        try:
            texte = page.extract_text() or ""
        except Exception:
            texte = ""
        for ligne in texte.splitlines():
            propre = ligne.strip()
            if propre:
                lignes_texte.append(propre)

    if not lignes_texte:
        raise PdfIllisible(
            "Ce PDF ne contient pas de texte lisible (document scanné ?). "
            "Exportez-le en texte ou utilisez l'import Excel/CSV."
        )
    return nb_pages, lignes_texte


def _type_connu(valeur: str) -> TypeLigne | None:
    code = _TYPES.get(_cle(valeur))
    return cast(TypeLigne, code) if code is not None else None


def _unite_connue(valeur: str) -> Unite | None:
    code = _UNITES.get(_cle(valeur))
    return cast(Unite, code) if code is not None else None


def _lire_prix_cellule(valeur: str) -> Decimal | None:
    nettoyee = re.sub(r"\b(?:ht|ttc|eur(?:os?)?)\b", "", valeur, flags=re.IGNORECASE).strip()
    if not nettoyee or _SUR_DEVIS.search(nettoyee):
        return None
    try:
        return lire_prix(nettoyee)
    except ValueError:
        return None


def _deviner_type(designation: str, unite: Unite | None) -> TypeLigne:
    normalisee = _cle(designation)
    if unite == "FORFAIT" or any(_cle(m) in normalisee for m in _MOTS_FORFAIT):
        return "FORFAIT"
    if any(_cle(m) in normalisee for m in _MOTS_MAIN_OEUVRE):
        return "MAIN_OEUVRE"
    if any(_cle(m) in normalisee for m in _MOTS_FOURNITURE):
        return "FOURNITURE"
    return "MAIN_OEUVRE"


def _nettoyer_designation(texte: str) -> str:
    propre = _PUCE_DEBUT.sub("", texte.strip())
    propre = _PONCTUATION_BORD.sub("", propre).strip()
    propre = re.sub(r"\s+", " ", propre)
    return propre[:LONGUEUR_DESIGNATION]


def _est_en_tete_tableau(cellules: list[str]) -> bool:
    mots = {_cle(c) for c in cellules}
    return bool(mots & {"designation", "prestation", "libelle"}) and bool(
        mots & {"prix", "prixht", "prixunitaireht", "unite", "type", "typeligne"}
    )


def _est_bruit(ligne: str) -> bool:
    if len(ligne) < 3 or _MOTIFS_BAVARDAGE.search(ligne):
        return True
    # Ignorer les lignes purement numériques, dates ou téléphones.
    return not any(c.isalpha() for c in ligne)


def _analyser_ligne_tabulaire(cellules: list[str], source: str) -> PropositionPdf | None:
    if _est_en_tete_tableau(cellules):
        return None
    designation_brute = cellules[0]
    if _est_bruit(designation_brute):
        return None

    type_trouve: TypeLigne | None = None
    unite_trouvee: Unite | None = None
    prix_trouve: Decimal | None = None
    cellule_prix_vue = False
    sur_devis = False

    for cellule in cellules[1:]:
        propre = cellule.strip()
        if not propre:
            continue
        if _SUR_DEVIS.fullmatch(propre):
            sur_devis = True
            continue
        if type_trouve is None and (t := _type_connu(propre)) is not None:
            type_trouve = t
            continue
        if unite_trouvee is None and (u := _unite_connue(propre)) is not None:
            unite_trouvee = u
            continue
        # Cas « 45,50 € / m² » dans une même cellule de droite.
        correspondance = _PRIX_FIN_LIGNE.search(propre)
        if correspondance and prix_trouve is None:
            brut_prix = correspondance.group("prix") or correspondance.group("prix_ht") or ""
            prix_parse = _lire_prix_cellule(brut_prix)
            if prix_parse is not None:
                prix_trouve = prix_parse
                cellule_prix_vue = True
                u_slash = correspondance.group("unite_slash") or correspondance.group("unite_ht")
                if u_slash and unite_trouvee is None:
                    unite_trouvee = _unite_connue(u_slash)
                continue
        if prix_trouve is None and (p := _lire_prix_cellule(propre)) is not None:
            prix_trouve = p
            cellule_prix_vue = True

    if not cellule_prix_vue and not sur_devis and unite_trouvee is None and type_trouve is None:
        return None

    designation = _nettoyer_designation(designation_brute)
    if len(designation) < 2 or _est_bruit(designation):
        return None

    type_final = type_trouve or _deviner_type(designation, unite_trouvee)
    unite_finale: Unite = (
        unite_trouvee
        if unite_trouvee is not None
        else ("FORFAIT" if type_final == "FORFAIT" else "UNITE")
    )
    confiance: ConfianceImportPdf = (
        "HAUTE" if (prix_trouve is not None and unite_trouvee is not None) else "A_VERIFIER"
    )
    return PropositionPdf(
        designation=designation,
        type_ligne=type_final,
        unite=unite_finale,
        prix_unitaire_ht=prix_trouve,
        confiance=confiance,
        ligne_source=source[:300],
    )


def _analyser_ligne_libre(ligne: str) -> PropositionPdf | None:
    if _est_bruit(ligne):
        return None

    reste = ligne
    prix_trouve: Decimal | None = None
    unite_trouvee: Unite | None = None
    type_trouve: TypeLigne | None = None

    correspondance = _PRIX_FIN_LIGNE.search(reste)
    if correspondance:
        brut_prix = correspondance.group("prix") or correspondance.group("prix_ht") or ""
        prix_trouve = _lire_prix_cellule(brut_prix)
        u_slash = correspondance.group("unite_slash") or correspondance.group("unite_ht")
        if u_slash:
            unite_trouvee = _unite_connue(u_slash)
        reste = reste[: correspondance.start()].strip()
    elif _SUR_DEVIS.search(reste):
        reste = _SUR_DEVIS.sub("", reste).strip()
    else:
        return None

    reste = _PONCTUATION_BORD.sub("", reste).strip()

    # Unité éventuelle entre parenthèses à la fin : « Peinture acrylique (m²) ».
    if unite_trouvee is None and (m_par := _UNITE_PARENTHESES.search(reste)):
        if (u := _unite_connue(m_par.group(1))) is not None:
            unite_trouvee = u
            reste = _PONCTUATION_BORD.sub("", reste[: m_par.start()]).strip()

    # Jeton d'unité ou de type séparé par « - » ou en fin de chaîne.
    morceaux = re.split(r"\s+[-–—]\s+", reste)
    if len(morceaux) >= 2:
        conserves: list[str] = [morceaux[0]]
        for morceau in morceaux[1:]:
            if type_trouve is None and (t := _type_connu(morceau)) is not None:
                type_trouve = t
            elif unite_trouvee is None and (u := _unite_connue(morceau)) is not None:
                unite_trouvee = u
            else:
                conserves.append(morceau)
        reste = " - ".join(conserves)

    # Dernier mot isolé correspondant exactement à une unité explicite (ex. « ... Forfait »).
    mots = reste.split()
    if len(mots) >= 2 and unite_trouvee is None:
        dernier = mots[-1].strip(".,:;-()")
        if len(dernier) >= 2 and (u := _unite_connue(dernier)) is not None:
            unite_trouvee = u
            reste = " ".join(mots[:-1])
            mots = reste.split()
    if len(mots) >= 2 and type_trouve is None:
        dernier = mots[-1].strip(".,:;-()")
        if len(dernier) >= 4 and (t := _type_connu(dernier)) is not None:
            type_trouve = t
            reste = " ".join(mots[:-1])

    designation = _nettoyer_designation(reste)
    if len(designation) < 2 or _est_bruit(designation):
        return None

    type_final = type_trouve or _deviner_type(designation, unite_trouvee)
    unite_finale: Unite = (
        unite_trouvee
        if unite_trouvee is not None
        else ("FORFAIT" if type_final == "FORFAIT" else "UNITE")
    )
    confiance: ConfianceImportPdf = (
        "HAUTE" if (prix_trouve is not None and unite_trouvee is not None) else "A_VERIFIER"
    )
    return PropositionPdf(
        designation=designation,
        type_ligne=type_final,
        unite=unite_finale,
        prix_unitaire_ht=prix_trouve,
        confiance=confiance,
        ligne_source=ligne[:300],
    )


def analyser_pdf(contenu: bytes) -> AnalysePdf:
    """Extrait les propositions de prestations d'un PDF de tarifs (sans rien écrire en base)."""
    nb_pages, lignes_texte = _extraire_texte_pdf(contenu)

    propositions: list[PropositionPdf] = []
    avertissements: list[str] = []
    deja_vues: set[str] = set()
    doublons = 0
    tronque = False

    for brute in lignes_texte:
        if len(propositions) >= LIGNES_MAX_PDF:
            tronque = True
            break

        cellules = [c.strip() for c in _SEPARATEUR_COLONNES.split(brute)]
        proposition: PropositionPdf | None = None
        if len(cellules) >= 2:
            proposition = _analyser_ligne_tabulaire(cellules, brute)
        if proposition is None:
            proposition = _analyser_ligne_libre(brute)
        if proposition is None:
            continue

        cle = proposition.designation.casefold()
        if cle in deja_vues:
            doublons += 1
            continue
        deja_vues.add(cle)
        propositions.append(proposition)

    if not propositions:
        raise PdfIllisible(
            "Aucune ligne de tarif exploitable n'a été détectée dans ce PDF. "
            "Vérifiez qu'il s'agit d'une grille tarifaire lisible ou utilisez l'import Excel/CSV."
        )

    if doublons > 0:
        avertissements.append(
            f"{doublons} doublon{'s' if doublons > 1 else ''} de désignation "
            f"{'ont été ignorés' if doublons > 1 else 'a été ignoré'}."
        )
    if tronque:
        avertissements.append(
            f"Seules les {LIGNES_MAX_PDF} premières lignes détectées sont proposées."
        )
    sans_prix = sum(1 for p in propositions if p.prix_unitaire_ht is None)
    if sans_prix > 0:
        avertissements.append(
            f"{sans_prix} prestation{'s' if sans_prix > 1 else ''} sans prix détecté "
            f"({'laissées' if sans_prix > 1 else 'laissée'} « à renseigner », aucun prix inventé)."
        )

    return AnalysePdf(nb_pages=nb_pages, lignes=propositions, avertissements=avertissements)
