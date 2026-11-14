# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json

import pdfbau
import pytest
from conftest import BEISPIELE, pruefe

from partask import cli, paket
from partask.erzeugen import csvdatei, erzeugen, erzeugen_aus_bytes
from partask.erzeugen import text as t
from partask.erzeugen.fund import Fund
from partask.erzeugen.pdf import PdfExtraktor
from partask.erzeugen.werk24 import Werk24Extraktor, Werk24NichtEingerichtet

JETZT = "2026-11-06T10:00:00+01:00"
STEP = (BEISPIELE / "buchse" / "buchse.stp").read_bytes()


# ---------------------------------------------------------------- Textregeln


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [
        ("Ø30 0/-0,03", {"kind": "dimension", "nominal": "30", "diameter": True, "upper": "0", "lower": "-0.03"}),
        ("Ø10 +0,02/0", {"kind": "dimension", "nominal": "10", "upper": "0.02", "lower": "0"}),
        ("Ø25 -0,041/-0,020", {"upper": "-0.020", "lower": "-0.041"}),
        ("14,5 ±0,05", {"kind": "dimension", "nominal": "14.5", "upper": "0.05", "lower": "-0.05", "unit": "mm"}),
        ("45° ±0,5°", {"nominal": "45", "unit": "deg", "upper": "0.5", "lower": "-0.5"}),
        ("R3 ±0,2", {"nominal": "3", "note": "Radius", "upper": "0.2"}),
        ("4x Ø6 H7", {"nominal": "6", "diameter": True, "fitClass": "H7", "note": "4×"}),
        ("Ø16 k6", {"fitClass": "k6"}),
        ("R0,5 max", {"nominal": "0.5", "upper": "0", "lower": "-0.5"}),
        ("max. 0,5", {"nominal": "0.5", "upper": "0", "lower": "-0.5"}),
        ("M10x1-6g", {"kind": "thread", "designation": "M10x1-6g"}),
        ("M8-6H", {"kind": "thread", "designation": "M8-6H"}),
        ("M6", {"kind": "thread", "designation": "M6"}),
        ("G1/4", {"kind": "thread", "designation": "G1/4"}),
        ("2x M5", {"kind": "thread", "designation": "M5", "note": "2×"}),
        ("Ra 1,6", {"kind": "roughness", "parameter": "Ra", "max": "1.6", "unit": "µm"}),
        ("Rz 6,3", {"parameter": "Rz", "max": "6.3"}),
        ("⌖ Ø0,05 A B", {"kind": "geometric", "characteristic": "position", "tolerance": "0.05",
                         "modifiers": ["Ø"], "datums": ["A", "B"]}),
        ("⏥ 0,01", {"characteristic": "flatness", "tolerance": "0.01"}),
        ("↗ 0,02 A", {"characteristic": "circularRunout", "datums": ["A"]}),
        ("⊥ 0,02 A", {"characteristic": "perpendicularity"}),
    ],
)
def test_merkmal_aus_text(text, erwartet):
    m = t.merkmal_aus_text(text)
    assert m is not None, text
    for k, v in erwartet.items():
        assert m[k] == v, (text, k, m)


@pytest.mark.parametrize(
    "text",
    ["Ø22,5", "1x45°", "SW13", "3,2", "45°", "Z-4711", "06.11.2026", "ISO 2768-mK", "Benennung", "(Ø42)", "R2",
     "A", "M", "Maßstab 1:1", "Ø12 ±", "+0,02/0"],
)
def test_untoleriert_oder_kein_merkmal(text):
    assert t.merkmal_aus_text(text) is None


