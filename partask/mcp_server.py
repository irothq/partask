# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""MCP-Server: jeder Agent kann PartAsk-Anfragen erzeugen, prüfen, lesen und beantworten.

Start: ``partask mcp`` (stdio) oder ``partask mcp --transport streamable-http``.

Werkzeuge (alle ohne Netz, ohne Dateisystem – Dateien kommen als Base64):

* ``partask_vorlage`` – leeres, gültiges Gerüst einer Anfrage
* ``partask_aus_zeichnung`` – Entwurf aus PDF und/oder STEP
* ``partask_pruefen`` – Prüfung mit Befunden
* ``partask_zusammenfassen`` – Anfrage als kurze Textzeilen für ein Sprachmodell
* ``partask_bewerten`` – Eigenprüfung der Anfrage: Rückfragen-Antwort oder die Liste der offenen Punkte
* ``antwort_erstellen`` – Antwort einer Werkstatt mit richtigem Bezug (Kennung + Fingerabdruck)
* ``antwort_pruefen`` – Prüfung einer Antwort, auf Wunsch gegen ihre Anfrage

Es gibt bewusst kein Werkzeug für Preis, Bestellung oder Werkstattsuche (SPEC § 1).
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import uuid
from datetime import datetime
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import modell, paket, schema_bauen
from .erzeugen import erzeugen_aus_bytes
from .machbarkeit import BewertungsFehler, bewerten
from .pruefen import pruefen
from .viewer import merkmal_text

HOECHSTE_ANHANG = 20 * 1024 * 1024

ANLEITUNG = (
    "PartAsk ist ein offenes Format, um ein Fertigungsteil anzufragen (Request) und die Machbarkeit zu "
    "beantworten (Response). Preis, Angebot und Bestellung gehören nicht hinein – die Prüfung weist solche "
    "Schlüssel ab. Erzeugte Anfragen sind Entwürfe: Werte mit Sicherheit unter 0,9 muss ein Mensch bestätigen."
)


class WerkzeugFehler(ToolError):
    """Erwarteter Fehler: der Agent bekommt den Satz zu lesen, der Server loggt ohne Stacktrace."""


_SPRACHKUERZEL = re.compile(r"[a-z]{2}(-[A-Z]{2})?")


def _dokumentsprache(sprache: str) -> str:
    if not _SPRACHKUERZEL.fullmatch(sprache):
        raise WerkzeugFehler(f"sprache: {sprache!r} ist kein Sprachkürzel wie »de« oder »pt-BR«")
    return sprache


def _anzeigesprache(sprache: str) -> str:
    if sprache not in modell.SPRACHEN:
        raise WerkzeugFehler(f"sprache: {sprache!r} wird nicht unterstützt ({', '.join(modell.SPRACHEN)})")
    return sprache


def _bytes(wert: str, name: str) -> bytes:
    try:
        # Zeilenumbrüche und Leerzeichen gehören nicht zum Inhalt (MIME-Base64, `base64` auf Linux).
        daten = base64.b64decode("".join(wert.split()), validate=True)
    except (binascii.Error, ValueError) as fehler:
        raise WerkzeugFehler(f"{name}: kein gültiges Base64") from fehler
    if len(daten) > HOECHSTE_ANHANG:
        raise WerkzeugFehler(f"{name}: größer als {HOECHSTE_ANHANG} Byte")
    return daten


def _anhaenge(anhaenge: dict[str, str] | None) -> dict[str, bytes]:
    return {pfad: _bytes(inhalt, pfad) for pfad, inhalt in (anhaenge or {}).items()}


def _schema_oder_fehler(teilbrief: Any) -> None:
    """Zusammenfassen und Antworten setzen einen Teilbrief voraus, der dem Schema entspricht."""
    e = pruefen(paket.aus_dokument(teilbrief if isinstance(teilbrief, dict) else {}))
    schema = [b for b in e.befunde if b.code in ("RQ001", "RQ002")]
    if schema:
        erste = "; ".join(f"{b.pfad}: {b.de}" for b in schema[:3])
        raise WerkzeugFehler(f"Anfrage entspricht nicht dem Schema ({len(schema)} Befunde, erst partask_pruefen): "
                             f"{erste}")


def vorlage(sprache: str = "de") -> dict[str, Any]:
    return {
        "@context": modell.KONTEXT_URL,
        "@type": "Request",
        "specVersion": modell.SPEC_VERSION,
        "id": f"urn:uuid:{uuid.uuid4()}",
        "issued": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "draft",
        "language": sprache,
        "part": {"designation": "?"},
        "quantities": [{"quantity": "1", "unit": "C62"}],
    }


