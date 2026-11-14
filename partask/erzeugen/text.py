# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Aus einem Textstück einer Zeichnung ein Merkmal, eine Behandlung oder ein Schriftfeld lesen.

Reine Funktionen ohne PDF – damit jede Regel für sich prüfbar ist. Ein Textstück ist, was
auf der Zeichnung zusammensteht (»Ø30 0/-0,03«, »Ra 1,6«, »58-62 HRC«).

Gelesen werden nur **tolerierte** Angaben: Maße mit Abmaßen, ±, Toleranzklasse oder »max«,
Gewinde, Form- und Lagetoleranzen, Rauheit, Härte und Schichtdicke. Maße ohne Toleranz
(»Ø22,5«, »1x45°«, »SW13«) gelten mit der Allgemeintoleranz und werden nicht einzeln
übernommen – sonst würde jede Zahl der Zeichnung ein Merkmal.

Die Zuordnung Werkstoff → Norm beschränkt sich auf das Sichere: Werkstoffnummer 1.nnnn →
EN 10027-2, Stahlkurzname → EN 10027-1. Für Kupfer, Aluminium und alles andere bleibt die
Norm leer (die Prüfung sagt dann RQ052), statt eine zu raten.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

ZAHL = r"\d+(?:[.,]\d+)?"
VZ_ZAHL = r"[+\-−]?\d+(?:[.,]\d+)?"

GDT = {
    "⏤": "straightness",
    "⏥": "flatness",
    "○": "roundness",
    "⌭": "cylindricity",
    "⌒": "lineProfile",
    "⌓": "surfaceProfile",
    "∥": "parallelism",
    "//": "parallelism",
    "⟂": "perpendicularity",
    "⊥": "perpendicularity",
    "∠": "angularity",
    "⌖": "position",
    "◎": "concentricity",
    "⌯": "symmetry",
    "↗": "circularRunout",
    "⌰": "totalRunout",
}

_GDT = re.compile(
    r"^(" + "|".join(re.escape(z) for z in GDT) + r")\s*(Ø)?\s*(" + ZAHL + r")((?:\s+[A-Z]{1,2})*)$"
)
_ANZAHL = r"(?:(\d+)\s*[x×]\s+)?"
_ABMASSE = re.compile(r"^" + _ANZAHL + r"(Ø|R)?(" + ZAHL + r")(°)?\s+(" + VZ_ZAHL + r")\s*/\s*(" + VZ_ZAHL + r")$")
_PLUSMINUS = re.compile(r"^" + _ANZAHL + r"(Ø|R)?(" + ZAHL + r")(°)?\s*±\s*(" + ZAHL + r")°?$")
_KLASSE = re.compile(r"^" + _ANZAHL + r"(Ø)?(" + ZAHL + r")\s+([A-Za-z]{1,2}\d{1,2})$")
_MAX = re.compile(r"^(?:(Ø|R)?(" + ZAHL + r")\s*max\.?|max\.?\s*(Ø|R)?(" + ZAHL + r"))$", re.I)
_GEWINDE = re.compile(
    r"^(?:(\d+)\s*[x×]\s+)?(M\d+(?:[.,]\d+)?(?:\s*[x×]\s*\d+(?:[.,]\d+)?)?(?:-\d[a-hA-H](?:\d[a-hA-H])?)?"
    r"|G\s?\d+(?:/\d+)?(?:\s?[AB])?|Tr\s?\d+\s*[x×]\s*\d+)$"
)
_RAUHEIT = re.compile(r"^(Ra|Rz|Rq|Rt|Rmax)\s*(?:max\.?\s*)?(" + ZAHL + r")(?:\s*µm)?$")
_HAERTE = re.compile(r"^(\d+)\s*[-–…]\s*(\d+)\s*(HRC|HV\s?\d*|HB\w*)$")
_SCHICHT = re.compile(r"^(" + ZAHL + r")\s*[-–…]\s*(" + ZAHL + r")\s*µm$")

ALLGEMEIN = re.compile(r"ISO\s*2768\s*(?:-\s*1\s*)?[-\s(]*([fmcv])\s*([HKL])?\b", re.I)
ALLGEMEIN_22081 = re.compile(r"ISO\s*22081", re.I)

SCHRIFTFELD = [
    ("designation", re.compile(r"^(Benennung|Bezeichnung|Title|Designation|Denominaci[óo]n)\s*:?$", re.I)),
    ("partNumber", re.compile(r"^(Teilenummer|Teile-?Nr\.?|Sachnummer|Part\s*(No\.?|number)|Referencia)\s*:?$", re.I)),
    ("drawing.number", re.compile(r"^(Zeichnungs-?(nummer|nr\.?)|Zeichn\.-?Nr\.?|Drawing\s*(No\.?|number)|"
                                  r"N\.?[º°]?\s*de\s*plano)\s*:?$", re.I)),
    ("drawing.revision", re.compile(r"^(Index|Änderungsindex|Ausgabe|Rev\.?|Revision|Revisi[óo]n)\s*:?$", re.I)),
    ("material", re.compile(r"^(Werkstoff|Material)\s*:?$", re.I)),
    ("generalTolerance", re.compile(r"^(Allgemeintoleranz(en)?|General\s*tolerances?|Tolerancia\s*general)\s*:?$",
                                    re.I)),
]

_NICHT_STAHL = re.compile(r"^(Cu|Al|Ti|Zn|Ni|Mg|EN\s*A[WC]|CW|CC|PA|POM|PEEK|PTFE|PE|PP)", re.I)
_STAHLNAME = re.compile(r"^(\d{1,3}[A-Z][A-Za-z0-9]*|[CSEPLGB]\d+[A-Za-z0-9]*|X\d+[A-Za-z0-9-]+|HS[\d-]+)$")


