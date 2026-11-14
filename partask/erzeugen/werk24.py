# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Werk24 als Extraktor – vorbereitet, ausgeschaltet.

Werk24 (werk24.io, Stand 06.11.2026: 1,25 €/Seite nach Verbrauch) liest auch gescannte Zeichnungen.
Die Anbindung ist vorbereitet, aber nicht eingerichtet:

* Ohne ``WERK24_TOKEN`` in der Umgebung **und** ohne ausdrückliches ``aktiv=True`` wird nichts
  gesendet – keine Zeichnung verlässt den Rechner.
* Die Abbildung der Werk24-Antwort auf einen ``Fund`` ist nicht geschrieben: das Antwortformat
  wird erst gegen echte Antworten gebaut und geprüft.
"""

from __future__ import annotations

import os

from .fund import Fund


class Werk24NichtEingerichtet(RuntimeError):
    pass


class Werk24Extraktor:
    name = "werk24"

    def __init__(self, aktiv: bool = False, token: str | None = None) -> None:
        self.aktiv = aktiv
        self.token = token if token is not None else os.environ.get("WERK24_TOKEN")

    @property
    def bereit(self) -> bool:
        return bool(self.aktiv and self.token)

    def lesen(self, daten: bytes) -> Fund:
        if not self.bereit:
            raise Werk24NichtEingerichtet(
                "Werk24 ist ausgeschaltet (kein WERK24_TOKEN oder nicht aktiviert) – es wurde nichts gesendet"
            )
        raise Werk24NichtEingerichtet("Abbildung der Werk24-Antwort noch nicht gebaut")
