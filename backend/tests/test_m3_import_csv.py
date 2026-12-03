"""m3_catalogue : import CSV ou Excel du catalogue (US-23, DEC-028), RG_02, RG_03, RG_06.

Lecture : encodages et séparateurs d'Excel, classeurs .xlsx (nombres flottants, fichiers
piégés), libellés français, prix en texte, erreurs de ligne et de fichier. API : création ou
mise à jour par désignation, prix vide conservé, rapport d'erreurs, modèle, pagination,
isolation A/B, devis validé intact.
"""

import io
import zipfile
from datetime import date
from decimal import Decimal
from typing import Any

import openpyxl
import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.database import DbRole, get_sessionmaker
from app.modules.m3_catalogue import import_csv, service
from app.modules.m3_catalogue.import_csv import FichierInvalide, lire_fichier, lire_prix
from tests.conftest import DeuxEntreprises, OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import Compte, _compte_verifie
from tests.test_m1_entreprise_champs import _modifier, _profil_complet_franchise

EN_TETE = "designation;type_ligne;unite;prix_unitaire_ht\r\n"


def _csv(*lignes: str, en_tete: str = EN_TETE) -> bytes:
    return (en_tete + "".join(f"{ligne}\r\n" for ligne in lignes)).encode("utf-8")


def _xlsx(*lignes: list[object], autre_feuille: bool = False) -> bytes:
    """Classeur dont la première feuille porte l'en-tête du modèle puis `lignes`."""
    classeur = openpyxl.Workbook()
    feuille = classeur.active
    assert feuille is not None
    feuille.append(["designation", "type_ligne", "unite", "prix_unitaire_ht"])
    for ligne in lignes:
        feuille.append(ligne)
    if autre_feuille:  # ignorée : seule la première feuille est lue
        classeur.create_sheet("Notes").append(["Ne pas importer", "FORFAIT", "LOT", 1])
    tampon = io.BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()


