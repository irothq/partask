# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Schreibt Schema und Kontext aus ``modell`` nach ``partask/schema/``.

Aufruf: ``python -m partask.schema_bauen`` (oder ``partask schema``). Der Test
``test_schema_dateien_aktuell`` schlägt fehl, wenn die eingecheckten Dateien veraltet sind.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import modell

ORDNER = Path(__file__).parent / "schema"


def dateien() -> dict[str, str]:
    v = modell.SPEC_VERSION
    inhalt = {
        f"request-v{v}.schema.json": modell.schema_teilbrief(),
        f"response-v{v}.schema.json": modell.schema_antwort(),
        f"context-v{v}.jsonld": modell.kontext(),
    }
    return {name: json.dumps(wert, ensure_ascii=False, indent=2) + "\n" for name, wert in inhalt.items()}


def schreiben(ordner: Path = ORDNER) -> list[Path]:
    ordner.mkdir(parents=True, exist_ok=True)
    geschrieben = []
    for name, text in dateien().items():
        ziel = ordner / name
        ziel.write_text(text, encoding="utf-8")
        geschrieben.append(ziel)
    return geschrieben


if __name__ == "__main__":
    for p in schreiben():
        print(p)
