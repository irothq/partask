# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Feindliche und zufällige Eingaben: Prüfung, Viewer, Leser und Konverter stürzen nie ab.

Erlaubt ist nur der jeweils angekündigte Fehler (PaketFehler, StepFehler, QifFehler, ValueError beim
Konverter ohne Eingabe). Alles andere ist ein Absturz und damit ein Fehler dieser Implementierung.
Der Zufall ist gesät; ein roter Lauf lässt sich mit derselben Zahl wiederholen.
"""

from __future__ import annotations

import contextlib
import copy
import random
from typing import Any

import pytest
from conftest import beispiel

from partask import paket, qif, step, step_pmi, viewer
from partask.erzeugen import text as text_modul
from partask.pruefen import pruefen

SONDERWERTE: list[Any] = [
    None, True, False, 0, -1, 2**53 - 1, 0.5, 1e308, "", " ", "x" * 5000, "-0.021", "1e3", "NaN", "\u0000",
    "\U0001f600", "<script>", [], [None], {}, {"id": None}, [[[]]], {"kind": "dimension"},
]


def _knoten(wert: Any, pfad: tuple = ()) -> list[tuple]:
    aus = [pfad]
    if isinstance(wert, dict):
        for k, v in wert.items():
            aus += _knoten(v, (*pfad, k))
    elif isinstance(wert, list):
        for i, v in enumerate(wert):
            aus += _knoten(v, (*pfad, i))
    return aus


def _veraendern(dok: dict, zufall: random.Random) -> dict:
    dok = copy.deepcopy(dok)
    for _ in range(zufall.randint(1, 4)):
        pfade = [p for p in _knoten(dok) if p]
        if not pfade:
            break
        pfad = zufall.choice(pfade)
        eltern = dok
        for teil in pfad[:-1]:
            eltern = eltern[teil]
        letztes = pfad[-1]
        art = zufall.random()
        if art < 0.35:
            eltern[letztes] = copy.deepcopy(zufall.choice(SONDERWERTE))
        elif art < 0.6:
            del eltern[letztes]
        elif art < 0.8 and isinstance(eltern, dict):
            eltern[zufall.choice(["id", "kind", "verdict", "feature", "source", "attachment", "x"])] = \
                copy.deepcopy(zufall.choice(SONDERWERTE))
        else:
            eltern[letztes] = copy.deepcopy(eltern[letztes]) if not isinstance(eltern[letztes], dict) \
                else {"tiefe": eltern[letztes]}
    return dok


@pytest.mark.parametrize("saat", range(40))
def test_pruefung_und_viewer_ueberstehen_zufall(saat):
    zufall = random.Random(saat)
    tb, anh = beispiel("buchse")
    aw, _ = beispiel("buchse", "response.json")
    for _ in range(25):
        tb_neu = _veraendern(tb, zufall)
        aw_neu = _veraendern(aw, zufall)
        p_tb = paket.aus_dokument(tb_neu, anh)
        p_aw = paket.aus_dokument(aw_neu)
        pruefen(p_tb)
        pruefen(p_aw, tb_neu)
        pruefen(p_aw, tb)
        html = viewer.seite(p_tb, p_aw, zufall.choice(["de", "en", "es"]))
        assert html.startswith("<!doctype html>") and "<script>" not in html


@pytest.mark.parametrize("wurzel", [[], "x", 1, None, {"@type": "Response"}, {"@type": "Request"}, {"@type": 5}])
def test_pruefung_mit_fremder_wurzel(wurzel):
    e = pruefen(paket.Paket(wurzel, lambda p: None))
    assert not e.gueltig


def test_tiefe_verschachtelung():
    tief: Any = "x"
    for _ in range(5000):
        tief = [tief]
    with pytest.raises(paket.PaketFehler):
        paket._json(("[" * 100000 + "]" * 100000).encode(), "tief.json")
    dok, anh = beispiel("buchse")
    dok["extensions"] = {"tief": tief}
    e = pruefen(paket.aus_dokument(dok, anh))
    assert e.fingerabdruck is None or len(e.fingerabdruck) == 64


@pytest.mark.parametrize("saat", range(20))
def test_step_und_qif_leser_ueberstehen_zufall(saat):
    zufall = random.Random(1000 + saat)
    _, anh = beispiel("buchse")
    from test_step_pmi import STEP_PMI

    anh["pmi.stp"] = STEP_PMI
    for name, leser, fehler in (("buchse.stp", step.lesen, step.StepFehler), ("buchse.qif", qif.lesen, qif.QifFehler),
                                ("pmi.stp", step_pmi.lesen, step.StepFehler)):
        roh = bytearray(anh[name])
        for _ in range(30):
            daten = bytearray(roh)
            for _ in range(zufall.randint(1, 8)):
                i = zufall.randrange(len(daten))
                art = zufall.random()
                if art < 0.4:
                    daten[i] = zufall.randrange(256)
                elif art < 0.7:
                    del daten[i: i + zufall.randint(1, 40)]
                else:
                    daten[i:i] = zufall.choice([b"'", b"(", b")", b";", b"#", b"<", b"&", b"\xff", b"=", b"/*"])
            with contextlib.suppress(fehler):
                leser(bytes(daten))


@pytest.mark.parametrize("saat", range(10))
def test_textparser_ueberstehen_zufall(saat):
    zufall = random.Random(2000 + saat)
    zeichen = "0123456789.,+-±ØMRaRzHVHRC µm()/×x ISO2768-mK1.4305 HfgsH7h6⌭⏥⌖° \t"
    for _ in range(400):
        s = "".join(zufall.choice(zeichen) for _ in range(zufall.randint(0, 40)))
        for f in (text_modul.merkmal_aus_text, text_modul.behandlung_aus_text, text_modul.werkstoff_aus_text,
                  text_modul.allgemeintoleranz_aus_text, text_modul.schriftfeld_feld):
            f(s)
