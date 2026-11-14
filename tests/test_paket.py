# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
import zipfile

import pytest
from conftest import BEISPIELE, beispiel

from partask import paket
from partask.pruefen import pruefen


def test_fingerabdruck_unabhaengig_von_reihenfolge_und_einrueckung():
    a = {"b": 1, "a": {"y": "ä", "x": [1, 2]}}
    b = json.loads(json.dumps(a, indent=4, sort_keys=False))
    b = {"a": {"x": [1, 2], "y": "ä"}, "b": 1}
    assert paket.fingerabdruck(a) == paket.fingerabdruck(b)
    assert paket.fingerabdruck(a) != paket.fingerabdruck({**a, "b": 2})


def test_fingerabdruck_fester_wert():
    """Erwartung von außen gerechnet (sha256 über die kanonische Zeichenkette), nicht aus dem Prüfling."""
    import hashlib

    assert paket.fingerabdruck({"b": "ü", "a": 1}) == hashlib.sha256('{"a":1,"b":"ü"}'.encode()).hexdigest()


@pytest.mark.parametrize("pfad", ["../x", "/etc/passwd", "a/../b", "C:x", "a\\b", "", "./a", "a//b", "a\x00"])
def test_unsichere_pfade(pfad):
    assert not paket.sicherer_pfad(pfad)


@pytest.mark.parametrize("pfad", ["a.stp", "plaene/z-4711.pdf", "ä ö.qif"])
def test_sichere_pfade(pfad):
    assert paket.sicherer_pfad(pfad)


def test_ordnerform_liest_nur_innerhalb(tmp_path):
    (tmp_path / "geheim.txt").write_text("x")
    innen = tmp_path / "innen"
    innen.mkdir()
    (innen / "t.json").write_text("{}")
    p = paket.laden(innen / "t.json")
    assert p.lesen("../geheim.txt") is None
    assert p.lesen("fehlt.stp") is None


def test_ordnerform_symlink_nach_aussen(tmp_path):
    (tmp_path / "geheim.txt").write_text("x")
    innen = tmp_path / "innen"
    innen.mkdir()
    (innen / "t.json").write_text("{}")
    (innen / "link.stp").symlink_to(tmp_path / "geheim.txt")
    assert paket.laden(innen / "t.json").lesen("link.stp") is None


def test_container_hin_und_zurueck(tmp_path):
    dok, anh = beispiel("buchse")
    ziel = paket.packen(tmp_path / "b.partask", dok, anh)
    p = paket.laden(ziel)
    assert p.dokument == dok
    assert p.lesen("buchse.stp") == anh["buchse.stp"]
    assert pruefen(p).gueltig


def test_container_antwort_heisst_antwort_json(tmp_path):
    aw, _ = beispiel("buchse", "response.json")
    ziel = paket.packen(tmp_path / "a.partask", aw, {})
    assert zipfile.ZipFile(ziel).namelist() == ["response.json"]


def test_container_mit_unsicherem_pfad(tmp_path):
    ziel = tmp_path / "boese.partask"
    with zipfile.ZipFile(ziel, "w") as z:
        z.writestr("request.json", "{}")
        z.writestr("../ausbruch.txt", "x")
    with pytest.raises(paket.PaketFehler, match="unsicherer Pfad"):
        paket.laden(ziel)


def test_container_zu_viele_eintraege(tmp_path, monkeypatch):
    monkeypatch.setattr(paket, "HOECHSTE_EINTRAEGE", 3)
    ziel = tmp_path / "viel.partask"
    with zipfile.ZipFile(ziel, "w") as z:
        for i in range(4):
            z.writestr(f"{i}.txt", "x")
    with pytest.raises(paket.PaketFehler, match="Einträge"):
        paket.laden(ziel)


def test_container_zu_gross(tmp_path, monkeypatch):
    monkeypatch.setattr(paket, "HOECHSTE_DATEI", 100)
    ziel = tmp_path / "gross.partask"
    with zipfile.ZipFile(ziel, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("request.json", "{}")
        z.writestr("a.stp", b"0" * 1000)
    with pytest.raises(paket.PaketFehler, match="größer"):
        paket.laden(ziel)


def test_container_ohne_dokument(tmp_path):
    ziel = tmp_path / "leer.partask"
    with zipfile.ZipFile(ziel, "w") as z:
        z.writestr("a.stp", "x")
    with pytest.raises(paket.PaketFehler, match="weder"):
        paket.laden(ziel)


def test_packen_weist_unsichere_pfade_ab(tmp_path):
    with pytest.raises(paket.PaketFehler):
        paket.packen(tmp_path / "x.partask", {"@type": "Request"}, {"../a": b""})
    with pytest.raises(paket.PaketFehler):
        paket.packen(tmp_path / "x.partask", {"@type": "Request"}, {"request.json": b""})


@pytest.mark.parametrize("inhalt", [b"kein json", b"[1,2]", b"\xff\xfe"])
def test_kein_objekt(tmp_path, inhalt):
    d = tmp_path / "x.json"
    d.write_bytes(inhalt)
    with pytest.raises(paket.PaketFehler):
        paket.laden(d)


def test_bom_wird_toleriert(tmp_path):
    d = tmp_path / "x.json"
    d.write_bytes(chr(0xFEFF).encode() + (BEISPIELE / "flansch" / "request.json").read_bytes())
    assert pruefen(paket.laden(d)).gueltig


def test_datei_fehlt(tmp_path):
    with pytest.raises(paket.PaketFehler, match="nicht gefunden"):
        paket.laden(tmp_path / "nichts.json")
