# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Der Machbarkeitsmotor über die Kommandozeile und über MCP."""

from __future__ import annotations

import json

import pytest
from conftest import BEISPIELE, beispiel
from test_mcp import rufen

from partask import cli

WELLE = str(BEISPIELE / "welle" / "request.json")
BUCHSE = str(BEISPIELE / "buchse" / "request.json")


def test_cli_bewerten_schreibt_eine_rueckfrage_antwort(tmp_path, capsys):
    ziel = tmp_path / "response.json"
    assert cli.main(["bewerten", WELLE, "--antwortender", "Beispiel Drehteile", "-o", str(ziel)]) == 0
    aw = json.loads(ziel.read_text(encoding="utf-8"))
    assert aw["verdict"] == "needs_clarification"
    assert aw["responder"] == {"organization": "Beispiel Drehteile"}
    assert len(aw["questions"]) == 2
    err = capsys.readouterr().err
    assert "needs_clarification" in err and "2" in err
    assert cli.main(["pruefen", str(ziel), "--zu", WELLE]) == 0  # und sie ist gültig


def test_cli_bewerten_ohne_zielpfad_schreibt_json_auf_die_ausgabe(capsys):
    assert cli.main(["bewerten", WELLE, "--antwortender", "W", "--sprache", "en"]) == 0
    aus = capsys.readouterr().out
    assert json.loads(aus)["questions"][0]["text"].startswith("Please confirm")


def test_cli_bewerten_mit_allen_angaben_des_antwortenden(tmp_path):
    ziel = tmp_path / "r.json"
    assert cli.main(["bewerten", WELLE, "--antwortender", "W", "--email", "a@example.org", "--land", "DE",
                     "--gueltig-bis", "2027-01-31", "-o", str(ziel)]) == 0
    aw = json.loads(ziel.read_text(encoding="utf-8"))
    assert aw["responder"] == {"organization": "W", "email": "a@example.org", "country": "DE"}
    assert aw["validUntil"] == "2027-01-31"


def test_cli_bewerten_nichts_zu_beanstanden_heisst_noch_keine_antwort(tmp_path, capsys):
    ziel = tmp_path / "response.json"
    assert cli.main(["bewerten", BUCHSE, "--antwortender", "W", "-o", str(ziel)]) == 1
    assert not ziel.exists()
    err = capsys.readouterr().err
    assert "18" in err and "keine Antwort" in err


def test_cli_bewerten_ungueltige_anfrage_gibt_2(tmp_path, capsys):
    dok, _ = beispiel("buchse")
    dok["part"]["designation"] = ""
    datei = tmp_path / "request.json"
    datei.write_text(json.dumps(dok), encoding="utf-8")
    assert cli.main(["bewerten", str(datei), "--antwortender", "W"]) == 2
    assert "nicht bewertbar" in capsys.readouterr().err


def test_cli_bewerten_eine_antwort_ist_keine_anfrage(capsys):
    assert cli.main(["bewerten", str(BEISPIELE / "buchse" / "response.json"), "--antwortender", "W"]) == 2
    assert "nicht bewertbar" in capsys.readouterr().err


def test_cli_bewerten_verlangt_den_antwortenden():
    with pytest.raises(SystemExit) as e:
        cli.main(["bewerten", WELLE])
    assert e.value.code == 2


def test_mcp_bewerten_liefert_antwort_und_urteile():
    tb, _ = beispiel("welle")
    r = rufen("partask_bewerten", {"teilbrief": tb, "antwortender": {"organization": "W"}})
    assert not r.is_error
    d = r.structured_content
    assert d["antwort"]["verdict"] == "needs_clarification"
    assert {(u["target"], u["verdict"]) for u in d["urteile"]} == {
        ("feature:W1", "needs_clarification"), ("requirement:material", "needs_clarification")}
    assert len(d["offen"]) > 0


def test_mcp_bewerten_ohne_beanstandung_gibt_keine_antwort_aber_die_offenen_punkte():
    tb, _ = beispiel("buchse")
    d = rufen("partask_bewerten", {"teilbrief": tb, "antwortender": {"organization": "W"}}).structured_content
    assert d["antwort"] is None
    assert len(d["offen"]) == 18


def test_mcp_bewerten_ungueltige_anfrage_ist_ein_lesbarer_fehler():
    tb, _ = beispiel("buchse")
    tb["part"]["designation"] = ""
    r = rufen("partask_bewerten", {"teilbrief": tb, "antwortender": {"organization": "W"}})
    assert r.is_error
    assert "Schema" in " ".join(getattr(c, "text", "") for c in r.content)


def test_mcp_bewerten_in_nicht_unterstuetzter_sprache():
    tb, _ = beispiel("welle")
    r = rufen("partask_bewerten", {"teilbrief": tb, "antwortender": {"organization": "W"}, "sprache": "fr"})
    assert r.is_error
    assert "de, en, es" in " ".join(getattr(c, "text", "") for c in r.content)
