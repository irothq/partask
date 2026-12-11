# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Prüfung von Anfrage (Request) und Antwort (Response): Schema, dann Regeln mit Code, Stufe und Pfad.

Stufen: ``FEHLER`` (Dokument ungültig), ``WARNUNG`` (gültig, aber ein Mensch sollte hinsehen),
``HINWEIS`` (zur Kenntnis). Ein Dokument ist gültig, wenn kein FEHLER bleibt.

Jede Regel hat einen Code (RQ… für die Anfrage, RS… für die Antwort), einen deutschen und
einen englischen Satz und eine Prüfung, die sie absichtlich auslöst (tests/test_regeln_*.py).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from functools import cache
from typing import Any

from jsonschema import Draft202012Validator

from . import modell, qif, step
from .paket import HOECHSTE_TIEFE, Paket, PaketFehler, fingerabdruck, sha256_bytes, sicherer_pfad, zu_tief

FEHLER, WARNUNG, HINWEIS = "FEHLER", "WARNUNG", "HINWEIS"
# Wie die Stufe heißt, wenn ein Mensch sie liest. Die maschinenlesbare Ausgabe nennt sie wie die Spezifikation.
STUFE_TEXT = {
    "de": {FEHLER: "FEHLER", WARNUNG: "WARNUNG", HINWEIS: "HINWEIS"},
    "en": {FEHLER: "ERROR", WARNUNG: "WARNING", HINWEIS: "NOTICE"},
    "es": {FEHLER: "ERROR", WARNUNG: "AVISO", HINWEIS: "NOTA"},
}

