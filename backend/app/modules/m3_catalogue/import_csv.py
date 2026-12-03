"""Lecture d'un fichier de prestations, CSV ou Excel (US-23, DEC-028). Aucun accès à la base.

Formats acceptés : classeur Excel `.xlsx` (première feuille, en-tête en ligne 1), ou CSV
exporté par un tableur, encodé en UTF-8 (avec ou sans BOM) ou en Windows-1252, séparé par
« ; » ou « , ». Colonnes : désignation, type, unité,
prix HT ; libellés français (« Main-d'œuvre », « m² ») ou codes du MPD (« MAIN_OEUVRE »,
« M2 »). Prix « 45,50 », « 45.50 » ou « 1 945,50 € », converti en `Decimal` (RG_03) ; une
cellule vide laisse le prix « à renseigner » (RG_02).

Les erreurs de fichier (encodage, en-tête, taille) rejettent tout le fichier ; les erreurs
de ligne sont rapportées avec le numéro de ligne du tableur (en-tête = ligne 1).
"""

import csv
import io
import re
import unicodedata
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import get_args

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.xml import DEFUSEDXML
from pydantic import ValidationError

from app.modules.m3_catalogue.schemas import PrestationCreate, TypeLigne, Unite

TAILLE_MAX_OCTETS = 1_000_000
LIGNES_MAX = 2000
COLONNES = ("designation", "type_ligne", "unite", "prix_unitaire_ht")
SEPARATEUR_MODELE = ";"  # Excel en français ouvre directement un CSV séparé par « ; »
LONGUEUR_DESIGNATION = 255
# Garde-fou contre les archives piégées : un .xlsx de 1 Mo ne décompresse pas au-delà.
TAILLE_DECOMPRESSEE_MAX = 30_000_000
# Lignes vides consécutives au-delà desquelles la feuille est considérée comme terminée
# (Excel garde parfois des milliers de lignes vides mises en forme).
LIGNES_VIDES_FIN = 1000

# Fail-closed : sans defusedxml (absent, ou coupé par OPENPYXL_DEFUSEDXML=False), un .xlsx
# piégé (entités XML imbriquées) pourrait saturer la mémoire : l'application ne démarre pas.
if not DEFUSEDXML:
    raise RuntimeError("defusedxml inactif : import Excel refusé (OPENPYXL_DEFUSEDXML ?)")

_SIGNATURE_XLSX = b"PK\x03\x04"
_SIGNATURE_XLS = b"\xd0\xcf\x11\xe0"
# Erreurs possibles d'un classeur corrompu ou piégé (defusedxml lève des ValueError).
_ERREURS_CLASSEUR = (
    zipfile.BadZipFile,
    InvalidFileException,
    KeyError,
    OSError,
    ValueError,
    EOFError,
)


class FichierInvalide(ValueError):
    """Le fichier entier est refusé (message affiché tel quel à l'artisan)."""


@dataclass(frozen=True)
class LigneValide:
    numero_ligne: int
    prestation: PrestationCreate


@dataclass(frozen=True)
class ErreurLigne:
    numero_ligne: int
    motif_rejet: str


@dataclass(frozen=True)
class Lecture:
    lignes: list[LigneValide]
    erreurs: list[ErreurLigne]


def _cle(texte: str) -> str:
    """Forme comparable : minuscules, sans accents, « œ » → « oe », « ² » → « 2 », sans
    espaces ni ponctuation (« Main-d'œuvre » → « maindoeuvre », « m² » → « m2 »)."""
    texte = texte.lower().replace("œ", "oe").replace("²", "2").replace("³", "3")
    sans_accents = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in sans_accents if c.isalnum() and not unicodedata.combining(c))


def _table(correspondances: dict[str, tuple[str, ...]]) -> dict[str, str]:
    return {
        _cle(libelle): code for code, libelles in correspondances.items() for libelle in libelles
    }


# Libellés du frontend (m3/catalogue.ts), variantes courantes et codes du MPD.
_TYPES = _table(
    {
        "MAIN_OEUVRE": ("MAIN_OEUVRE", "Main-d'œuvre", "main oeuvre", "MO"),
        "FOURNITURE": ("FOURNITURE", "Fournitures"),
        "FORFAIT": ("FORFAIT", "Forfaits"),
    }
)
_UNITES = _table(
    {
        "HEURE": ("HEURE", "h", "heures", "Heure (h)"),
        "JOUR": ("JOUR", "j", "jours"),
        "UNITE": ("UNITE", "u", "unités", "Unité (u)", "pièce", "pièces", "pce"),
        "FORFAIT": ("FORFAIT", "forfaits", "ft"),
        "LOT": ("LOT", "lots"),
        "M": ("M", "mètre", "mètres", "Mètre (m)"),
        "ML": ("ML", "mètre linéaire", "mètres linéaires", "Mètre linéaire (ml)"),
        "M2": ("M2", "m²", "mètre carré", "mètres carrés", "Mètre carré (m²)"),
        "M3": ("M3", "m³", "mètre cube", "mètres cubes", "Mètre cube (m³)"),
        "KG": ("KG", "kilo", "kilos", "kilogramme", "kilogrammes", "Kilogramme (kg)"),
    }
)
# Le schéma et les tables de correspondance doivent couvrir exactement les mêmes codes.
if set(_TYPES.values()) != set(get_args(TypeLigne)) or set(_UNITES.values()) != set(
    get_args(Unite)
):
    raise RuntimeError("Libellés d'import CSV désalignés avec les types et unités du schéma")