_SCHLICHTE_ZAHL = re.compile(r"[+-]?(?:\d+[.,]?\d*|[.,]\d+)", re.ASCII)


def zahl(text: str) -> str:
    """»+0,02« → »0.02«, »−0,03« → »-0.03«, »0« → »0«; Format des PartAsk-Dokuments (Zeichenkette).

    Nur schlichte Dezimalzahlen mit ASCII-Ziffern: kein Exponent (``1E999999999`` würde eine Zeichenkette von der
    Länge des Exponenten bauen), kein ``NaN``, kein ``Infinity``, keine fremden Ziffern."""
    t = text.replace("−", "-")
    if not _SCHLICHTE_ZAHL.fullmatch(t):
        raise ValueError(text)
    t = t.replace(",", ".").lstrip("+")
    try:
        d = Decimal(t)
    except InvalidOperation as fehler:
        raise ValueError(text) from fehler
    s = format(d, "f")
    return "0" if s in ("-0", "-0.0") or Decimal(s) == 0 else s


def _abmasse(a: str, b: str) -> tuple[str, str]:
    x, y = zahl(a), zahl(b)
    return (x, y) if Decimal(x) >= Decimal(y) else (y, x)


def _mass(anzahl: str | None, praefix: str | None, nenn: str, grad: str | None) -> dict[str, Any]:
    m: dict[str, Any] = {"kind": "dimension", "nominal": zahl(nenn), "unit": "deg" if grad else "mm"}
    if praefix == "Ø":
        m["diameter"] = True
    notizen = []
    if praefix == "R":
        notizen.append("Radius")
    if anzahl:
        notizen.append(f"{anzahl}×")
    if notizen:
        m["note"] = ", ".join(notizen)
    return m


def merkmal_aus_text(text: str) -> dict[str, Any] | None:
    """Ein toleriertes Merkmal oder ``None``. Ohne ``id`` und ohne Herkunft."""
    t = " ".join(text.split())
    if m := _GDT.match(t):
        zeichen, durchmesser, wert, bezuege = m.groups()
        g: dict[str, Any] = {"kind": "geometric", "characteristic": GDT[zeichen], "tolerance": zahl(wert),
                             "unit": "mm"}
        if durchmesser:
            g["modifiers"] = ["Ø"]
        if bezuege.split():
            g["datums"] = bezuege.split()
        return g
    if m := _ABMASSE.match(t):
        anzahl, praefix, nenn, grad, a, b = m.groups()
        mass = _mass(anzahl, praefix, nenn, grad)
        mass["upper"], mass["lower"] = _abmasse(a, b)
        return mass
    if m := _PLUSMINUS.match(t):
        anzahl, praefix, nenn, grad, tol = m.groups()
        mass = _mass(anzahl, praefix, nenn, grad)
        mass["upper"], mass["lower"] = zahl(tol), zahl("-" + tol.replace(",", "."))
        return mass
    if m := _KLASSE.match(t):
        anzahl, praefix, nenn, klasse = m.groups()
        mass = _mass(anzahl, praefix, nenn, None)
        mass["fitClass"] = klasse
        return mass
    if m := _MAX.match(t):
        praefix = m.group(1) or m.group(3)
        wert = m.group(2) or m.group(4)
        mass = _mass(None, praefix, wert, None)
        mass["upper"], mass["lower"] = "0", zahl("-" + wert.replace(",", "."))
        return mass
    if m := _GEWINDE.match(t):
        anzahl, bezeichnung = m.groups()
        g = {"kind": "thread", "designation": bezeichnung.replace("×", "x").replace(" ", "")}
        if anzahl:
            g["note"] = f"{anzahl}×"
        return g
    if m := _RAUHEIT.match(t):
        kenn, wert = m.groups()
        return {"kind": "roughness", "parameter": kenn, "max": zahl(wert), "unit": "µm"}
    return None


def behandlung_aus_text(text: str) -> dict[str, Any] | None:
    t = " ".join(text.split())
    if m := _HAERTE.match(t):
        tief, hoch, skala = m.groups()
        skala = skala.replace(" ", "")
        return {"kind": "heat", "designation": f"Härte {tief}–{hoch} {skala}",
                "parameters": [{"name": skala, "min": zahl(tief), "max": zahl(hoch)}]}
    if m := _SCHICHT.match(t):
        tief, hoch = m.groups()
        return {"kind": "coating", "designation": "Schichtdicke",
                "parameters": [{"name": "thickness", "min": zahl(tief), "max": zahl(hoch), "unit": "µm"}]}
    return None


def werkstoff_aus_text(text: str) -> dict[str, Any] | None:
    t = " ".join(text.split()).strip()
    if not t:
        return None
    bezeichnung, _, zustand = t.partition("+")
    bezeichnung = bezeichnung.strip()
    w: dict[str, Any] = {"designation": bezeichnung}
    if zustand.strip():
        w["condition"] = "+" + zustand.strip()
    if re.fullmatch(r"1\.\d{4}", bezeichnung):
        w["standard"] = "EN 10027-2"
    elif not _NICHT_STAHL.match(bezeichnung) and _STAHLNAME.match(bezeichnung):
        w["standard"] = "EN 10027-1"
    return w


def allgemeintoleranz_aus_text(text: str) -> dict[str, Any] | None:
    if m := ALLGEMEIN.search(text):
        klasse, form = m.groups()
        return {"standard": "ISO 2768", "designation": klasse.lower() + (form or "").upper()}
    if ALLGEMEIN_22081.search(text):
        return {"standard": "ISO 22081"}
    return None


def schriftfeld_feld(text: str) -> str | None:
    t = " ".join(text.split())
    for feld, muster in SCHRIFTFELD:
        if muster.match(t):
            return feld
    return None
