# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Merkmale von Hand als CSV – für Zeichnungen, die kein Extraktor liest.

Spalten (Kopfzeile, Reihenfolge frei, Trennzeichen ``;`` oder ``,``): ``id``, ``kind``,
``nominal``, ``upper``, ``lower``, ``fitClass``, ``diameter``, ``designation``,
``characteristic``, ``tolerance``, ``datums`` (mit Leerzeichen), ``parameter``, ``max``,
``critical``, ``description``. Dezimalkomma ist erlaubt. Herkunft: ``manual``, Sicherheit 1.
"""

from __future__ import annotations

import csv
import io
from typing import Any

from .fund import Fund
from .text import zahl

ZAHLENFELDER = {"nominal", "upper", "lower", "tolerance", "max", "min", "length"}
WAHRFELDER = {"diameter", "critical"}
TEXTFELDER = {"id", "kind", "fitClass", "designation", "characteristic", "parameter", "description", "unit",
              "balloon", "note"}


class CsvFehler(ValueError):
    pass


def _dekodieren(daten: bytes) -> tuple[str, list[str]]:
    """UTF-8 (auch mit BOM); sonst Windows-1252, wie Excel in Deutschland und Spanien es schreibt."""
    try:
        return daten.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        pass
    try:
        return daten.decode("cp1252"), ["CSV war nicht UTF-8 und wurde als Windows-1252 gelesen (Excel-Standard)"]
    except UnicodeDecodeError as fehler:
        raise CsvFehler("die Datei ist weder UTF-8 noch Windows-1252 – bitte als UTF-8 speichern") from fehler


def lesen(daten: bytes) -> Fund:
    text, hinweise = _dekodieren(daten)
    try:
        dialekt = csv.Sniffer().sniff(text.splitlines()[0], delimiters=";,")
    except (csv.Error, IndexError):
        dialekt = csv.excel
    fund = Fund(hinweise=hinweise)
    for nr, zeile in enumerate(csv.DictReader(io.StringIO(text), dialect=dialekt), start=2):
        m: dict[str, Any] = {}
        for schluessel, wert in zeile.items():
            if schluessel is None or wert is None or not wert.strip():
                continue
            schluessel, wert = schluessel.strip(), wert.strip()
            if schluessel in ZAHLENFELDER:
                try:
                    m[schluessel] = zahl(wert)
                except ValueError as fehler:
                    raise CsvFehler(f"Zeile {nr}: {schluessel}={wert!r} ist keine Zahl") from fehler
            elif schluessel in WAHRFELDER:
                m[schluessel] = wert.lower() in ("1", "ja", "x", "true", "yes", "sí", "si")
            elif schluessel == "datums":
                m["datums"] = wert.split()
            elif schluessel in TEXTFELDER:
                m[schluessel] = wert
            else:
                raise CsvFehler(f"Zeile {nr}: unbekannte Spalte {schluessel!r}")
        if not m:
            continue
        if "kind" not in m:
            raise CsvFehler(f"Zeile {nr}: Spalte »kind« fehlt")
        m["source"] = {"kind": "manual", "confidence": 1.0}
        fund.merkmale.append(m)
    return fund