_EN_TETES = _table(
    {
        "designation": ("designation", "désignation", "prestation", "libellé"),
        "type_ligne": ("type_ligne", "type", "type de ligne"),
        "unite": ("unite", "unité"),
        "prix_unitaire_ht": ("prix_unitaire_ht", "prix", "prix HT", "prix unitaire HT"),
    }
)

_ESPACES = re.compile(r"\s+")  # \s couvre aussi les espaces insécables (U+00A0, U+202F)
_PRIX = re.compile(r"[0-9]{1,8}(\.[0-9]{1,2})?")


def _decoder(contenu: bytes) -> str:
    try:
        return contenu.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        # Excel en français enregistre ses CSV en Windows-1252 par défaut.
        return contenu.decode("cp1252")
    except UnicodeDecodeError:
        raise FichierInvalide(
            "Encodage non reconnu : enregistrez le fichier en CSV UTF-8."
        ) from None


def _separateur(premiere_ligne: str) -> str:
    return ";" if premiere_ligne.count(";") >= premiere_ligne.count(",") else ","


def _positions(en_tete: list[str]) -> dict[str, int]:
    positions: dict[str, int] = {}
    for index, nom in enumerate(en_tete):
        colonne = _EN_TETES.get(_cle(nom))
        if colonne is not None and colonne not in positions:
            positions[colonne] = index
    manquantes = [c for c in COLONNES if c not in positions]
    if manquantes:
        raise FichierInvalide(
            f"Colonnes manquantes : {', '.join(manquantes)}. Partez du modèle à télécharger."
        )
    return positions


def lire_prix(cellule: str) -> Decimal | None:
    """« 1 945,50 € » → Decimal("1945.50") ; vide → None (RG_02). ValueError si invalide."""
    texte = _ESPACES.sub("", cellule).removesuffix("€")
    if not texte:
        return None
    if "," in texte and "." in texte:
        raise ValueError("Prix ambigu : utilisez une seule virgule décimale, ex. « 1945,50 »")
    texte = texte.replace(",", ".")
    if texte.startswith("-"):
        raise ValueError("Prix négatif refusé")
    if not _PRIX.fullmatch(texte):
        raise ValueError("Prix invalide : nombre positif, 2 décimales au plus, ex. « 45,50 »")
    return Decimal(texte)


def _ligne(cellules: list[str], positions: dict[str, int]) -> PrestationCreate:
    """Contrôle une ligne ; ValueError (motif en français) si elle est refusée."""

    def cellule(colonne: str) -> str:
        index = positions[colonne]
        return cellules[index].strip() if index < len(cellules) else ""

    designation = cellule("designation")
    if not designation:
        raise ValueError("Désignation vide")
    if len(designation) > LONGUEUR_DESIGNATION:
        raise ValueError(f"Désignation trop longue ({LONGUEUR_DESIGNATION} caractères au plus)")
    type_ligne = _TYPES.get(_cle(cellule("type_ligne")))
    if type_ligne is None:
        raise ValueError(
            f"Type inconnu « {cellule('type_ligne')} » : Main-d'œuvre, Fourniture ou Forfait"
        )
    unite = _UNITES.get(_cle(cellule("unite")))
    if unite is None:
        raise ValueError(
            f"Unité inconnue « {cellule('unite')} » : h, jour, u, forfait, lot, m, ml, m², m³ ou kg"
        )
    prix = lire_prix(cellule("prix_unitaire_ht"))
    try:
        # Mêmes règles que POST /prestations (le prix est repassé en texte : RG_03).
        return PrestationCreate.model_validate(
            {
                "designation": designation,
                "type_ligne": type_ligne,
                "unite": unite,
                "prix_unitaire_ht": None if prix is None else str(prix),
            }
        )
    except ValidationError:
        raise ValueError("Ligne invalide") from None


def _flottant_en_texte(valeur: float) -> str:
    """Nombre d'une cellule Excel (stocké en flottant) → texte décimal, sans arithmétique
    flottante (RG_03) : `repr` donne l'écriture exacte la plus courte (« 45.5 »).

    Après un calcul, Excel stocke parfois « 45.499999999999993 » pour 45,50 affiché : un écart
    de représentation (< 1e-9) est ramené au centime (ROUND_HALF_UP). Toute autre valeur est
    gardée telle quelle et le contrôle du prix la refuse si elle a plus de 2 décimales.
    """
    exacte = Decimal(repr(valeur))
    if not exacte.is_finite() or abs(exacte) >= 10**12:
        return repr(valeur)
    centimes = exacte.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    texte = format(centimes if abs(exacte - centimes) < Decimal("1e-9") else exacte, "f")
    return texte.rstrip("0").rstrip(".") if "." in texte else texte


