# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Erzeugt die Beispiele unter ``beispiele/`` – alle Teile erfunden, alle Prüfsummen gerechnet.

Aufruf: ``.venv/bin/python beispiele/bauen.py``. Der Test ``test_beispiele_reproduzierbar``
verlangt, dass ein erneuter Lauf dieselben Bytes schreibt.

* ``buchse/``  – Drehteil, ausgestellt, STEP AP242 + QIF-Prüfplan, Zeugnis 3.1, EMPB.
* ``welle/``   – Entwurf aus einem Konverter, Prüfpunkte direkt im Dokument, Werte mit Herkunft.
* ``flansch/`` – das Nötigste: Zeichnungsnummer, Werkstoff, Menge, Termin.
* ``buchse/response.json`` – Antwort einer Werkstatt auf die Buchse: machbar mit Änderungen.
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))

from partask import paket  # noqa: E402
from partask.modell import KONTEXT_URL, SPEC_VERSION  # noqa: E402

NAMENSRAUM = uuid.UUID("7e1b2c90-0000-4000-8000-000000000003")


def _id(name: str) -> str:
    return f"urn:uuid:{uuid.uuid5(NAMENSRAUM, name)}"


STEP_BUCHSE = """ISO-10303-21;
HEADER;
/* synthetisch: erfundene Buchse fuer die Beispiele des PartAsk-Formats */
FILE_DESCRIPTION(('Buchse 40x25'),'2;1');
FILE_NAME('buchse.stp','2026-11-06T09:00:00',('Beispiel'),('PartAsk'),'partask beispiele','partask','');
FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }'));
ENDSEC;
DATA;
#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));
#2=CARTESIAN_POINT('',(0.,0.,0.));
#3=CARTESIAN_POINT('',(-20.,-20.,0.));
#4=CARTESIAN_POINT('',(20.,20.,0.));
#5=CARTESIAN_POINT('',(20.,-20.,25.));
#6=CARTESIAN_POINT('',(-20.,20.,25.));
#7=DIRECTION('',(0.,0.,1.));
#8=DATUM('A','',#20,.F.,'A');
#9=DIMENSIONAL_SIZE(#21,'diameter');
#10=DIMENSIONAL_SIZE(#22,'diameter');
#11=CYLINDRICITY_TOLERANCE('',$,0.005,#23);
ENDSEC;
END-ISO-10303-21;
"""

QIF_BUCHSE = """<?xml version="1.0" encoding="UTF-8"?>
<!-- synthetisch: erfundener Pruefplan fuer die Beispiele des PartAsk-Formats -->
<QIFDocument xmlns="http://qifstandards.org/xsd/qif3" versionQIF="3.0.0" idMax="4">
  <Characteristics>
    <CharacteristicItems n="3">
      <DiameterCharacteristicItem id="1"><Name>B1 Bohrung 20</Name></DiameterCharacteristicItem>
      <DiameterCharacteristicItem id="2"><Name>B2 Aussen 40</Name></DiameterCharacteristicItem>
      <CylindricityCharacteristicItem id="3"><Name>B3 Zylinderform</Name></CylindricityCharacteristicItem>
    </CharacteristicItems>
  </Characteristics>
</QIFDocument>
"""


