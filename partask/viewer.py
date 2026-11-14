# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""HTML-Ansicht eines Teilbriefs, auf Wunsch mit der Antwort daneben.

Eine Datei, ohne Netz: keine Schrift, kein Skript, kein Bild von außen. Sprache de/en/es.
Die Ansicht trägt keine Marke – sie wird von Einkauf und Werkstatt unter eigenem Namen
weitergegeben (Hausregel 20).

Jeder Wert aus dem Dokument geht durch ``html.escape``; das Dokument ist fremde Eingabe.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any

from . import modell
from .paket import Paket, sha256_bytes, zu_tief
from .pruefen import FEHLER, HINWEIS, WARNUNG, Ergebnis, pruefen

GDT_ZEICHEN = {
    "straightness": "⏤",
    "flatness": "⏥",
    "roundness": "○",
    "cylindricity": "⌭",
    "lineProfile": "⌒",
    "surfaceProfile": "⌓",
    "parallelism": "∥",
    "perpendicularity": "⟂",
    "angularity": "∠",
    "position": "⌖",
    "concentricity": "◎",
    "coaxiality": "◎",
    "symmetry": "⌯",
    "circularRunout": "↗",
    "totalRunout": "⌰",
}

TEXTE = {
    "titel_antwort": {"de": "Antwort der Werkstatt", "en": "Shop response", "es": "Respuesta del taller"},
    "pruefung": {"de": "Prüfung", "en": "Validation", "es": "Validación"},
    "gueltig": {"de": "gültig", "en": "valid", "es": "válido"},
    "ungueltig": {"de": "ungültig", "en": "invalid", "es": "no válido"},
    "keine_befunde": {"de": "keine Befunde", "en": "no findings", "es": "sin observaciones"},
    "wert": {"de": "Wert", "en": "Value", "es": "Valor"},
    "geprueft": {"de": "Prüfsumme stimmt", "en": "checksum matches", "es": "suma correcta"},
    "falsch": {"de": "Prüfsumme falsch", "en": "checksum wrong", "es": "suma incorrecta"},
    "fehlt": {"de": "liegt nicht bei", "en": "not present", "es": "no adjunto"},
    "unverbindlich": {
        "de": "Unverbindliche Auskunft zur Machbarkeit. Preis und Bestellung sind nicht Teil des Formats.",
        "en": "Non-binding feasibility statement. Price and order are not part of the format.",
        "es": "Información no vinculante sobre factibilidad. Precio y pedido no forman parte del formato.",
    },
    "fuss": {"de": "PartAsk-Format", "en": "PartAsk format", "es": "Formato PartAsk"},
    "roh": {"de": "Das Dokument entspricht nicht dem Schema. Es wird deshalb ungeordnet gezeigt.",
            "en": "The document does not match the schema. It is therefore shown as is.",
            "es": "El documento no cumple el esquema. Por eso se muestra tal cual."},
}

STUFE_KLASSE = {FEHLER: "rot", WARNUNG: "gelb", HINWEIS: "grau"}
URTEIL_KLASSE = {
    "feasible": "gruen",
    "feasible_with_changes": "gelb",
    "needs_clarification": "blau",
    "not_feasible": "rot",
}