def _texte_cellule(valeur: object) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, float):
        return _flottant_en_texte(valeur)
    if isinstance(valeur, datetime | date | time):
        return valeur.isoformat()
    return str(valeur)


def _lignes_xlsx(contenu: bytes) -> Iterator[list[str]]:
    """Première feuille, depuis la ligne 1 ; valeurs calculées des formules (`data_only`).
    Lecture en flux (`read_only`) ; XML lu par defusedxml (installé : openpyxl l'utilise)."""
    try:
        with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
            taille = sum(entree.file_size for entree in archive.infolist())
    except zipfile.BadZipFile:
        raise FichierInvalide(_XLSX_ILLISIBLE) from None
    if taille > TAILLE_DECOMPRESSEE_MAX:
        raise FichierInvalide("Fichier Excel trop volumineux une fois décompressé.")
    classeur = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
    try:
        if not classeur.worksheets:
            raise FichierInvalide("Classeur Excel sans feuille.")
        for ligne in classeur.worksheets[0].iter_rows(min_row=1, values_only=True):
            yield [_texte_cellule(v) for v in ligne]
    finally:
        classeur.close()


_XLSX_ILLISIBLE = "Fichier Excel illisible : enregistrez-le de nouveau en .xlsx ou en CSV."


def _lignes_csv(contenu: bytes) -> Iterator[list[str]]:
    texte = _decoder(contenu)
    if not texte.strip():
        raise FichierInvalide("Fichier vide.")
    return csv.reader(io.StringIO(texte), delimiter=_separateur(texte.splitlines()[0]))


def lire_fichier(contenu: bytes) -> Lecture:
    """Lit et contrôle tout le fichier (.xlsx ou CSV, reconnu à son contenu) ; ne lève
    `FichierInvalide` que pour le fichier entier."""
    if len(contenu) > TAILLE_MAX_OCTETS:
        raise FichierInvalide("Fichier trop volumineux : 1 Mo au plus.")
    if contenu.startswith(_SIGNATURE_XLS):
        raise FichierInvalide(
            "Ancien format Excel (.xls) : enregistrez le fichier en .xlsx ou en CSV."
        )
    if not contenu.startswith(_SIGNATURE_XLSX):
        try:
            return _lire_lignes(_lignes_csv(contenu))
        except csv.Error:
            raise FichierInvalide("Fichier CSV illisible : enregistrez-le de nouveau.") from None
    try:
        return _lire_lignes(_lignes_xlsx(contenu))
    except FichierInvalide:
        raise
    except _ERREURS_CLASSEUR:
        raise FichierInvalide(_XLSX_ILLISIBLE) from None


def _lire_lignes(lignes_brutes: Iterable[list[str]]) -> Lecture:
    lecteur = iter(lignes_brutes)
    en_tete = next(lecteur, None)
    if en_tete is None:
        raise FichierInvalide("Fichier vide.")
    positions = _positions(en_tete)

    lignes: list[LigneValide] = []
    erreurs: list[ErreurLigne] = []
    deja_vues: dict[str, int] = {}
    nb_lignes = 0
    vides = 0
    # Numéro de ligne du tableur : l'en-tête est la ligne 1.
    for numero, cellules in enumerate(lecteur, start=2):
        if not any(c.strip() for c in cellules):
            vides += 1  # ligne vide (fréquente en fin de fichier Excel)
            if vides > LIGNES_VIDES_FIN:
                break
            continue
        vides = 0
        nb_lignes += 1
        if nb_lignes > LIGNES_MAX:
            raise FichierInvalide(f"Trop de lignes : {LIGNES_MAX} prestations au plus par import.")
        try:
            prestation = _ligne(cellules, positions)
        except ValueError as exc:
            erreurs.append(ErreurLigne(numero, str(exc)))
            continue
        # Même clé que l'index uq_cat_designation_actif : lower(btrim(designation)).
        cle = prestation.designation.lower()
        if cle in deja_vues:
            erreurs.append(ErreurLigne(numero, f"Doublon de la ligne {deja_vues[cle]} du fichier"))
            continue
        deja_vues[cle] = numero
        lignes.append(LigneValide(numero, prestation))
    if nb_lignes == 0:
        raise FichierInvalide("Aucune prestation dans le fichier.")
    return Lecture(lignes, erreurs)


def modele_csv() -> str:
    """En-tête seul : aucune ligne d'exemple, qui serait importée avec un prix inventé (RG_02).
    BOM UTF-8 : Excel affiche alors correctement les accents."""
    return "\ufeff" + SEPARATEUR_MODELE.join(COLONNES) + "\r\n"
