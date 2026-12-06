"""Schémas Pydantic du module m2_ia (US-08 à US-10).

Deux familles :
* l'API (`DemandeOut`, `DemandeDetail`) : suivi des demandes par la PWA (US-09) ;
* la réponse du fournisseur d'IA (`Extraction`), validée avant tout usage. Elle n'a AUCUN
  champ prix : un prix renvoyé par le modèle est ignoré, jamais recopié (RG_02).
"""

import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.core.types_api import TexteNonVide
from app.modules.m3_catalogue.schemas import Designation, TypeLigne, Unite

TypeSource = Literal["VOCAL", "ECRIT"]
StatutDemande = Literal["ATTENTE_ENVOI", "ENVOYE", "TRANSCRIPTION", "EXTRACTION", "PRET", "ERREUR"]
ObjetSignalement = Literal[
    "TRANSCRIPTION", "LIGNES", "QUANTITE", "CATALOGUE", "CLIENT_ADRESSE", "AUTRE"
]

# Saisie écrite (US-08.1) : de quoi dicter un devis, pas un roman.
TEXTE_MAX_CARACTERES = 2000  # compteur « / 2 000 » de E09
COMMENTAIRE_SIGNALEMENT_MAX = 1000
TexteSaisi = Annotated[TexteNonVide, StringConstraints(max_length=TEXTE_MAX_CARACTERES)]
CommentaireSignalement = Annotated[
    TexteNonVide, StringConstraints(max_length=COMMENTAIRE_SIGNALEMENT_MAX)
]


class SignalementCreate(BaseModel):
    """Signalement d'une erreur IA par l'artisan (US-12)."""

    model_config = ConfigDict(extra="forbid")

    objet: ObjetSignalement
    commentaire: CommentaireSignalement | None = None


class SignalementOut(BaseModel):
    id: UUID
    demande_source_id: UUID
    objet: ObjetSignalement
    commentaire: str | None
    created_at: datetime


class DemandeOut(BaseModel):
    """Suivi d'une demande (US-09, US-11). `devis_id` : brouillon créé, une fois PRET."""

    id: UUID
    idempotency_key: UUID
    type_source: TypeSource
    statut: StatutDemande
    nb_tentatives: int
    erreur_message: str | None
    created_at: datetime
    updated_at: datetime
    devis_id: UUID | None
    notification_vue_le: datetime | None = None


class DemandeDetail(DemandeOut):
    """Avec le texte source : transcription (vocal, effacée par la purge US-45) ou saisie,
    et ce que l'IA y a relevé (client, type, adresse du chantier : DEC-049), effacé avec."""

    texte: str | None
    duree_secondes: int | None
    audio_disponible: bool
    client_cite: str | None
    type_client_cite: Literal["PARTICULIER", "PRO"] | None
    adresse_citee: str | None
    signalements: list[SignalementOut] = []


# ---------------------------------------------------------------------------
# Réponse du fournisseur d'IA (extraction structurée)
# ---------------------------------------------------------------------------

_MOTIF_QUANTITE = re.compile(r"[0-9]{1,8}(\.[0-9]{1,2})?")


def _quantite_en_texte(valeur: object) -> object:
    """Quantité en texte (« 2.5 ») ou entier JSON ; jamais un flottant (RG_03)."""
    if isinstance(valeur, bool):
        raise ValueError("Quantité invalide")
    if isinstance(valeur, int):
        return Decimal(valeur)
    if isinstance(valeur, str) and _MOTIF_QUANTITE.fullmatch(valeur.strip()):
        return valeur.strip()
    raise ValueError("Quantité attendue en texte, ex. « 2.5 » (2 décimales au plus)")


QuantiteExtraite = Annotated[
    Decimal,
    BeforeValidator(_quantite_en_texte),
    Field(gt=0, max_digits=10, decimal_places=2),
]


def _numero_ou_rien(valeur: object) -> int | None:
    # Numéro mal formé (texte, booléen, zéro…) : la ligne reste, sans rattachement.
    return valeur if type(valeur) is int and valeur >= 1 else None


class LigneExtraite(BaseModel):
    """Une ligne comprise par l'IA. `reference_catalogue` : désignation ou alias du
    catalogue que l'IA croit reconnaître ; le rapprochement est refait par le code (m3).

    `extra="ignore"` : tout champ en trop (dont un prix) est écarté sans être lu (RG_02).
    """

    model_config = ConfigDict(extra="ignore")

    # Numéro de l'élément de `Extraction.travaux` que la ligne chiffre (DEC-052).
    travail: Annotated[int | None, BeforeValidator(_numero_ou_rien)] = None
    designation: Designation
    reference_catalogue: Annotated[str, StringConstraints(max_length=255)] | None = None
    quantite: QuantiteExtraite = Decimal(1)
    unite: Unite | None = None
    type_ligne: TypeLigne | None = None
    faible_confiance: bool = False


OUBLIS_MAX = 5


class OubliSuggere(BaseModel):
    """Suggestion d'un poste connexe souvent oublié (US-21, RG_02 : jamais de prix)."""

    model_config = ConfigDict(extra="ignore")

    designation: Designation
    motif: Annotated[TexteNonVide, StringConstraints(max_length=200)]
    reference_catalogue: Annotated[str, StringConstraints(max_length=255)] | None = None
    unite: Unite | None = None
    type_ligne: TypeLigne | None = None