async def _importer(
    client: AsyncClient, compte: Compte, contenu: bytes, nom: str = "catalogue.csv"
) -> Any:
    resp = await client.post(
        "/catalogue/import-csv",
        files={"fichier": (nom, contenu, "application/octet-stream")},
        headers=compte.auth,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _catalogue(client: AsyncClient, compte: Compte) -> dict[str, tuple[Any, ...]]:
    resp = await client.get("/prestations?inclure_inactives=true", headers=compte.auth)
    return {
        p["designation"]: (p["type_ligne"], p["unite"], p["prix_unitaire_ht"], p["actif"])
        for p in resp.json()
    }


# ---------------------------------------------------------------------------
# Lecture du fichier (sans base)
# ---------------------------------------------------------------------------


def test_lit_un_csv_excel_en_francais() -> None:
    """Excel FR : Windows-1252, « ; », libellés de l'interface, prix à virgule et en euros."""
    contenu = (
        "Désignation;Type;Unité;Prix HT\r\n"
        "Pose de faïence;Main-d'œuvre;m²;45,50 €\r\n"
        "Évacuation des gravats;Forfait;forfait;1\u00a0945,5\r\n"
        "Sac de colle;fourniture;U;\r\n"
    ).encode("cp1252")
    lecture = lire_fichier(contenu)
    assert lecture.erreurs == []
    assert [
        (
            ligne.numero_ligne,
            ligne.prestation.designation,
            ligne.prestation.type_ligne,
            ligne.prestation.unite,
            ligne.prestation.prix_unitaire_ht,
        )
        for ligne in lecture.lignes
    ] == [
        (2, "Pose de faïence", "MAIN_OEUVRE", "M2", Decimal("45.50")),
        (3, "Évacuation des gravats", "FORFAIT", "FORFAIT", Decimal("1945.5")),
        (4, "Sac de colle", "FOURNITURE", "UNITE", None),  # RG_02 : aucun prix inventé
    ]


def test_lit_un_csv_utf8_avec_bom_virgules_et_codes() -> None:
    contenu = (
        "\ufeffdesignation,type_ligne,unite,prix_unitaire_ht\n"
        '"Pose, dépose",MAIN_OEUVRE,ML,"12.30"\n'
    )
    lecture = lire_fichier(contenu.encode("utf-8"))
    assert [(ligne.prestation.designation, ligne.prestation.unite) for ligne in lecture.lignes] == [
        ("Pose, dépose", "ML")
    ]


@pytest.mark.parametrize(
    ("cellule", "attendu"),
    [
        ("", None),
        ("  ", None),
        ("0", Decimal("0")),
        ("45", Decimal("45")),
        ("45,5", Decimal("45.5")),
        ("45.50", Decimal("45.50")),
        ("1 945,50 €", Decimal("1945.50")),
        ("1\u202f945,50", Decimal("1945.50")),
        ("99999999,99", Decimal("99999999.99")),
    ],
)
def test_lire_prix_accepte(cellule: str, attendu: Decimal | None) -> None:
    assert lire_prix(cellule) == attendu


@pytest.mark.parametrize(
    "cellule", ["-5", "45,505", "1.945,50", "1e3", "abc", "100000000", "NaN", "45,"]
)
def test_lire_prix_refuse(cellule: str) -> None:
    with pytest.raises(ValueError):
        lire_prix(cellule)


def test_rapporte_les_lignes_refusees_avec_leur_numero() -> None:
    lecture = lire_fichier(
        _csv(
            "Pose de carrelage;MAIN_OEUVRE;M2;45",
            ";MAIN_OEUVRE;M2;45",
            "Peinture;Location;M2;10",
            "Peinture;MAIN_OEUVRE;litre;10",
            "",  # ligne vide : ignorée, mais compte dans la numérotation du tableur
            "Enduit;MAIN_OEUVRE;M2;-3",
            "  pose DE carrelage ;FORFAIT;FORFAIT;10",
            f"{'x' * 256};FORFAIT;FORFAIT;10",
            "Ragréage;FORFAIT;FORFAIT;1.945,50",
        )
    )
    assert [ligne.numero_ligne for ligne in lecture.lignes] == [2]
    assert [(e.numero_ligne, e.motif_rejet) for e in lecture.erreurs] == [
        (3, "Désignation vide"),
        (4, "Type inconnu « Location » : Main-d'œuvre, Fourniture ou Forfait"),
        (5, "Unité inconnue « litre » : h, jour, u, forfait, lot, m, ml, m², m³ ou kg"),
        (7, "Prix négatif refusé"),
        (8, "Doublon de la ligne 2 du fichier"),
        (9, "Désignation trop longue (255 caractères au plus)"),
        (10, "Prix ambigu : utilisez une seule virgule décimale, ex. « 1945,50 »"),
    ]


@pytest.mark.parametrize(
    ("contenu", "message"),
    [
        (b"PK\x03\x04xlsx", "Fichier Excel illisible"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "Ancien format Excel (.xls)"),
        (_xlsx(), "Aucune prestation dans le fichier."),
        (b"", "Fichier vide."),
        (b"designation;unite;prix\r\nPose;M2;4\r\n", "Colonnes manquantes : type_ligne"),
        (EN_TETE.encode(), "Aucune prestation dans le fichier."),
        (
            b"designation;type_ligne;unite;prix\r\n\x81\x8d;FORFAIT;LOT;1\r\n",
            "Encodage non reconnu",
        ),
        (b"x" * (import_csv.TAILLE_MAX_OCTETS + 1), "Fichier trop volumineux"),
        (
            _csv(*[f"P{i};FORFAIT;LOT;1" for i in range(import_csv.LIGNES_MAX + 1)]),
            "Trop de lignes",
        ),
    ],
)
def test_refuse_le_fichier_entier(contenu: bytes, message: str) -> None:
    with pytest.raises(FichierInvalide, match=message.replace("(", r"\(").replace(")", r"\)")):
        lire_fichier(contenu)


def test_lit_un_classeur_xlsx() -> None:
    """Première feuille seulement ; nombres d'Excel (flottants) lus sans arithmétique
    flottante, écart de représentation ramené au centime (RG_03), formule sans valeur = vide."""
    contenu = _xlsx(
        ["Pose de faïence", "Main-d'œuvre", "m²", 45.5],
        ["Évacuation des gravats", "Forfait", "forfait", 1945.5],
        [],  # ligne vide : ignorée, numérotation du tableur conservée
        ["Sac de colle", "fourniture", "u", None],
        ["Prix calculé", "FORFAIT", "LOT", 45.499999999999993],  # 45,50 affiché par Excel
        ["Remise", "FORFAIT", "LOT", "=D2*0.9"],  # formule sans valeur en cache
        ["Forfait entier", "FORFAIT", "LOT", 100],
        ["Prix en texte", "FORFAIT", "LOT", "1 945,50 €"],
        ["Trop précis", "FORFAIT", "LOT", 12.345],
        ["Prix en date", "FORFAIT", "LOT", date(2026, 1, 1)],
        autre_feuille=True,
    )
    lecture = lire_fichier(contenu)
    assert [
        (ligne.numero_ligne, ligne.prestation.designation, ligne.prestation.prix_unitaire_ht)
        for ligne in lecture.lignes
    ] == [
        (2, "Pose de faïence", Decimal("45.5")),
        (3, "Évacuation des gravats", Decimal("1945.5")),
        (5, "Sac de colle", None),
        (6, "Prix calculé", Decimal("45.5")),
        (7, "Remise", None),  # RG_02 : jamais de prix déduit
        (8, "Forfait entier", Decimal("100")),
        (9, "Prix en texte", Decimal("1945.50")),
    ]
    motif = "Prix invalide : nombre positif, 2 décimales au plus, ex. « 45,50 »"
    assert [(e.numero_ligne, e.motif_rejet) for e in lecture.erreurs] == [(10, motif), (11, motif)]
    assert (lecture.lignes[0].prestation.type_ligne, lecture.lignes[0].prestation.unite) == (
        "MAIN_OEUVRE",
        "M2",
    )


def _remplacer_dans_archive(contenu: bytes, nom: str, donnees: bytes) -> bytes:
    sortie = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(contenu)) as source, zipfile.ZipFile(sortie, "w") as cible:
        for entree in source.infolist():
            corps = donnees if entree.filename == nom else source.read(entree.filename)
            cible.writestr(entree.filename, corps, compress_type=zipfile.ZIP_DEFLATED)
    return sortie.getvalue()


