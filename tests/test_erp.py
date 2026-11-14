# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import ast
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import BEISPIELE, beispiel, pruefe

from partask import cli, paket
from partask.erp import aas, cx0129, order
from partask.erp.antwort import antwort_aus_punkten, gesamturteil

WERKRAIL = Path.home() / "Proyectos" / "werkrail-vorarbeit" / "werkrail" / "objekte.py"
JETZT = "2026-11-06T12:00:00+01:00"


# ---------------------------------------------------------------- irot Order


def test_vorgang_aus_buchse():
    tb, _ = beispiel("buchse")
    v = order.zu_vorgang(tb)
    assert v["typ"] == "ANFRAGE" and v["kunde"] == "Beispiel Maschinenbau GmbH" and v["anfrage_nr"] == "ANF-2026-0815"
    assert v["teilbrief_sha256"] == paket.fingerabdruck(tb)
    assert v["positionen"] == [{
        "pos": "10", "kunden_teilnr": "BSP-4711", "bezeichnung": "Buchse", "menge": "500", "einheit": "C62",
        "liefertermin": "2027-01-15", "zeichnung_nr": "Z-4711", "zeichnung_index": "B",
    }]
    assert Decimal(v["positionen"][0]["menge"]) == 500
    assert not any("preis" in k for k in v["positionen"][0])


def test_vorgang_staffel():
    tb, _ = beispiel("flansch")
    tb["quantities"] = [{"quantity": "100"}, {"quantity": "1000", "unit": "C62"}]
    assert [p["pos"] for p in order.zu_vorgang(tb)["positionen"]] == ["10", "20"]


@pytest.mark.skipif(not WERKRAIL.exists(), reason="irot Order (werkrail-vorarbeit) nicht auf diesem Rechner")
def test_feldnamen_wie_werkrail():
    """Nur gelesen: die Positionsfelder heißen wie in werkrail/objekte.py, Klasse Position."""
    baum = ast.parse(WERKRAIL.read_text(encoding="utf-8"))
    klasse = next(k for k in baum.body if isinstance(k, ast.ClassDef) and k.name == "Position")
    felder = {s.target.id for s in klasse.body if isinstance(s, ast.AnnAssign)}
    assert set(order.POSITIONSFELDER) <= felder
    assert re.search(r'^STUECK = "C62"', WERKRAIL.read_text(encoding="utf-8"), re.M)


# ---------------------------------------------------------------- Antwort aus Punkten


@pytest.mark.parametrize(
    ("urteile", "gesamt"),
    [([], "feasible"), (["feasible"], "feasible"), (["feasible", "feasible_with_changes"], "feasible_with_changes"),
     (["feasible_with_changes", "needs_clarification"], "needs_clarification"),
     (["needs_clarification", "not_feasible", "feasible"], "not_feasible")],
)
def test_gesamturteil(urteile, gesamt):
    assert gesamturteil([{"verdict": u} for u in urteile]) == gesamt


def test_antwort_aus_punkten_ist_gueltig():
    tb, _ = beispiel("buchse")
    a = antwort_aus_punkten(
        tb, {"organization": "Werkstatt"},
        je_anforderung=[{"requirement": "material", "verdict": "feasible"},
                        {"requirement": "certificate", "ref": "EMPB", "verdict": "not_feasible",
                         "reason": "CERTIFICATE_NOT_OFFERED"}],
        je_merkmal=[{"feature": "B1", "verdict": "feasible"}],
        gueltig_bis="2026-12-31", jetzt=JETZT,
    )
    assert a["verdict"] == "not_feasible"
    e = pruefe(a, teilbrief=tb)
    assert e.gueltig and e.codes() == []


def test_rueckfrage_macht_aus_machbar_rueckfrage():
    tb, _ = beispiel("buchse")
    a = antwort_aus_punkten(tb, {"organization": "W"}, rueckfragen=[{"id": "Q1", "text": "Fase an B1?"}], jetzt=JETZT)
    assert a["verdict"] == "needs_clarification"
    assert pruefe(a, teilbrief=tb).gueltig


# ---------------------------------------------------------------- CX-0129

