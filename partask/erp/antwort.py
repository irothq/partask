# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Antwort aus den Einzelentscheidungen einer Werkstatt bauen.

Das ERP (oder der Mensch an der Maske) entscheidet je Anforderung und je Merkmal; das
Gesamturteil wird gerechnet, nicht getippt: es ist das strengste Einzelurteil
(machbar < mit Änderungen < Rückfrage < nicht machbar). So kann RS020 nicht entstehen.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from ..modell import KONTEXT_URL, SPEC_VERSION
from ..paket import fingerabdruck
from ..pruefen import STRENGE


def gesamturteil(punkte: list[dict[str, Any]]) -> str:
    if not punkte:
        return "feasible"
    return max((p["verdict"] for p in punkte), key=STRENGE.__getitem__)


def antwort_aus_punkten(
    teilbrief: dict[str, Any],
    antwortender: dict[str, Any],
    je_anforderung: list[dict[str, Any]] | None = None,
    je_merkmal: list[dict[str, Any]] | None = None,
    rueckfragen: list[dict[str, Any]] | None = None,
    gueltig_bis: str | None = None,
    hinweis: str | None = None,
    sprache: str = "de",
    jetzt: str | None = None,
    kennung: str | None = None,
) -> dict[str, Any]:
    je_anforderung = je_anforderung or []
    je_merkmal = je_merkmal or []
    antwort: dict[str, Any] = {
        "@context": KONTEXT_URL,
        "@type": "Response",
        "specVersion": SPEC_VERSION,
        "id": kennung or f"urn:uuid:{uuid.uuid4()}",
        "issued": jetzt or datetime.now().astimezone().isoformat(timespec="seconds"),
        "language": sprache,
        "inResponseTo": {"id": teilbrief["id"], "sha256": fingerabdruck(teilbrief)},
        "responder": antwortender,
        "verdict": gesamturteil(je_anforderung + je_merkmal),
        "nonBinding": True,
    }
    if rueckfragen and antwort["verdict"] == "feasible":
        antwort["verdict"] = "needs_clarification"
    for schluessel, wert in (("perRequirement", je_anforderung), ("perFeature", je_merkmal),
                             ("questions", rueckfragen), ("validUntil", gueltig_bis), ("note", hinweis)):
        if wert:
            antwort[schluessel] = wert
    return antwort