def _oublis_ou_rien(valeur: object) -> list[OubliSuggere]:
    """Suggestions d'oublis (US-21) : un élément mal formé est ignoré sans bloquer la dictée."""
    if not isinstance(valeur, list):
        return []
    valides: list[OubliSuggere] = []
    vus: set[str] = set()
    for brut in valeur:
        if len(valides) >= OUBLIS_MAX:
            break
        try:
            item = OubliSuggere.model_validate(brut)
        except Exception:
            continue
        cle = item.designation.casefold()
        if cle not in vus:
            vus.add(cle)
            valides.append(item)
    return valides


def _cite_ou_rien(longueur_max: int) -> BeforeValidator:
    """Élément cité par l'artisan (client, adresse) : vide, trop long ou d'un autre type =>
    ignoré (None). Un détail mal compris ne fait jamais échouer toute la dictée."""

    def valider(valeur: object) -> str | None:
        if not isinstance(valeur, str):
            return None
        texte = " ".join(valeur.split())
        return texte if 0 < len(texte) <= longueur_max else None

    return BeforeValidator(valider)


def _type_client_ou_rien(valeur: object) -> str | None:
    return valeur if valeur in ("PARTICULIER", "PRO") else None


TypeClientCite = Literal["PARTICULIER", "PRO"]
ClientCite = Annotated[str | None, _cite_ou_rien(255)]
AdresseCitee = Annotated[str | None, _cite_ou_rien(500)]
Remarques = Annotated[str | None, _cite_ou_rien(1000)]


TRAVAUX_MAX = 200
LIGNES_MAX = 200


def _travaux_ou_rien(valeur: object) -> list[str]:
    """Travaux tels que dits (DEC-052) ; liste mal formée ou trop longue : ignorée, jamais
    bloquante (le devis se fait alors sans le contrôle des oublis)."""
    if not isinstance(valeur, list) or len(valeur) > TRAVAUX_MAX:
        return []
    if not all(isinstance(t, str) and 0 < len(t.strip()) <= 255 for t in valeur):
        return []
    return [" ".join(t.split()) for t in valeur]


# Quantité dite approximative : la ligne est « à vérifier » (DEC-052). Seulement des
# tournures sans autre sens sur un chantier (« dans les combles » n'est pas une quantité).
_APPROXIMATIONS = re.compile(
    r"\b(environ|a peu pres|approximativement|grosso modo|aux alentours de|pas loin de"
    r"|un peu plus de|un peu moins de|a vue de nez|a vue d.oeil|quasiment|presque)\b"
)
# Mots de liaison en tête d'un élément recopié (« et le raccordement… »).
_DEBUT_DE_LIAISON = re.compile(
    r"^(?:(?:et|puis|aussi|avec|plus)\s+)?(?:(?:les?|la|un|une|des|du|de la)\s+|l['’]|d['’])?",
    re.IGNORECASE,
)


def _sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte.casefold().replace("œ", "oe"))
    return "".join(c for c in decompose if not unicodedata.combining(c))


def est_approximatif(travail: str) -> bool:
    return _APPROXIMATIONS.search(_sans_accents(travail)) is not None


def designation_du_travail(travail: str) -> str:
    """« et le raccordement de la hotte » -> « Raccordement de la hotte »."""
    reste = _DEBUT_DE_LIAISON.sub("", travail.strip(), count=1).strip() or travail.strip()
    return reste[:1].upper() + reste[1:]


class Extraction(BaseModel):
    """`client`, `type_client`, `adresse_chantier` : tels que cités dans la dictée (DEC-049).
    Jamais créés ni rattachés par l'IA : le code rattache un client existant seulement si
    son nom est exactement celui-là (m4), sinon l'artisan choisit (US-15)."""

    model_config = ConfigDict(extra="ignore")

    objet: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    client: ClientCite = None
    type_client: Annotated[TypeClientCite | None, BeforeValidator(_type_client_ou_rien)] = None
    adresse_chantier: AdresseCitee = None
    # Accès, contraintes, délais… : note interne du devis, jamais imprimée (DEC-050).
    remarques: Remarques = None
    # Ce qui a été demandé, recopié avant les lignes : contrôle des oublis (DEC-052).
    travaux: Annotated[list[str], BeforeValidator(_travaux_ou_rien)] = []
    lignes: Annotated[list[LigneExtraite], Field(max_length=LIGNES_MAX)]
    # Suggestions de postes connexes souvent oubliés (US-21, RG_02 : sans aucun prix).
    oublis_possibles: Annotated[list[OubliSuggere], BeforeValidator(_oublis_ou_rien)] = []

    @model_validator(mode="after")
    def _aucun_travail_oublie(self) -> Self:
        """Chaque élément de `travaux` a sa ligne : un élément oublié par le modèle devient
        une ligne « à vérifier » avec les mots de l'artisan, quantité 1, sans prix (RG_02) ;
        une ligne dont l'élément est approximatif (« environ ») est « à vérifier ». Seulement
        si toutes les lignes désignent un élément existant : sinon rien n'est ajouté."""
        n = len(self.travaux)
        if n == 0 or any(lg.travail is None or lg.travail > n for lg in self.lignes):
            return self
        lignes: list[LigneExtraite] = []
        for numero, travail in enumerate(self.travaux, start=1):
            les_siennes = [lg for lg in self.lignes if lg.travail == numero]
            if not les_siennes:
                les_siennes = [
                    LigneExtraite(
                        travail=numero,
                        designation=designation_du_travail(travail),
                        faible_confiance=True,
                    )
                ]
            elif est_approximatif(travail):
                les_siennes = [
                    lg.model_copy(update={"faible_confiance": True}) for lg in les_siennes
                ]
            lignes.extend(les_siennes)
        self.lignes = lignes[:LIGNES_MAX]
        return self
