# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
BEISPIELE = WURZEL / "beispiele"
sys.path.insert(0, str(WURZEL))

from partask import paket  # noqa: E402
from partask.pruefen import Ergebnis, pruefen  # noqa: E402


def beispiel(name: str, datei: str = "request.json") -> tuple[dict, dict[str, bytes]]:
    ordner = BEISPIELE / name
    dok = json.loads((ordner / datei).read_text(encoding="utf-8"))
    anhaenge = {a["path"]: (ordner / a["path"]).read_bytes() for a in dok.get("attachments", [])}
    return copy.deepcopy(dok), anhaenge


def pruefe(dok: dict, anhaenge: dict[str, bytes] | None = None, teilbrief: dict | None = None) -> Ergebnis:
    return pruefen(paket.aus_dokument(dok, anhaenge), teilbrief)


@pytest.fixture
def buchse() -> tuple[dict, dict[str, bytes]]:
    return beispiel("buchse")


@pytest.fixture
def antwort() -> tuple[dict, dict]:
    tb, _ = beispiel("buchse")
    aw, _ = beispiel("buchse", "response.json")
    return aw, tb