@pytest.mark.parametrize(
    ("text", "art", "param"),
    [("58-62 HRC", "heat", {"name": "HRC", "min": "58", "max": "62"}),
     ("8-12 µm", "coating", {"name": "thickness", "min": "8", "max": "12", "unit": "µm"}),
     ("550-650 HV10", "heat", {"name": "HV10", "min": "550", "max": "650"})],
)
def test_behandlung_aus_text(text, art, param):
    b = t.behandlung_aus_text(text)
    assert b["kind"] == art and b["parameters"] == [param]


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [
        ("1.4305", {"designation": "1.4305", "standard": "EN 10027-2"}),
        ("11SMnPb30+C", {"designation": "11SMnPb30", "condition": "+C", "standard": "EN 10027-1"}),
        ("42CrMo4+QT", {"designation": "42CrMo4", "condition": "+QT", "standard": "EN 10027-1"}),
        ("C45", {"designation": "C45", "standard": "EN 10027-1"}),
        ("X5CrNi18-10", {"designation": "X5CrNi18-10", "standard": "EN 10027-1"}),
        ("CuZn39Pb3", {"designation": "CuZn39Pb3"}),
        ("EN AW-6082 T6", {"designation": "EN AW-6082 T6"}),
        ("POM-C", {"designation": "POM-C"}),
    ],
)
def test_werkstoff_aus_text(text, erwartet):
    assert t.werkstoff_aus_text(text) == erwartet


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [
        ("ISO 2768-mK", {"standard": "ISO 2768", "designation": "mK"}),
        ("DIN ISO 2768-fH", {"standard": "ISO 2768", "designation": "fH"}),
        ("ISO 2768-1 m", {"standard": "ISO 2768", "designation": "m"}),
        ("ISO 2768 c", {"standard": "ISO 2768", "designation": "c"}),
        ("ISO 22081", {"standard": "ISO 22081"}),
        ("ISO 286", None),
    ],
)
def test_allgemeintoleranz(text, erwartet):
    assert t.allgemeintoleranz_aus_text(text) == erwartet


@pytest.mark.parametrize(
    ("text", "feld"),
    [("Benennung", "designation"), ("Title:", "designation"), ("Denominación", "designation"),
     ("Teilenummer", "partNumber"), ("Part No.", "partNumber"), ("Zeichnungs-Nr.", "drawing.number"),
     ("Drawing number", "drawing.number"), ("Index", "drawing.revision"), ("Rev.", "drawing.revision"),
     ("Werkstoff", "material"), ("Allgemeintoleranzen", "generalTolerance"), ("Maßstab", None), ("Welle", None)],
)
def test_schriftfeld(text, feld):
    assert t.schriftfeld_feld(text) == feld


@pytest.mark.parametrize(("ein", "aus"), [("0,02", "0.02"), ("+0,02", "0.02"), ("−0,03", "-0.03"), ("-0", "0"),
                                          ("0,0", "0"), ("14,50", "14.50"), ("120", "120")])
def test_zahl(ein, aus):
    assert t.zahl(ein) == aus


def test_zahl_falsch():
    with pytest.raises(ValueError):
        t.zahl("1,2,3")


# ---------------------------------------------------------------- PDF


def test_pdf_welle():
    e = erzeugen_aus_bytes(zeichnung=("welle.pdf", pdfbau.zeichnung_welle()), jetzt=JETZT)
    d = e.dokument
    assert d["status"] == "draft" and d["issued"] == JETZT
    assert d["part"]["designation"] == "Welle"
    assert d["part"]["drawing"] == {"number": "Z-100", "revision": "C", "attachment": "zeichnung"}
    assert {k: d["material"][k] for k in ("designation", "condition", "standard")} == {
        "designation": "C45", "condition": "+N", "standard": "EN 10027-1"}
    assert d["generalTolerance"]["designation"] == "mK"
    texte = [m["source"]["text"] for m in d["features"]]
    assert texte == ["Ø25 -0,020/-0,041", "Ra 0,8", "120 ±0,1", "Ø12 h6", "M8x1-6g"]
    assert [m["id"] for m in d["features"]] == ["F1", "F2", "F3", "F4", "F5"]
    assert d["treatments"][0]["parameters"] == [{"name": "HRC", "min": "58", "max": "62"}]
    senkrecht = d["features"][3]
    assert senkrecht["fitClass"] == "h6" and senkrecht["source"]["page"] == 1
    assert d["attachments"][0]["role"] == "drawing"
    e2 = pruefe(d, e.anhaenge)
    assert e2.gueltig and e2.codes() == ["RQ012", "RQ090"]