CSS = """
:root{--grund:#fff;--text:#1b1d21;--leise:#5d6470;--linie:#d9dce1;--feld:#f5f6f8;
--gruen:#1f7a3f;--gelb:#8a5a00;--rot:#b3261e;--blau:#1d5fa8;--grau:#5d6470}
@media (prefers-color-scheme:dark){:root{--grund:#15171a;--text:#e8eaed;--leise:#a3a9b3;--linie:#33373d;
--feld:#1e2125;--gruen:#5cc285;--gelb:#e0b252;--rot:#f08a82;--blau:#7fb2f0;--grau:#a3a9b3}}
*{box-sizing:border-box}body{margin:0;background:var(--grund);color:var(--text);
font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding:24px 16px 48px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px;border-bottom:1px solid var(--linie);
padding-bottom:4px}.leise{color:var(--leise)}.kopf{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:baseline}
.marke{display:inline-block;padding:2px 8px;border-radius:999px;font-size:13px;border:1px solid currentColor}
.gruen{color:var(--gruen)}.gelb{color:var(--gelb)}.rot{color:var(--rot)}.blau{color:var(--blau)}
.grau{color:var(--grau)}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;vertical-align:top;padding:6px 8px;border-bottom:1px solid var(--linie)}
th{color:var(--leise);font-weight:600;white-space:nowrap}dl{display:grid;grid-template-columns:max-content 1fr;
gap:4px 16px;margin:0}dt{color:var(--leise)}dd{margin:0}.raster{display:grid;gap:0 32px;
grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}.tabelle{overflow-x:auto}
.urteil{padding:12px 16px;border:1px solid currentColor;border-radius:8px;margin:16px 0;font-weight:600}
code{font:13px ui-monospace,SFMono-Regular,Menlo,monospace;word-break:break-all}
pre{font:12px ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap;overflow-wrap:anywhere;
background:var(--feld);border:1px solid var(--linie);border-radius:6px;padding:10px;max-height:70vh;overflow:auto}
.befund{margin:2px 0}footer{margin-top:40px;font-size:12px;color:var(--leise)}
@media print{body{font-size:12px}main{max-width:none}}
"""


def _b(schluessel: str, sprache: str) -> str:
    return escape(modell.beschriftung(schluessel, sprache))


def _t(schluessel: str, sprache: str) -> str:
    return escape(TEXTE[schluessel].get(sprache) or TEXTE[schluessel]["de"])


def _vorzeichen(wert: str) -> str:
    if wert.startswith("-"):
        return "−" + wert[1:]
    return "0" if wert in ("0", "0.0") else "+" + wert


def merkmal_text(m: dict[str, Any]) -> str:
    """Ein Merkmal so, wie es auf einer Zeichnung stünde (ohne HTML)."""
    art = m.get("kind")
    einheit = m.get("unit", "")
    if art == "dimension":
        text = ("Ø" if m.get("diameter") else "") + m["nominal"]
        if "upper" in m:
            text += f" {_vorzeichen(m['upper'])}/{_vorzeichen(m['lower'])}"
        if m.get("fitClass"):
            text += f" ({m['fitClass']})"
        return f"{text} {einheit}".strip()
    if art == "thread":
        return m["designation"] + (f" × {m['length']}" if m.get("length") else "")
    if art == "geometric":
        zeichen = GDT_ZEICHEN.get(m["characteristic"], m["characteristic"])
        bezuege = "".join(f" | {b}" for b in m.get("datums", []))
        zusatz = " " + " ".join(m["modifiers"]) if m.get("modifiers") else ""
        return f"{zeichen} {m['tolerance']}{zusatz}{bezuege}"
    if art == "roughness":
        text = f"{m['parameter']} ≤ {m['max']}"
        if m.get("min"):
            text = f"{m['min']} ≤ " + text
        return f"{text} {einheit or 'µm'}".strip()
    return str(m.get("description", ""))


def _herkunft(quelle: dict | None, sprache: str) -> str:
    if not quelle:
        return ""
    teile = [quelle.get("kind", "")]
    if "page" in quelle:
        teile.append(f"{modell.beschriftung('page', sprache)} {quelle['page']}")
    if "confidence" in quelle:
        teile.append(f"{quelle['confidence']:.0%}")
    return escape(" · ".join(str(t) for t in teile))


def _urteil(urteil: str | None, sprache: str) -> str:
    if not urteil:
        return ""
    return f'<span class="marke {URTEIL_KLASSE.get(urteil, "grau")}">{_b(urteil, sprache)}</span>'


def _dl(eintraege: list[tuple[str, Any]], sprache: str) -> str:
    zeilen = [f"<dt>{_b(k, sprache)}</dt><dd>{escape(str(v))}</dd>" for k, v in eintraege if v not in (None, "")]
    return "<dl>" + "".join(zeilen) + "</dl>" if zeilen else ""


def _ja_nein(wert: Any) -> str | None:
    if wert is None:
        return None
    return "✓" if wert else "–"