MELDUNGEN: dict[str, tuple[str, str, str]] = {
    # Code: (Stufe, deutsch, englisch) – {x} wird gefüllt
    "RQ001": (FEHLER, "Schema: {x}", "Schema: {x}"),
    "RQ002": (FEHLER, "unbekannte Dokumentart {x!r}", "unknown document type {x!r}"),
    "RQ010": (FEHLER, "oberes Abmaß {x} liegt unter dem unteren", "upper deviation {x} is below the lower one"),
    "RQ011": (WARNUNG, "Maß ohne Toleranz und ohne Allgemeintoleranz",
              "dimension without tolerance and without general tolerance"),
    "RQ012": (WARNUNG, "nur Toleranzklasse {x}: das Format löst Klassen nicht auf, bitte Abmaße angeben",
              "tolerance class {x} only: the format does not resolve classes, give deviations"),
    "RQ013": (FEHLER, "Mindestwert über Höchstwert ({x})", "minimum above maximum ({x})"),
    "RQ020": (FEHLER, "Kennung {x!r} doppelt", "duplicate id {x!r}"),
    "RQ021": (FEHLER, "Anhang {x!r} ist nicht unter »attachments« aufgeführt", "attachment {x!r} not listed"),
    "RQ022": (FEHLER, "Prüfpunkt verweist auf unbekanntes Merkmal {x!r}", "inspection item refers to unknown "
              "feature {x!r}"),
    "RQ023": (WARNUNG, "Anhang {x} hat eine unpassende Rolle", "attachment {x} has an unexpected role"),
    "RQ030": (WARNUNG, "Anhang {x!r} liegt nicht bei – Prüfsumme nicht geprüft",
              "attachment {x!r} not present – checksum not verified"),
    "RQ031": (FEHLER, "Prüfsumme von {x!r} stimmt nicht", "checksum of {x!r} does not match"),
    "RQ032": (FEHLER, "Größe von {x!r} stimmt nicht", "size of {x!r} does not match"),
    "RQ033": (FEHLER, "unsicherer Pfad {x!r}", "unsafe path {x!r}"),
    "RQ040": (FEHLER, "STEP-Datei nicht lesbar: {x}", "STEP file not readable: {x}"),
    "RQ041": (WARNUNG, "STEP ist {x}, nicht AP242: keine semantischen PMI zu erwarten",
              "STEP is {x}, not AP242: no semantic PMI expected"),
    "RQ042": (FEHLER, "Einheit widerspricht der STEP-Datei ({x})", "unit contradicts the STEP file ({x})"),
    "RQ045": (FEHLER, "QIF-Datei nicht lesbar: {x}", "QIF file not readable: {x}"),
    "RQ046": (WARNUNG, "QIF-Version {x}: erwartet wird QIF 3", "QIF version {x}: QIF 3 expected"),
    "RQ050": (FEHLER, "Werkstoffnummer {x!r} passt nicht zu EN 10027-2 (1.nnnn)",
              "material number {x!r} does not match EN 10027-2 (1.nnnn)"),
    "RQ051": (FEHLER, "ausgestellte Anfrage ohne Werkstoff", "issued request without material"),
    "RQ052": (WARNUNG, "Werkstoff ohne Norm", "material without standard"),
    "RQ053": (WARNUNG, "{x!r} ist kein genormter Werkstoff", "{x!r} is not a standardised material"),
    "RQ060": (FEHLER, "kein gültiges Datum: {x}", "not a valid date: {x}"),
    "RQ061": (FEHLER, "Datum liegt vor der Ausstellung: {x}", "date lies before issue: {x}"),
    "RQ062": (FEHLER, "letzte Lieferung vor der ersten", "last delivery before the first"),
    "RQ070": (FEHLER, "Schlüssel {x!r} gehört zum Geschäft (Preis, Zahlung, Bestellung), nicht ins Format",
              "key {x!r} is commercial (price, payment, order) and not part of the format"),
    "RQ071": (FEHLER, "Schlüssel {x!r} beschreibt die Werkstatt (Maschinen, Kapazität), nicht die Anfrage",
              "key {x!r} describes the shop (machines, capacity), not the request"),
    "RQ080": (WARNUNG, "{x} verlangt, aber kein Prüfplan", "{x} requested but no inspection plan"),
    "RQ081": (WARNUNG, "kritisches Merkmal {x!r} ohne Prüfpunkt", "critical feature {x!r} without inspection item"),
    "RQ082": (FEHLER, "ausgestellte Anfrage ohne Menge", "issued request without quantity"),
    "RQ083": (WARNUNG, "ausgestellte Anfrage ohne Termin", "issued request without delivery date"),
    "RQ090": (HINWEIS, "Entwurf: {x} Werte noch nicht bestätigt", "draft: {x} values not yet confirmed"),
    "RQ091": (WARNUNG, "unbestätigter Vorschlag (Sicherheit {x}) in einer ausgestellten Anfrage",
              "unconfirmed suggestion (confidence {x}) in an issued request"),
    "RQ092": (HINWEIS, "Mengeneinheit {x!r} ist kein gängiger Code nach UN/ECE Empf. 20",
              "unit {x!r} is not a common UN/ECE Rec. 20 code"),
    "RS001": (FEHLER, "Schema: {x}", "Schema: {x}"),
    "RS010": (FEHLER, "Antwort passt nicht zu dieser Anfrage ({x})", "response does not match this request ({x})"),
    "RS011": (HINWEIS, "Bezug auf die Anfrage nicht geprüft (Anfrage nicht übergeben)",
              "reference to the request not checked (request not given)"),
    "RS012": (FEHLER, "unbekanntes Merkmal {x!r}", "unknown feature {x!r}"),
    "RS013": (FEHLER, "Bezug {x} nicht in der Anfrage", "reference {x} not in the request"),
    "RS014": (WARNUNG, "Anforderung {x!r} steht nicht in der Anfrage", "requirement {x!r} not in the request"),
    "RS015": (WARNUNG, "die übergebene Anfrage entspricht nicht dem Schema – Bezug nicht geprüft",
              "the request given does not match the schema – reference not checked"),
    "RS020": (FEHLER, "Gesamturteil {x} ist milder als ein Einzelurteil",
              "overall verdict {x} is milder than an item verdict"),
    "RS021": (WARNUNG, "Gesamturteil {x} strenger als alle Einzelurteile – ohne Hinweis",
              "overall verdict {x} stricter than every item – without note"),
    "RS022": (FEHLER, "»feasible_with_changes« ohne einen Punkt mit Änderung",
              "'feasible_with_changes' without any item with a change"),
    "RS023": (FEHLER, "»needs_clarification« ohne Rückfrage", "'needs_clarification' without a question"),
    "RS024": (FEHLER, "Urteil {x} ohne Grundcode", "verdict {x} without reason code"),
    "RS025": (WARNUNG, "Änderung ohne Vorschlag", "change without proposal"),
    "RS026": (FEHLER, "vorgeschlagenes oberes Abmaß unter dem unteren", "proposed upper deviation below lower"),
    "RS027": (FEHLER, "Merkmal {x!r} doppelt beantwortet", "feature {x!r} answered twice"),
    "RS028": (FEHLER, "Kennung {x!r} bei den Rückfragen doppelt", "duplicate question id {x!r}"),
    "RS030": (FEHLER, "kein gültiges Datum: {x}", "not a valid date: {x}"),
    "RS031": (FEHLER, "»validUntil« liegt vor der Ausstellung", "'validUntil' lies before issue"),
    "RS032": (WARNUNG, "Antwort älter als die Anfrage", "response older than the request"),
    "RS070": (FEHLER, "Schlüssel {x!r} gehört zum Geschäft (Preis, Zahlung, Bestellung), nicht ins Format",
              "key {x!r} is commercial (price, payment, order) and not part of the format"),
    "RS071": (FEHLER, "Schlüssel {x!r} beschreibt die Werkstatt (Maschinen, Kapazität), nicht die Anfrage",
              "key {x!r} describes the shop (machines, capacity), not the request"),
}

