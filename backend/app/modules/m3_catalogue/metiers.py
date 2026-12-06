"""Catalogues de départ par métier BTP (US-26) avec synonymes vocaux par défaut (US-27).

RG_02 (règle inviolable) : AUCUN prix unitaire n'est défini ni inventé ici. Toutes les
prestations créées depuis un catalogue type ont `prix_unitaire_ht = None` et
`prix_a_confirmer = True` (« À renseigner »), afin que chaque artisan saisisse ses propres
tarifs.
"""

from dataclasses import dataclass
from typing import Literal

MetierCatalogue = Literal[
    "PLOMBERIE",
    "ELECTRICITE",
    "PEINTURE",
    "MACONNERIE",
    "CARRELAGE",
    "MENUISERIE",
    "PLATRERIE",
]
Metier = Literal[
    "PLOMBERIE",
    "ELECTRICITE",
    "PEINTURE",
    "MACONNERIE",
    "CARRELAGE",
    "MENUISERIE",
    "PLATRERIE",
    "AUTRE",
]
TypeLigneDef = Literal["MAIN_OEUVRE", "FOURNITURE", "FORFAIT"]
UniteDef = Literal["HEURE", "JOUR", "UNITE", "FORFAIT", "LOT", "M", "ML", "M2", "M3", "KG"]


@dataclass(frozen=True, slots=True)
class PrestationModele:
    """Prestation type d'un métier : volontairement SANS prix (RG_02)."""

    designation: str
    type_ligne: TypeLigneDef
    unite: UniteDef
    alias: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CatalogueMetier:
    code: MetierCatalogue
    libelle: str
    description: str
    prestations: tuple[PrestationModele, ...]


