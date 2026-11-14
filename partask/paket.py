# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Laden und Packen: ein Teilbrief ist ein JSON-Dokument plus seine Anhänge.

Zwei Formen, gleichwertig:

* **Ordner**: ``pumpe.request.json`` und daneben die Anhänge unter ihrem ``path``.
* **Container** ``*.partask``: ZIP mit ``request.json`` (oder ``response.json``) und den Anhängen.

Der Fingerabdruck eines Dokuments ist SHA-256 über die kanonische Form nach RFC 8785 (JCS):
Schlüssel nach UTF-16-Codeeinheiten sortiert, keine Leerzeichen, Zahlen wie ECMAScript
``Number.prototype.toString``, UTF-8. So kommt jede Sprache mit einer JCS-Bibliothek auf denselben
Wert. Beim Laden gilt I-JSON (RFC 7493): kein NaN/Infinity, ganze Zahlen höchstens ±(2^53 − 1),
keine doppelten Schlüssel.
"""

from __future__ import annotations

import hashlib
import json
import math
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any

HOECHSTE_DATEI = 64 * 1024 * 1024
HOECHSTE_SUMME = 256 * 1024 * 1024
HOECHSTE_EINTRAEGE = 500
DOKUMENTNAMEN = ("request.json", "response.json")


class PaketFehler(ValueError):
    """Das Paket ist nicht lesbar (kein JSON, unsicherer Pfad, zu groß)."""


GROESSTE_GANZZAHL = 2**53 - 1
# Ein Teilbrief ist etwa 6 Ebenen tief; 64 lässt Erweiterungen Raum und hält jede Rekursion klein.
HOECHSTE_TIEFE = 64


def zu_tief(wert: Any, grenze: int = HOECHSTE_TIEFE) -> bool:
    """Ob Objekte/Listen tiefer als ``grenze`` verschachtelt sind – ohne Rekursion gezählt."""
    stapel = [(wert, 1)]
    while stapel:
        w, tiefe = stapel.pop()
        if isinstance(w, dict | list):
            if tiefe > grenze:
                return True
            stapel.extend((v, tiefe + 1) for v in (w.values() if isinstance(w, dict) else w))
    return False


def _zahl(wert: int | float) -> str:
    """ECMAScript Number::toString (ECMA-262 § 6.1.6.1.20), wie RFC 8785 § 3.2.2.3 verlangt."""
    x = float(wert)
    if not math.isfinite(x):
        raise PaketFehler(f"Zahl {wert!r} ist in JSON nicht erlaubt")
    if x == 0:
        return "0"
    vorzeichen = "-" if x < 0 else ""
    # repr liefert die kürzeste Ziffernfolge, die zurück zur selben Zahl führt (wie ECMAScript).
    _, ziffern_t, exponent = Decimal(repr(abs(x))).as_tuple()
    ziffern = "".join(map(str, ziffern_t)).rstrip("0")
    k = len(ziffern)
    n = exponent + len(ziffern_t)  # Stelle des Kommas: Wert = 0.ziffern × 10^n
    if k <= n <= 21:
        text = ziffern + "0" * (n - k)
    elif 0 < n <= 21:
        text = ziffern[:n] + "." + ziffern[n:]
    elif -6 < n <= 0:
        text = "0." + "0" * (-n) + ziffern
    else:
        e = n - 1
        mantisse = ziffern if k == 1 else ziffern[0] + "." + ziffern[1:]
        text = f"{mantisse}e{'+' if e >= 0 else '-'}{abs(e)}"
    return vorzeichen + text


def _schreiben(wert: Any, teile: list[str]) -> None:
    if wert is None:
        teile.append("null")
    elif wert is True:
        teile.append("true")
    elif wert is False:
        teile.append("false")
    elif isinstance(wert, (int, float)):
        teile.append(_zahl(wert))
    elif isinstance(wert, str):
        teile.append(json.dumps(wert, ensure_ascii=False))
    elif isinstance(wert, (list, tuple)):
        teile.append("[")
        for i, w in enumerate(wert):
            if i:
                teile.append(",")
            _schreiben(w, teile)
        teile.append("]")
    elif isinstance(wert, dict):
        if not all(isinstance(s, str) for s in wert):
            raise PaketFehler("Schlüssel müssen Zeichenketten sein")
        teile.append("{")
        for i, s in enumerate(sorted(wert, key=lambda s: s.encode("utf-16-be", "surrogatepass"))):
            if i:
                teile.append(",")
            teile.append(json.dumps(s, ensure_ascii=False))
            teile.append(":")
            _schreiben(wert[s], teile)
        teile.append("}")
    else:
        raise PaketFehler(f"Wert vom Typ {type(wert).__name__} ist kein JSON")


def kanonisch(dokument: Any) -> bytes:
    """RFC 8785. Einzelne Ersatzzeichen (lone surrogates) sind kein gültiges UTF-8 und werden abgewiesen."""
    if zu_tief(dokument):
        raise PaketFehler(f"tiefer als {HOECHSTE_TIEFE} Ebenen verschachtelt")
    teile: list[str] = []
    _schreiben(dokument, teile)
    try:
        return "".join(teile).encode("utf-8")
    except UnicodeEncodeError as fehler:
        raise PaketFehler("Zeichenkette enthält ein einzelnes Ersatzzeichen (kein Unicode)") from fehler


def fingerabdruck(dokument: Any) -> str:
    return hashlib.sha256(kanonisch(dokument)).hexdigest()


def sha256_bytes(daten: bytes) -> str:
    return hashlib.sha256(daten).hexdigest()


def sicherer_pfad(pfad: str) -> bool:
    """Relativ, ohne ``..``, ohne Laufwerk, ohne Rückstrich – sonst nie öffnen."""
    if not pfad or "\\" in pfad or ":" in pfad or "\x00" in pfad:
        return False
    teile = PurePosixPath(pfad)
    if teile.is_absolute():
        return False
    return all(t not in ("", ".", "..") for t in pfad.split("/"))


@dataclass
class Paket:
    dokument: dict[str, Any]
    lesen: Callable[[str], bytes | None] = field(repr=False)
    herkunft: str = ""

    @property
    def art(self) -> str | None:
        t = self.dokument.get("@type") if isinstance(self.dokument, dict) else None
        return t if isinstance(t, str) else None


def _kein_sonderwert(name: str) -> Any:
    raise ValueError(f"{name} ist in JSON nicht erlaubt")


def _ganzzahl(text: str) -> int:
    wert = int(text)
    if abs(wert) > GROESSTE_GANZZAHL:
        raise ValueError(f"ganze Zahl {text[:30]} außerhalb ±(2^53 − 1)")
    return wert


def _gleitzahl(text: str) -> float:
    wert = float(text)
    if not math.isfinite(wert):
        raise ValueError(f"Zahl {text[:30]} außerhalb des Zahlbereichs")
    return wert


def _ohne_doppelte(paare: list[tuple[str, Any]]) -> dict[str, Any]:
    ergebnis: dict[str, Any] = {}
    for schluessel, wert in paare:
        if schluessel in ergebnis:
            raise ValueError(f"Schlüssel {schluessel!r} doppelt")
        ergebnis[schluessel] = wert
    return ergebnis


def json_lesen(text: str) -> Any:
    """JSON nach I-JSON (RFC 7493) – das, was der Fingerabdruck in jeder Sprache gleich rechnen kann."""
    return json.loads(text, parse_constant=_kein_sonderwert, parse_int=_ganzzahl, parse_float=_gleitzahl,
                      object_pairs_hook=_ohne_doppelte)


def _json(daten: bytes, wo: str) -> dict[str, Any]:
    try:
        wert = json_lesen(daten.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError) as fehler:
        raise PaketFehler(f"{wo}: kein gültiges JSON ({fehler})") from fehler
    if zu_tief(wert):
        raise PaketFehler(f"{wo}: tiefer als {HOECHSTE_TIEFE} Ebenen verschachtelt")
    if not isinstance(wert, dict):
        raise PaketFehler(f"{wo}: oberste Ebene muss ein Objekt sein")
    return wert


def aus_ordner(datei: Path) -> Paket:
    if datei.stat().st_size > HOECHSTE_DATEI:
        raise PaketFehler(f"{datei.name}: größer als {HOECHSTE_DATEI} Byte")
    dokument = _json(datei.read_bytes(), datei.name)
    basis = datei.resolve().parent

    def lesen(pfad: str) -> bytes | None:
        if not sicherer_pfad(pfad):
            return None
        ziel = (basis / pfad).resolve()
        if basis not in ziel.parents or not ziel.is_file():
            return None
        if ziel.stat().st_size > HOECHSTE_DATEI:
            raise PaketFehler(f"{pfad}: größer als {HOECHSTE_DATEI} Byte")
        return ziel.read_bytes()

    return Paket(dokument, lesen, str(datei))


def aus_container(datei: Path) -> Paket:
    try:
        archiv = zipfile.ZipFile(datei)
    except zipfile.BadZipFile as fehler:
        raise PaketFehler(f"{datei.name}: kein ZIP-Container") from fehler
    with archiv:
        eintraege = archiv.infolist()
        if len(eintraege) > HOECHSTE_EINTRAEGE:
            raise PaketFehler(f"{datei.name}: mehr als {HOECHSTE_EINTRAEGE} Einträge")
        summe = 0
        inhalt: dict[str, bytes] = {}
        for e in eintraege:
            if e.is_dir():
                continue
            if not sicherer_pfad(e.filename):
                raise PaketFehler(f"{datei.name}: unsicherer Pfad im Container: {e.filename!r}")
            if e.filename in inhalt:
                raise PaketFehler(f"{datei.name}: Eintrag {e.filename!r} kommt doppelt vor")
            if e.file_size > HOECHSTE_DATEI:
                raise PaketFehler(f"{e.filename}: größer als {HOECHSTE_DATEI} Byte")
            summe += e.file_size
            if summe > HOECHSTE_SUMME:
                raise PaketFehler(f"{datei.name}: Inhalt größer als {HOECHSTE_SUMME} Byte")
            with archiv.open(e) as f:
                daten = f.read(HOECHSTE_DATEI + 1)
            if len(daten) > HOECHSTE_DATEI:
                raise PaketFehler(f"{e.filename}: größer als angegeben")
            inhalt[e.filename] = daten
    vorhanden = [n for n in DOKUMENTNAMEN if n in inhalt]
    if not vorhanden:
        raise PaketFehler(f"{datei.name}: weder request.json noch response.json im Container")
    if len(vorhanden) > 1:
        raise PaketFehler(f"{datei.name}: enthält beide Dokumente ({' und '.join(vorhanden)}) – welches gilt?")
    dokument = _json(inhalt[vorhanden[0]], f"{datei.name}/{vorhanden[0]}")
    return Paket(dokument, lambda pfad: inhalt.get(pfad) if sicherer_pfad(pfad) else None, str(datei))


def laden(datei: str | Path) -> Paket:
    pfad = Path(datei)
    if pfad.is_dir():
        raise PaketFehler(f"{pfad}: ist ein Ordner – die JSON-Datei oder den .partask-Container angeben")
    if not pfad.is_file():
        raise PaketFehler(f"{pfad}: Datei nicht gefunden")
    with pfad.open("rb") as f:
        kopf = f.read(4)
    if kopf.startswith(b"PK\x03\x04"):
        return aus_container(pfad)
    return aus_ordner(pfad)


def aus_dokument(dokument: dict[str, Any], anhaenge: dict[str, bytes] | None = None) -> Paket:
    """Für Aufrufer ohne Dateisystem (MCP, ERP): das Dokument und die Anhänge im Speicher."""
    inhalt = dict(anhaenge or {})
    return Paket(dokument, lambda pfad: inhalt.get(pfad) if sicherer_pfad(pfad) else None, "<speicher>")


def packen(ziel: str | Path, dokument: dict[str, Any], anhaenge: dict[str, bytes]) -> Path:
    """Container schreiben. Der Dokumentname folgt der Art (Teilbrief/Antwort)."""
    name = "response.json" if dokument.get("@type") == "Response" else "request.json"
    for pfad in anhaenge:
        if not sicherer_pfad(pfad) or pfad in DOKUMENTNAMEN:
            raise PaketFehler(f"unzulässiger Anhangpfad: {pfad!r}")
    ziel = Path(ziel)
    with zipfile.ZipFile(ziel, "w", compression=zipfile.ZIP_DEFLATED) as archiv:
        archiv.writestr(name, json.dumps(dokument, ensure_ascii=False, indent=2) + "\n")
        for pfad, daten in sorted(anhaenge.items()):
            archiv.writestr(pfad, daten)
    return ziel


def anhang_eintrag(kennung: str, rolle: str, pfad: str, daten: bytes, medientyp: str | None = None) -> dict:
    eintrag: dict[str, Any] = {
        "id": kennung,
        "role": rolle,
        "path": pfad,
        "sha256": sha256_bytes(daten),
        "size": len(daten),
    }
    if medientyp:
        eintrag["mediaType"] = medientyp
    return eintrag