# Grenze des Formats (SPEC § 1: keine Transaktion, kein Profil der Werkstatt). Geprüft werden
# Schlüssel, nicht freie Texte: »Preis folgt per Mail« in einem Hinweis bleibt erlaubt.
_GESCHAEFT_TEIL = re.compile(
    r"price|preis|precio|currency|w(ä|ae)hrung|moneda|incoterm|zahlung|payment|discount|rabatt|descuento|"
    r"skonto|purchaseorder|bestell|pedido|invoice|rechnung|factura",
    re.I,
)
_GESCHAEFT_GANZ = re.compile(r"^(amount|betrag|importe|cost|costs|kosten|coste|costo|total|summe|tax|vat|"
                             r"ust|mwst|iva|quote|angebot|oferta)$", re.I)
_WERKSTATT = re.compile(
    r"machine|maschine|m(á|a)quina|capacit|kapazit|capacidad|spindle|spindel|freeslot|auslastung|"
    r"availability|verf(ü|ue)gbar|disponib|shopprofile|werkstattprofil|perfil",
    re.I,
)

GAENGIGE_EINHEITEN = {"C62", "H87", "KGM", "GRM", "MTR", "MMT", "MTK", "LTR", "SET", "PR", "MIL", "TNE"}
UNSCHARFE_WERKSTOFFE = {
    "stahl", "steel", "acero", "edelstahl", "stainless", "inox", "alu", "aluminium", "aluminum", "aluminio",
    "messing", "brass", "latón", "laton", "kunststoff", "plastic", "plástico", "kupfer", "copper", "cobre",
}
STRENGE = {"feasible": 0, "feasible_with_changes": 1, "needs_clarification": 2, "not_feasible": 3}
BESTAETIGT_AB = 0.9


@dataclass(frozen=True)
class Befund:
    code: str
    stufe: str
    pfad: str
    de: str
    en: str

    def stufe_text(self, sprache: str = "de") -> str:
        return STUFE_TEXT.get(sprache, STUFE_TEXT["en"])[self.stufe]

    def als_dict(self) -> dict[str, str]:
        return {"code": self.code, "level": STUFE_TEXT["en"][self.stufe], "path": self.pfad, "de": self.de,
                "en": self.en}


@dataclass
class Ergebnis:
    art: str | None
    befunde: list[Befund] = field(default_factory=list)
    fingerabdruck: str | None = None

    @property
    def gueltig(self) -> bool:
        return not any(b.stufe == FEHLER for b in self.befunde)

    def codes(self) -> list[str]:
        return [b.code for b in self.befunde]

    def als_dict(self) -> dict[str, Any]:
        return {
            "type": self.art,
            "valid": self.gueltig,
            "sha256": self.fingerabdruck,
            "findings": [b.als_dict() for b in self.befunde],
        }


class _Sammler:
    def __init__(self) -> None:
        self.befunde: list[Befund] = []

    def __call__(self, code: str, pfad: str, x: Any = "", x_en: Any = None) -> None:
        stufe, de, en = MELDUNGEN[code]
        self.befunde.append(Befund(code, stufe, pfad or "/", de.format(x=x), en.format(x=x if x_en is None else x_en)))


@cache
def _validator(art: str) -> Draft202012Validator:
    schema = modell.schema_teilbrief() if art == "Request" else modell.schema_antwort()
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _zeiger(teile: Any) -> str:
    return "/" + "/".join(str(t) for t in teile)


def _abdruck(dokument: Any) -> str | None:
    """Fingerabdruck oder None, wenn das Dokument keine kanonische Form hat (NaN, Ersatzzeichen …)."""
    try:
        return fingerabdruck(dokument)
    except PaketFehler:
        return None


_TYPEN_DE = {"string": "Zeichenkette", "number": "Zahl", "integer": "ganze Zahl", "boolean": "Wahrheitswert",
             "object": "Objekt", "array": "Liste", "null": "null"}