def test_refuse_les_classeurs_pieges() -> None:
    sain = _xlsx(["Pose", "FORFAIT", "LOT", 1])
    # Bombe XML (entités imbriquées) : refusée par defusedxml, utilisé par openpyxl.
    bombe_xml = (
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa">'
        b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        b'<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>&b;</t></is></c></row>'
        b"</sheetData></worksheet>"
    )
    with pytest.raises(FichierInvalide, match="Fichier Excel illisible"):
        lire_fichier(_remplacer_dans_archive(sain, "xl/worksheets/sheet1.xml", bombe_xml))
    # Archive qui décompresse bien au-delà de sa taille (bombe zip).
    gonfle = _remplacer_dans_archive(
        sain, "xl/worksheets/sheet1.xml", b" " * (import_csv.TAILLE_DECOMPRESSEE_MAX + 1)
    )
    assert len(gonfle) < import_csv.TAILLE_MAX_OCTETS
    with pytest.raises(FichierInvalide, match="trop volumineux une fois décompressé"):
        lire_fichier(gonfle)


def test_le_modele_se_relit_et_ne_contient_aucun_prix() -> None:
    """RG_02 : le modèle n'a que l'en-tête (une ligne d'exemple serait importée telle quelle)."""
    modele = import_csv.modele_csv()
    assert modele == "\ufeffdesignation;type_ligne;unite;prix_unitaire_ht\r\n"
    contenu = (modele + "Pose;FORFAIT;LOT;\r\n").encode("utf-8")
    assert len(lire_fichier(contenu).lignes) == 1


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