CATALOGUES_METIERS: dict[MetierCatalogue, CatalogueMetier] = {
    "PLOMBERIE": CatalogueMetier(
        code="PLOMBERIE",
        libelle="Plomberie / Chauffage",
        description="Sanitaires, chauffe-eau, robinetterie, réseaux et dépannage",
        prestations=(
            PrestationModele(
                "Main-d'œuvre plomberie",
                "MAIN_OEUVRE",
                "HEURE",
                ("heure plombier", "mo plomberie"),
            ),
            PrestationModele(
                "Forfait déplacement plomberie",
                "FORFAIT",
                "FORFAIT",
                ("déplacement", "frais de déplacement"),
            ),
            PrestationModele(
                "Remplacement de chauffe-eau électrique",
                "FORFAIT",
                "UNITE",
                ("ballon d'eau chaude", "cumulus", "chauffe-eau"),
            ),
            PrestationModele(
                "Pose de mitigeur lavabo ou évier",
                "MAIN_OEUVRE",
                "UNITE",
                ("mitigeur", "robinet"),
            ),
            PrestationModele(
                "Pose de pack WC suspendu avec bâti-support",
                "MAIN_OEUVRE",
                "UNITE",
                ("wc suspendu", "toilettes suspendues"),
            ),
            PrestationModele(
                "Pose de receveur de douche extra-plat",
                "MAIN_OEUVRE",
                "UNITE",
                ("bac à douche", "receveur"),
            ),
            PrestationModele(
                "Création d'alimentation eau chaude et eau froide multicouche",
                "MAIN_OEUVRE",
                "ML",
                ("tuyau multicouche", "alimentation eau"),
            ),
            PrestationModele(
                "Création d'évacuation PVC eaux usées",
                "MAIN_OEUVRE",
                "ML",
                ("évacuation pvc", "vidange"),
            ),
            PrestationModele(
                "Dépose et évacuation d'ancien appareil sanitaire",
                "FORFAIT",
                "UNITE",
                ("dépose sanitaire",),
            ),
            PrestationModele(
                "Fourniture petites fournitures et raccords plomberie",
                "FOURNITURE",
                "FORFAIT",
                ("raccords", "petites fournitures"),
            ),
        ),
    ),
    "ELECTRICITE": CatalogueMetier(
        code="ELECTRICITE",
        libelle="Électricité",
        description="Tableau électrique, appareillage, éclairage et mise aux normes",
        prestations=(
            PrestationModele(
                "Main-d'œuvre électricité",
                "MAIN_OEUVRE",
                "HEURE",
                ("heure électricien", "mo électricité"),
            ),
            PrestationModele(
                "Fourniture et pose de prise de courant 16A",
                "MAIN_OEUVRE",
                "UNITE",
                ("prise 16a", "prise électrique", "prise de courant"),
            ),
            PrestationModele(
                "Fourniture et pose d'interrupteur va-et-vient",
                "MAIN_OEUVRE",
                "UNITE",
                ("interrupteur", "va-et-vient"),
            ),
            PrestationModele(
                "Création de point lumineux plafond avec DCL",
                "MAIN_OEUVRE",
                "UNITE",
                ("point lumineux", "dcl", "plafonnier"),
            ),
            PrestationModele(
                "Pose de spot LED encastré",
                "MAIN_OEUVRE",
                "UNITE",
                ("spot led", "spot encastré"),
            ),
            PrestationModele(
                "Remplacement de tableau électrique équipé",
                "FORFAIT",
                "UNITE",
                ("tableau électrique", "coffret électrique"),
            ),
            PrestationModele(
                "Création de circuit spécialisé 20A ou 32A",
                "FORFAIT",
                "UNITE",
                ("circuit spécialisé", "ligne 32a", "prise plaque"),
            ),
            PrestationModele(
                "Tirage de gaine ICTA précâblée",
                "MAIN_OEUVRE",
                "ML",
                ("gaine icta", "tirage câble"),
            ),
            PrestationModele(
                "Pose de radiateur électrique à inertie",
                "MAIN_OEUVRE",
                "UNITE",
                ("radiateur électrique", "convecteur"),
            ),
            PrestationModele(
                "Mise en sécurité et diagnostic électrique",
                "FORFAIT",
                "FORFAIT",
                ("mise aux normes", "mise en sécurité"),
            ),
        ),
    ),
    "PEINTURE": CatalogueMetier(
        code="PEINTURE",
        libelle="Peinture / Revêtements",
        description="Préparation des supports, enduit, peinture murs/plafonds et sols souples",
        prestations=(
            PrestationModele(
                "Protection des sols et du mobilier",
                "FORFAIT",
                "FORFAIT",
                ("bâchage", "protection chantier"),
            ),
            PrestationModele(
                "Préparation des murs : rebouchage et ponçage",
                "MAIN_OEUVRE",
                "M2",
                ("préparation murs", "rebouchage"),
            ),
            PrestationModele(
                "Enduit de lissage complet sur murs",
                "MAIN_OEUVRE",
                "M2",
                ("ratissage", "enduit lissage"),
            ),
            PrestationModele(
                "Application impression et deux couches peinture murs",
                "MAIN_OEUVRE",
                "M2",
                ("peinture murs", "peinture murale"),
            ),
            PrestationModele(
                "Application peinture mat plafond deux couches",
                "MAIN_OEUVRE",
                "M2",
                ("peinture plafond", "plafond blanc"),
            ),
            PrestationModele(
                "Peinture boiseries, portes et plinthes",
                "MAIN_OEUVRE",
                "ML",
                ("peinture boiseries", "peinture plinthes"),
            ),
            PrestationModele(
                "Pose de toile de verre à peindre",
                "MAIN_OEUVRE",
                "M2",
                ("toile de verre", "fibre de verre"),
            ),
            PrestationModele(
                "Dépose de papier peint existant",
                "MAIN_OEUVRE",
                "M2",
                ("détapissage", "dépose papier peint"),
            ),
            PrestationModele(
                "Fourniture peinture acrylique professionnelle",
                "FOURNITURE",
                "M2",
                ("fourniture peinture",),
            ),
            PrestationModele(
                "Nettoyage de fin de chantier",
                "FORFAIT",
                "FORFAIT",
                ("nettoyage", "repli chantier"),
            ),
        ),
    ),
    "MACONNERIE": CatalogueMetier(
        code="MACONNERIE",
        libelle="Maçonnerie / Gros œuvre",
        description="Démolition, parpaings, dalles béton, chapes et ouvertures",
        prestations=(
            PrestationModele(
                "Démolition de cloison ou mur non porteur",
                "MAIN_OEUVRE",
                "M2",
                ("démolition mur", "abattage cloison"),
            ),
            PrestationModele(
                "Évacuation des gravats en déchetterie",
                "FORFAIT",
                "M3",
                ("gravats", "benne gravats", "évacuation gravats"),
            ),
            PrestationModele(
                "Montage de mur en parpaings creux 20 cm",
                "MAIN_OEUVRE",
                "M2",
                ("parpaing", "mur parpaings", "agglo"),
            ),
            PrestationModele(
                "Coulage de dalle béton armé",
                "MAIN_OEUVRE",
                "M2",
                ("dalle béton", "dalle"),
            ),
            PrestationModele(
                "Réalisation de chape ciment dressée",
                "MAIN_OEUVRE",
                "M2",
                ("chape", "chape ciment"),
            ),
            PrestationModele(
                "Création d'ouverture dans mur porteur avec IPN",
                "FORFAIT",
                "UNITE",
                ("ouverture mur porteur", "pose ipn"),
            ),
            PrestationModele(
                "Enduit de façade monocouche gratté",
                "MAIN_OEUVRE",
                "M2",
                ("crépis", "enduit façade", "ravalement"),
            ),
            PrestationModele(
                "Terrassement en tranchée pour fondations",
                "MAIN_OEUVRE",
                "ML",
                ("fondations", "fouille", "tranchée"),
            ),
            PrestationModele(
                "Fourniture béton prêt à l'emploi",
                "FOURNITURE",
                "M3",
                ("béton toupie", "béton"),
            ),
            PrestationModele(
                "Main-d'œuvre maçonnerie",
                "MAIN_OEUVRE",
                "HEURE",
                ("heure maçon", "mo maçonnerie"),
            ),
        ),
    ),
    "CARRELAGE": CatalogueMetier(
        code="CARRELAGE",
        libelle="Carrelage / Faïence",
        description="Ragréage, étanchéité, pose de carrelage sol, faïence et plinthes",
        prestations=(
            PrestationModele(
                "Dépose de carrelage existant et évacuation",
                "MAIN_OEUVRE",
                "M2",
                ("dépose carrelage", "casse carrelage"),
            ),
            PrestationModele(
                "Ragréage fibré autolissant P3",
                "MAIN_OEUVRE",
                "M2",
                ("ragréage", "ragréage sol"),
            ),
            PrestationModele(
                "Système d'étanchéité liquide sous carrelage (SPEC)",
                "MAIN_OEUVRE",
                "M2",
                ("étanchéité douche", "spec"),
            ),
            PrestationModele(
                "Pose de carrelage sol grès cérame avec joints",
                "MAIN_OEUVRE",
                "M2",
                ("carrelage sol", "pose carrelage", "grès cérame"),
            ),
            PrestationModele(
                "Pose de faïence murale avec joints",
                "MAIN_OEUVRE",
                "M2",
                ("faïence", "carrelage mural"),
            ),
            PrestationModele(
                "Pose de plinthes carrelées",
                "MAIN_OEUVRE",
                "ML",
                ("plinthes carrelage", "plinthe"),
            ),
            PrestationModele(
                "Fourniture colle flex C2S et mortier de jointoiement",
                "FOURNITURE",
                "M2",
                ("colle carrelage", "joints carrelage"),
            ),
            PrestationModele(
                "Pose de profilé de finition aluminium",
                "MAIN_OEUVRE",
                "ML",
                ("baguette angle", "profilé alu"),
            ),
            PrestationModele(
                "Joints silicone périphériques sanitaires",
                "FORFAIT",
                "ML",
                ("joint silicone", "silicone"),
            ),
        ),
    ),
    "MENUISERIE": CatalogueMetier(
        code="MENUISERIE",
        libelle="Menuiserie",
        description="Fenêtres, portes, parquet, placards et terrasses bois",
        prestations=(
            PrestationModele(
                "Dépose de menuiserie existante et évacuation",
                "MAIN_OEUVRE",
                "UNITE",
                ("dépose fenêtre", "dépose porte"),
            ),
            PrestationModele(
                "Pose de fenêtre double vitrage PVC ou alu",
                "MAIN_OEUVRE",
                "UNITE",
                ("fenêtre", "pose fenêtre"),
            ),
            PrestationModele(
                "Pose de porte-fenêtre ou baie vitrée coulissante",
                "MAIN_OEUVRE",
                "UNITE",
                ("baie vitrée", "porte-fenêtre"),
            ),
            PrestationModele(
                "Pose de bloc-porte intérieur",
                "MAIN_OEUVRE",
                "UNITE",
                ("porte intérieure", "bloc-porte"),
            ),
            PrestationModele(
                "Pose de volet roulant motorisé",
                "MAIN_OEUVRE",
                "UNITE",
                ("volet roulant", "vr électrique"),
            ),
            PrestationModele(
                "Pose de parquet stratifié ou contrecollé flottant",
                "MAIN_OEUVRE",
                "M2",
                ("parquet", "parquet flottant", "stratifié"),
            ),
            PrestationModele(
                "Pose de plinthes bois ou MDF",
                "MAIN_OEUVRE",
                "ML",
                ("plinthes bois", "plinthes mdf"),
            ),
            PrestationModele(
                "Aménagement de placard avec portes coulissantes",
                "FORFAIT",
                "UNITE",
                ("placard", "dressing"),
            ),
            PrestationModele(
                "Pose de terrasse bois sur lambourdes",
                "MAIN_OEUVRE",
                "M2",
                ("terrasse bois", "lames bois"),
            ),
        ),
    ),
    "PLATRERIE": CatalogueMetier(
        code="PLATRERIE",
        libelle="Plâtrerie / Isolation",
        description="Cloisons BA13, faux plafonds, doublage isolant et bandes à joints",
        prestations=(
            PrestationModele(
                "Création de cloison plaques de plâtre BA13 sur ossature",
                "MAIN_OEUVRE",
                "M2",
                ("placo", "cloison placo", "ba13"),
            ),
            PrestationModele(
                "Création de cloison hydrofuge BA13 pièce humide",
                "MAIN_OEUVRE",
                "M2",
                ("placo vert", "placo hydro", "ba13 hydrofuge"),
            ),
            PrestationModele(
                "Doublage isolant thermique murs avec laine minérale",
                "MAIN_OEUVRE",
                "M2",
                ("doublage isolant", "isolation mur"),
            ),
            PrestationModele(
                "Pose de faux plafond plaques de plâtre sur suspentes",
                "MAIN_OEUVRE",
                "M2",
                ("faux plafond", "plafond placo"),
            ),
            PrestationModele(
                "Isolation des combles perdus par laine soufflée",
                "MAIN_OEUVRE",
                "M2",
                ("isolation combles", "laine soufflée"),
            ),
            PrestationModele(
                "Traitement des joints plaques de plâtre (bandes et enduit)",
                "MAIN_OEUVRE",
                "M2",
                ("bandes placo", "bandes à joints"),
            ),
            PrestationModele(
                "Création de coffrage technique plaques de plâtre",
                "MAIN_OEUVRE",
                "ML",
                ("coffrage", "caisson placo"),
            ),
            PrestationModele(
                "Fourniture plaques BA13, rails, montants et isolant",
                "FOURNITURE",
                "M2",
                ("fourniture placo", "laine de verre"),
            ),
            PrestationModele(
                "Main-d'œuvre plâtrerie / plaquiste",
                "MAIN_OEUVRE",
                "HEURE",
                ("heure plaquiste", "mo placo"),
            ),
        ),
    ),
}

ORDRE_METIERS: tuple[MetierCatalogue, ...] = (
    "PLOMBERIE",
    "ELECTRICITE",
    "PEINTURE",
    "MACONNERIE",
    "CARRELAGE",
    "MENUISERIE",
    "PLATRERIE",
)
