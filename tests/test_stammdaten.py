# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Referenzprüfer »Stammdaten«: freigegebener Zeichnungsstand und Verpackungseinheit aus den Teilestammdaten des
Betriebs (so wie irot Order sie führt). Kein Werkstattprofil: nichts über Maschinen oder Kapazität."""

from __future__ import annotations

import pytest
from conftest import beispiel, pruefe

from partask.erp.stammdaten import StammdatenPruefer
from partask.machbarkeit import Punkt, bewerten

JETZT = "2026-11-10T12:00:00+01:00"
ANTWORTENDER = {"organization": "Beispiel Drehteile"}


def _pruefer(**eintrag):
    return StammdatenPruefer({"BSP-4711": eintrag})


def _anfrage():
    tb, _ = beispiel("buchse")  # Teilenummer BSP-4711, Zeichnungsindex B, Menge 500
    return tb


class Alles:
    def merkmal(self, merkmal, anfrage):
        return Punkt("feasible")

    def anforderung(self, art, ref, inhalt, anfrage):
        return Punkt("feasible")


def _urteile(b):
    return {u.ziel: u.urteil for u in b.urteile}


def test_freigegebener_stand_stimmt_und_menge_ist_ein_vielfaches():
    b = bewerten(_anfrage(), ANTWORTENDER, [_pruefer(zeichnung_index="B", vpe="50")], jetzt=JETZT)
    assert _urteile(b) == {"requirement:drawing": "feasible", "requirement:quantity:1": "feasible"}
    assert len(b.offen) == 16  # 18 Punkte minus die zwei beurteilten
    assert b.antwort is None  # »machbar« gibt es nicht, solange anderes offen ist


def test_anderer_zeichnungsindex_wird_zur_rueckfrage():
    b = bewerten(_anfrage(), ANTWORTENDER, [_pruefer(zeichnung_index="C")], jetzt=JETZT)
    assert _urteile(b) == {"requirement:drawing": "needs_clarification"}
    frage = b.antwort["questions"][0]
    assert frage["requirement"] == "drawing"
    assert "B" in frage["text"] and "C" in frage["text"]
    assert b.antwort["perRequirement"][0]["reason"] == "DRAWING_INCONSISTENT"
    assert pruefe(b.antwort, teilbrief=_anfrage()).gueltig


def test_menge_kein_vielfaches_der_verpackungseinheit_bekommt_einen_vorschlag():
    # 500 / 60 = 8,33 → 9 × 60 = 540
    b = bewerten(_anfrage(), ANTWORTENDER, [_pruefer(vpe="60"), Alles()], jetzt=JETZT)
    assert b.antwort["verdict"] == "feasible_with_changes"
    menge = next(x for x in b.antwort["perRequirement"] if x["requirement"] == "quantity")
    assert menge["reason"] == "OTHER"
    assert "540" in menge["proposedChange"] and "60" in menge["proposedChange"]  # bei Anforderungen ein Text
    assert "60" in menge["note"]
    assert pruefe(b.antwort, teilbrief=_anfrage()).gueltig


def test_menge_mit_nachkommastellen_der_einheit():
    tb = _anfrage()
    tb["quantities"] = [{"quantity": "2.5", "unit": "KGM"}]
    b = bewerten(tb, ANTWORTENDER, [_pruefer(vpe="0.5")], jetzt=JETZT)
    assert _urteile(b)["requirement:quantity:1"] == "feasible"


def test_jede_staffelmenge_wird_einzeln_beurteilt():
    tb = _anfrage()
    tb["quantities"] = [{"quantity": "100", "unit": "C62"}, {"quantity": "1000", "unit": "C62"}]
    b = bewerten(tb, ANTWORTENDER, [_pruefer(vpe="300")], jetzt=JETZT)
    # 100 → 300 (1 × 300), 1000 → 1200 (4 × 300)
    assert _urteile(b) == {"requirement:quantity:1": "feasible_with_changes",
                           "requirement:quantity:2": "feasible_with_changes"}


def test_unbekanntes_teil_oder_fehlende_teilenummer_bleibt_offen():
    b = bewerten(_anfrage(), ANTWORTENDER, [StammdatenPruefer({"ANDERE-1": {"vpe": "50"}})], jetzt=JETZT)
    assert b.urteile == [] and len(b.offen) == 18
    tb = _anfrage()
    del tb["part"]["partNumber"]
    b = bewerten(tb, ANTWORTENDER, [_pruefer(vpe="50")], jetzt=JETZT)
    assert b.urteile == []


@pytest.mark.parametrize("vpe", ["0", "-5", "abc", "", "1E999999999"])
def test_unbrauchbare_verpackungseinheit_wird_uebergangen_nicht_geraten(vpe):
    b = bewerten(_anfrage(), ANTWORTENDER, [_pruefer(vpe=vpe)], jetzt=JETZT)
    assert "requirement:quantity:1" not in _urteile(b)


def test_ohne_angaben_im_stammdatensatz_wird_nichts_beurteilt():
    b = bewerten(_anfrage(), ANTWORTENDER, [_pruefer()], jetzt=JETZT)
    assert b.urteile == []


def test_ohne_zeichnungsindex_in_der_anfrage_wird_der_stand_nicht_beurteilt():
    tb = _anfrage()
    del tb["part"]["drawing"]["revision"]
    b = bewerten(tb, ANTWORTENDER, [_pruefer(zeichnung_index="C")], jetzt=JETZT)
    assert "requirement:drawing" not in _urteile(b)


def test_der_pruefer_kennt_keine_maschinen():
    """Grenze des Formats: weder Eingabe noch Ausgabe handeln von Werkstattfähigkeiten."""
    import inspect

    from partask.erp import stammdaten

    quelle = inspect.getsource(stammdaten).lower()
    for wort in ("maschine", "kapazit", "spindel", "auslastung", "machine", "capacity"):
        assert wort not in quelle