def buchse() -> tuple[dict, dict[str, bytes]]:
    step = STEP_BUCHSE.encode("ascii")
    qif = QIF_BUCHSE.encode("utf-8")
    dok = {
        "@context": KONTEXT_URL,
        "@type": "Request",
        "specVersion": SPEC_VERSION,
        "id": _id("buchse"),
        "issued": "2026-11-06T09:30:00+01:00",
        "status": "issued",
        "language": "de",
        "responseBy": "2026-11-13",
        "requester": {"organization": "Beispiel Maschinenbau GmbH", "email": "einkauf@example.com",
                      "country": "DE", "reference": "ANF-2026-0815"},
        "part": {
            "designation": "Buchse",
            "partNumber": "BSP-4711",
            "drawing": {"number": "Z-4711", "revision": "B"},
            "geometry": {"attachment": "step", "unit": "mm",
                         "boundingBox": {"x": "40", "y": "40", "z": "25"}, "approximate": True},
        },
        "material": {"standard": "EN 10027-2", "designation": "1.4305", "condition": "+AT",
                     "form": "Rundstab", "alternativesAllowed": False},
        "generalTolerance": {"standard": "ISO 2768", "designation": "mK"},
        "features": [
            {"id": "B1", "kind": "dimension", "balloon": "1", "nominal": "20", "unit": "mm", "diameter": True,
             "upper": "0.021", "lower": "0", "fitClass": "H7", "critical": True},
            {"id": "B2", "kind": "dimension", "balloon": "2", "nominal": "40", "unit": "mm", "diameter": True,
             "upper": "0", "lower": "-0.1"},
            {"id": "B3", "kind": "geometric", "balloon": "3", "characteristic": "cylindricity",
             "tolerance": "0.005", "unit": "mm", "critical": True},
            {"id": "B4", "kind": "roughness", "balloon": "4", "parameter": "Ra", "max": "0.8", "unit": "µm"},
            {"id": "B5", "kind": "thread", "balloon": "5", "designation": "M6-6H", "length": "10"},
        ],
        "treatments": [
            {"id": "T1", "kind": "surface", "designation": "Glasperlstrahlen", "order": 1},
        ],
        "quantities": [{"quantity": "500", "unit": "C62", "lots": 2, "callOff": True}],
        "delivery": {"firstDate": "2027-01-15", "lastDate": "2027-03-15"},
        "certificates": [
            {"kind": "EN10204-3.1", "scope": "material"},
            {"kind": "EMPB", "standard": "VDA 2", "level": 2},
            {"kind": "RoHS"},
        ],
        "inspectionPlan": {
            "qif": {"attachment": "qif"},
            "items": [
                {"feature": "B1", "method": "Messdorn", "sampling": "5 je Los"},
                {"feature": "B3", "method": "Formprüfgerät", "sampling": "1 je Los"},
            ],
            "resultsFormat": "QIF",
        },
        "packaging": {"description": "KLT 4314, lagenweise mit Zwischenlage"},
        "marking": {"description": "Etikett mit Teilenummer und Charge am Behälter"},
        "attachments": [
            paket.anhang_eintrag("step", "geometry", "buchse.stp", step, "model/step"),
            paket.anhang_eintrag("qif", "inspectionPlan", "buchse.qif", qif, "application/xml"),
        ],
    }
    return dok, {"buchse.stp": step, "buchse.qif": qif}


def buchse_antwort(teilbrief: dict) -> dict:
    return {
        "@context": KONTEXT_URL,
        "@type": "Response",
        "specVersion": SPEC_VERSION,
        "id": _id("buchse-antwort"),
        "issued": "2026-11-06T11:05:00+01:00",
        "language": "de",
        "inResponseTo": {"id": teilbrief["id"], "sha256": paket.fingerabdruck(teilbrief)},
        "responder": {"organization": "Beispiel Drehteile", "email": "anfrage@example.org", "country": "DE"},
        "verdict": "feasible_with_changes",
        "perRequirement": [
            {"requirement": "material", "verdict": "feasible"},
            {"requirement": "certificate", "ref": "EN10204-3.1", "verdict": "feasible"},
            {"requirement": "certificate", "ref": "EMPB", "verdict": "feasible"},
            {"requirement": "treatment", "ref": "T1", "verdict": "feasible"},
            {"requirement": "quantity", "ref": "1", "verdict": "feasible"},
            {"requirement": "delivery", "verdict": "feasible"},
        ],
        "perFeature": [
            {"feature": "B1", "verdict": "feasible"},
            {"feature": "B3", "verdict": "feasible_with_changes", "reason": "TOLERANCE_NOT_ACHIEVABLE",
             "proposedChange": {"text": "Zylinderform 0,01 statt 0,005"}},
        ],
        "validUntil": "2026-12-06",
        "nonBinding": True,
    }


