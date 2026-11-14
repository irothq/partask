# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json

from conftest import BEISPIELE

from partask import cli, paket

BUCHSE = str(BEISPIELE / "buchse" / "request.json")
ANTWORT = str(BEISPIELE / "buchse" / "response.json")


def test_pruefen_gueltig(capsys):
    assert cli.main(["pruefen", BUCHSE]) == 0
    assert "gültig" in capsys.readouterr().out


def test_pruefen_antwort_mit_bezug(capsys):
    assert cli.main(["pruefen", ANTWORT, "--zu", BUCHSE, "--json"]) == 0
    aus = json.loads(capsys.readouterr().out)
    assert aus["valid"] is True and aus["type"] == "Response" and aus["findings"] == []


def test_pruefen_ungueltig(tmp_path, capsys):
    dok = json.loads((BEISPIELE / "flansch" / "request.json").read_text())
    dok["quantities"][0]["price"] = "3"
    d = tmp_path / "x.json"
    d.write_text(json.dumps(dok))
    assert cli.main(["pruefen", str(d), "--sprache", "en"]) == 1
    aus = capsys.readouterr().out
    assert "INVALID" in aus and "RQ070" in aus and "commercial" in aus


def test_pruefen_nicht_lesbar(tmp_path, capsys):
    d = tmp_path / "x.json"
    d.write_text("nein")
    assert cli.main(["pruefen", str(d)]) == 2
    assert "nicht lesbar" in capsys.readouterr().err


def test_fingerabdruck_gleich_inResponseTo(capsys):
    assert cli.main(["fingerabdruck", BUCHSE]) == 0
    wert = capsys.readouterr().out.strip()
    assert wert == json.loads((BEISPIELE / "buchse" / "response.json").read_text())["inResponseTo"]["sha256"]


def test_packen_und_wieder_pruefen(tmp_path, capsys):
    ziel = tmp_path / "b.partask"
    assert cli.main(["packen", BUCHSE, "-o", str(ziel)]) == 0
    assert cli.main(["pruefen", str(ziel)]) == 0
    assert paket.laden(ziel).lesen("buchse.qif")


def test_packen_anhang_fehlt(tmp_path, capsys):
    dok = json.loads((BEISPIELE / "buchse" / "request.json").read_text())
    d = tmp_path / "t.json"
    d.write_text(json.dumps(dok))
    assert cli.main(["packen", str(d), "-o", str(tmp_path / "x.partask")]) == 2


def test_schema_schreibt_drei_dateien(tmp_path, capsys):
    assert cli.main(["schema", "--ordner", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "context-v0.1.jsonld",
        "request-v0.1.schema.json",
        "response-v0.1.schema.json",
    ]
