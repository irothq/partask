# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Die Stufen heißen in der maschinenlesbaren Ausgabe wie in docs/SPEC.md: ERROR, WARNING, NOTICE."""

from __future__ import annotations

import json

from conftest import BEISPIELE, beispiel, pruefe

from partask import cli, paket, viewer

SPEC_STUFEN = {"ERROR", "WARNING", "NOTICE"}


def _dokument_mit_allen_stufen():
    dok, anh = beispiel("buchse")
    dok["status"] = "draft"  # RQ090 (Hinweis)
    dok["features"][0]["upper"], dok["features"][0]["lower"] = "-0.1", "0.1"  # RQ010 (Fehler)
    del dok["features"][0]["upper"]
    del dok["features"][0]["lower"]  # RQ012 (Warnung)
    dok["part"]["designation"] = ""  # RQ001 (Fehler)
    return dok, anh


def test_json_ausgabe_nennt_die_stufen_der_spec(tmp_path, capsys):
    dok, _ = _dokument_mit_allen_stufen()
    datei = tmp_path / "request.json"
    datei.write_text(json.dumps(dok), encoding="utf-8")
    cli.main(["pruefen", str(datei), "--json"])
    stufen = {f["level"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert stufen <= SPEC_STUFEN
    assert "ERROR" in stufen


def test_befund_als_dict_nennt_die_stufen_der_spec():
    e = pruefe(*_dokument_mit_allen_stufen())
    assert {b.als_dict()["level"] for b in e.befunde} <= SPEC_STUFEN


def test_englische_textausgabe_nennt_englische_stufen(capsys):
    cli.main(["pruefen", str(BEISPIELE / "welle" / "request.json"), "--sprache", "en"])
    aus = capsys.readouterr().out
    assert "NOTICE" in aus and "HINWEIS" not in aus


def test_deutsche_textausgabe_bleibt_deutsch(capsys):
    cli.main(["pruefen", str(BEISPIELE / "welle" / "request.json")])
    assert "HINWEIS" in capsys.readouterr().out


def test_viewer_zeigt_die_stufe_in_der_sprache_der_seite():
    p = paket.laden(BEISPIELE / "welle" / "request.json")
    assert "NOTICE" in viewer.seite(p, sprache="en")
    assert "HINWEIS" in viewer.seite(p, sprache="de")
    assert "NOTA" in viewer.seite(p, sprache="es")
