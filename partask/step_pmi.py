# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Semantische PMI aus STEP (AP242, teils AP214) als Merkmale des Teilbriefs.

Gelesen werden die Entitäten, die ISO 10303-47 für Maße und Toleranzen vorsieht:

* Maße: ``DIMENSIONAL_SIZE``, ``DIMENSIONAL_LOCATION``, ``ANGULAR_SIZE``, ``ANGULAR_LOCATION``; Nennwert über
  ``DIMENSIONAL_CHARACTERISTIC_REPRESENTATION`` → ``SHAPE_DIMENSION_REPRESENTATION``; Abmaße über
  ``PLUS_MINUS_TOLERANCE`` → ``TOLERANCE_VALUE``, Toleranzklasse über ``LIMITS_AND_FITS`` (nur als Text,
  aufgelöst wird sie nicht – Regel RQ012);
* Form und Lage: die 15 ``…_TOLERANCE`` der Liste ``modell.GDT_MERKMALE``, einfach oder als zusammengesetzte
  Instanz, mit ``GEOMETRIC_TOLERANCE_WITH_DATUM_REFERENCE`` (Bezüge über ``DATUM_SYSTEM`` →
  ``DATUM_REFERENCE_COMPARTMENT`` → ``DATUM``) und ``GEOMETRIC_TOLERANCE_WITH_MODIFIERS``.

Nicht gelesen: Rauheit (in AP242 meist nur grafisch), Gewinde, die Fläche, an der ein Maß hängt. Was nicht
eindeutig ist, wird ausgelassen und als Hinweis gemeldet – nie geraten. Eingabe ist Part-21-Text; der Leser
ist tolerant gegenüber der Schreibweise (einfache oder zusammengesetzte Instanz, Maß als
``LENGTH_MEASURE_WITH_UNIT`` oder ``MEASURE_REPRESENTATION_ITEM``).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from . import modell, step

GDT_TYPEN = {re.sub(r"(?<!^)([A-Z])", r"_\1", m).upper() + "_TOLERANCE": m for m in modell.GDT_MERKMALE}
MASSE = ("DIMENSIONAL_SIZE", "DIMENSIONAL_LOCATION", "ANGULAR_SIZE", "ANGULAR_LOCATION")
MODIFIKATOREN = {
    "MAXIMUM_MATERIAL_REQUIREMENT": "Ⓜ",
    "LEAST_MATERIAL_REQUIREMENT": "Ⓛ",
    "FREE_STATE": "Ⓕ",
    "TANGENT_PLANE": "Ⓣ",
    "RECIPROCITY_REQUIREMENT": "Ⓡ",
}
_MASSTYPEN = ("LENGTH_MEASURE", "POSITIVE_LENGTH_MEASURE", "PLANE_ANGLE_MEASURE", "POSITIVE_PLANE_ANGLE_MEASURE")


class Ref(int):
    """Verweis ``#n``."""


class Aufz(str):
    """Aufzählungswert ``.NAME.``."""

    __slots__ = ()


@dataclass(frozen=True)
class Getypt:
    """Getypter Parameter, z. B. ``LENGTH_MEASURE(20.)``."""

    typ: str
    werte: tuple


@dataclass
class Instanz:
    nummer: int
    teile: dict[str, list]  # Typname → Argumente; einfache Instanz hat genau einen Eintrag

    def hat(self, typ: str) -> bool:
        return typ in self.teile


# ---------------------------------------------------------------- Part-21-Argumente


_TOKEN = re.compile(
    r"\s*(?:(?P<text>'(?:[^']|'')*')|(?P<ref>#\d+)|(?P<aufz>\.[A-Z_][A-Z0-9_]*\.)|"
    r"(?P<zahl>[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?)|(?P<name>[A-Z_][A-Z0-9_]*)|(?P<zeichen>[(),$*]))",
    re.I,
)


def _tokens(text: str) -> list[tuple[str, str]]:
    aus: list[tuple[str, str]] = []
    i = 0
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        m = _TOKEN.match(text, i)
        if not m or m.end() == i:
            raise step.StepFehler(f"unerwartetes Zeichen {text[i]!r}")
        art = m.lastgroup or ""
        aus.append((art, m.group(art).strip()))
        i = m.end()
    return aus


