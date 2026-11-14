# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Erzeugt den Referenzteil von ``docs/SPEC.md`` aus ``modell``, ``pruefen`` und ``paket``.

Der Fließtext der Spezifikation ist von Hand geschrieben; alles, was sich aus dem Code ergibt
(Felder, Wertelisten, Grundcodes, Regeln, Grenzwerte), steht zwischen den Markierungen und wird
hier erzeugt. ``test_spec_aktuell`` schlägt fehl, wenn die eingecheckte Datei veraltet ist.

Aufruf: ``python -m partask.spec_bauen`` schreibt den Block in ``docs/SPEC.md``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import modell, paket, pruefen

SPEC = Path(__file__).resolve().parent.parent / "docs" / "SPEC.md"
ANFANG = "<!-- ERZEUGT: ANFANG (python -m partask.spec_bauen) -->"
ENDE = "<!-- ERZEUGT: ENDE -->"

_MUSTER = [
    (modell.DEZIMAL, "decimal string"),
    (modell.POSITIV, "positive decimal string"),
    (modell.DATUM, "date `YYYY-MM-DD`"),
    (modell.ZEITPUNKT, "date-time with offset (RFC 3339)"),
    (modell.KENNUNG, "id `[A-Za-z0-9_.-]{1,40}`"),
    (modell.URN_UUID, "`urn:uuid:` + lowercase UUID"),
    (modell.SHA256, "SHA-256, 64 lowercase hex"),
    (modell.SPRACHE, "language tag `ll` or `ll-CC`"),
    (modell.LAND, "country `CC` (ISO 3166-1 alpha-2)"),
    (modell.EMAIL, "e-mail address"),
]
_LISTEN = [
    (modell.GRUENDE, "reason code (§ B.3)"),
    (modell.GDT_MERKMALE, "GD&T characteristic (§ B.4)"),
    (modell.ZEUGNISSE, "certificate kind (§ B.4)"),
    (modell.ANFORDERUNGEN, "requirement (§ B.4)"),
]
_DEFS = {"#/$defs/source": "source object (§ B.2)", "#/$defs/organization": "organization object (§ B.2)"}


def _typ(s: dict[str, Any]) -> str:
    if "$ref" in s:
        return _DEFS[s["$ref"]]
    if "const" in s:
        return f"constant `{str(s['const']).lower() if isinstance(s['const'], bool) else s['const']}`"
    if "enum" in s:
        for liste, name in _LISTEN:
            if s["enum"] == liste:
                return name
        return "one of " + ", ".join(f"`{w}`" for w in s["enum"])
    if "anyOf" in s and "type" not in s:
        return "context IRI, array or object"
    for vorlage, name in _MUSTER:
        if s == vorlage:
            return name
    t = s.get("type")
    if t == "string":
        if "pattern" in s:
            return f"text matching `{s['pattern']}`"
        if "maxLength" in s:
            return f"text, {s.get('minLength', 0)}–{s['maxLength']} characters"
        return "text"
    if t in ("integer", "number"):
        grenzen = []
        if "minimum" in s:
            grenzen.append(f"≥ {s['minimum']}")
        if "maximum" in s:
            grenzen.append(f"≤ {s['maximum']}")
        return ("integer" if t == "integer" else "number") + (" " + ", ".join(grenzen) if grenzen else "")
    if t == "boolean":
        return "boolean"
    if t == "array":
        anzahl = []
        if "minItems" in s:
            anzahl.append(f"≥ {s['minItems']}")
        if "maxItems" in s:
            anzahl.append(f"≤ {s['maxItems']}")
        innen = s["items"]
        element = "objects" if innen.get("type") == "object" else _typ(innen)
        return f"list of {element}" + (f" ({', '.join(anzahl)} items)" if anzahl else "")
    if t == "object":
        return "object" if "properties" in s else "object (free, see § 8)"
    raise ValueError(f"unbekannte Schemaform: {s}")


def _zeilen(s: dict[str, Any], pfad: str, zeilen: list[tuple[str, str, str, str]]) -> None:
    pflicht = set(s.get("required", []))
    for name, wert in s.get("properties", {}).items():
        p = f"{pfad}.{name}" if pfad else name
        label = modell.BESCHRIFTUNG.get(name, {}).get("en", "")
        zeilen.append((p, _typ(wert), "yes" if name in pflicht else "", label))
        if wert.get("type") == "object" and "properties" in wert:
            _zeilen(wert, p, zeilen)
        elif wert.get("type") == "array" and wert["items"].get("type") == "object":
            _zeilen(wert["items"], p + "[]", zeilen)