# Form eines Textes, in Worten (der reguläre Ausdruck steht im Schema, nicht in der Meldung).
_MUSTER_SATZ = {
    modell.DEZIMAL["pattern"]: ("keine Dezimalzahl: erwartet wird eine Zeichenkette wie \"-0.021\" "
                                "(Punkt, kein Exponent)",
                                "not a decimal: a string such as \"-0.021\" is expected (dot, no exponent)"),
    modell.POSITIV["pattern"]: ("keine positive Dezimalzahl (größer als 0) als Zeichenkette",
                                "not a positive decimal (greater than 0) as a string"),
    modell.DATUM["pattern"]: ("kein Datum der Form JJJJ-MM-TT", "not a date of the form YYYY-MM-DD"),
    modell.ZEITPUNKT["pattern"]: ("kein Zeitpunkt, erwartet z. B. 2026-11-06T09:00:00+01:00",
                                  "not a date-time, expected e.g. 2026-11-06T09:00:00+01:00"),
    modell.KENNUNG["pattern"]: ("Kennung nur mit Buchstaben a–z, Ziffern und _ . - (1 bis 40 Zeichen)",
                                "identifier with letters a–z, digits and _ . - only (1 to 40 characters)"),
    modell.URN_UUID["pattern"]: ("keine Kennung der Form urn:uuid:…", "not an identifier of the form urn:uuid:…"),
    modell.SHA256["pattern"]: ("kein SHA-256 (64 Hexziffern, klein geschrieben)",
                               "not a SHA-256 (64 lowercase hex digits)"),
    modell.SPRACHE["pattern"]: ("Sprachkürzel wie »de« oder »pt-BR« erwartet",
                                "language code such as 'de' or 'pt-BR' expected"),
    modell.LAND["pattern"]: ("Ländercode aus zwei Großbuchstaben erwartet (z. B. DE)",
                             "country code of two capital letters expected (e.g. DE)"),
    modell.EMAIL["pattern"]: ("keine E-Mail-Adresse", "not an e-mail address"),
}


def _json_typ(wert: Any) -> str:
    if isinstance(wert, bool):
        return "boolean"
    for typ, name in ((int, "integer"), (float, "number"), (str, "string"), (dict, "object"), (list, "array")):
        if isinstance(wert, typ):
            return name
    return "null"


def _kurz(wert: Any, n: int = 60) -> str:
    text = json.dumps(wert, ensure_ascii=False)
    return text if len(text) <= n else text[: n - 1] + "…"


def _schema_satz(e: Any) -> tuple[str, str]:
    """Ein Schemafehler als Satz (deutsch, englisch). Was nicht bekannt ist, bleibt der Satz der Bibliothek."""
    v, w = e.validator, e.validator_value
    if v == "required" and isinstance(e.instance, dict):
        fehlt = ", ".join(k for k in w if k not in e.instance)
        return f"Pflichtfeld fehlt: {fehlt}", f"required field missing: {fehlt}"
    if v == "enum":
        liste = ", ".join(str(x) for x in w[:12]) + (" …" if len(w) > 12 else "")
        return f"Wert {_kurz(e.instance)} nicht erlaubt; erlaubt: {liste}", \
            f"value {_kurz(e.instance)} not allowed; allowed: {liste}"
    if v == "const":
        return f"muss {_kurz(w)} sein", f"must be {_kurz(w)}"
    if v == "type":
        erwartet = [w] if isinstance(w, str) else list(w)
        hat = _json_typ(e.instance)
        return (f"falscher Typ: erwartet {' oder '.join(_TYPEN_DE.get(t, t) for t in erwartet)}, "
                f"gefunden {_TYPEN_DE[hat]}",
                f"wrong type: expected {' or '.join(erwartet)}, found {hat}")
    if v == "pattern":
        return _MUSTER_SATZ.get(w, ("hat nicht die erwartete Form", "does not have the expected form"))
    if v == "additionalProperties" and isinstance(e.instance, dict):
        bekannt = set(e.schema.get("properties", {}))
        unbekannt = ", ".join(sorted(k for k in e.instance if k not in bekannt))
        return f"unbekannte Felder: {unbekannt}", f"unknown fields: {unbekannt}"
    if v == "maxLength":
        return f"zu lang: höchstens {w} Zeichen", f"too long: at most {w} characters"
    if v == "minLength":
        if w == 1:
            return "darf nicht leer sein", "must not be empty"
        return f"zu kurz: mindestens {w} Zeichen", f"too short: at least {w} characters"
    if v in ("minimum", "maximum"):
        unter = v == "minimum"
        return (f"Wert {_kurz(e.instance)} liegt {'unter dem Minimum' if unter else 'über dem Maximum'} {w}",
                f"value {_kurz(e.instance)} is {'below the minimum' if unter else 'above the maximum'} {w}")
    if v in ("minItems", "maxItems"):
        wenig = v == "minItems"
        return (f"Liste braucht {'mindestens' if wenig else 'höchstens'} {w} Einträge",
                f"list needs {'at least' if wenig else 'at most'} {w} entries")
    if v == "minProperties":
        return "Objekt darf nicht leer sein", "object must not be empty"
    return e.message, e.message