def _befunde(ergebnis: Ergebnis, sprache: str) -> str:
    zustand = _t("gueltig", sprache) if ergebnis.gueltig else _t("ungueltig", sprache)
    klasse = "gruen" if ergebnis.gueltig else "rot"
    zeilen = [f'<p><span class="marke {klasse}">{zustand}</span></p>']
    if not ergebnis.befunde:
        zeilen.append(f'<p class="leise">{_t("keine_befunde", sprache)}</p>')
    for b in ergebnis.befunde:
        satz = b.de if sprache == "de" else b.en
        marke = f"{escape(b.stufe_text(sprache))} {escape(b.code)}"
        zeilen.append(
            f'<p class="befund"><span class="{STUFE_KLASSE[b.stufe]}">{marke}</span> '
            f"<code>{escape(b.pfad)}</code> {escape(satz)}</p>"
        )
    return "".join(zeilen)


def _anforderungen(antwort: dict | None) -> dict[tuple[str, str | None], dict]:
    if not antwort:
        return {}
    return {(e["requirement"], e.get("ref")): e for e in antwort.get("perRequirement", [])}


def _grund(code: str, sprache: str) -> str:
    text = modell.GRUND_TEXT.get(code, {}).get(sprache, "")
    return f"<code>{escape(code)}</code>" + (f" ({escape(text)})" if text else "")


def _anforderung_zelle(anf: dict, art: str, ref: str | None, sprache: str) -> str:
    e = anf.get((art, ref)) or (anf.get((art, None)) if ref is not None else None)
    if not e:
        return ""
    teile = [_urteil(e["verdict"], sprache)]
    if e.get("reason"):
        teile.append(_grund(e["reason"], sprache))
    for k in ("proposedChange", "note"):
        if e.get(k):
            teile.append(escape(e[k]))
    return " ".join(teile)


def _abschnitt_urteil(anf: dict, art: str, sprache: str) -> str:
    zelle = _anforderung_zelle(anf, art, None, sprache)
    return f'<p>{_b("verdict", sprache)}: {zelle}</p>' if zelle else ""


def _merkmale(tb: dict, antwort: dict | None, sprache: str) -> str:
    merkmale = tb.get("features", [])
    if not merkmale:
        return ""
    je_merkmal = {e["feature"]: e for e in (antwort or {}).get("perFeature", [])}
    kopf = ["id", "balloon", "kind", None, "critical", "source"]
    zellen = "".join(f"<th>{_b(k, sprache) if k else _t('wert', sprache)}</th>" for k in kopf)
    if antwort:
        zellen += f"<th>{_b('verdict', sprache)}</th>"
    zeilen = [f"<tr>{zellen}</tr>"]
    for m in merkmale:
        z = [
            f"<td><code>{escape(m['id'])}</code></td>",
            f"<td>{escape(m.get('balloon', ''))}</td>",
            f"<td>{_b(m['kind'], sprache)}</td>",
            f"<td>{escape(merkmal_text(m))}</td>",
            f"<td>{'✓' if m.get('critical') else ''}</td>",
            f'<td class="leise">{_herkunft(m.get("source"), sprache)}</td>',
        ]
        if antwort:
            e = je_merkmal.get(m["id"])
            inhalt = ""
            if e:
                inhalt = _urteil(e["verdict"], sprache)
                if e.get("reason"):
                    inhalt += " " + _grund(e["reason"], sprache)
                vorschlag = e.get("proposedChange")
                if isinstance(vorschlag, dict):
                    if "upper" in vorschlag:
                        inhalt += f" {_vorzeichen(vorschlag['upper'])}/{_vorzeichen(vorschlag['lower'])}"
                    if vorschlag.get("text"):
                        inhalt += f" {escape(vorschlag['text'])}"
            z.append(f"<td>{inhalt}</td>")
        zeilen.append("<tr>" + "".join(z) + "</tr>")
    return f'<h2>{_b("features", sprache)}</h2><div class="tabelle"><table>{"".join(zeilen)}</table></div>'


