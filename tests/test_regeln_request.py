# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Jede Regel TB… wird einmal absichtlich ausgelöst – am gültigen Beispiel »buchse«.

Die Veränderungen stehen in ``konformitaet/faelle.py`` (eine Quelle mit dem Konformitätskorpus).
"""

from __future__ import annotations

import pytest
from conftest import beispiel, pruefe

from konformitaet.faelle import FAELLE_TB as FAELLE
from konformitaet.faelle import m_abmass, m_ohne_termin, m_preis


@pytest.mark.parametrize(("code", "mutation"), FAELLE, ids=[f"{c}-{m.__name__}" for c, m in FAELLE])
def test_regel_wird_ausgeloest(code, mutation):
    dok, anh = beispiel("buchse")
    vorher = pruefe(dok, anh)
    assert code not in vorher.codes()
    mutation(dok, anh)
    e = pruefe(dok, anh)
    assert code in e.codes(), [b.als_dict() for b in e.befunde]
    befund = next(b for b in e.befunde if b.code == code)
    assert e.gueltig is (befund.stufe != "FEHLER" and all(b.stufe != "FEHLER" for b in e.befunde))
    assert befund.de and befund.en and befund.pfad.startswith("/")


def test_rohe_freitexte_mit_preis_sind_erlaubt():
    dok, anh = beispiel("buchse")
    dok["packaging"]["description"] = "Preis und Zahlung klären wir per Mail"
    assert pruefe(dok, anh).gueltig


def test_fehler_macht_ungueltig_warnung_nicht():
    dok, anh = beispiel("buchse")
    m_ohne_termin(dok, anh)
    e = pruefe(dok, anh)
    assert e.gueltig and e.codes() == ["RQ083"]
    m_preis(dok, anh)
    assert not pruefe(dok, anh).gueltig


def test_schema_fehler_stoppt_folgeregeln():
    dok, anh = beispiel("buchse")
    dok["features"][0]["upper"] = 0.021  # Zahl statt Zeichenkette
    m_abmass(dok, anh)
    dok["features"][0]["upper"] = -0.1
    codes = pruefe(dok, anh).codes()
    assert "RQ001" in codes and "RQ010" not in codes


def test_dezimal_als_zeichenkette():
    dok, anh = beispiel("buchse")
    for falsch in ("1,5", "+0.1", "01", ".5", "1e3"):
        dok["features"][0]["upper"] = falsch
        assert "RQ001" in pruefe(dok, anh).codes(), falsch