def _schema(dokument: dict, art: str, melde: _Sammler, code: str) -> bool:
    if zu_tief(dokument):
        melde(code, "/", f"tiefer als {HOECHSTE_TIEFE} Ebenen verschachtelt")
        return False
    fehler = sorted(_validator(art).iter_errors(dokument), key=lambda e: list(map(str, e.absolute_path)))
    for e in fehler:
        de, en = _schema_satz(e)
        melde(code, _zeiger(e.absolute_path), de, en)
    try:
        fingerabdruck(dokument)
    except PaketFehler as f:
        melde(code, "/", f"keine kanonische Form nach RFC 8785: {f}")
        return False
    return not fehler


def _schluessel(wert: Any, pfad: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(wert, dict):
        for k, v in wert.items():
            yield k, f"{pfad}/{k}"
            yield from _schluessel(v, f"{pfad}/{k}")
    elif isinstance(wert, list):
        for i, v in enumerate(wert):
            yield from _schluessel(v, f"{pfad}/{i}")


def _grenzen(dokument: dict, melde: _Sammler, geschaeft: str, werkstatt: str) -> None:
    for k, pfad in _schluessel(dokument):
        if _GESCHAEFT_TEIL.search(k) or _GESCHAEFT_GANZ.match(k):
            melde(geschaeft, pfad, k)
        elif _WERKSTATT.search(k):
            melde(werkstatt, pfad, k)


def _datum(text: Any) -> date | None:
    try:
        return date.fromisoformat(text) if isinstance(text, str) else None
    except ValueError:
        return None


def _zeitpunkt(text: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(text) if isinstance(text, str) else None
    except ValueError:
        return None


def _dez(text: Any) -> Decimal | None:
    try:
        return Decimal(text) if isinstance(text, str) else None
    except ArithmeticError:
        return None


# ---------------------------------------------------------------- Teilbrief


def _merkmale(dok: dict, melde: _Sammler) -> None:
    allgemein = "generalTolerance" in dok
    for i, m in enumerate(dok.get("features", [])):
        p = f"/features/{i}"
        if m.get("kind") == "dimension":
            ob, un = _dez(m.get("upper")), _dez(m.get("lower"))
            if ob is not None and un is not None and ob < un:
                melde("RQ010", f"{p}/upper", m["upper"])
            if ob is None and un is None:
                if m.get("fitClass"):
                    melde("RQ012", f"{p}/fitClass", m["fitClass"])
                elif not allgemein:
                    melde("RQ011", p)
        if m.get("kind") == "roughness":
            hoch, tief = _dez(m.get("max")), _dez(m.get("min"))
            if hoch is not None and tief is not None and tief > hoch:
                melde("RQ013", f"{p}/min", f"{m['min']} > {m['max']}")
    for i, b in enumerate(dok.get("treatments", [])):
        for j, k in enumerate(b.get("parameters", [])):
            hoch, tief = _dez(k.get("max")), _dez(k.get("min"))
            if hoch is not None and tief is not None and tief > hoch:
                melde("RQ013", f"/treatments/{i}/parameters/{j}/min", f"{k['min']} > {k['max']}")


def _kennungen(dok: dict, melde: _Sammler) -> None:
    for liste in ("features", "treatments", "attachments"):
        gesehen: set[str] = set()
        for i, e in enumerate(dok.get(liste, [])):
            k = e.get("id")
            if k in gesehen:
                melde("RQ020", f"/{liste}/{i}/id", k)
            gesehen.add(k)


def _verweise(dok: dict, melde: _Sammler) -> dict[str, dict]:
    anhaenge = {a["id"]: a for a in dok.get("attachments", []) if isinstance(a, dict) and "id" in a}
    erwartet = {
        "/part/geometry/attachment": ("geometry", dok.get("part", {}).get("geometry", {}).get("attachment")),
        "/part/drawing/attachment": ("drawing", dok.get("part", {}).get("drawing", {}).get("attachment")),
        "/inspectionPlan/qif/attachment": (
            "inspectionPlan",
            dok.get("inspectionPlan", {}).get("qif", {}).get("attachment"),
        ),
    }
    for pfad, (rolle, kennung) in erwartet.items():
        if kennung is None:
            continue
        if kennung not in anhaenge:
            melde("RQ021", pfad, kennung)
        elif anhaenge[kennung].get("role") != rolle:
            melde("RQ023", pfad, f"{kennung!r} ({anhaenge[kennung].get('role')} ≠ {rolle})")
    merkmale = {m.get("id") for m in dok.get("features", [])}
    for i, punkt in enumerate(dok.get("inspectionPlan", {}).get("items", [])):
        if punkt.get("feature") not in merkmale:
            melde("RQ022", f"/inspectionPlan/items/{i}/feature", punkt.get("feature"))
    return anhaenge


def _anhaenge(dok: dict, paket: Paket, anhaenge: dict[str, dict], melde: _Sammler) -> None:
    for i, a in enumerate(dok.get("attachments", [])):
        p = f"/attachments/{i}"
        pfad = a.get("path", "")
        if not sicherer_pfad(pfad):
            melde("RQ033", f"{p}/path", pfad)
            continue
        daten = paket.lesen(pfad)
        if daten is None:
            melde("RQ030", f"{p}/path", pfad)
            continue
        if sha256_bytes(daten) != a.get("sha256"):
            melde("RQ031", f"{p}/sha256", pfad)
        if "size" in a and a["size"] != len(daten):
            melde("RQ032", f"{p}/size", pfad)
        if a.get("role") == "geometry":
            _step_pruefen(dok, daten, p, melde)
        elif a.get("role") == "inspectionPlan":
            try:
                kopf = qif.lesen(daten)
            except qif.QifFehler as fehler:
                melde("RQ045", p, fehler)
            else:
                if qif.hauptversion(kopf.version) != 3:
                    melde("RQ046", p, kopf.version or "?")


def _step_pruefen(dok: dict, daten: bytes, p: str, melde: _Sammler) -> None:
    try:
        kopf = step.lesen(daten)
    except step.StepFehler as fehler:
        melde("RQ040", p, fehler)
        return
    if kopf.protokoll != "AP242":
        melde("RQ041", p, kopf.protokoll or "unbekannt")
    angegeben = dok.get("part", {}).get("geometry", {}).get("unit")
    if angegeben and kopf.einheit and angegeben != kopf.einheit:
        melde("RQ042", "/part/geometry/unit", f"{angegeben} ≠ {kopf.einheit}")


def _werkstoff(dok: dict, melde: _Sammler) -> None:
    w = dok.get("material")
    if w is None:
        if dok.get("status") == "issued":
            melde("RQ051", "/material")
        return
    bezeichnung = str(w.get("designation", "")).strip()
    norm = str(w.get("standard", "")).replace(" ", "").upper()
    if not norm:
        melde("RQ052", "/material/standard")
    if norm.startswith("EN10027-2") and not re.fullmatch(r"1\.\d{4}", bezeichnung):
        melde("RQ050", "/material/designation", bezeichnung)
    if bezeichnung.casefold() in UNSCHARFE_WERKSTOFFE:
        melde("RQ053", "/material/designation", bezeichnung)


def _termine(dok: dict, melde: _Sammler) -> None:
    ausgestellt = _zeitpunkt(dok.get("issued"))
    if ausgestellt is None:
        melde("RQ060", "/issued", dok.get("issued"))
    tag = ausgestellt.date() if ausgestellt else None
    felder = [("/responseBy", dok.get("responseBy"))]
    lieferung = dok.get("delivery", {})
    felder += [("/delivery/firstDate", lieferung.get("firstDate")), ("/delivery/lastDate", lieferung.get("lastDate"))]
    werte: dict[str, date] = {}
    for pfad, text in felder:
        if text is None:
            continue
        d = _datum(text)
        if d is None:
            melde("RQ060", pfad, text)
            continue
        werte[pfad] = d
        if tag and d < tag:
            melde("RQ061", pfad, text)
    erste, letzte = werte.get("/delivery/firstDate"), werte.get("/delivery/lastDate")
    if erste and letzte and letzte < erste:
        melde("RQ062", "/delivery/lastDate")


def _vollstaendigkeit(dok: dict, melde: _Sammler) -> None:
    ausgestellt = dok.get("status") == "issued"
    if ausgestellt and not dok.get("quantities"):
        melde("RQ082", "/quantities")
    if ausgestellt and not dok.get("delivery"):
        melde("RQ083", "/delivery")
    plan = dok.get("inspectionPlan")
    for i, z in enumerate(dok.get("certificates", [])):
        if z.get("kind") in ("EMPB", "PPAP") and not plan:
            melde("RQ080", f"/certificates/{i}", z["kind"])
    if plan and plan.get("items"):
        geprueft = {p.get("feature") for p in plan["items"]}
        for i, m in enumerate(dok.get("features", [])):
            if m.get("critical") and m.get("id") not in geprueft:
                melde("RQ081", f"/features/{i}", m.get("id"))
    for i, q in enumerate(dok.get("quantities", [])):
        if q.get("unit") and q["unit"] not in GAENGIGE_EINHEITEN:
            melde("RQ092", f"/quantities/{i}/unit", q["unit"])


def unbestaetigte_sicherheit(wert: Any) -> float | None:
    """Sicherheit eines unbestätigten Werts, sonst ``None``.

    Maschinell gelesen (Agent, Zeichnung, STEP, Import) und nicht bestätigt: Sicherheit unter der Schwelle.
    Wer bestätigt, setzt »manual« oder die Sicherheit auf 1. Ein Agent ohne Angabe zählt als 0."""
    quelle = wert.get("source") if isinstance(wert, dict) else None
    if not isinstance(quelle, dict) or quelle.get("kind") == "manual":
        return None
    sicher = quelle.get("confidence")
    if sicher is None and quelle.get("kind") == "agent":
        sicher = 0.0
    if isinstance(sicher, int | float) and sicher < BESTAETIGT_AB:
        return float(sicher)
    return None


def _herkunft(dok: dict, melde: _Sammler) -> None:
    offen: list[tuple[str, float]] = []

    def gehe(wert: Any, pfad: str) -> None:
        if isinstance(wert, dict):
            sicher = unbestaetigte_sicherheit(wert)
            if sicher is not None:
                offen.append((pfad, sicher))
            for k, v in wert.items():
                if k != "source":
                    gehe(v, f"{pfad}/{k}")
        elif isinstance(wert, list):
            for i, v in enumerate(wert):
                gehe(v, f"{pfad}/{i}")

    gehe(dok, "")
    if dok.get("status") == "draft":
        melde("RQ090", "/status", len(offen))
    else:
        for pfad, sicher in offen:
            melde("RQ091", pfad or "/", f"{sicher:.2f}")


def pruefen_teilbrief(paket: Paket) -> Ergebnis:
    dok = paket.dokument
    melde = _Sammler()
    ergebnis = Ergebnis("Request", fingerabdruck=_abdruck(dok))
    schema_ok = _schema(dok, "Request", melde, "RQ001")
    if not zu_tief(dok):
        _grenzen(dok, melde, "RQ070", "RQ071")
    if schema_ok:
        _merkmale(dok, melde)
        _kennungen(dok, melde)
        anhaenge = _verweise(dok, melde)
        _anhaenge(dok, paket, anhaenge, melde)
        _werkstoff(dok, melde)
        _termine(dok, melde)
        _vollstaendigkeit(dok, melde)
        _herkunft(dok, melde)
    ergebnis.befunde = melde.befunde
    return ergebnis


# ---------------------------------------------------------------- Antwort


def _antwort_bezug(dok: dict, tb: dict, melde: _Sammler) -> None:
    bezug = dok.get("inResponseTo", {})
    if bezug.get("id") != tb.get("id"):
        melde("RS010", "/inResponseTo/id", "id")
    if bezug.get("sha256") != _abdruck(tb):
        melde("RS010", "/inResponseTo/sha256", "sha256")
    merkmale = {m.get("id") for m in tb.get("features", [])}
    for i, e in enumerate(dok.get("perFeature", [])):
        if e.get("feature") not in merkmale:
            melde("RS012", f"/perFeature/{i}/feature", e.get("feature"))
    for i, f in enumerate(dok.get("questions", [])):
        if "feature" in f and f["feature"] not in merkmale:
            melde("RS012", f"/questions/{i}/feature", f["feature"])
    abschnitt = {
        "geometry": tb.get("part", {}).get("geometry"),
        "drawing": tb.get("part", {}).get("drawing"),
        "material": tb.get("material"),
        "generalTolerance": tb.get("generalTolerance"),
        "treatment": tb.get("treatments"),
        "certificate": tb.get("certificates"),
        "inspectionPlan": tb.get("inspectionPlan"),
        "quantity": tb.get("quantities"),
        "delivery": tb.get("delivery"),
        "packaging": tb.get("packaging"),
        "marking": tb.get("marking"),
    }
    behandlungen = {b.get("id") for b in tb.get("treatments", [])}
    zeugnisse = {z.get("kind") for z in tb.get("certificates", [])}
    mengen = {str(i + 1) for i in range(len(tb.get("quantities", [])))}
    for i, e in enumerate(dok.get("perRequirement", [])):
        p = f"/perRequirement/{i}"
        art = e.get("requirement")
        if not abschnitt.get(art):
            melde("RS014", f"{p}/requirement", art)
            continue
        ref = e.get("ref")
        if ref is None:
            continue
        bekannt = {"treatment": behandlungen, "certificate": zeugnisse, "quantity": mengen}.get(art)
        if bekannt is not None and ref not in bekannt:
            melde("RS013", f"{p}/ref", f"{art} {ref!r}")
    t_aus, a_aus = _zeitpunkt(tb.get("issued")), _zeitpunkt(dok.get("issued"))
    if t_aus and a_aus and a_aus < t_aus:
        melde("RS032", "/issued")


def _antwort_logik(dok: dict, melde: _Sammler) -> None:
    einzel = [("perRequirement", e) for e in dok.get("perRequirement", [])]
    einzel += [("perFeature", e) for e in dok.get("perFeature", [])]
    gesamt = dok.get("verdict")
    hoechste = max((STRENGE[e["verdict"]] for _, e in einzel), default=0)
    if STRENGE[gesamt] < hoechste:
        melde("RS020", "/verdict", gesamt)
    elif (
        STRENGE[gesamt] > hoechste
        and gesamt != "needs_clarification"
        and not dok.get("note")
        and (gesamt != "not_feasible" or einzel)
    ):
        melde("RS021", "/verdict", gesamt)
    if gesamt == "feasible_with_changes" and not any(e["verdict"] == "feasible_with_changes" for _, e in einzel):
        melde("RS022", "/verdict")
    if (gesamt == "needs_clarification" or any(e["verdict"] == "needs_clarification" for _, e in einzel)) \
            and not dok.get("questions"):
        melde("RS023", "/questions")
    zaehler: dict[str, int] = {}
    for liste in ("perRequirement", "perFeature"):
        for i, e in enumerate(dok.get(liste, [])):
            p = f"/{liste}/{i}"
            if e["verdict"] in ("not_feasible", "feasible_with_changes") and "reason" not in e:
                melde("RS024", p, e["verdict"])
            if e["verdict"] == "feasible_with_changes" and "proposedChange" not in e:
                melde("RS025", p)
            vorschlag = e.get("proposedChange")
            if isinstance(vorschlag, dict):
                ob, un = _dez(vorschlag.get("upper")), _dez(vorschlag.get("lower"))
                if ob is not None and un is not None and ob < un:
                    melde("RS026", f"{p}/proposedChange")
            if liste == "perFeature":
                zaehler[e["feature"]] = zaehler.get(e["feature"], 0) + 1
                if zaehler[e["feature"]] == 2:
                    melde("RS027", f"{p}/feature", e["feature"])
    fragen: set[str] = set()
    for i, f in enumerate(dok.get("questions", [])):
        if f["id"] in fragen:
            melde("RS028", f"/questions/{i}/id", f["id"])
        fragen.add(f["id"])
    aus = _zeitpunkt(dok.get("issued"))
    if aus is None:
        melde("RS030", "/issued", dok.get("issued"))
    gueltig = dok.get("validUntil")
    if gueltig is not None:
        d = _datum(gueltig)
        if d is None:
            melde("RS030", "/validUntil", gueltig)
        elif aus and d < aus.date():
            melde("RS031", "/validUntil")


def pruefen_antwort(paket: Paket, teilbrief: dict | None = None) -> Ergebnis:
    dok = paket.dokument
    melde = _Sammler()
    ergebnis = Ergebnis("Response", fingerabdruck=_abdruck(dok))
    schema_ok = _schema(dok, "Response", melde, "RS001")
    if not zu_tief(dok):
        _grenzen(dok, melde, "RS070", "RS071")
    if schema_ok:
        _antwort_logik(dok, melde)
        if teilbrief is None:
            melde("RS011", "/inResponseTo")
        elif not isinstance(teilbrief, dict) or teilbrief.get("@type") != "Request" or zu_tief(teilbrief) \
                or any(True for _ in _validator("Request").iter_errors(teilbrief)):
            melde("RS015", "/inResponseTo")
        else:
            _antwort_bezug(dok, teilbrief, melde)
    ergebnis.befunde = melde.befunde
    return ergebnis


def pruefen(paket: Paket, teilbrief: dict | None = None) -> Ergebnis:
    art = paket.art
    if art == "Request":
        return pruefen_teilbrief(paket)
    if art == "Response":
        return pruefen_antwort(paket, teilbrief)
    melde = _Sammler()
    melde("RQ002", "/@type", art)
    return Ergebnis(art, melde.befunde, _abdruck(paket.dokument))