def _tabelle(titel: str, kopf: list[str], zeilen: list[list[str]], sprache: str) -> str:
    if not zeilen:
        return ""
    k = "".join(f"<th>{_b(s, sprache)}</th>" for s in kopf)
    rumpf = "".join("<tr>" + "".join(f"<td>{z}</td>" for z in zeile) + "</tr>" for zeile in zeilen)
    return f'<h2>{_b(titel, sprache)}</h2><div class="tabelle"><table><tr>{k}</tr>{rumpf}</table></div>'


def _anhang_zustand(paket: Paket, a: dict, sprache: str) -> str:
    daten = paket.lesen(a.get("path", ""))
    if daten is None:
        return f'<span class="grau">{_t("fehlt", sprache)}</span>'
    if sha256_bytes(daten) == a.get("sha256"):
        return f'<span class="gruen">✓ {_t("geprueft", sprache)}</span>'
    return f'<span class="rot">✗ {_t("falsch", sprache)}</span>'


def seite(teilbrief: Paket, antwort: Paket | None = None, sprache: str = "de") -> str:
    if sprache not in modell.SPRACHEN:
        raise ValueError(f"Sprache {sprache!r} wird nicht unterstützt ({', '.join(modell.SPRACHEN)})")
    tb = teilbrief.dokument
    aw = antwort.dokument if antwort else None
    pruef_tb = pruefen(teilbrief)
    pruef_aw = pruefen(antwort, tb) if antwort else None
    if not _schema_ok(pruef_tb, "Request"):
        return _roh(teilbrief, antwort, pruef_tb, pruef_aw, sprache)
    if pruef_aw and not _schema_ok(pruef_aw, "Response"):
        # Teilbrief geordnet, die Antwort darunter ungeordnet.
        return _seite_geordnet(teilbrief, None, pruef_tb, None, sprache).replace(
            "</main>", _roh_abschnitt(aw, pruef_aw, "Response", sprache) + "</main>")
    return _seite_geordnet(teilbrief, antwort, pruef_tb, pruef_aw, sprache)


def _schema_ok(ergebnis: Ergebnis, art: str) -> bool:
    return ergebnis.art == art and not {"RQ001", "RQ002", "RS001"} & set(ergebnis.codes())


def _roh_abschnitt(dok: Any, ergebnis: Ergebnis, art: str, sprache: str) -> str:
    text = "…" if zu_tief(dok) else json.dumps(dok, ensure_ascii=False, indent=2, default=repr)
    return (f'<h2>{_t("pruefung", sprache)}: {_b(art, sprache)}</h2>{_befunde(ergebnis, sprache)}'
            f'<p class="leise">{_t("roh", sprache)}</p><pre>{escape(text)}</pre>')


def _roh(teilbrief: Paket, antwort: Paket | None, pruef_tb: Ergebnis, pruef_aw: Ergebnis | None, sprache: str) -> str:
    teile = [f"<header><h1>{_b('Request', sprache)}</h1></header>",
             _roh_abschnitt(teilbrief.dokument, pruef_tb, "Request", sprache)]
    if antwort and pruef_aw:
        teile.append(_roh_abschnitt(antwort.dokument, pruef_aw, "Response", sprache))
    return _rahmen(_b("Request", sprache), teile, sprache)


def _rahmen(titel: str, teile: list[str], sprache: str) -> str:
    return (
        f'<!doctype html><html lang="{escape(sprache)}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(titel)}</title><style>{CSS}</style></head>"
        f"<body><main>{''.join(teile)}</main></body></html>\n"
    )