def zusammenfassen(dok: dict[str, Any], sprache: str = "de") -> str:
    b = modell.beschriftung
    teil = dok.get("part", {})
    zeilen = [f"{b('Request', sprache)} {dok.get('id', '')} ({b(dok.get('status', ''), sprache)})"]
    zeichnung = teil.get("drawing", {})
    zeilen.append(
        f"{b('part', sprache)}: {teil.get('designation', '?')} · {b('partNumber', sprache)} "
        f"{teil.get('partNumber', '–')} · {b('drawing', sprache)} {zeichnung.get('number', '–')} "
        f"{zeichnung.get('revision', '')}".rstrip()
    )
    if w := dok.get("material"):
        zeilen.append(
            f"{b('material', sprache)}: {w.get('designation')} {w.get('condition', '')} "
            f"({w.get('standard', '–')})".replace("  ", " ")
        )
    if g := dok.get("generalTolerance"):
        zeilen.append(f"{b('generalTolerance', sprache)}: {g['standard']} {g.get('designation', '')}".rstrip())
    for m in dok.get("features", []):
        kritisch = f" [{b('critical', sprache)}]" if m.get("critical") else ""
        zeilen.append(f"- {m['id']}: {merkmal_text(m)}{kritisch}")
    for t in dok.get("treatments", []):
        zeilen.append(f"- {t['id']}: {t['designation']}")
    for q in dok.get("quantities", []):
        zeilen.append(f"{b('quantity', sprache)}: {q['quantity']} {q.get('unit', 'C62')}")
    if d := dok.get("delivery"):
        zeilen.append(f"{b('delivery', sprache)}: {d.get('firstDate', '–')} … {d.get('lastDate', '')}".rstrip(" …"))
    if z := dok.get("certificates"):
        zeilen.append(f"{b('certificates', sprache)}: " + ", ".join(c["kind"] for c in z))
    if dok.get("responseBy"):
        zeilen.append(f"{b('responseBy', sprache)}: {dok['responseBy']}")
    return "\n".join(zeilen)


def antwort_bauen(
    teilbrief: dict[str, Any],
    verdict: str,
    responder: dict[str, Any],
    per_requirement: list[dict[str, Any]] | None = None,
    per_feature: list[dict[str, Any]] | None = None,
    questions: list[dict[str, Any]] | None = None,
    valid_until: str | None = None,
    note: str | None = None,
    sprache: str = "de",
) -> dict[str, Any]:
    antwort: dict[str, Any] = {
        "@context": modell.KONTEXT_URL,
        "@type": "Response",
        "specVersion": modell.SPEC_VERSION,
        "id": f"urn:uuid:{uuid.uuid4()}",
        "issued": datetime.now().astimezone().isoformat(timespec="seconds"),
        "language": sprache,
        "inResponseTo": {"id": teilbrief.get("id"), "sha256": paket.fingerabdruck(teilbrief)},
        "responder": responder,
        "verdict": verdict,
        "nonBinding": True,
    }
    for schluessel, wert in (("perRequirement", per_requirement), ("perFeature", per_feature),
                             ("questions", questions), ("validUntil", valid_until), ("note", note)):
        if wert:
            antwort[schluessel] = wert
    return antwort


