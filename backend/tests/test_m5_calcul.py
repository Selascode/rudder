"""m5_devis : moteur de calcul HT / TVA / TTC (RG_03, US-31, DEC-030). Tests purs, sans base."""

from decimal import Decimal

import pytest

from app.modules.m5_devis.calcul import (
    MONTANT_MAX,
    CalculImpossible,
    LigneACalculer,
    Remise,
    TotalTva,
    calculer,
    total_ligne,
)

D = Decimal


def _ligne(
    quantite: str, prix: str | None, taux: str = "20", remise: Remise | None = None
) -> LigneACalculer:
    return LigneACalculer(D(quantite), None if prix is None else D(prix), D(taux), remise)


def test_devis_vide() -> None:
    t = calculer([], None)
    assert (t.total_ht, t.total_tva, t.total_ttc, t.tva) == (D("0.00"), D("0.00"), D("0.00"), ())


def test_une_ligne_simple() -> None:
    t = calculer([_ligne("3", "45.50")], None)
    assert t.totaux_lignes == (D("136.50"),)
    assert t.tva == (TotalTva(D("20.00"), D("136.50"), D("27.30")),)
    assert (t.total_ht, t.total_tva, t.total_ttc) == (D("136.50"), D("27.30"), D("163.80"))


@pytest.mark.parametrize(
    ("quantite", "prix", "attendu"),
    [
        ("1.5", "10.33", "15.50"),  # 15,495 -> 15,50 (demi au supérieur)
        ("0.25", "0.10", "0.03"),  # 0,025 -> 0,03
        ("2.5", "0.01", "0.03"),  # 0,025 -> 0,03
        ("0.01", "0.49", "0.00"),  # 0,0049 -> 0,00
        ("3", "33.33", "99.99"),
        ("2.75", "45.50", "125.13"),  # 2,75 m² × 45,50 = 125,125 -> 125,13
    ],
)
def test_arrondi_demi_au_superieur_au_centime(quantite: str, prix: str, attendu: str) -> None:
    assert total_ligne(_ligne(quantite, prix)) == D(attendu)


def test_ligne_a_renseigner_vaut_zero_et_ignore_sa_remise() -> None:
    """RG_02 : pas de prix, pas de montant ; la remise d'une ligne sans prix est sans effet."""
    t = calculer([_ligne("2", None, remise=Remise("MONTANT", D("10"))), _ligne("1", "100")], None)
    assert t.totaux_lignes == (D("0.00"), D("100.00"))
    assert t.total_ttc == D("120.00")


def test_remise_de_ligne_en_pourcentage_et_en_montant() -> None:
    assert total_ligne(_ligne("1", "99.99", remise=Remise("POURCENTAGE", D("10")))) == D("89.99")
    assert total_ligne(_ligne("2", "50", remise=Remise("MONTANT", D("15.5")))) == D("84.50")
    assert total_ligne(_ligne("1", "50", remise=Remise("POURCENTAGE", D("100")))) == D("0.00")


def test_remise_de_ligne_superieure_au_montant_refusee() -> None:
    with pytest.raises(CalculImpossible, match="remise de la ligne"):
        total_ligne(_ligne("1", "50", remise=Remise("MONTANT", D("50.01"))))


def test_tva_calculee_par_taux_et_non_ligne_par_ligne() -> None:
    """3 lignes à 0,10 € HT à 5,5 % : ligne par ligne, 3 × 0,01 = 0,03 ; par taux, 0,02."""
    t = calculer([_ligne("1", "0.10", "5.5")] * 3, None)
    assert t.tva == (TotalTva(D("5.50"), D("0.30"), D("0.02")),)
    assert t.total_ttc == D("0.32")


def test_ventilation_par_taux_triee() -> None:
    t = calculer(
        [
            _ligne("10", "45", "10"),
            _ligne("1", "200", "20"),
            _ligne("2", "30", "10"),
            _ligne("1", "80", "0"),
        ],
        None,
    )
    assert t.tva == (
        TotalTva(D("0.00"), D("80.00"), D("0.00")),
        TotalTva(D("10.00"), D("510.00"), D("51.00")),
        TotalTva(D("20.00"), D("200.00"), D("40.00")),
    )
    assert (t.total_ht, t.total_tva, t.total_ttc) == (D("790.00"), D("91.00"), D("881.00"))


