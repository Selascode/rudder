"""Génération native Factur-X (XML UN/CEFACT CII EN 16931 + PDF/A-3 embarqué via pypdf)."""

import io
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID
from xml.etree import ElementTree as ET

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    TextStringObject,
)

_CENTIME = Decimal("0.01")

_NS_RSM = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
_NS_RAM = "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
_NS_UDT = "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"
_NS_QDT = "urn:un:unece:uncefact:data:standard:QualifiedDataType:100"

ET.register_namespace("rsm", _NS_RSM)
ET.register_namespace("ram", _NS_RAM)
ET.register_namespace("udt", _NS_UDT)
ET.register_namespace("qdt", _NS_QDT)

_TYPE_CODES = {
    "FINALE": "380",
    "INTERMEDIAIRE": "380",
    "SOLDE": "380",
    "ACOMPTE": "386",
    "AVOIR": "381",
}


@dataclass(frozen=True, slots=True)
class LigneFactureDoc:
    ordre: int
    designation: str
    unite: str
    quantite: Decimal
    prix_unitaire_ht: Decimal
    taux_tva: Decimal
    total_ligne_ht: Decimal


@dataclass(frozen=True, slots=True)
class TvaFactureDoc:
    taux_tva: Decimal
    base_ht: Decimal
    montant_tva: Decimal


@dataclass(frozen=True, slots=True)
class FactureDoc:
    id: UUID
    numero: str
    type_facture: str
    numero_devis: str | None
    numero_facture_origine: str | None
    objet: str | None
    date_emission: date
    date_echeance: date
    conditions_paiement: str | None
    penalites_retard: str | None
    mention_escompte: str | None
    pourcentage_acompte: Decimal | None
    remise_globale_ht: Decimal
    total_ht: Decimal
    total_tva: Decimal
    total_ttc: Decimal
    montant_regle_ttc: Decimal
    lignes: tuple[LigneFactureDoc, ...]
    totaux_tva: tuple[TvaFactureDoc, ...]
    snapshot: Mapping[str, Any]

    def total_lignes_ht(self, taux_tva: Decimal | None = None) -> Decimal:
        """Somme des lignes avant remise globale, toutes ou pour un seul taux de TVA."""
        return sum(
            (
                lg.total_ligne_ht
                for lg in self.lignes
                if taux_tva is None or lg.taux_tva == taux_tva
            ),
            Decimal("0.00"),
        )


def _fmt_montant(val: Decimal) -> str:
    return f"{val.quantize(_CENTIME, rounding=ROUND_HALF_UP):.2f}"


def _fmt_date_102(d: date) -> str:
    return d.strftime("%Y%m%d")


def _sub(
    parent: ET.Element, ns: str, tag: str, text: str | None = None, **attrs: str
) -> ET.Element:
    el = ET.SubElement(parent, f"{{{ns}}}{tag}", attrs)
    if text is not None:
        el.text = text
    return el