def server() -> MCPServer:
    s = MCPServer("partask", instructions=ANLEITUNG, version="0.1.0")

    @s.tool(description="Leeres, gültiges Gerüst einer Anfrage (Entwurf) zum Ausfüllen.")
    def partask_vorlage(sprache: str = "de") -> dict[str, Any]:
        return vorlage(_dokumentsprache(sprache))

    @s.tool(description="Entwurf einer Anfrage aus einer technischen Zeichnung (PDF, Base64) und/oder STEP (Base64). "
                        "Jeder Wert trägt Herkunft und Sicherheit; nichts wird ergänzt.")
    def partask_aus_zeichnung(
        pdf_base64: str | None = None,
        pdf_name: str = "zeichnung.pdf",
        step_base64: str | None = None,
        step_name: str = "teil.stp",
        sprache: str = "de",
    ) -> dict[str, Any]:
        if not pdf_base64 and not step_base64:
            raise WerkzeugFehler("pdf_base64 oder step_base64 angeben")
        entwurf = erzeugen_aus_bytes(
            zeichnung=(pdf_name, _bytes(pdf_base64, pdf_name)) if pdf_base64 else None,
            step_datei=(step_name, _bytes(step_base64, step_name)) if step_base64 else None,
            sprache=_dokumentsprache(sprache),
        )
        ergebnis = pruefen(paket.aus_dokument(entwurf.dokument, entwurf.anhaenge))
        return {"teilbrief": entwurf.dokument, "hinweise": entwurf.hinweise, "pruefung": ergebnis.als_dict()}

    @s.tool(description="Anfrage oder Antwort prüfen. Anhänge optional als {Pfad: Base64}; "
                        "für eine Antwort optional unter »teilbrief« die Anfrage, auf die sie sich bezieht.")
    def partask_pruefen(
        dokument: dict[str, Any],
        anhaenge: dict[str, str] | None = None,
        teilbrief: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return pruefen(paket.aus_dokument(dokument, _anhaenge(anhaenge)), teilbrief).als_dict()

    @s.tool(description="Anfrage als kurze Textzeilen (de/en/es) – zum Lesen für ein Sprachmodell.")
    def partask_zusammenfassen(dokument: dict[str, Any], sprache: str = "de") -> str:
        _anzeigesprache(sprache)
        _schema_oder_fehler(dokument)
        return zusammenfassen(dokument, sprache)

    @s.tool(description="Anfrage (Parameter »teilbrief«) auf das prüfen, was sich aus ihr allein ergibt: unbestätigte "
                        "Werte, fehlende Toleranz, Maß größer als das Modell, fehlender Werkstoff oder Menge, Termin "
                        "vor der Antwort, Erstmusterbericht ohne Prüfplan. Ergebnis: eine Antwort mit Rückfragen oder, "
                        "wenn nichts zu beanstanden ist, keine Antwort und die Liste der noch nicht bewerteten Punkte "
                        "(»offen«). Nie ein »machbar« ohne Urteil der Werkstatt, nie ein Urteil über Maschinen.")
    def partask_bewerten(teilbrief: dict[str, Any], antwortender: dict[str, Any],
                         sprache: str | None = None) -> dict[str, Any]:
        if sprache is not None:
            _anzeigesprache(sprache)
        try:
            b = bewerten(teilbrief, antwortender, sprache=sprache)
        except BewertungsFehler as fehler:
            raise WerkzeugFehler(str(fehler)) from fehler
        return {"antwort": b.antwort, "offen": b.offen,
                "urteile": [{"target": u.ziel, "verdict": u.urteil, "reason": u.grund} for u in b.urteile]}

    @s.tool(description="Antwort einer Werkstatt auf eine Anfrage (Parameter »teilbrief«) bauen und prüfen. "
                        "verdict: feasible | feasible_with_changes | not_feasible | needs_clarification. "
                        "Ohne Preis, immer unverbindlich.")
    def antwort_erstellen(
        teilbrief: dict[str, Any],
        verdict: str,
        responder: dict[str, Any],
        per_requirement: list[dict[str, Any]] | None = None,
        per_feature: list[dict[str, Any]] | None = None,
        questions: list[dict[str, Any]] | None = None,
        valid_until: str | None = None,
        note: str | None = None,
        sprache: str = "de",
    ) -> dict[str, Any]:
        _dokumentsprache(sprache)
        _schema_oder_fehler(teilbrief)
        antwort = antwort_bauen(teilbrief, verdict, responder, per_requirement, per_feature, questions,
                                valid_until, note, sprache)
        ergebnis = pruefen(paket.aus_dokument(antwort), teilbrief)
        return {"antwort": antwort, "pruefung": ergebnis.als_dict()}

    @s.tool(description="Antwort prüfen, auf Wunsch gegen ihre Anfrage (Kennung, Fingerabdruck, Merkmale).")
    def antwort_pruefen(antwort: dict[str, Any], teilbrief: dict[str, Any] | None = None) -> dict[str, Any]:
        return pruefen(paket.aus_dokument(antwort), teilbrief).als_dict()

    dateien = schema_bauen.dateien()
    v = modell.SPEC_VERSION

    @s.resource("partask://schema/request", mime_type="application/schema+json",
                description="JSON Schema der Anfrage (Request)")
    def schema_teilbrief() -> str:
        return dateien[f"request-v{v}.schema.json"]

    @s.resource("partask://schema/response", mime_type="application/schema+json",
                description="JSON Schema der Antwort")
    def schema_antwort() -> str:
        return dateien[f"response-v{v}.schema.json"]

    @s.resource("partask://context", mime_type="application/ld+json", description="JSON-LD-Kontext")
    def kontext() -> str:
        return dateien[f"context-v{v}.jsonld"]

    @s.resource("partask://gruende", mime_type="application/json",
                description="Grundcodes der Antwort (geschlossene Liste) mit Bedeutung de/en/es")
    def gruende() -> str:
        return json.dumps({code: modell.GRUND_TEXT[code] for code in modell.GRUENDE}, ensure_ascii=False)

    return s