def test_taux_ecrits_differemment_regroupes() -> None:
    t = calculer([_ligne("1", "10", "5.5"), _ligne("1", "10", "5.50")], None)
    assert [x.taux_tva for x in t.tva] == [D("5.50")]


def test_remise_globale_repartie_au_prorata() -> None:
    """Remise de 100 € sur 600 € HT (400 à 20 %, 200 à 10 %) : 66,67 + 33,33."""
    t = calculer([_ligne("1", "400", "20"), _ligne("1", "200", "10")], Remise("MONTANT", D("100")))
    assert t.sous_total_ht == D("600.00")
    assert t.remise_globale_ht == D("100.00")
    assert t.tva == (
        TotalTva(D("10.00"), D("166.67"), D("16.67")),
        TotalTva(D("20.00"), D("333.33"), D("66.67")),
    )
    assert (t.total_ht, t.total_tva, t.total_ttc) == (D("500.00"), D("83.34"), D("583.34"))


def test_reste_d_arrondi_sur_la_plus_grosse_base() -> None:
    """Remise de 0,02 € sur 3 bases égales : prorata 0,0067 -> 0,01 chacune, soit 0,03.
    Le centime en trop est rendu par la base la plus élevée (à égalité : taux le plus fort)."""
    t = calculer(
        [_ligne("1", "1", "5.5"), _ligne("1", "1", "10"), _ligne("1", "1", "20")],
        Remise("MONTANT", D("0.02")),
    )
    assert [x.base_ht for x in t.tva] == [D("0.99"), D("0.99"), D("1.00")]
    assert t.total_ht == D("2.98")


def test_remise_globale_en_pourcentage() -> None:
    t = calculer([_ligne("1", "333.33", "20")], Remise("POURCENTAGE", D("15")))
    assert t.remise_globale_ht == D("50.00")  # 49,9995 -> 50,00
    assert (t.total_ht, t.total_tva, t.total_ttc) == (D("283.33"), D("56.67"), D("340.00"))


def test_remise_globale_totale_ne_laisse_aucune_base_negative() -> None:
    t = calculer(
        [_ligne("1", "0.01", "5.5"), _ligne("1", "0.02", "20")], Remise("POURCENTAGE", D("100"))
    )
    assert all(x.base_ht == 0 for x in t.tva)
    assert t.total_ttc == D("0.00")


@pytest.mark.parametrize("valeur", ["0.01", "0.02", "1.03", "2.99"])
def test_remise_presque_totale_sur_nombreux_taux_reste_exacte(valeur: str) -> None:
    """Somme des bases = sous-total − remise au centime près, aucune base négative."""
    lignes = [_ligne("1", "0.01", t) for t in ("0", "2.1", "5.5", "10")] + [
        _ligne("1", "2.96", "20")
    ]
    t = calculer(lignes, Remise("MONTANT", D("3.00") - D(valeur)))
    assert t.total_ht == D(valeur)
    assert all(x.base_ht >= 0 for x in t.tva)


def test_remise_globale_superieure_au_total_refusee() -> None:
    with pytest.raises(CalculImpossible, match="remise globale"):
        calculer([_ligne("1", "100")], Remise("MONTANT", D("100.01")))


def test_montant_hors_limite_refuse() -> None:
    with pytest.raises(CalculImpossible, match="trop élevé"):
        calculer([_ligne("99999999.99", "99999999.99")], None)
    with pytest.raises(CalculImpossible, match="trop élevé"):
        calculer([_ligne("1", "99999999.99")] * 101, None)
    assert calculer([_ligne("100", "99999999.99", "0")], None).total_ht <= MONTANT_MAX


def test_ttc_egal_ht_plus_tva_sur_un_grand_nombre_de_cas() -> None:
    """Contrainte ck_devis_totaux : TTC = HT + TVA, et HT = somme des bases ventilées."""
    for i in range(1, 300):
        lignes = [
            _ligne(f"{i % 7 + 1}.{i % 100:02d}", str(D(i) * D("1.37")), "20"),
            _ligne("1", f"{i % 13}.{i % 97:02d}", "5.5", Remise("POURCENTAGE", D(i % 30))),
            _ligne("2.5", f"{i % 11}.99", "10"),
        ]
        t = calculer(lignes, Remise("MONTANT", D(i % 5)))
        assert t.total_ttc == t.total_ht + t.total_tva
        assert t.total_ht == t.sous_total_ht - t.remise_globale_ht
        assert t.total_ht == sum((x.base_ht for x in t.tva), D(0))
