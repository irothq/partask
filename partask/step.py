# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""STEP-Dateien (ISO 10303-21, »Part 21«) so weit lesen, wie ein Teilbrief es braucht.

Gelesen wird: der Kopf (Beschreibung, Dateiname, Anwendungsprotokoll), die Längeneinheit,
ein ungefährer Hüllquader aus allen ``CARTESIAN_POINT`` und die Anzahl der PMI-Elemente
(Maße, Form- und Lagetoleranzen, Bezüge). Werte und Toleranzen der PMI liest ``step_pmi``.

Der Hüllquader ist »ungefähr«: Achsen- und Platzierungspunkte zählen mit. Für eine einfache
Dreh- oder Frästeilgeometrie liegt er nahe am Rohteil, für Baugruppen nicht.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

PROTOKOLLE = (
    ("AP242", re.compile(r"AP242|MANAGED_MODEL_BASED_3D_ENGINEERING", re.I)),
    ("AP214", re.compile(r"AUTOMOTIVE_DESIGN", re.I)),
    ("AP203", re.compile(r"CONFIG_CONTROL_DESIGN|AP203", re.I)),
)

PMI_ELEMENTE = re.compile(
    r"^(DIMENSIONAL_SIZE|DIMENSIONAL_LOCATION|ANGULAR_LOCATION|ANGULAR_SIZE|DATUM|DATUM_FEATURE|"
    r"DATUM_SYSTEM|DATUM_REFERENCE_COMPARTMENT|GEOMETRIC_TOLERANCE|[A-Z_]+_TOLERANCE|"
    r"PLUS_MINUS_TOLERANCE|TOLERANCE_VALUE|LIMITS_AND_FITS)$"
)

_ENTITAET = re.compile(r"^\s*#(\d+)\s*=\s*(.*)$", re.S)
_NAME = re.compile(r"^\s*([A-Z_][A-Z0-9_]*)\s*\(", re.I)
_ZAHL = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?"
_PUNKT = re.compile(r"CARTESIAN_POINT\s*\(\s*'(?:[^']|'')*'\s*,\s*\(\s*(" + _ZAHL + r")\s*,\s*(" + _ZAHL
                    + r")\s*,\s*(" + _ZAHL + r")\s*\)\s*\)", re.I)


class StepFehler(ValueError):
    pass


@dataclass
class StepKopf:
    protokoll: str | None
    schema: list[str]
    dateiname: str | None
    zeitstempel: str | None
    system: str | None
    einheit: str | None
    huelle: tuple[Decimal, Decimal, Decimal] | None
    entitaeten: int
    pmi: dict[str, int] = field(default_factory=dict)

    @property
    def pmi_anzahl(self) -> int:
        return sum(self.pmi.values())


def anweisungen(text: str) -> list[str]:
    """Part-21-Text in Anweisungen zerlegen: ``;`` außerhalb von Zeichenketten und Kommentaren."""
    teile: list[str] = []
    aktuell: list[str] = []
    i, n = 0, len(text)
    in_text = False
    while i < n:
        c = text[i]
        if in_text:
            aktuell.append(c)
            if c == "'":
                if i + 1 < n and text[i + 1] == "'":
                    aktuell.append("'")
                    i += 1
                else:
                    in_text = False
        elif c == "'":
            in_text = True
            aktuell.append(c)
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            ende = text.find("*/", i + 2)
            i = n if ende < 0 else ende + 1
        elif c == ";":
            teile.append("".join(aktuell).strip())
            aktuell = []
        else:
            aktuell.append(c)
        i += 1
    if in_text:
        raise StepFehler("Zeichenkette nicht geschlossen")
    rest = "".join(aktuell).strip()
    if rest:
        teile.append(rest)
    return teile


def _zeichenketten(anweisung: str) -> list[str]:
    return [s.replace("''", "'") for s in re.findall(r"'((?:[^']|'')*)'", anweisung)]


def lesen(daten: bytes) -> StepKopf:
    text = daten.decode("latin-1")
    if not text.lstrip().upper().startswith("ISO-10303-21"):
        raise StepFehler("keine STEP-Datei: der Kopf »ISO-10303-21;« fehlt")
    liste = anweisungen(text)
    if not any(a.upper() == "END-ISO-10303-21" for a in liste):
        raise StepFehler("»END-ISO-10303-21;« fehlt – Datei abgeschnitten?")
    schema: list[str] = []
    dateiname = zeitstempel = system = None
    einheit = None
    xs: list[Decimal] = []
    ys: list[Decimal] = []
    zs: list[Decimal] = []
    pmi: dict[str, int] = {}
    entitaeten = 0
    for a in liste:
        oben = a.upper()
        if oben.startswith("FILE_SCHEMA"):
            schema = _zeichenketten(a)
        elif oben.startswith("FILE_NAME"):
            werte = _zeichenketten(a)
            if werte:
                dateiname = werte[0] or None
            if len(werte) > 1:
                zeitstempel = werte[1] or None
            if len(werte) > 2:
                system = werte[-2] or None
        m = _ENTITAET.match(a)
        if not m:
            continue
        entitaeten += 1
        rumpf = m.group(2)
        rumpf_oben = rumpf.upper()
        if "LENGTH_UNIT" in rumpf_oben and einheit is None:
            if re.search(r"SI_UNIT\s*\(\s*\.MILLI\.\s*,\s*\.METRE\.\s*\)", rumpf_oben):
                einheit = "mm"
            elif re.search(r"SI_UNIT\s*\(\s*\$\s*,\s*\.METRE\.\s*\)", rumpf_oben):
                einheit = "m"
            elif "CONVERSION_BASED_UNIT" in rumpf_oben and "INCH" in rumpf_oben:
                einheit = "in"
        p = _PUNKT.search(rumpf)
        if p:
            x, y, z = (Decimal(v) for v in p.groups())
            xs.append(x)
            ys.append(y)
            zs.append(z)
            continue
        n = _NAME.match(rumpf)
        if n and PMI_ELEMENTE.match(n.group(1).upper()):
            name = n.group(1).upper()
            pmi[name] = pmi.get(name, 0) + 1
    protokoll = None
    gesamt = " ".join(schema)
    for name, muster in PROTOKOLLE:
        if muster.search(gesamt):
            protokoll = name
            break
    huelle = None
    if xs:
        huelle = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    return StepKopf(protokoll, schema, dateiname, zeitstempel, system, einheit, huelle, entitaeten, pmi)


def dezimal_text(wert: Decimal, stellen: int = 3) -> str:
    """``Decimal`` als Zeichenkette des Formats: höchstens ``stellen`` Nachkommastellen, ohne Nullen."""
    gerundet = wert.quantize(Decimal(1).scaleb(-stellen))
    text = format(gerundet, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text
