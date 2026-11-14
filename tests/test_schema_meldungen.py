# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Schemafehler (RQ001/RS001) in Worten, die ein Mensch versteht – deutsch und englisch, ohne den regulären Ausdruck."""

from __future__ import annotations

import pytest
from conftest import beispiel, pruefe


def _befund(dok, anh, pfad: str):
    e = pruefe(dok, anh)
    treffer = [b for b in e.befunde if b.code in ("RQ001", "RS001") and b.pfad == pfad]
    assert treffer, [b.als_dict() for b in e.befunde]
    return treffer[0]


def _tb():
    return beispiel("buchse")


def test_pflichtfeld_fehlt():
    dok, anh = _tb()
    del dok["part"]["designation"]
    b = _befund(dok, anh, "/part")
    assert "Pflichtfeld" in b.de and "designation" in b.de
    assert "required field" in b.en and "designation" in b.en


def test_wert_nicht_in_liste():
    dok, anh = _tb()
    dok["status"] = "fertig"
    b = _befund(dok, anh, "/status")
    assert "erlaubt" in b.de and "draft" in b.de and "issued" in b.de and "fertig" in b.de
    assert "allowed" in b.en and "draft" in b.en


def test_zeitpunkt_in_falscher_form_ohne_regex():
    dok, anh = _tb()
    dok["issued"] = "6.11.2026"
    b = _befund(dok, anh, "/issued")
    assert "Zeitpunkt" in b.de and "2026-11-06T09:00:00+01:00" in b.de
    assert "date-time" in b.en
    assert "^[0-9]" not in b.de and "^[0-9]" not in b.en


def test_dezimalzahl_als_zahl_statt_zeichenkette():
    dok, anh = _tb()
    dok["features"][0]["nominal"] = 20
    b = _befund(dok, anh, "/features/0/nominal")
    assert "Zeichenkette" in b.de and "ganze Zahl" in b.de
    assert "string" in b.en and "integer" in b.en


def test_dezimalzahl_mit_komma():
    dok, anh = _tb()
    dok["features"][0]["nominal"] = "20,5"
    b = _befund(dok, anh, "/features/0/nominal")
    assert "Dezimalzahl" in b.de and "Punkt" in b.de
    assert "decimal" in b.en


def test_unbekanntes_feld():
    dok, anh = _tb()
    dok["wert"] = 1
    b = _befund(dok, anh, "/")
    assert "unbekannt" in b.de and "wert" in b.de
    assert "unknown" in b.en and "wert" in b.en


def test_zu_langer_text():
    dok, anh = _tb()
    dok["part"]["designation"] = "x" * 201  # die Benennung ist auf 200 Zeichen begrenzt
    b = _befund(dok, anh, "/part/designation")
    assert "200" in b.de and "Zeichen" in b.de
    assert "200" in b.en and "characters" in b.en


def test_leerer_text():
    dok, anh = _tb()
    dok["part"]["designation"] = ""
    b = _befund(dok, anh, "/part/designation")
    assert "leer" in b.de or "mindestens" in b.de
    assert "empty" in b.en or "at least" in b.en


def test_kennung_mit_leerzeichen():
    dok, anh = _tb()
    dok["features"][0]["id"] = "Maß 1"
    b = _befund(dok, anh, "/features/0/id")
    assert "Buchstaben" in b.de
    assert "letters" in b.en


def test_antwort_urteil_unbekannt():
    dok, anh = beispiel("buchse", "response.json")
    dok["verdict"] = "vielleicht"
    b = _befund(dok, anh, "/verdict")
    assert "feasible" in b.de and "vielleicht" in b.de


@pytest.mark.parametrize("schluessel", ["de", "en"])
def test_jeder_schemabefund_hat_eine_meldung_ohne_python_repr(schluessel):
    dok, anh = _tb()
    dok["quantities"][0]["quantity"] = []
    dok["features"][1]["kind"] = "gewinde"
    befunde = [b for b in pruefe(dok, anh).befunde if b.code == "RQ001"]
    assert len(befunde) >= 2
    for b in befunde:
        assert "is not of type" not in getattr(b, schluessel)
        assert "is not one of" not in getattr(b, schluessel)