class _Leser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.t = tokens
        self.i = 0

    def _sehen(self) -> tuple[str, str]:
        return self.t[self.i] if self.i < len(self.t) else ("ende", "")

    def _nehmen(self, erwartet: str | None = None) -> tuple[str, str]:
        art, wert = self._sehen()
        if erwartet is not None and wert != erwartet:
            raise step.StepFehler(f"erwartet {erwartet!r}, gefunden {wert!r}")
        self.i += 1
        return art, wert

    def liste(self) -> list:
        self._nehmen("(")
        werte: list = []
        if self._sehen()[1] == ")":
            self._nehmen()
            return werte
        while True:
            werte.append(self.wert())
            _, w = self._nehmen()
            if w == ")":
                return werte
            if w != ",":
                raise step.StepFehler(f"»,« oder »)« erwartet, gefunden {w!r}")

    def wert(self) -> Any:
        art, w = self._sehen()
        if w == "(":
            return self.liste()
        self._nehmen()
        if art == "text":
            return w[1:-1].replace("''", "'")
        if art == "ref":
            return Ref(int(w[1:]))
        if art == "aufz":
            return Aufz(w.strip(".").upper())
        if art == "zahl":
            try:
                return Decimal(w)
            except InvalidOperation as fehler:
                raise step.StepFehler(f"Zahl {w!r}") from fehler
        if art == "name":
            return Getypt(w.upper(), tuple(self.liste()))
        if w in ("$", "*"):
            return None
        raise step.StepFehler(f"unerwartet {w!r}")

    def instanz(self) -> dict[str, list]:
        if self._sehen()[1] == "(":  # zusammengesetzte Instanz: (A(...) B(...))
            self._nehmen("(")
            teile: dict[str, list] = {}
            while self._sehen()[1] != ")":
                art, name = self._nehmen()
                if art != "name":
                    raise step.StepFehler(f"Typname erwartet, gefunden {name!r}")
                teile[name.upper()] = self.liste()
            self._nehmen(")")
            return teile
        art, name = self._nehmen()
        if art != "name":
            raise step.StepFehler(f"Typname erwartet, gefunden {name!r}")
        return {name.upper(): self.liste()}


_KOPF = re.compile(r"^\s*#(\d+)\s*=\s*(.*)$", re.S)


def instanzen(daten: bytes) -> dict[int, Instanz]:
    """Alle Instanzen des DATA-Abschnitts. Nicht lesbare Instanzen werden übersprungen, nicht geraten."""
    text = daten.decode("latin-1")
    aus: dict[int, Instanz] = {}
    for anweisung in step.anweisungen(text):
        m = _KOPF.match(anweisung)
        if not m:
            continue
        try:
            leser = _Leser(_tokens(m.group(2)))
            teile = leser.instanz()
        except (step.StepFehler, IndexError, RecursionError):
            continue
        aus[int(m.group(1))] = Instanz(int(m.group(1)), teile)
    return aus


# ---------------------------------------------------------------- Auflösen


@dataclass
class PmiErgebnis:
    merkmale: list[dict[str, Any]] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


def _verweise(wert: Any) -> list[Ref]:
    if isinstance(wert, Ref):
        return [wert]
    if isinstance(wert, list | tuple):
        return [r for w in wert for r in _verweise(w)]
    if isinstance(wert, Getypt):
        return _verweise(list(wert.werte))
    return []


def _zahl_in(inst: Instanz) -> tuple[Decimal, str] | None:
    """Erster getypter Messwert einer Maß-Instanz: (Wert, Typ)."""
    for argumente in inst.teile.values():
        for a in argumente:
            if isinstance(a, Getypt) and a.typ in _MASSTYPEN and a.werte and isinstance(a.werte[0], Decimal):
                return a.werte[0], a.typ
    return None


def _name_in(inst: Instanz) -> str:
    for typ in ("REPRESENTATION_ITEM", "MEASURE_REPRESENTATION_ITEM"):
        if typ in inst.teile and inst.teile[typ] and isinstance(inst.teile[typ][0], str):
            return inst.teile[typ][0].strip().lower()
    return ""


