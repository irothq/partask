# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""PartAsk – offenes Format für die Anfrage eines Fertigungsteils und die Antwort zur Machbarkeit.

Referenzimplementierung, Version des Formats: siehe ``modell.SPEC_VERSION``.
Prüfen: ``partask.pruefen.pruefen(partask.laden(datei))``.
"""

from .modell import SPEC_VERSION
from .paket import Paket, PaketFehler, aus_dokument, fingerabdruck, laden

__all__ = ["SPEC_VERSION", "Paket", "PaketFehler", "aus_dokument", "fingerabdruck", "laden"]
__version__ = "0.1.0"