# Eigene Beispielanfrage in der Struktur von CX-0129 (Werte erfunden).
CX_ANFRAGE = {
    "cxHeader": {"messageId": "11111111-2222-4333-8444-555555555555", "senderBpn": "BPNL000000000001",
                 "receiverBpn": "BPNL000000000002", "sentDateTime": "2026-11-05T08:00:00Z", "version": "2.0.0",
                 "context": cx0129.KONTEXT_CX},
    "rfqIdentification": {"rfqId": "RFQ-77", "rfqName": "Lagerdeckel", "rfqDateTime": "2026-11-05T08:00:00Z"},
    "rfqSender": {"senderCompanyName": "Muster Antriebe AG", "senderEMail": "rfq@example.net",
                  "deliveryRequirements": "Gitterbox"},
    "rfqConfiguration": {
        "firstDeliveryDate": "2026-12-10", "lastDeliveryDate": "2027-02-10",
        "orderQuantity": {"quantityNumber": 250, "measurementUnit": "unit:piece"},
        "cadFile": {"fileName": "deckel", "fileType": "STEP", "filePath": "https://example.net/deckel.stp"},
        "additionalComments": "Muster zuerst",
        "parts": {"partId": "LD-77", "partName": "Lagerdeckel", "generalTolerance": "ISO 2768-1 (m)",
                  "material": {"materialFamily": "steel"}, "additionalRequirements": "3.1",
                  "manufacturingDomain": "machining",
                  "billOfProcess": {"process": []}},
    },
}


def test_export_buchse():
    tb, _ = beispiel("buchse")
    cx = cx0129.nach_cx(tb)
    assert set(cx) == {"cxHeader", "rfqIdentification", "rfqSender", "rfqConfiguration"}
    k = cx["rfqConfiguration"]
    assert k["parts"]["partName"] == "Buchse" and k["parts"]["partId"] == "BSP-4711"
    assert k["parts"]["generalTolerance"] == "ISO 2768-mK"
    assert k["parts"]["material"] == {"materialFamily": "1.4305+AT (EN 10027-2)"}
    assert k["orderQuantity"] == {"quantityNumber": 500, "measurementUnit": "unit:piece"}
    assert k["cadFile"] == {"fileName": "buchse.stp", "fileType": "STEP", "filePath": "buchse.stp"}
    assert "billOfProcess" not in k["parts"]
    assert "EN10204-3.1" in k["parts"]["additionalRequirements"]
    assert paket.fingerabdruck(tb) in k["additionalComments"] and "5 Merkmale" in k["additionalComments"]
    assert "senderBpn" not in cx["cxHeader"]
    assert cx["cxHeader"]["expectedResponseBy"] == "2026-11-13T23:59:59Z"


def test_export_dezimalmenge():
    tb, _ = beispiel("flansch")
    tb["quantities"] = [{"quantity": "2.5", "unit": "KGM"}]
    assert cx0129.nach_cx(tb)["rfqConfiguration"]["orderQuantity"] == {"quantityNumber": 2.5,
                                                                         "measurementUnit": "unit:kilogram"}


def test_import_ist_gueltiger_entwurf():
    tb = cx0129.aus_cx(CX_ANFRAGE)
    e = pruefe(tb)
    assert e.gueltig, [b.als_dict() for b in e.befunde]
    assert tb["status"] == "draft"
    assert tb["part"] == {"designation": "Lagerdeckel", "source": {"kind": "import", "confidence": 0.5,
                                                                   "text": "Lagerdeckel"}, "partNumber": "LD-77"}
    assert tb["requester"] == {"organization": "Muster Antriebe AG", "email": "rfq@example.net", "reference": "RFQ-77"}
    assert tb["generalTolerance"]["designation"] == "m"
    assert tb["quantities"] == [{"quantity": "250", "unit": "C62"}]
    assert tb["delivery"] == {"firstDate": "2026-12-10", "lastDate": "2027-02-10"}
    assert tb["packaging"] == {"description": "Gitterbox"}
    assert tb["extensions"]["cx0129"]["rfqId"] == "RFQ-77"
    assert "billOfProcess" not in json.dumps(tb)
    assert "attachments" not in tb  # CX trägt keine Prüfsummen


def test_import_kennung_stabil():
    assert cx0129.aus_cx(CX_ANFRAGE)["id"] == cx0129.aus_cx(json.loads(json.dumps(CX_ANFRAGE)))["id"]


