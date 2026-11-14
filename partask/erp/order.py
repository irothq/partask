# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Teilbrief → Vorgang »Anfrage« für irot Order (Werkrail).

Die Positionsfelder tragen die Namen der Klasse ``Position`` in
``werkrail-vorarbeit/werkrail/objekte.py`` (Stand Commit 6c1b2cd, 06.11.2026); der Test
``test_feldnamen_wie_werkrail`` vergleicht sie mit der Datei, solange sie lesbar ist.
Preisfelder gibt es hier nicht – eine Anfrage hat keinen Preis.

Je Mengenangabe eine Position (Staffelanfrage: 100 / 500 / 1000 Stück). Mengen bleiben
Zeichenketten; ``decimal.Decimal(menge)`` macht daraus die Werkrail-Zahl ohne Rundung.
"""

from __future__ import annotations

from typing import Any

from ..paket import fingerabdruck

POSITIONSFELDER = ("pos", "kunden_teilnr", "bezeichnung", "menge", "einheit", "liefertermin", "zeichnung_nr",
                   "zeichnung_index")
STUECK = "C62"


def zu_vorgang(teilbrief: dict[str, Any]) -> dict[str, Any]:
    teil = teilbrief.get("part", {})
    zeichnung = teil.get("drawing", {})
    anfragender = teilbrief.get("requester", {})
    lieferung = teilbrief.get("delivery", {})
    positionen = []
    for i, q in enumerate(teilbrief.get("quantities", []), start=1):
        positionen.append({
            "pos": str(10 * i),
            "kunden_teilnr": teil.get("partNumber"),
            "bezeichnung": teil.get("designation"),
            "menge": q["quantity"],
            "einheit": q.get("unit", STUECK),
            "liefertermin": lieferung.get("firstDate"),
            "zeichnung_nr": zeichnung.get("number"),
            "zeichnung_index": zeichnung.get("revision"),
        })
    return {
        "typ": "ANFRAGE",
        "kunde": anfragender.get("organization"),
        "anfrage_nr": anfragender.get("reference"),
        "antwort_bis": teilbrief.get("responseBy"),
        "teilbrief_id": teilbrief.get("id"),
        "teilbrief_sha256": fingerabdruck(teilbrief),
        "werkstoff": (teilbrief.get("material") or {}).get("designation"),
        "positionen": positionen,
    }