def generer_xml_facturx(facture: FactureDoc) -> bytes:
    """Produit le XML CII D16B conforme au profil Factur-X EN 16931."""
    ent = facture.snapshot.get("entreprise") or {}
    cli = facture.snapshot.get("client") or {}
    franchise = ent.get("regime_tva") == "FRANCHISE_BASE"

    root = ET.Element(f"{{{_NS_RSM}}}CrossIndustryInvoice")

    # 1. Contexte d'échange (Profil EN 16931)
    ctx = _sub(root, _NS_RSM, "ExchangedDocumentContext")
    guide = _sub(ctx, _NS_RAM, "GuidelineSpecifiedDocumentContextParameter")
    _sub(
        guide,
        _NS_RAM,
        "ID",
        "urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:en16931",
    )

    # 2. En-tête document
    doc = _sub(root, _NS_RSM, "ExchangedDocument")
    _sub(doc, _NS_RAM, "ID", facture.numero)
    _sub(doc, _NS_RAM, "TypeCode", _TYPE_CODES.get(facture.type_facture, "380"))
    dt = _sub(doc, _NS_RAM, "IssueDateTime")
    _sub(dt, _NS_UDT, "DateTimeString", _fmt_date_102(facture.date_emission), format="102")
    if facture.objet:
        note = _sub(doc, _NS_RAM, "IncludedNote")
        _sub(note, _NS_RAM, "Content", facture.objet)

    # 3. Transaction commerciale
    tx = _sub(root, _NS_RSM, "SupplyChainTradeTransaction")

    for lg in facture.lignes:
        item = _sub(tx, _NS_RAM, "IncludedSupplyChainTradeLineItem")
        line_doc = _sub(item, _NS_RAM, "AssociatedDocumentLineDocument")
        _sub(line_doc, _NS_RAM, "LineID", str(lg.ordre))
        prod = _sub(item, _NS_RAM, "SpecifiedTradeProduct")
        _sub(prod, _NS_RAM, "Name", lg.designation)
        agree = _sub(item, _NS_RAM, "SpecifiedLineTradeAgreement")
        net_p = _sub(agree, _NS_RAM, "NetPriceProductTradePrice")
        _sub(net_p, _NS_RAM, "ChargeAmount", _fmt_montant(lg.prix_unitaire_ht))
        deliv = _sub(item, _NS_RAM, "SpecifiedLineTradeDelivery")
        _sub(deliv, _NS_RAM, "BilledQuantity", f"{lg.quantite:.3f}", unitCode="C62")
        settle = _sub(item, _NS_RAM, "SpecifiedLineTradeSettlement")
        tax = _sub(settle, _NS_RAM, "ApplicableTradeTax")
        _sub(tax, _NS_RAM, "TypeCode", "VAT")
        _sub(tax, _NS_RAM, "CategoryCode", "E" if franchise or lg.taux_tva == 0 else "S")
        _sub(tax, _NS_RAM, "RateApplicablePercent", _fmt_montant(lg.taux_tva))
        summ = _sub(settle, _NS_RAM, "SpecifiedTradeSettlementLineMonetarySummation")
        _sub(summ, _NS_RAM, "LineTotalAmount", _fmt_montant(lg.total_ligne_ht))

    # Accord vendeur / acheteur
    hdr_agree = _sub(tx, _NS_RAM, "ApplicableHeaderTradeAgreement")
    if facture.numero_devis:
        ref = _sub(hdr_agree, _NS_RAM, "BuyerOrderReferencedDocument")
        _sub(ref, _NS_RAM, "IssuerAssignedID", facture.numero_devis)

    seller = _sub(hdr_agree, _NS_RAM, "SellerTradeParty")
    _sub(seller, _NS_RAM, "Name", str(ent.get("nom_commercial") or "Artisan"))
    if ent.get("siret"):
        legal = _sub(seller, _NS_RAM, "SpecifiedLegalOrganization")
        _sub(legal, _NS_RAM, "ID", str(ent["siret"]), schemeID="0002")
    s_addr = _sub(seller, _NS_RAM, "PostalTradeAddress")
    _sub(s_addr, _NS_RAM, "LineOne", str(ent.get("adresse_siege") or ""))
    _sub(s_addr, _NS_RAM, "CountryID", "FR")
    if ent.get("numero_tva_intracom"):
        tax_reg = _sub(seller, _NS_RAM, "SpecifiedTaxRegistration")
        _sub(tax_reg, _NS_RAM, "ID", str(ent["numero_tva_intracom"]), schemeID="VA")

    buyer = _sub(hdr_agree, _NS_RAM, "BuyerTradeParty")
    _sub(buyer, _NS_RAM, "Name", str(cli.get("nom_ou_raison_sociale") or "Client"))
    if cli.get("siret"):
        b_legal = _sub(buyer, _NS_RAM, "SpecifiedLegalOrganization")
        _sub(b_legal, _NS_RAM, "ID", str(cli["siret"]), schemeID="0002")
    b_addr = _sub(buyer, _NS_RAM, "PostalTradeAddress")
    _sub(b_addr, _NS_RAM, "LineOne", str(cli.get("adresse_facturation") or ""))
    _sub(b_addr, _NS_RAM, "CountryID", "FR")

    _sub(tx, _NS_RAM, "ApplicableHeaderTradeDelivery")

    hdr_settle = _sub(tx, _NS_RAM, "ApplicableHeaderTradeSettlement")
    _sub(hdr_settle, _NS_RAM, "InvoiceCurrencyCode", "EUR")
    if ent.get("iban_rib"):
        means = _sub(hdr_settle, _NS_RAM, "SpecifiedTradeSettlementPaymentMeans")
        _sub(means, _NS_RAM, "TypeCode", "58")
        acct = _sub(means, _NS_RAM, "PayeePartyCreditorFinancialAccount")
        _sub(acct, _NS_RAM, "IBANID", str(ent["iban_rib"]))

    if franchise:
        t = _sub(hdr_settle, _NS_RAM, "ApplicableTradeTax")
        _sub(t, _NS_RAM, "CalculatedAmount", "0.00")
        _sub(t, _NS_RAM, "TypeCode", "VAT")
        _sub(t, _NS_RAM, "ExemptionReason", "TVA non applicable, art. 293 B du CGI")
        _sub(t, _NS_RAM, "BasisAmount", _fmt_montant(facture.total_ht))
        _sub(t, _NS_RAM, "CategoryCode", "E")
        _sub(t, _NS_RAM, "RateApplicablePercent", "0.00")
    else:
        for tva in facture.totaux_tva:
            t = _sub(hdr_settle, _NS_RAM, "ApplicableTradeTax")
            _sub(t, _NS_RAM, "CalculatedAmount", _fmt_montant(tva.montant_tva))
            _sub(t, _NS_RAM, "TypeCode", "VAT")
            _sub(t, _NS_RAM, "BasisAmount", _fmt_montant(tva.base_ht))
            _sub(t, _NS_RAM, "CategoryCode", "E" if tva.taux_tva == 0 else "S")
            _sub(t, _NS_RAM, "RateApplicablePercent", _fmt_montant(tva.taux_tva))

    # Remise globale (BG-20) : une par taux, écart entre les lignes et la base taxable du taux.
    for tva in facture.totaux_tva if facture.remise_globale_ht else ():
        part = facture.total_lignes_ht(tva.taux_tva) - tva.base_ht
        if part == 0:
            continue
        remise = _sub(hdr_settle, _NS_RAM, "SpecifiedTradeAllowanceCharge")
        indicateur = _sub(remise, _NS_RAM, "ChargeIndicator")
        _sub(indicateur, _NS_UDT, "Indicator", "false")
        _sub(remise, _NS_RAM, "ActualAmount", _fmt_montant(part))
        _sub(remise, _NS_RAM, "Reason", "Remise globale")
        categorie = _sub(remise, _NS_RAM, "CategoryTradeTax")
        _sub(categorie, _NS_RAM, "TypeCode", "VAT")
        _sub(categorie, _NS_RAM, "CategoryCode", "E" if franchise or tva.taux_tva == 0 else "S")
        _sub(categorie, _NS_RAM, "RateApplicablePercent", _fmt_montant(tva.taux_tva))

    terms = _sub(hdr_settle, _NS_RAM, "SpecifiedTradePaymentTerms")
    if facture.conditions_paiement:
        _sub(terms, _NS_RAM, "Description", facture.conditions_paiement)
    due = _sub(terms, _NS_RAM, "DueDateDateTime")
    _sub(due, _NS_UDT, "DateTimeString", _fmt_date_102(facture.date_echeance), format="102")

    reste = max(Decimal("0.00"), facture.total_ttc - facture.montant_regle_ttc)
    totals = _sub(hdr_settle, _NS_RAM, "SpecifiedTradeSettlementHeaderMonetarySummation")
    _sub(totals, _NS_RAM, "LineTotalAmount", _fmt_montant(facture.total_lignes_ht()))
    if facture.remise_globale_ht:
        _sub(totals, _NS_RAM, "AllowanceTotalAmount", _fmt_montant(facture.remise_globale_ht))
    _sub(totals, _NS_RAM, "TaxBasisTotalAmount", _fmt_montant(facture.total_ht))
    _sub(totals, _NS_RAM, "TaxTotalAmount", _fmt_montant(facture.total_tva), currencyID="EUR")
    _sub(totals, _NS_RAM, "GrandTotalAmount", _fmt_montant(facture.total_ttc))
    _sub(totals, _NS_RAM, "TotalPrepaidAmount", _fmt_montant(facture.montant_regle_ttc))
    _sub(totals, _NS_RAM, "DuePayableAmount", _fmt_montant(reste))

    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if not isinstance(xml_bytes, bytes):
        raise TypeError("XML Factur-X attendu en bytes")
    ET.fromstring(xml_bytes)
    return xml_bytes