def welle() -> tuple[dict, dict[str, bytes]]:
    def vorschlag(seite: int, text: str, sicher: float, bereich: list[float]) -> dict:
        return {"kind": "agent", "page": seite, "text": text, "confidence": sicher, "bbox": bereich}

    dok = {
        "@context": KONTEXT_URL,
        "@type": "Request",
        "specVersion": SPEC_VERSION,
        "id": _id("welle"),
        "issued": "2026-11-06T10:00:00+01:00",
        "status": "draft",
        "language": "es",
        "part": {"designation": "Welle", "drawing": {"number": "W-100", "revision": "A"},
                 "source": vorschlag(1, "Welle W-100 A", 0.95, [400, 40, 560, 70])},
        "material": {"standard": "EN 10027-1", "designation": "C45", "condition": "+N",
                     "source": vorschlag(1, "C45+N", 0.82, [400, 80, 480, 95])},
        "generalTolerance": {"standard": "ISO 2768", "designation": "m",
                             "source": vorschlag(1, "ISO 2768-m", 0.97, [400, 100, 500, 112])},
        "features": [
            {"id": "W1", "kind": "dimension", "nominal": "25", "diameter": True, "upper": "-0.020",
             "lower": "-0.041", "fitClass": "f7", "unit": "mm", "critical": True,
             "source": vorschlag(1, "Ø25 f7", 0.71, [120, 220, 170, 236])},
            {"id": "W2", "kind": "dimension", "nominal": "120", "unit": "mm",
             "source": vorschlag(1, "120", 0.93, [200, 300, 230, 312])},
        ],
        "quantities": [{"quantity": "50", "unit": "C62"}],
        "inspectionPlan": {"items": [{"feature": "W1", "method": "Bügelmessschraube", "sampling": "100 %"}],
                           "resultsFormat": "CSV"},
    }
    return dok, {}


def flansch() -> tuple[dict, dict[str, bytes]]:
    dok = {
        "@context": KONTEXT_URL,
        "@type": "Request",
        "specVersion": SPEC_VERSION,
        "id": _id("flansch"),
        "issued": "2026-11-06T12:00:00Z",
        "status": "issued",
        "language": "en",
        "part": {"designation": "Flange", "drawing": {"number": "F-200"}},
        "material": {"standard": "EN 573-3", "designation": "EN AW-6082 T6"},
        "generalTolerance": {"standard": "ISO 2768", "designation": "f"},
        "quantities": [{"quantity": "20"}],
        "delivery": {"firstDate": "2026-12-18"},
    }
    return dok, {}


def blech() -> tuple[dict, dict[str, bytes]]:
    """Laserteil mit Biegung und Pulverbeschichtung, Staffelmenge – ohne STEP (nur Zeichnungsangaben)."""
    dok = {
        "@context": KONTEXT_URL,
        "@type": "Request",
        "specVersion": SPEC_VERSION,
        "id": _id("blech"),
        "issued": "2026-11-09T08:15:00+01:00",
        "status": "issued",
        "language": "de",
        "responseBy": "2026-11-16",
        "requester": {"organization": "Beispiel Metallbau GmbH", "email": "einkauf@example.com", "country": "DE",
                      "reference": "ANF-2026-0902"},
        "part": {"designation": "Winkelblech", "partNumber": "BSP-5120",
                 "drawing": {"number": "Z-5120", "revision": "A"}},
        "material": {"standard": "EN 10027-1", "designation": "S235JR", "form": "Blech 3 mm",
                     "alternativesAllowed": True},
        "generalTolerance": {"standard": "ISO 2768", "designation": "mK"},
        "features": [
            {"id": "L1", "kind": "dimension", "balloon": "1", "nominal": "8.5", "unit": "mm", "diameter": True,
             "upper": "0.1", "lower": "-0.1"},
            {"id": "L2", "kind": "dimension", "balloon": "2", "nominal": "90", "unit": "deg", "upper": "1",
             "lower": "-1"},
            {"id": "L3", "kind": "dimension", "balloon": "3", "nominal": "60", "unit": "mm", "upper": "0.15",
             "lower": "-0.15", "critical": True},
            {"id": "L4", "kind": "geometric", "balloon": "4", "characteristic": "flatness", "tolerance": "0.5",
             "unit": "mm"},
            {"id": "L5", "kind": "other", "balloon": "5", "description": "Kanten entgraten, Schnittkanten gebrochen"},
        ],
        "treatments": [
            {"id": "T1", "kind": "coating", "designation": "Pulverbeschichtung RAL 7035", "order": 1,
             "parameters": [{"name": "thickness", "min": "60", "max": "80", "unit": "µm"}]},
        ],
        "quantities": [{"quantity": "200", "unit": "C62"}, {"quantity": "1000", "unit": "C62"}],
        "delivery": {"firstDate": "2027-01-25", "lastDate": "2027-02-12"},
        "certificates": [{"kind": "EN10204-2.2", "scope": "material"}, {"kind": "RoHS"}],
        "inspectionPlan": {"items": [{"feature": "L3", "method": "Messschieber", "sampling": "5 je Los"}],
                           "resultsFormat": "CSV"},
        "packaging": {"description": "Palette, Teile einzeln getrennt, kratzfrei"},
        "marking": {"description": "Teilenummer eingelasert"},
    }
    return dok, {}