def _tabelle(s: dict[str, Any], pfad: str = "") -> str:
    zeilen: list[tuple[str, str, str, str]] = []
    _zeilen(s, pfad, zeilen)
    aus = ["| Field | Type | Required | Label (en) |", "|---|---|---|---|"]
    aus += [f"| `{p}` | {t.replace('|', '\\|')} | {r} | {lab} |" for p, t, r, lab in zeilen]
    return "\n".join(aus)


def _regeln(vorsilbe: str) -> str:
    aus = ["| Code | Level | Meaning (en) |", "|---|---|---|"]
    stufe = pruefen.STUFE_TEXT["en"]
    for code, (s, _de, en) in pruefen.MELDUNGEN.items():
        if code.startswith(vorsilbe):
            text = en.replace("{x!r}", "…").replace("{x}", "…").replace("|", "\\|")
            aus.append(f"| {code} | {stufe[s]} | {text} |")
    return "\n".join(aus)


def block() -> str:
    t = modell.schema_teilbrief()
    a = modell.schema_antwort()
    mb = 1024 * 1024
    teile = [
        ANFANG,
        "",
        f"## Annex B — Reference (generated from the reference implementation, format {modell.SPEC_VERSION})",
        "",
        "### B.1 Request fields",
        "",
        _tabelle(t),
        "",
        "### B.1a Response fields",
        "",
        _tabelle(a),
        "",
        "### B.2 Shared objects",
        "",
        "**source**",
        "",
        _tabelle(modell.HERKUNFT),
        "",
        "**organization**",
        "",
        _tabelle(modell.ORGANISATION),
        "",
        "### B.3 Reason codes",
        "",
        "| Code | Meaning (en) | Bedeutung (de) |",
        "|---|---|---|",
        *[f"| `{c}` | {modell.GRUND_TEXT[c]['en']} | {modell.GRUND_TEXT[c]['de']} |" for c in modell.GRUENDE],
        "",
        "### B.4 Value lists",
        "",
        "- Verdicts, from mildest to strictest: "
        + " < ".join(f"`{u}`" for u in sorted(pruefen.STRENGE, key=pruefen.STRENGE.__getitem__)),
        "- GD&T characteristics: " + ", ".join(f"`{w}`" for w in modell.GDT_MERKMALE),
        "- Certificate kinds: " + ", ".join(f"`{w}`" for w in modell.ZEUGNISSE),
        "- Requirements (Response `perRequirement.requirement`): " + ", ".join(f"`{w}`" for w in modell.ANFORDERUNGEN),
        "- Common UN/ECE Rec. 20 quantity units (others give RQ092): "
        + ", ".join(f"`{w}`" for w in sorted(pruefen.GAENGIGE_EINHEITEN)),
        "",
        "### B.5 Rules of the Request",
        "",
        _regeln("RQ"),
        "",
        "### B.6 Rules of the Response",
        "",
        _regeln("RS"),
        "",
        "### B.7 Limits and thresholds",
        "",
        f"- Confirmed from confidence ≥ {pruefen.BESTAETIGT_AB} (§ 6); a value with source `agent` and no "
        "confidence counts as 0.",
        f"- One file at most {paket.HOECHSTE_DATEI // mb} MiB; a container at most "
        f"{paket.HOECHSTE_SUMME // mb} MiB unpacked and {paket.HOECHSTE_EINTRAEGE} entries.",
        f"- Integers at most ±{paket.GROESSTE_GANZZAHL} (I-JSON); nesting of objects and lists at most "
        f"{paket.HOECHSTE_TIEFE} levels.",
        "- Keys refused as commercial (RQ070/RS070), case-insensitive: containing "
        f"`{pruefen._GESCHAEFT_TEIL.pattern}`, or equal to `{pruefen._GESCHAEFT_GANZ.pattern}`.",
        f"- Keys refused as shop profile (RQ071/RS071), case-insensitive: containing `{pruefen._WERKSTATT.pattern}`.",
        "",
        ENDE,
    ]
    return "\n".join(teile) + "\n"


def einsetzen(text: str) -> str:
    vorne, rest = text.split(ANFANG, 1)
    _, hinten = rest.split(ENDE + "\n", 1)
    return vorne + block() + hinten


def schreiben(datei: Path = SPEC) -> Path:
    datei.write_text(einsetzen(datei.read_text(encoding="utf-8")), encoding="utf-8")
    return datei


if __name__ == "__main__":
    print(schreiben())