def test_hin_und_zurueck():
    tb, _ = beispiel("buchse")
    zurueck = cx0129.aus_cx(cx0129.nach_cx(tb))
    assert zurueck["part"]["designation"] == "Buchse" and zurueck["part"]["partNumber"] == "BSP-4711"
    assert {k: zurueck["material"][k] for k in ("designation", "condition", "standard")} == {
        "designation": "1.4305", "condition": "+AT", "standard": "EN 10027-2"}
    assert {k: zurueck["generalTolerance"][k] for k in ("standard", "designation")} == tb["generalTolerance"]
    assert zurueck["quantities"] == [{"quantity": "500", "unit": "C62"}]
    assert zurueck["delivery"] == tb["delivery"]
    assert zurueck["requester"]["organization"] == tb["requester"]["organization"]
    assert pruefe(zurueck).gueltig


def test_import_ohne_kopf_und_mit_teileliste():
    cx = json.loads(json.dumps(CX_ANFRAGE))
    cx["rfqConfiguration"]["parts"] = [cx["rfqConfiguration"]["parts"]]
    del cx["rfqSender"]
    tb = cx0129.aus_cx(cx)
    assert tb["part"]["designation"] == "Lagerdeckel" and "requester" not in tb


def test_cli_cx0129(tmp_path, capsys):
    aus = tmp_path / "cx.json"
    assert cli.main(["cx0129", "export", str(BEISPIELE / "buchse" / "request.json"), "-o", str(aus)]) == 0
    zurueck = tmp_path / "tb.json"
    assert cli.main(["cx0129", "import", str(aus), "-o", str(zurueck)]) == 0
    assert cli.main(["pruefen", str(zurueck)]) == 0


# ---------------------------------------------------------------- AAS

ID_SHORT = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*$")


def _elemente(e: dict, in_liste: bool = False):
    yield e, in_liste
    if e["modelType"] in ("SubmodelElementCollection", "SubmodelElementList"):
        for k in e["value"]:
            yield from _elemente(k, e["modelType"] == "SubmodelElementList")


@pytest.mark.parametrize("name", ["buchse", "welle", "flansch"])
def test_aas_teilmodell_regeln(name):
    tb, _ = beispiel(name)
    sm = aas.submodell(tb)
    assert sm["modelType"] == "Submodel" and sm["id"] == tb["id"] and ID_SHORT.match(sm["idShort"])
    for oben in sm["submodelElements"]:
        for e, in_liste in _elemente(oben):
            if in_liste:
                assert "idShort" not in e
            else:
                assert ID_SHORT.match(e["idShort"]), e["idShort"]
                assert e["semanticId"]["keys"][0]["value"].endswith("#" + e["idShort"])
            if e["modelType"] == "Property":
                assert e["valueType"] in ("xs:string", "xs:int", "xs:double", "xs:boolean")
                assert isinstance(e["value"], str)
            if e["modelType"] == "SubmodelElementList" and e["value"]:
                assert e["typeValueListElement"] == e["value"][0]["modelType"]


def test_aas_werte():
    tb, _ = beispiel("buchse")
    sm = aas.submodell(tb)
    nach_name = {e["idShort"]: e for e in sm["submodelElements"]}
    assert "@context" not in json.dumps(sm)
    merkmale = nach_name["features"]
    assert merkmale["modelType"] == "SubmodelElementList" and len(merkmale["value"]) == 5
    b1 = {e["idShort"]: e for e in merkmale["value"][0]["value"]}
    assert b1["upper"] == {"modelType": "Property", "valueType": "xs:string", "value": "0.021", "idShort": "upper",
                           "semanticId": aas._semantik("upper")}
    assert b1["critical"]["valueType"] == "xs:boolean" and b1["critical"]["value"] == "true"
    lose = {e["idShort"]: e for e in nach_name["quantities"]["value"][0]["value"]}["lots"]
    assert lose["valueType"] == "xs:int" and lose["value"] == "2"


def test_cli_aas(tmp_path, capsys):
    assert cli.main(["aas", str(BEISPIELE / "flansch" / "request.json")]) == 0
    assert json.loads(capsys.readouterr().out)["idShort"] == "Request"