def blech_antwort(anfrage: dict) -> dict:
    return {
        "@context": KONTEXT_URL,
        "@type": "Response",
        "specVersion": SPEC_VERSION,
        "id": _id("blech-antwort"),
        "issued": "2026-11-10T14:20:00+01:00",
        "language": "de",
        "inResponseTo": {"id": anfrage["id"], "sha256": paket.fingerabdruck(anfrage)},
        "responder": {"organization": "Beispiel Laser und Kanttechnik", "email": "anfrage@example.org",
                      "country": "DE"},
        "verdict": "needs_clarification",
        "perRequirement": [
            {"requirement": "material", "verdict": "feasible"},
            {"requirement": "treatment", "ref": "T1", "verdict": "needs_clarification",
             "reason": "CLARIFICATION_NEEDED"},
            {"requirement": "quantity", "ref": "1", "verdict": "feasible"},
            {"requirement": "quantity", "ref": "2", "verdict": "feasible"},
            {"requirement": "certificate", "ref": "EN10204-2.2", "verdict": "feasible"},
        ],
        "perFeature": [
            {"feature": "L2", "verdict": "feasible"},
            {"feature": "L3", "verdict": "feasible"},
            {"feature": "L4", "verdict": "feasible_with_changes", "reason": "TOLERANCE_NOT_ACHIEVABLE",
             "proposedChange": {"text": "Ebenheit 1,0 statt 0,5 (Blech 3 mm, Richten nicht vorgesehen)"}},
        ],
        "questions": [{"id": "Q1", "text": "Pulverbeschichtung einseitig oder beidseitig?",
                       "requirement": "treatment"}],
        "validUntil": "2026-12-10",
        "nonBinding": True,
    }


def soporte() -> tuple[dict, dict[str, bytes]]:
    """Gefrästes Aluminiumteil mit Form- und Lagetoleranz, Gewinde und Eloxal – spanisch."""
    dok = {
        "@context": KONTEXT_URL,
        "@type": "Request",
        "specVersion": SPEC_VERSION,
        "id": _id("soporte"),
        "issued": "2026-11-09T09:40:00+01:00",
        "status": "issued",
        "language": "es",
        "responseBy": "2026-11-18",
        "requester": {"organization": "Ejemplo Maquinaria S.L.", "email": "compras@example.es", "country": "ES",
                      "reference": "SOL-2026-0231"},
        "part": {"designation": "Soporte", "partNumber": "EJ-7740", "drawing": {"number": "P-7740", "revision": "C"}},
        "material": {"standard": "EN 573-3", "designation": "EN AW-6082", "condition": "T6", "form": "Placa 20 mm"},
        "generalTolerance": {"standard": "ISO 2768", "designation": "mK"},
        "features": [
            {"id": "S1", "kind": "dimension", "balloon": "1", "nominal": "80", "unit": "mm", "upper": "0.05",
             "lower": "-0.05", "critical": True},
            {"id": "S2", "kind": "dimension", "balloon": "2", "nominal": "10", "unit": "mm", "diameter": True,
             "upper": "0.015", "lower": "0", "fitClass": "H7"},
            {"id": "S3", "kind": "geometric", "balloon": "3", "characteristic": "flatness", "tolerance": "0.02",
             "unit": "mm", "critical": True},
            {"id": "S4", "kind": "geometric", "balloon": "4", "characteristic": "perpendicularity",
             "tolerance": "0.05", "unit": "mm", "datums": ["A"]},
            {"id": "S5", "kind": "roughness", "balloon": "5", "parameter": "Ra", "max": "1.6", "unit": "µm"},
            {"id": "S6", "kind": "thread", "balloon": "6", "designation": "M8-6H", "length": "15"},
        ],
        "treatments": [
            {"id": "T1", "kind": "coating", "designation": "Anodizado incoloro", "order": 1,
             "parameters": [{"name": "thickness", "min": "15", "max": "20", "unit": "µm"}]},
        ],
        "quantities": [{"quantity": "25", "unit": "C62"}],
        "delivery": {"firstDate": "2027-02-05", "lastDate": "2027-02-19"},
        "certificates": [{"kind": "EN10204-3.1", "scope": "material"}, {"kind": "REACH"}],
        "inspectionPlan": {"items": [{"feature": "S1", "method": "Máquina de medir por coordenadas",
                                      "sampling": "100 %"},
                                     {"feature": "S3", "method": "Planitud sobre mármol", "sampling": "5 por lote"}],
                           "resultsFormat": "CSV"},
        "packaging": {"description": "Piezas separadas con papel, sin contacto entre superficies anodizadas"},
    }
    return dok, {}