def _seite_geordnet(teilbrief: Paket, antwort: Paket | None, pruef_tb: Ergebnis, pruef_aw: Ergebnis | None,
                    sprache: str) -> str:
    tb = teilbrief.dokument
    aw = antwort.dokument if antwort else None
    anf = _anforderungen(aw)
    teil = tb.get("part", {})
    zeichnung = teil.get("drawing", {})
    titel = teil.get("designation", "")
    teile: list[str] = []

    status = tb.get("status")
    marke = f' <span class="marke gelb">{_b("draft", sprache)}</span>' if status == "draft" else ""
    teile.append(
        f'<header><p class="leise">{_b("Request", sprache)} · {_b("specVersion", sprache)} '
        f"{escape(str(tb.get('specVersion', '')))}</p><h1>{escape(titel)}{marke}</h1>"
        f'<div class="kopf leise"><span>{_b("partNumber", sprache)}: {escape(teil.get("partNumber", "–"))}</span>'
        f'<span>{_b("drawing", sprache)}: {escape(zeichnung.get("number", "–"))} '
        f'{escape(zeichnung.get("revision", ""))}</span>'
        f'<span>{_b("issued", sprache)}: {escape(str(tb.get("issued", "")))}</span>'
        f'<span>{_b("responseBy", sprache)}: {escape(str(tb.get("responseBy", "–")))}</span></div></header>'
    )
    if aw:
        klasse = URTEIL_KLASSE.get(aw.get("verdict"), "grau")
        verantwortlich = escape(aw.get("responder", {}).get("organization", ""))
        teile.append(
            f'<div class="urteil {klasse}">{_t("titel_antwort", sprache)} ({verantwortlich}): '
            f"{_b(aw.get('verdict', ''), sprache)}"
            f'<br><span class="leise" style="font-weight:400">{_t("unverbindlich", sprache)}'
            f"{' · ' + _b('validUntil', sprache) + ' ' + escape(aw['validUntil']) if aw.get('validUntil') else ''}"
            "</span></div>"
        )

    werkstoff = tb.get("material", {})
    allgemein = tb.get("generalTolerance", {})
    geometrie = teil.get("geometry", {})
    huelle = geometrie.get("boundingBox")
    links = [
        f'<h2>{_b("requester", sprache)}</h2>'
        + _dl([(k, tb.get("requester", {}).get(k)) for k in ("organization", "email", "country", "reference")],
              sprache),
        f'<h2>{_b("material", sprache)}</h2>'
        + _dl(
            [
                ("designation", werkstoff.get("designation")),
                ("standard", werkstoff.get("standard")),
                ("condition", werkstoff.get("condition")),
                ("form", werkstoff.get("form")),
                ("alternativesAllowed", _ja_nein(werkstoff.get("alternativesAllowed"))),
                ("source", _herkunft(werkstoff.get("source"), sprache) or None),
            ],
            sprache,
        )
        + _abschnitt_urteil(anf, "material", sprache),
    ]
    rechts = [
        f'<h2>{_b("geometry", sprache)}</h2>'
        + _dl(
            [
                ("attachment", geometrie.get("attachment")),
                ("unit", geometrie.get("unit")),
                ("boundingBox", f"{huelle['x']} × {huelle['y']} × {huelle['z']}" if huelle else None),
                ("approximate", _ja_nein(geometrie.get("approximate"))),
            ],
            sprache,
        )
        + _abschnitt_urteil(anf, "geometry", sprache),
        f'<h2>{_b("generalTolerance", sprache)}</h2>'
        + _dl([("standard", allgemein.get("standard")), ("designation", allgemein.get("designation"))], sprache)
        + _abschnitt_urteil(anf, "generalTolerance", sprache),
    ]
    teile.append(f'<div class="raster"><section>{"".join(links)}</section><section>{"".join(rechts)}</section></div>')
    teile.append(_merkmale(tb, aw, sprache))

    mit_urteil = ["verdict"] if aw else []
    teile.append(
        _tabelle(
            "treatments",
            ["id", "kind", "designation", "standard", "parameters", *mit_urteil],
            [
                [
                    f"<code>{escape(b['id'])}</code>",
                    _b(b["kind"], sprache),
                    escape(b["designation"]),
                    escape(b.get("standard", "")),
                    escape(", ".join(
                        f"{p['name']} {p.get('min', '')}–{p.get('max', '')} {p.get('unit', '')}".strip()
                        for p in b.get("parameters", [])
                    )),
                    *([_anforderung_zelle(anf, "treatment", b["id"], sprache)] if aw else []),
                ]
                for b in tb.get("treatments", [])
            ],
            sprache,
        )
    )
    teile.append(
        _tabelle(
            "quantities",
            ["quantity", "unit", "lots", "callOff", *mit_urteil],
            [
                [
                    escape(q["quantity"]),
                    escape(q.get("unit", "C62")),
                    escape(str(q.get("lots", ""))),
                    _ja_nein(q.get("callOff")) or "",
                    *([_anforderung_zelle(anf, "quantity", str(i + 1), sprache)] if aw else []),
                ]
                for i, q in enumerate(tb.get("quantities", []))
            ],
            sprache,
        )
    )
    lieferung = tb.get("delivery")
    if lieferung:
        teile.append(
            f'<h2>{_b("delivery", sprache)}</h2>'
            + _dl([(k, lieferung.get(k)) for k in ("firstDate", "lastDate", "note")], sprache)
            + _abschnitt_urteil(anf, "delivery", sprache)
        )
    teile.append(
        _tabelle(
            "certificates",
            ["kind", "scope", "standard", "level", *mit_urteil],
            [
                [
                    escape(z["kind"]),
                    _b(z["scope"], sprache) if z.get("scope") else "",
                    escape(z.get("standard", "")),
                    escape(str(z.get("level", ""))),
                    *([_anforderung_zelle(anf, "certificate", z["kind"], sprache)] if aw else []),
                ]
                for z in tb.get("certificates", [])
            ],
            sprache,
        )
    )
    plan = tb.get("inspectionPlan")
    if plan:
        kopf = f'<h2>{_b("inspectionPlan", sprache)}</h2>' + _dl(
            [("qif", plan.get("qif", {}).get("attachment")), ("resultsFormat", plan.get("resultsFormat"))], sprache
        ) + _abschnitt_urteil(anf, "inspectionPlan", sprache)
        punkte = _tabelle(
            "items",
            ["feature", "method", "instrumentClass", "sampling", "frequency"],
            [[escape(p.get(k, "")) for k in ("feature", "method", "instrumentClass", "sampling", "frequency")]
             for p in plan.get("items", [])],
            sprache,
        ).replace("<h2>", "<h3>").replace("</h2>", "</h3>")
        teile.append(kopf + punkte)
    for abschnitt in ("packaging", "marking"):
        if tb.get(abschnitt):
            teile.append(
                f"<h2>{_b(abschnitt, sprache)}</h2><p>{escape(tb[abschnitt]['description'])}</p>"
                + _abschnitt_urteil(anf, abschnitt, sprache)
            )
    teile.append(
        _tabelle(
            "attachments",
            ["id", "role", "path", "sha256", "size", "status"],
            [
                [
                    f"<code>{escape(a['id'])}</code>",
                    _b(a["role"], sprache),
                    escape(a["path"]),
                    f"<code>{escape(a['sha256'][:16])}…</code>",
                    escape(str(a.get("size", ""))),
                    _anhang_zustand(teilbrief, a, sprache),
                ]
                for a in tb.get("attachments", [])
            ],
            sprache,
        )
    )
    if aw and aw.get("questions"):
        teile.append(
            f'<h2>{_b("questions", sprache)}</h2><ul>'
            + "".join(
                f"<li><code>{escape(f['id'])}</code> {escape(f['text'])}"
                + (f" <span class='leise'>({escape(f['feature'])})</span>" if f.get("feature") else "")
                + "</li>"
                for f in aw["questions"]
            )
            + "</ul>"
        )
    pruefung = f'<h2>{_t("pruefung", sprache)}: {_b("Request", sprache)}</h2>' + _befunde(pruef_tb, sprache)
    if pruef_aw:
        pruefung += f'<h2>{_t("pruefung", sprache)}: {_b("Response", sprache)}</h2>' + _befunde(pruef_aw, sprache)
    teile.append(pruefung)
    teile.append(
        f"<footer>{_t('fuss', sprache)} {escape(modell.SPEC_VERSION)} · {_b('sha256', sprache)} "
        f"<code>{escape(pruef_tb.fingerabdruck or '')}</code></footer>"
    )
    return _rahmen(f"{titel} – {_b('Request', sprache)}", teile, sprache)
