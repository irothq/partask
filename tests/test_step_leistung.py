# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Große STEP-Dateien: die Lesezeit wächst mit der Größe, nicht mit der Zahl der PMI-Elemente.

Erlaubt sind bis zu 64 MB je Datei (paket.HOECHSTE_DATEI). Gemessen wird CPU-Zeit, nicht Wanduhrzeit:
die Entwicklungsmaschine ist oft voll. Die Grenzen sind weit über dem, was der Code braucht, und weit unter
dem, was die zeichenweise Schleife vorher brauchte.
"""

from __future__ import annotations

import time

import pytest
from test_step_pmi import STEP_PMI

from partask import step, step_pmi

PUNKTE = 20_000


def _gross() -> bytes:
    nummern = range(10_000, 10_000 + PUNKTE)
    punkte = "".join(f"#{n}=CARTESIAN_POINT('p{n}',({n}.5,-{n}.25,{n % 97}.0));\n" for n in nummern)
    kopf, rest = STEP_PMI.decode().split("DATA;\n", 1)
    return (kopf + "DATA;\n" + punkte + rest).encode()


def _cpu(f, *args):
    t = time.process_time()
    wert = f(*args)
    return wert, time.process_time() - t


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [
        ("A;B;", ["A", "B"]),
        ("A;B", ["A", "B"]),
        ("A('x;y');B;", ["A('x;y')", "B"]),
        ("A('it''s;ok');B;", ["A('it''s;ok')", "B"]),
        ("A/* ein; Kommentar */;B;", ["A", "B"]),
        ("A /* x */ B;", ["A  B"]),
        ("  A  ;  ", ["A"]),
        ("", []),
        (";;", ["", ""]),
        ("A'/* kein Kommentar */';", ["A'/* kein Kommentar */'"]),
        ("A/B;C/;", ["A/B", "C/"]),
    ],
)
def test_anweisungen_von_hand_zerlegt(text, erwartet):
    assert step.anweisungen(text) == erwartet


@pytest.mark.parametrize("text", ["A('offen;", "A('x''", "A(';"])
def test_anweisungen_offene_zeichenkette_ist_ein_fehler(text):
    with pytest.raises(step.StepFehler):
        step.anweisungen(text)


def test_grosse_datei_kopf_in_zeit():
    gross = _gross()
    kopf, sekunden = _cpu(step.lesen, gross)
    assert kopf.huelle is not None
    assert sekunden < 1.5, f"step.lesen: {sekunden:.1f} s CPU für {PUNKTE} Punkte"


def test_grosse_datei_pmi_gleich_und_in_zeit():
    gross = _gross()
    kopf = step.lesen(gross)
    pmi, sekunden = _cpu(step_pmi.lesen, gross, kopf)
    assert pmi.merkmale == step_pmi.lesen(STEP_PMI).merkmale
    assert sekunden < 3.0, f"step_pmi.lesen: {sekunden:.1f} s CPU für {PUNKTE} Punkte"