def soporte_antwort(anfrage: dict) -> dict:
    return {
        "@context": KONTEXT_URL,
        "@type": "Response",
        "specVersion": SPEC_VERSION,
        "id": _id("soporte-antwort"),
        "issued": "2026-11-10T10:05:00+01:00",
        "language": "es",
        "inResponseTo": {"id": anfrage["id"], "sha256": paket.fingerabdruck(anfrage)},
        "responder": {"organization": "Ejemplo Mecanizados Norte", "email": "oferta@example.es", "country": "ES"},
        "verdict": "not_feasible",
        "perRequirement": [
            {"requirement": "material", "verdict": "feasible"},
            {"requirement": "treatment", "ref": "T1", "verdict": "not_feasible", "reason": "TREATMENT_NOT_OFFERED",
             "note": "El anodizado no forma parte de nuestro alcance."},
            {"requirement": "certificate", "ref": "EN10204-3.1", "verdict": "feasible"},
            {"requirement": "quantity", "ref": "1", "verdict": "feasible"},
            {"requirement": "delivery", "verdict": "feasible"},
        ],
        "perFeature": [
            {"feature": "S1", "verdict": "feasible"},
            {"feature": "S2", "verdict": "feasible"},
            {"feature": "S3", "verdict": "feasible_with_changes", "reason": "TOLERANCE_NOT_ACHIEVABLE",
             "proposedChange": {"text": "Planitud 0,05 en lugar de 0,02"}},
        ],
        "validUntil": "2026-12-10",
        "nonBinding": True,
    }


def _json(wert: dict) -> str:
    return json.dumps(wert, ensure_ascii=False, indent=2) + "\n"


def schreiben(ziel: Path = HIER) -> list[Path]:
    geschrieben: list[Path] = []
    # Name, Erzeuger der Anfrage, Erzeuger der Antwort (oder None)
    beispiele = (("buchse", buchse, buchse_antwort), ("welle", welle, None), ("flansch", flansch, None),
                 ("blech", blech, blech_antwort), ("soporte", soporte, soporte_antwort))
    for name, bau, bau_antwort in beispiele:
        dok, anhaenge = bau()
        ordner = ziel / name
        ordner.mkdir(parents=True, exist_ok=True)
        (ordner / "request.json").write_text(_json(dok), encoding="utf-8")
        geschrieben.append(ordner / "request.json")
        for pfad, daten in anhaenge.items():
            (ordner / pfad).write_bytes(daten)
            geschrieben.append(ordner / pfad)
        if bau_antwort:
            (ordner / "response.json").write_text(_json(bau_antwort(dok)), encoding="utf-8")
            geschrieben.append(ordner / "response.json")
    return geschrieben


if __name__ == "__main__":
    for p in schreiben():
        print(p.relative_to(HIER))