def test_pdf_ohne_textebene():
    f = PdfExtraktor().lesen(pdfbau.pdf([[]]))
    assert f.merkmale == [] and "ohne Textebene" in f.hinweise[0]


def test_pdf_zwei_seiten():
    d = pdfbau.pdf([[(100, 100, "Ra 3,2", False)], [(100, 100, "M6", False)]])
    e = erzeugen_aus_bytes(zeichnung=("z.pdf", d), jetzt=JETZT)
    assert [m["source"]["page"] for m in e.dokument["features"]] == [1, 2]


def test_kaputtes_pdf_wird_hinweis():
    e = erzeugen_aus_bytes(zeichnung=("z.pdf", b"%PDF-kaputt"), jetzt=JETZT)
    assert any(h.startswith("pdf-vektor:") for h in e.hinweise)
    assert e.dokument["part"]["designation"] == "z"


# ---------------------------------------------------------------- STEP, CSV, Werk24, Zusammenführung


def test_nur_step():
    e = erzeugen_aus_bytes(step_datei=("buchse.stp", STEP), jetzt=JETZT, kennung=None)
    d = e.dokument
    assert d["part"]["designation"] == "buchse"
    assert d["part"]["source"] == {"kind": "import", "confidence": 0.0, "text": "Dateiname"}
    assert d["part"]["geometry"] == {"attachment": "step", "unit": "mm",
                                     "boundingBox": {"x": "40", "y": "40", "z": "25"}, "approximate": True}
    assert any("PMI" in h for h in e.hinweise) and any("Dateiname" in h for h in e.hinweise)
    assert pruefe(d, e.anhaenge).gueltig


def test_step_kaputt_wird_hinweis():
    e = erzeugen_aus_bytes(step_datei=("x.stp", b"kein step"), jetzt=JETZT)
    assert any("STEP nicht lesbar" in h for h in e.hinweise)
    assert "RQ040" in pruefe(e.dokument, e.anhaenge).codes()


CSV = (
    b"id;kind;nominal;upper;lower;critical;designation\n"
    b"B1;dimension;20;0,021;0;ja;\n"
    b";thread;;;;;M6-6H\n"
)


def test_csv_hat_vorrang_und_eigene_kennungen():
    e = erzeugen_aus_bytes(zeichnung=("w.pdf", pdfbau.zeichnung_welle()), merkmale_csv=CSV, jetzt=JETZT)
    m = e.dokument["features"]
    assert m[0]["id"] == "B1" and m[0]["upper"] == "0.021" and m[0]["critical"] is True
    assert m[0]["source"] == {"kind": "manual", "confidence": 1.0}
    assert m[1]["id"] == "F1" and m[1]["designation"] == "M6-6H"
    assert len({x["id"] for x in m}) == len(m) == 7


@pytest.mark.parametrize(
    ("csv", "fehler"),
    [(b"kind;nominal\ndimension;1,2,3\n", "keine Zahl"), (b"kind;preis\ndimension;3\n", "unbekannte Spalte"),
     (b"nominal\n20\n", "kind")],
)
def test_csv_fehler(csv, fehler):
    with pytest.raises(csvdatei.CsvFehler, match=fehler):
        csvdatei.lesen(csv)


def test_werk24_ist_aus():
    w = Werk24Extraktor(token="geheim")
    assert not w.bereit
    with pytest.raises(Werk24NichtEingerichtet, match="nichts gesendet"):
        w.lesen(b"%PDF")


def test_werk24_ohne_token_auch_aktiv_nicht_bereit(monkeypatch):
    monkeypatch.delenv("WERK24_TOKEN", raising=False)
    assert not Werk24Extraktor(aktiv=True).bereit


def test_ausfallender_extraktor_bricht_nicht():
    e = erzeugen_aus_bytes(zeichnung=("w.pdf", pdfbau.zeichnung_welle()),
                           extraktoren=[Werk24Extraktor(), PdfExtraktor()], jetzt=JETZT)
    assert e.hinweise and e.hinweise[0].startswith("werk24:")
    assert len(e.dokument["features"]) == 5