class _Aufloeser:
    def __init__(self, alle: dict[int, Instanz], laenge: str | None, winkel_bogenmass: bool) -> None:
        self.alle = alle
        self.laenge = laenge
        self.winkel_bogenmass = winkel_bogenmass
        self.rueck: dict[int, list[Instanz]] = {}
        for inst in alle.values():
            for argumente in inst.teile.values():
                for r in _verweise(argumente):
                    self.rueck.setdefault(int(r), []).append(inst)

    def zeigt_auf(self, nummer: int, typ: str) -> list[Instanz]:
        return [i for i in self.rueck.get(nummer, []) if i.hat(typ)]

    def messwert(self, ref: Any) -> tuple[Decimal, str] | None:
        inst = self.alle.get(int(ref)) if isinstance(ref, Ref) else None
        if inst is None:
            return None
        gefunden = _zahl_in(inst)
        if gefunden is None:
            return None
        wert, typ = gefunden
        if "ANGLE" in typ:
            if self.winkel_bogenmass:
                wert = Decimal(str(round(math.degrees(float(wert)), 6)))
        elif self.laenge == "m":
            wert = wert * 1000
        return wert, typ

    def mass(self, inst: Instanz, typ: str) -> dict[str, Any] | None:
        winkel = typ.startswith("ANGULAR")
        argumente = inst.teile[typ]
        name = ""
        if typ in ("DIMENSIONAL_SIZE", "ANGULAR_SIZE") and len(argumente) > 1 and isinstance(argumente[1], str):
            name = argumente[1].strip().lower()
        elif len(argumente) > 0 and isinstance(argumente[0], str):
            name = argumente[0].strip().lower()
        nenn = None
        for d in self.zeigt_auf(inst.nummer, "DIMENSIONAL_CHARACTERISTIC_REPRESENTATION"):
            argumente_dcr = d.teile["DIMENSIONAL_CHARACTERISTIC_REPRESENTATION"]
            if len(argumente_dcr) < 2 or not isinstance(argumente_dcr[1], Ref):
                continue
            darst = self.alle.get(int(argumente_dcr[1]))
            if darst is None:
                continue
            for argumente_d in darst.teile.values():
                for r in _verweise(argumente_d[1:2]):
                    element = self.alle.get(int(r))
                    if element is None:
                        continue
                    w = self.messwert(r)
                    if w and _name_in(element) in ("", "nominal value"):
                        nenn = w[0]
                        break
                if nenn is not None:
                    break
        if nenn is None:
            return None
        merkmal: dict[str, Any] = {"kind": "dimension", "nominal": step.dezimal_text(nenn, 6),
                                   "unit": "deg" if winkel else ("in" if self.laenge == "in" else "mm")}
        if name == "diameter":
            merkmal["diameter"] = True
        elif name and name not in ("size", "distance", "linear distance", "angle", "curve length"):
            merkmal["note"] = name
        for tol in self.zeigt_auf(inst.nummer, "PLUS_MINUS_TOLERANCE"):
            bereich = self.alle.get(int(tol.teile["PLUS_MINUS_TOLERANCE"][0])) \
                if tol.teile["PLUS_MINUS_TOLERANCE"] and isinstance(tol.teile["PLUS_MINUS_TOLERANCE"][0], Ref) \
                else None
            if bereich is None:
                continue
            if bereich.hat("TOLERANCE_VALUE") and len(bereich.teile["TOLERANCE_VALUE"]) >= 2:
                unten = self.messwert(bereich.teile["TOLERANCE_VALUE"][0])
                oben = self.messwert(bereich.teile["TOLERANCE_VALUE"][1])
                if unten and oben:
                    merkmal["upper"] = step.dezimal_text(oben[0], 6)
                    merkmal["lower"] = step.dezimal_text(unten[0], 6)
            if bereich.hat("LIMITS_AND_FITS"):
                texte = [a for a in bereich.teile["LIMITS_AND_FITS"][:3] if isinstance(a, str)]
                buchstabe = next((t for t in texte if re.fullmatch(r"[A-Za-z]{1,2}", t)), None)
                grad = next((t for t in texte if re.fullmatch(r"\d{1,2}", t)), None)
                if buchstabe and grad:
                    merkmal["fitClass"] = buchstabe + grad
        return merkmal

    def datums(self, refs: list[Ref]) -> list[str]:
        """Bezugsbuchstaben in der Reihenfolge der Fächer, durch Verweise hindurch gesucht."""
        buchstaben: list[str] = []
        gesehen: set[int] = set()

        def suche(ref: Ref, tiefe: int) -> None:
            if tiefe > 6 or int(ref) in gesehen:
                return
            gesehen.add(int(ref))
            inst = self.alle.get(int(ref))
            if inst is None:
                return
            if inst.hat("DATUM"):
                argumente = inst.teile["DATUM"]
                kennung = argumente[4] if len(argumente) > 4 else None
                if isinstance(kennung, str) and re.fullmatch(r"[A-Z]{1,2}", kennung) and kennung not in buchstaben:
                    buchstaben.append(kennung)
                return
            for argumente in inst.teile.values():
                for r in _verweise(argumente):
                    suche(r, tiefe + 1)

        for r in refs:
            suche(r, 0)
        return buchstaben

    def toleranz(self, inst: Instanz) -> dict[str, Any] | None:
        typ = next((t for t in inst.teile if t in GDT_TYPEN), None)
        if typ is None:
            return None
        grund = inst.teile.get("GEOMETRIC_TOLERANCE") or inst.teile[typ]
        if len(grund) < 3:
            return None
        betrag = self.messwert(grund[2])
        if betrag is None or betrag[0] <= 0:
            return None
        merkmal: dict[str, Any] = {"kind": "geometric", "characteristic": GDT_TYPEN[typ],
                                   "tolerance": step.dezimal_text(betrag[0], 6)}
        bezug: list[Ref] = []
        if "GEOMETRIC_TOLERANCE_WITH_DATUM_REFERENCE" in inst.teile:
            bezug = _verweise(inst.teile["GEOMETRIC_TOLERANCE_WITH_DATUM_REFERENCE"])
        elif len(inst.teile[typ]) > 4:
            bezug = _verweise(inst.teile[typ][4:])
        if bezug:
            buchstaben = self.datums(bezug)
            if buchstaben:
                merkmal["datums"] = buchstaben
        mods = inst.teile.get("GEOMETRIC_TOLERANCE_WITH_MODIFIERS")
        if mods:
            werte = [w for w in (mods[0] if isinstance(mods[0], list) else mods) if isinstance(w, Aufz)]
            if werte:
                merkmal["modifiers"] = [MODIFIKATOREN.get(w, w.lower()) for w in werte]
        return merkmal


