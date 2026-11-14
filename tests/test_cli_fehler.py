# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Fehlbedienung und kaputte Eingaben: eine lesbare Meldung und Ausgangscode 2, nie ein Traceback."""

from __future__ import annotations

import sys
import zipfile

import pytest
from conftest import BEISPIELE

from partask import cli, paket

BUCHSE = str(BEISPIELE / "buchse" / "request.json")
ANTWORT = str(BEISPIELE / "buchse" / "response.json")


def test_ansehen_in_fehlenden_ordner(tmp_path, capsys):
    assert cli.main(["ansehen", BUCHSE, "-o", str(tmp_path / "gibt-es-nicht" / "a.html")]) == 2
    assert "nicht schreibbar" in capsys.readouterr().err


def test_erzeugen_mit_fehlender_zeichnung(tmp_path, capsys):
    assert cli.main(["erzeugen", "--zeichnung", str(tmp_path / "fehlt.pdf"), "-o", str(tmp_path / "a.json")]) == 2
    assert "fehlt.pdf" in capsys.readouterr().err


def test_erzeugen_in_fehlenden_ordner(tmp_path, capsys):
    csv = tmp_path / "m.csv"
    csv.write_text("nr;nennmass\n", encoding="utf-8")
    assert cli.main(["erzeugen", "--merkmale", str(csv), "-o", str(tmp_path / "x" / "a.json")]) == 2
    assert "nicht schreibbar" in capsys.readouterr().err


@pytest.mark.parametrize("inhalt", ["kein json", "[]", "{}", '{"cxHeader": 5}', "null"])
def test_cx0129_import_kaputt(tmp_path, capsys, inhalt):
    datei = tmp_path / "cx.json"
    datei.write_text(inhalt, encoding="utf-8")
    assert cli.main(["cx0129", "import", str(datei)]) == 2
    assert capsys.readouterr().err.startswith("nicht lesbar")


def test_cx0129_import_fehlende_datei(tmp_path, capsys):
    assert cli.main(["cx0129", "import", str(tmp_path / "fehlt.json")]) == 2
    assert "fehlt.json" in capsys.readouterr().err


def test_pruefen_macht_nach_unlesbarer_datei_weiter(tmp_path, capsys):
    kaputt = tmp_path / "kaputt.json"
    kaputt.write_text("{", encoding="utf-8")
    assert cli.main(["pruefen", BUCHSE, str(kaputt), ANTWORT]) == 2
    aus = capsys.readouterr()
    assert "request.json: Request gültig" in aus.out
    assert "response.json: Response gültig" in aus.out
    assert "kaputt.json" in aus.err


def test_pruefen_ungueltig_und_unlesbar_gibt_2(tmp_path, capsys):
    dok = tmp_path / "x.json"
    dok.write_text('{"@type": "Request"}', encoding="utf-8")
    assert cli.main(["pruefen", str(dok), str(tmp_path / "fehlt.json")]) == 2


def test_ordner_statt_datei_wird_benannt(tmp_path):
    with pytest.raises(paket.PaketFehler, match="Ordner"):
        paket.laden(tmp_path)


def _zip(pfad, eintraege):
    with zipfile.ZipFile(pfad, "w") as z:
        for name, daten in eintraege:
            z.writestr(name, daten)


def test_container_mit_doppeltem_eintrag(tmp_path):
    ziel = tmp_path / "d.partask"
    with pytest.warns(UserWarning):
        _zip(ziel, [("request.json", '{"a": 1}'), ("request.json", '{"a": 2}')])
    with pytest.raises(paket.PaketFehler, match="doppelt"):
        paket.laden(ziel)


def test_mcp_ohne_installiertes_mcp_sagt_was_fehlt(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "partask.mcp_server", None)  # wie: pip install ohne den Zusatz »mcp«
    assert cli.main(["mcp"]) == 2
    assert "partask[mcp]" in capsys.readouterr().err


def test_container_mit_beiden_dokumenten(tmp_path):
    ziel = tmp_path / "b.partask"
    _zip(ziel, [("request.json", '{"@type": "Request"}'), ("response.json", '{"@type": "Response"}')])
    with pytest.raises(paket.PaketFehler, match="beide Dokumente"):
        paket.laden(ziel)