async def test_import_cree_puis_met_a_jour_sans_doublon(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    premier = await _importer(
        client,
        compte,
        _csv(
            "Pose de carrelage;MAIN_OEUVRE;M2;45,00",
            "Forfait salle de bain;FORFAIT;FORFAIT;",
            "Sac de colle;FOURNITURE;UNITE;12.5",
        ),
    )
    assert premier == {"nb_importees": 3, "nb_mises_a_jour": 0, "erreurs": []}

    # Ré-import : casse et espaces différents, prix modifié, prix vide, nouvelle ligne.
    second = await _importer(
        client,
        compte,
        _csv(
            "  POSE DE CARRELAGE ;MAIN_OEUVRE;ML;52",
            "forfait salle de bain;FORFAIT;LOT;800",
            "Sac de colle;FOURNITURE;KG;",
            "Plinthes;FOURNITURE;ML;8",
        ),
    )
    assert second == {"nb_importees": 1, "nb_mises_a_jour": 3, "erreurs": []}
    assert await _catalogue(client, compte) == {
        # Désignation existante conservée ; type, unité et prix mis à jour.
        "Pose de carrelage": ("MAIN_OEUVRE", "ML", "52.00", True),
        "Forfait salle de bain": ("FORFAIT", "LOT", "800.00", True),
        # DEC-028 : prix vide dans le fichier, prix existant conservé.
        "Sac de colle": ("FOURNITURE", "KG", "12.50", True),
        "Plinthes": ("FOURNITURE", "ML", "8.00", True),
    }
    resp = await client.get("/prestations?q=Forfait", headers=compte.auth)
    assert resp.json()[0]["prix_a_confirmer"] is False  # recalculé avec le prix importé


async def test_prix_vide_garde_la_prestation_a_renseigner(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await _importer(client, compte, _csv("Ragréage;MAIN_OEUVRE;M2;"))
    await _importer(client, compte, _csv("Ragréage;MAIN_OEUVRE;M2;"))
    (p,) = (await client.get("/prestations", headers=compte.auth)).json()
    assert (p["prix_unitaire_ht"], p["prix_a_confirmer"]) == (None, True)


async def test_import_partiel_rapporte_les_erreurs(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    resultat = await _importer(
        client, compte, _csv("Pose;MAIN_OEUVRE;M2;45", "Peinture;MAIN_OEUVRE;litre;10")
    )
    assert resultat == {
        "nb_importees": 1,
        "nb_mises_a_jour": 0,
        "erreurs": [
            {
                "numero_ligne": 3,
                "motif_rejet": "Unité inconnue « litre » : h, jour, u, forfait, lot, m, ml, "
                "m², m³ ou kg",
            }
        ],
    }
    assert list(await _catalogue(client, compte)) == ["Pose"]


async def test_import_d_un_classeur_xlsx(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    contenu = _xlsx(["Pose", "Main-d'œuvre", "m²", 45.5], ["Pose", "FORFAIT", "LOT", 1])
    resultat = await _importer(client, compte, contenu, nom="tarifs.xlsx")
    assert resultat == {
        "nb_importees": 1,
        "nb_mises_a_jour": 0,
        "erreurs": [{"numero_ligne": 3, "motif_rejet": "Doublon de la ligne 2 du fichier"}],
    }
    assert await _catalogue(client, compte) == {"Pose": ("MAIN_OEUVRE", "M2", "45.50", True)}


async def test_fichier_refuse_n_importe_rien(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.post(
        "/catalogue/import-csv",
        files={"fichier": ("tarifs.xls", b"\xd0\xcf\x11\xe0...", "application/vnd.ms-excel")},
        headers=compte.auth,
    )
    assert resp.status_code == 422
    assert resp.json()["detail"].startswith("Ancien format Excel (.xls)")
    resp = await client.post("/catalogue/import-csv", headers=compte.auth)  # sans fichier
    assert resp.status_code == 422
    assert await _catalogue(client, compte) == {}


async def test_import_ne_reactive_pas_une_prestation_desactivee(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Une prestation désactivée garde son prix et reste inactive ; l'import en crée une
    nouvelle (l'index d'unicité ne porte que sur les prestations actives, DEC-021)."""
    compte = await _compte_verifie(client, outbox, registre)
    await _importer(client, compte, _csv("Pose;MAIN_OEUVRE;M2;45"))
    (ancienne,) = (await client.get("/prestations", headers=compte.auth)).json()
    await client.patch(f"/prestations/{ancienne['id']}", json={"actif": False}, headers=compte.auth)

    assert (await _importer(client, compte, _csv("Pose;MAIN_OEUVRE;M2;50")))["nb_importees"] == 1
    toutes = (await client.get("/prestations?inclure_inactives=true", headers=compte.auth)).json()
    assert sorted((p["prix_unitaire_ht"], p["actif"]) for p in toutes) == [
        ("45.00", False),
        ("50.00", True),
    ]


async def test_modele_csv(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    assert (await client.get("/catalogue/modele-csv")).status_code == 401
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.get("/catalogue/modele-csv", headers=compte.auth)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/csv; charset=utf-8"
    assert "attachment" in resp.headers["content-disposition"]
    assert resp.content == "\ufeffdesignation;type_ligne;unite;prix_unitaire_ht\r\n".encode()


async def test_import_exige_une_session(client: AsyncClient) -> None:
    resp = await client.post(
        "/catalogue/import-csv",
        files={"fichier": ("c.csv", _csv("Pose;FORFAIT;LOT;1"), "text/csv")},
    )
    assert resp.status_code == 401


async def test_pagination_au_dela_de_200(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    lignes = [f"Prestation {i:03d};FORFAIT;LOT;{i}" for i in range(205)]
    assert (await _importer(client, compte, _csv(*lignes)))["nb_importees"] == 205

    page1 = (await client.get("/prestations", headers=compte.auth)).json()
    page2 = (await client.get("/prestations?decalage=200", headers=compte.auth)).json()
    assert (len(page1), len(page2)) == (200, 5)
    noms = [p["designation"] for p in page1 + page2]
    assert noms == sorted(noms) and len(set(noms)) == 205
    assert (await client.get("/prestations?decalage=-1", headers=compte.auth)).status_code == 422

    # Filtre exact « désactivées » (E17) : la page ne contient que des prestations inactives.
    derniere = page2[-1]
    await client.patch(f"/prestations/{derniere['id']}", json={"actif": False}, headers=compte.auth)
    inactives = (await client.get("/prestations?actif=false", headers=compte.auth)).json()
    assert [p["designation"] for p in inactives] == [derniere["designation"]]
    actives = (await client.get("/prestations?actif=true&decalage=200", headers=compte.auth)).json()
    assert len(actives) == 4


async def test_isolation_import_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """RG_06 : l'import de A ne lit ni ne met à jour la prestation homonyme de B."""
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    await _importer(client, b, _csv("Pose de carrelage;MAIN_OEUVRE;M2;45"))

    resultat = await _importer(client, a, _csv("Pose de carrelage;FORFAIT;LOT;99"))
    assert (resultat["nb_importees"], resultat["nb_mises_a_jour"]) == (1, 0)
    assert await _catalogue(client, b) == {
        "Pose de carrelage": ("MAIN_OEUVRE", "M2", "45.00", True)
    }
    assert await _catalogue(client, a) == {"Pose de carrelage": ("FORFAIT", "LOT", "99.00", True)}


# ---------------------------------------------------------------------------
# Base : devis validé intact
# ---------------------------------------------------------------------------


async def test_import_ne_touche_pas_un_devis_valide(deux_entreprises: DeuxEntreprises) -> None:
    """US-24 : la mise à jour d'un prix par import ne modifie pas la ligne d'un devis validé.
    Transaction ANNULÉE (devis validé immuable : aucune trace, aucun numéro consommé)."""
    a, client_a = deux_entreprises.entreprise_a, deux_entreprises.client_a
    await _modifier(a, _profil_complet_franchise("A"))

    async with get_sessionmaker(DbRole.APP)() as s:
        await s.begin()
        try:
            await s.execute(
                text(
                    "SELECT set_config('app.entreprise_id', :e, true), "
                    "set_config('app.utilisateur_id', '', true)"
                ),
                {"e": str(a)},
            )
            await service.importer_csv(s, _csv("Forfait salle de bain;FORFAIT;FORFAIT;100"))
            prestation_id = (
                await s.execute(text("SELECT id FROM prestation_catalogue WHERE actif"))
            ).scalar_one()
            await s.execute(
                text("UPDATE client SET adresse_facturation = 'Lyon' WHERE id = :id"),
                {"id": client_a},
            )
            dossier = (
                await s.execute(
                    text("INSERT INTO dossier_devis (entreprise_id) VALUES (:e) RETURNING id"),
                    {"e": a},
                )
            ).scalar_one()
            devis = (
                await s.execute(
                    text(
                        "INSERT INTO devis (entreprise_id, dossier_id, client_id, mode_creation, "
                        "total_ht, total_tva, total_ttc) "
                        "VALUES (:e, :d, :c, 'MANUEL', 100, 0, 100) RETURNING id"
                    ),
                    {"e": a, "d": dossier, "c": client_a},
                )
            ).scalar_one()
            await s.execute(
                text(
                    "INSERT INTO ligne_devis (entreprise_id, devis_id, prestation_catalogue_id, "
                    "ordre, designation, type_ligne, unite, quantite, prix_unitaire_ht, "
                    "taux_tva, total_ligne_ht) VALUES (:e, :d, :p, 1, 'Forfait salle de bain', "
                    "'FORFAIT', 'FORFAIT', 1, 100, 0, 100)"
                ),
                {"e": a, "d": devis, "p": prestation_id},
            )
            await s.execute(
                text("UPDATE devis SET statut = 'A_VALIDER' WHERE id = :d"), {"d": devis}
            )
            await s.execute(text("SELECT valider_devis(:d)"), {"d": devis})
            lire_devis = text(
                "SELECT d.statut, d.total_ht::text, l.unite, l.prix_unitaire_ht::text "
                "FROM devis d JOIN ligne_devis l ON l.devis_id = d.id WHERE d.id = :d"
            )
            avant = (await s.execute(lire_devis, {"d": devis})).one()

            resultat = await service.importer_csv(
                s, _csv("FORFAIT SALLE DE BAIN;FORFAIT;LOT;999,99")
            )
            assert (resultat.nb_importees, resultat.nb_mises_a_jour) == (0, 1)
            prix = (
                await s.execute(
                    text("SELECT prix_unitaire_ht::text FROM prestation_catalogue WHERE id = :p"),
                    {"p": prestation_id},
                )
            ).scalar_one()
            assert prix == "999.99"
            assert (await s.execute(lire_devis, {"d": devis})).one() == avant
            assert tuple(avant) == ("VALIDE", "100.00", "FORFAIT", "100.00")
        finally:
            await s.rollback()