def lesen(daten: bytes, kopf: step.StepKopf | None = None) -> PmiErgebnis:
    kopf = kopf or step.lesen(daten)
    alle = instanzen(daten)
    text_oben = daten.decode("latin-1").upper()
    bogenmass = bool(re.search(r"PLANE_ANGLE_UNIT\s*\(\s*\)\s*SI_UNIT\s*\(\s*\$\s*,\s*\.RADIAN\.", text_oben)) \
        and "DEGREE" not in text_oben
    auf = _Aufloeser(alle, kopf.einheit, bogenmass)
    ergebnis = PmiErgebnis()
    ausgelassen = 0
    for nummer in sorted(alle):
        inst = alle[nummer]
        merkmal = None
        typ = next((t for t in MASSE if inst.hat(t)), None)
        if typ:
            merkmal = auf.mass(inst, typ)
        elif any(t in GDT_TYPEN for t in inst.teile):
            merkmal = auf.toleranz(inst)
        else:
            continue
        if merkmal is None:
            ausgelassen += 1
            continue
        merkmal = {"id": f"P{len(ergebnis.merkmale) + 1}", **merkmal,
                   "source": {"kind": "pmi", "text": f"#{nummer}"}}
        ergebnis.merkmale.append(merkmal)
    if ausgelassen:
        ergebnis.hinweise.append(f"{ausgelassen} PMI-Elemente ohne lesbaren Wert ausgelassen")
    return ergebnis
