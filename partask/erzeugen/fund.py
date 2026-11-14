# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Was ein Extraktor findet – und die Schnittstelle, die jeder Extraktor erfüllt.

Ein ``Fund`` enthält nur, was gelesen wurde; nichts wird ergänzt (»lieber leer als plausibel«).
Jeder Wert trägt seine Herkunft (``source``: Art, Seite, Bereich, Sicherheit, Originaltext).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Fund:
    teil: dict[str, Any] = field(default_factory=dict)  # designation, partNumber, source
    zeichnung: dict[str, Any] = field(default_factory=dict)  # number, revision
    werkstoff: dict[str, Any] | None = None
    allgemeintoleranz: dict[str, Any] | None = None
    merkmale: list[dict[str, Any]] = field(default_factory=list)
    behandlungen: list[dict[str, Any]] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


class Extraktor(Protocol):
    """Liest eine Zeichnung (Bytes) und gibt einen ``Fund`` zurück. Nie raten, nie ergänzen."""

    name: str

    def lesen(self, daten: bytes) -> Fund: ...
