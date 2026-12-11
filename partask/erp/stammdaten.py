# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Referenzprüfer für den Machbarkeitsmotor: Teilestammdaten des Betriebs.

Ein ERP wie irot Order führt je Teil des Kunden, was der Betrieb über *das Teil* weiß: den freigegebenen
Zeichnungsstand und die Verpackungseinheit. Dieser Prüfer vergleicht eine Anfrage damit. Er arbeitet auf einfachen
Wörterbüchern, importiert keinen Code eines ERP und weiß nichts über Verfahren des Betriebs – Kein Werkstattprofil
(SPEC § 1)::

    StammdatenPruefer({"BSP-4711": {"zeichnung_index": "C", "vpe": "50"}})

Schlüssel ist die Teilenummer des Kunden (``part.partNumber``); die Felder heißen wie in irot Order
(``Teil.zeichnung_index``, ``Teil.vpe``). Fehlt ein Feld oder ist es unbrauchbar, sagt der Prüfer dazu nichts
(``None``): ein geratener Wert ist schlimmer als ein offener Punkt.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from ..machbarkeit import Punkt


def _positiv(wert: Any) -> Decimal | None:
    try:
        d = Decimal(str(wert))
    except InvalidOperation:
        return None
    # Der Exponent-Deckel hält eine Eingabe wie 1E999999999 von der Rechnung fern.
    return d if d.is_finite() and d > 0 and d.adjusted() <= 12 else None


class StammdatenPruefer:
    name = "stammdaten"

    def __init__(self, teile: Mapping[str, Mapping[str, Any]]) -> None:
        self.teile = teile

    def _eintrag(self, anfrage: dict[str, Any]) -> Mapping[str, Any] | None:
        nummer = anfrage.get("part", {}).get("partNumber")
        return self.teile.get(nummer) if nummer else None

    def anforderung(self, art: str, ref: str | None, inhalt: Any, anfrage: dict[str, Any]) -> Punkt | None:
        eintrag = self._eintrag(anfrage)
        if not eintrag or not isinstance(inhalt, dict):
            return None
        if art == "drawing":
            return self._zeichnung(inhalt, eintrag)
        if art == "quantity":
            return self._menge(inhalt, eintrag)
        return None

    @staticmethod
    def _zeichnung(inhalt: dict[str, Any], eintrag: Mapping[str, Any]) -> Punkt | None:
        angefragt, frei = inhalt.get("revision"), eintrag.get("zeichnung_index")
        if not angefragt or not frei:
            return None
        if angefragt == frei:
            return Punkt("feasible")
        return Punkt("needs_clarification", grund="DRAWING_INCONSISTENT",
                     frage=f"Angefragt ist Zeichnungsindex {angefragt}, freigegeben ist {frei}: welcher Stand gilt?")

    @staticmethod
    def _menge(inhalt: dict[str, Any], eintrag: Mapping[str, Any]) -> Punkt | None:
        vpe, menge = _positiv(eintrag.get("vpe")), _positiv(inhalt.get("quantity"))
        if vpe is None or menge is None:
            return None
        if menge % vpe == 0:
            return Punkt("feasible")
        aufgerundet = ((menge // vpe) + 1) * vpe
        text = f"Menge {format(aufgerundet.normalize(), 'f')} statt {format(menge.normalize(), 'f')}"
        einheit = format(vpe.normalize(), "f")
        return Punkt("feasible_with_changes", grund="OTHER", vorschlag=f"{text} (Verpackungseinheit {einheit})",
                     hinweis=f"Die Menge ist kein Vielfaches der Verpackungseinheit {einheit}.")
