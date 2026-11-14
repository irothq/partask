# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Eingaben, wie sie im Betrieb vorkommen: Excel-CSV in Windows-1252, Windows-Pfade als Dateinamen."""

from __future__ import annotations

import pdfbau
import pytest
from conftest import pruefe

from partask import cli
from partask.erzeugen import csvdatei, erzeugen_aus_bytes

JETZT = "2026-11-13T10:00:00+01:00"

STEP = (b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF'));\nENDSEC;\n"
        b"DATA;\n#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\nENDSEC;\nEND-ISO-10303-21;\n")


def test_csv_in_windows_1252_wird_gelesen():
    roh = "id;kind;description\nF1;other;Fase Ø 0,5 mm\n".encode("cp1252")
    assert b"\xd8" in roh  # das Ø steht als ein Byte da, nicht als UTF-8
    fund = csvdatei.lesen(roh)
    assert fund.merkmale[0]["description"] == "Fase Ø 0,5 mm"
    assert any("Windows-1252" in h for h in fund.hinweise)


def test_csv_in_utf8_braucht_keinen_hinweis():
    fund = csvdatei.lesen("id;kind;description\nF1;other;Fase Ø\n".encode())
    assert fund.merkmale[0]["description"] == "Fase Ø"
    assert fund.hinweise == []


def test_csv_in_keiner_bekannten_kodierung():
    with pytest.raises(csvdatei.CsvFehler, match="UTF-8"):
        csvdatei.lesen(b"id;kind\nF1;\x81\x8d\n")


def test_cli_erzeugen_mit_unbrauchbarer_csv_gibt_2(tmp_path, capsys):
    csv = tmp_path / "m.csv"
    csv.write_text("id;kind;gibtsnicht\nF1;other;1\n", encoding="utf-8")
    assert cli.main(["erzeugen", "--merkmale", str(csv), "-o", str(tmp_path / "a.json")]) == 2
    assert "Zeile 2" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "erwartet"),
    [
        ("C:\\Users\\Meier\\Teil 1.pdf", "Teil 1.pdf"),
        ("/home/x/Teil 2.pdf", "Teil 2.pdf"),
        ("Zeichnung 10:30.pdf", "Zeichnung 10_30.pdf"),
        ("..", "zeichnung.pdf"),
        ("", "zeichnung.pdf"),
        ("a/b/", "zeichnung.pdf"),
    ],
)
def test_anhangname_wird_bereinigt(name, erwartet):
    e = erzeugen_aus_bytes(zeichnung=(name, pdfbau.zeichnung_welle()), jetzt=JETZT)
    assert e.dokument["attachments"][0]["path"] == erwartet
    assert erwartet in e.anhaenge
    assert "RQ033" not in pruefe(e.dokument, e.anhaenge).codes()


def test_step_name_wird_bereinigt():
    e = erzeugen_aus_bytes(step_datei=("D:\\cad\\Teil.stp", STEP), jetzt=JETZT)
    assert e.dokument["attachments"][0]["path"] == "Teil.stp"
    assert "RQ033" not in pruefe(e.dokument, e.anhaenge).codes()


def test_gleicher_name_fuer_zeichnung_und_step_ueberschreibt_nichts():
    e = erzeugen_aus_bytes(zeichnung=("teil", pdfbau.zeichnung_welle()), step_datei=("teil", STEP), jetzt=JETZT)
    pfade = [a["path"] for a in e.dokument["attachments"]]
    assert len(set(pfade)) == 2
    assert set(pfade) == set(e.anhaenge)