class _Fester:
    name = "fest"

    def __init__(self, fund: Fund) -> None:
        self.fund = fund

    def lesen(self, daten: bytes) -> Fund:
        return self.fund


def test_erster_extraktor_gewinnt_beim_schriftfeld():
    a = Fund(teil={"designation": "Erste"}, werkstoff={"designation": "1.4305"})
    b = Fund(teil={"designation": "Zweite", "partNumber": "P-2"}, werkstoff={"designation": "C45"})
    d = erzeugen_aus_bytes(zeichnung=("z.pdf", b"x"), extraktoren=[_Fester(a), _Fester(b)], jetzt=JETZT).dokument
    assert d["part"]["designation"] == "Erste" and d["part"]["partNumber"] == "P-2"
    assert d["material"]["designation"] == "1.4305"


def test_nichts_angegeben():
    with pytest.raises(ValueError):
        erzeugen_aus_bytes()


def test_ausstellen_ohne_bestaetigung_warnt():
    e = erzeugen_aus_bytes(zeichnung=("w.pdf", pdfbau.zeichnung_welle()), jetzt=JETZT)
    d = e.dokument
    d["status"] = "issued"
    d["quantities"] = [{"quantity": "10"}]
    d["delivery"] = {"firstDate": "2026-12-01"}
    codes = pruefe(d, e.anhaenge).codes()
    assert codes.count("RQ091") == 9  # Benennung, Werkstoff, Allgemeintoleranz, 5 Merkmale, 1 Behandlung


# ---------------------------------------------------------------- Befehl


def test_cli_erzeugen_json_und_anhaenge(tmp_path, capsys):
    z = tmp_path / "quelle" / "welle.pdf"
    z.parent.mkdir()
    z.write_bytes(pdfbau.zeichnung_welle())
    s = tmp_path / "quelle" / "welle.stp"
    s.write_bytes(STEP)
    ziel = tmp_path / "aus" / "welle.request.json"
    ziel.parent.mkdir()
    assert cli.main(["erzeugen", "--zeichnung", str(z), "--step", str(s), "-o", str(ziel)]) == 0
    assert (ziel.parent / "welle.pdf").read_bytes() == z.read_bytes()
    assert (ziel.parent / "welle.stp").read_bytes() == STEP
    d = json.loads(ziel.read_text())
    assert d["part"]["designation"] == "Welle" and d["part"]["geometry"]["unit"] == "mm"
    aus = capsys.readouterr()
    assert "gültig" in aus.out and "PMI" in aus.err


def test_cli_erzeugen_ueberschreibt_nichts(tmp_path, capsys):
    z = tmp_path / "welle.pdf"
    z.write_bytes(pdfbau.zeichnung_welle())
    ziel = tmp_path / "aus" / "t.json"
    ziel.parent.mkdir()
    (ziel.parent / "welle.pdf").write_bytes(b"anderes")
    assert cli.main(["erzeugen", "--zeichnung", str(z), "-o", str(ziel)]) == 2
    assert not ziel.exists()


def test_cli_erzeugen_container(tmp_path, capsys):
    z = tmp_path / "welle.pdf"
    z.write_bytes(pdfbau.zeichnung_welle())
    ziel = tmp_path / "w.partask"
    assert cli.main(["erzeugen", "--zeichnung", str(z), "-o", str(ziel)]) == 0
    assert paket.laden(ziel).lesen("welle.pdf") == z.read_bytes()


def test_cli_erzeugen_ohne_quelle(tmp_path, capsys):
    assert cli.main(["erzeugen", "-o", str(tmp_path / "x.json")]) == 2


def test_erzeugen_mit_pfaden(tmp_path):
    s = tmp_path / "teil.stp"
    s.write_bytes(STEP)
    e = erzeugen(step=s, jetzt=JETZT)
    assert e.anhaenge == {"teil.stp": STEP}
