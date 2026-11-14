# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Jede Regel AW… wird einmal absichtlich ausgelöst – an der Beispielantwort zur »buchse«.

Die Veränderungen stehen in ``konformitaet/faelle.py`` (eine Quelle mit dem Konformitätskorpus).
"""

from __future__ import annotations

import pytest
from conftest import beispiel, pruefe

import partask.pruefen as pruefen_modul
from konformitaet.faelle import FAELLE_AW as FAELLE
from konformitaet.faelle import FAELLE_TB


@pytest.mark.parametrize(("code", "mutation"), FAELLE, ids=[f"{c}-{m.__name__}" for c, m in FAELLE])
def test_regel_wird_ausgeloest(code, mutation):
    aw, _ = beispiel("buchse", "response.json")
    tb, _ = beispiel("buchse")
    assert code not in pruefe(aw, teilbrief=tb).codes()
    ohne = mutation(aw, tb) == "ohne"
    e = pruefe(aw, teilbrief=None if ohne else tb)
    assert code in e.codes(), [b.als_dict() for b in e.befunde]


def test_jede_regel_hat_einen_fall():
    """Keine Regel ohne Prüfung, die sie auslöst (Hausregel: jede Prüfung einmal fallen lassen)."""
    abgedeckt = {c for c, _ in FAELLE} | {c for c, _ in FAELLE_TB}
    assert abgedeckt == set(pruefen_modul.MELDUNGEN)


def test_nicht_machbar_ohne_einzelpunkte_ist_erlaubt():
    aw, _ = beispiel("buchse", "response.json")
    tb, _ = beispiel("buchse")
    aw["verdict"] = "not_feasible"
    aw.pop("perRequirement")
    aw.pop("perFeature")
    aw["note"] = "Werkstoff 1.4305 führen wir nicht"
    e = pruefe(aw, teilbrief=tb)
    assert e.gueltig and e.codes() == []