def _xmp_facturx(numero: str) -> bytes:
    xmp = (
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" '
        'xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/" '
        'xmlns:fx="urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#">'
        "<pdfaid:part>3</pdfaid:part>"
        "<pdfaid:conformance>B</pdfaid:conformance>"
        "<fx:DocumentType>INVOICE</fx:DocumentType>"
        "<fx:DocumentFileName>factur-x.xml</fx:DocumentFileName>"
        "<fx:Version>1.0</fx:Version>"
        "<fx:ConformanceLevel>EN 16931</fx:ConformanceLevel>"
        f"<fx:DocumentIdentifier>{numero}</fx:DocumentIdentifier>"
        "</rdf:Description>"
        "</rdf:RDF>"
        "</x:xmpmeta>"
        '<?xpacket end="w"?>'
    )
    return xmp.encode("utf-8")


def assembler_pdf_facturx(pdf_bytes: bytes, xml_bytes: bytes, numero: str) -> bytes:
    """Embarque `factur-x.xml` + métadonnées XMP PDF/A-3 dans le PDF WeasyPrint."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter()
    writer.append(reader)

    ef = writer.add_attachment("factur-x.xml", xml_bytes)
    ef.associated_file_relationship = NameObject("/Alternative")
    ef.subtype = NameObject("/text#2Fxml")
    ef.description = TextStringObject("Factur-X EN 16931 XML")

    if ef.pdf_object.indirect_reference is not None:
        writer._root_object[NameObject("/AF")] = ArrayObject([ef.pdf_object.indirect_reference])

    meta_stream = DecodedStreamObject()
    meta_stream.set_data(_xmp_facturx(numero))
    meta_stream.update(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Metadata"),
                NameObject("/Subtype"): NameObject("/XML"),
            }
        )
    )
    meta_ref = writer._add_object(meta_stream)
    writer._root_object[NameObject("/Metadata")] = meta_ref

    sortie = io.BytesIO()
    writer.write(sortie)
    return sortie.getvalue()
