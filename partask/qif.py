# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""QIF-Dateien (ISO 23952, QIF 3) so weit lesen, wie ein Teilbrief es braucht.

Geprüft wird die Wurzel ``QIFDocument``, die Version (``versionQIF``) und die Zahl der
Merkmale (``…CharacteristicItem``). Gegen die XSD wird hier nicht geprüft: ob die Schemadateien
mit dem Paket ausgeliefert werden dürfen, ist offen (Lizenz der DMSC).

DOCTYPE und ENTITY werden abgewiesen, bevor ein Parser die Datei sieht.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass


class QifFehler(ValueError):
    pass


@dataclass
class QifKopf:
    version: str | None
    merkmale: int
    merkmal_kennungen: list[str]


def _lokal(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def lesen(daten: bytes) -> QifKopf:
    kopf = daten[:4096].upper()
    if b"<!DOCTYPE" in kopf or b"<!ENTITY" in daten.upper():
        raise QifFehler("DOCTYPE/ENTITY sind in einem PartAsk-Anhang nicht erlaubt")
    try:
        wurzel = ET.fromstring(daten)
    except (ET.ParseError, LookupError, ValueError) as fehler:
        # LookupError: unbekannte Kodierung in der XML-Deklaration.
        raise QifFehler(f"kein wohlgeformtes XML ({fehler})") from fehler
    if _lokal(wurzel.tag) != "QIFDocument":
        raise QifFehler(f"Wurzel ist {_lokal(wurzel.tag)!r}, erwartet »QIFDocument«")
    version = wurzel.get("versionQIF")
    kennungen: list[str] = []
    for element in wurzel.iter():
        name = _lokal(element.tag)
        if name.endswith("CharacteristicItem"):
            kennungen.append(element.get("id") or "")
    return QifKopf(version, len(kennungen), kennungen)


def hauptversion(version: str | None) -> int | None:
    if not version:
        return None
    m = re.match(r"^(\d+)", version)
    return int(m.group(1)) if m else None
