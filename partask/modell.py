# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Die eine Quelle des Formats PartAsk: Anfrage (Request) und Antwort (Response), Version 0.1.

Aus diesem Modul entstehen drei Dinge, nie von Hand:

* das JSON Schema (2020-12) je Dokumentart – ``schema_teilbrief()``, ``schema_antwort()``,
* der JSON-LD-Kontext – ``kontext()``: jeder Schlüssel bekommt eine IRI im Vokabular,
* die Beschriftungen de/en/es für den Viewer – ``BESCHRIFTUNG``.

``python -m partask.schema_bauen`` schreibt die Dateien nach ``partask/schema/``; ein Test
prüft, dass die eingecheckten Dateien dem Modell entsprechen.

Grenzen des Formats (SPEC § 1): kein Preis, keine Bestellung, kein Profil der Werkstatt
(was sie kann, welche Maschinen, welche Kapazität). Diese Schlüssel sind nicht nur nicht
vorgesehen, die Prüfung weist sie aktiv ab (``pruefen.VERBOTENE_SCHLUESSEL``).

Dezimalzahlen sind Zeichenketten (``"-0.021"``), damit kein Leser über Gleitkomma rundet.
"""

from __future__ import annotations

import copy
from typing import Any

SPEC_VERSION = "0.1"
# Vorläufige Kennung: unter dieser Adresse wird noch nichts ausgeliefert (SPEC § 2).
VOKABULAR = "https://irot.com/partask/v0.1/vocab#"
KONTEXT_URL = "https://irot.com/partask/v0.1/context.jsonld"

# Sprachen der Beschriftungen (Viewer, Zusammenfassung); die Sprache eines Dokuments darf jedes Kürzel sein.
SPRACHEN = ("de", "en", "es")

DEZIMAL = {"type": "string", "pattern": r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$"}
POSITIV = {"type": "string", "pattern": r"^(0\.[0-9]*[1-9][0-9]*|[1-9][0-9]*(\.[0-9]+)?)$"}
DATUM = {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"}
ZEITPUNKT = {
    "type": "string",
    "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]+)?)?(Z|[+-][0-9]{2}:[0-9]{2})$",
}
KENNUNG = {"type": "string", "pattern": r"^[A-Za-z0-9_.-]{1,40}$"}
URN_UUID = {"type": "string", "pattern": r"^urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"}
SHA256 = {"type": "string", "pattern": r"^[0-9a-f]{64}$"}
TEXT = {"type": "string", "minLength": 1, "maxLength": 2000}
KURZTEXT = {"type": "string", "minLength": 1, "maxLength": 200}
SPRACHE = {"type": "string", "pattern": r"^[a-z]{2}(-[A-Z]{2})?$"}
LAND = {"type": "string", "pattern": r"^[A-Z]{2}$"}
EMAIL = {"type": "string", "pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$", "maxLength": 254}

URTEILE = ["feasible", "feasible_with_changes", "not_feasible", "needs_clarification"]

GRUENDE = [
    "TOLERANCE_NOT_ACHIEVABLE",
    "SURFACE_NOT_ACHIEVABLE",
    "GEOMETRY_NOT_MANUFACTURABLE",
    "SIZE_OUT_OF_RANGE",
    "MATERIAL_NOT_AVAILABLE",
    "MATERIAL_ALTERNATIVE_PROPOSED",
    "TREATMENT_NOT_OFFERED",
    "CERTIFICATE_NOT_OFFERED",
    "INSPECTION_METHOD_NOT_AVAILABLE",
    "QUANTITY_BELOW_MINIMUM",
    "QUANTITY_ABOVE_MAXIMUM",
    "DATE_NOT_ACHIEVABLE",
    "DRAWING_INCONSISTENT",
    "INFORMATION_MISSING",
    "CLARIFICATION_NEEDED",
    "OTHER",
]

# Bedeutung jedes Grundcodes – für Viewer, MCP-Ressource und SPEC.md. Ein Test verlangt alle drei Sprachen.
GRUND_TEXT: dict[str, dict[str, str]] = {
    "TOLERANCE_NOT_ACHIEVABLE": {
        "de": "Toleranz mit dem verfügbaren Verfahren nicht sicher erreichbar",
        "en": "tolerance cannot be held reliably with the available process",
        "es": "la tolerancia no se puede mantener con el proceso disponible"},
    "SURFACE_NOT_ACHIEVABLE": {
        "de": "geforderte Oberfläche (Rauheit) nicht erreichbar",
        "en": "required surface finish (roughness) cannot be achieved",
        "es": "no se alcanza el acabado superficial (rugosidad) pedido"},
    "GEOMETRY_NOT_MANUFACTURABLE": {
        "de": "Form so nicht fertigbar (Zugänglichkeit, Hinterschnitt, Wandstärke …)",
        "en": "shape cannot be made as drawn (access, undercut, wall thickness …)",
        "es": "la forma no se puede fabricar así (acceso, destalonado, espesor …)"},
    "SIZE_OUT_OF_RANGE": {
        "de": "Teil zu groß oder zu klein für die Werkstatt",
        "en": "part too large or too small for the shop",
        "es": "pieza demasiado grande o pequeña para el taller"},
    "MATERIAL_NOT_AVAILABLE": {
        "de": "Werkstoff nicht beschaffbar oder nicht bearbeitbar",
        "en": "material cannot be sourced or machined",
        "es": "el material no se consigue o no se puede mecanizar"},
    "MATERIAL_ALTERNATIVE_PROPOSED": {
        "de": "anderer Werkstoff vorgeschlagen",
        "en": "an alternative material is proposed",
        "es": "se propone otro material"},
    "TREATMENT_NOT_OFFERED": {
        "de": "Behandlung wird nicht angeboten",
        "en": "treatment is not offered",
        "es": "el tratamiento no se ofrece"},
    "CERTIFICATE_NOT_OFFERED": {
        "de": "Zeugnis oder Nachweis wird nicht ausgestellt",
        "en": "certificate or evidence is not issued",
        "es": "no se emite el certificado o la prueba"},
    "INSPECTION_METHOD_NOT_AVAILABLE": {
        "de": "verlangte Prüfung nicht möglich (Prüfmittel, Verfahren)",
        "en": "requested inspection not possible (instrument, method)",
        "es": "la inspección pedida no es posible (instrumento, método)"},
    "QUANTITY_BELOW_MINIMUM": {
        "de": "Menge unter der kleinsten sinnvollen Losgröße",
        "en": "quantity below the smallest sensible lot",
        "es": "cantidad por debajo del lote mínimo razonable"},
    "QUANTITY_ABOVE_MAXIMUM": {
        "de": "Menge über dem, was die Werkstatt liefern kann",
        "en": "quantity above what the shop can deliver",
        "es": "cantidad superior a lo que el taller puede entregar"},
    "DATE_NOT_ACHIEVABLE": {
        "de": "Termin nicht haltbar",
        "en": "delivery date cannot be met",
        "es": "no se puede cumplir el plazo"},
    "DRAWING_INCONSISTENT": {
        "de": "Zeichnung, Modell oder Angaben widersprechen sich",
        "en": "drawing, model or data contradict each other",
        "es": "plano, modelo o datos se contradicen"},
    "INFORMATION_MISSING": {
        "de": "Angabe fehlt, ohne sie ist keine Aussage möglich",
        "en": "information is missing; no statement is possible without it",
        "es": "falta un dato; sin él no se puede responder"},
    "CLARIFICATION_NEEDED": {
        "de": "Angabe ist mehrdeutig, Rückfrage nötig",
        "en": "information is ambiguous; a question is needed",
        "es": "el dato es ambiguo; hace falta preguntar"},
    "OTHER": {
        "de": "anderer Grund, im Hinweis erklärt",
        "en": "other reason, explained in the note",
        "es": "otro motivo, explicado en la nota"},
}

GDT_MERKMALE = [
    "straightness",
    "flatness",
    "roundness",
    "cylindricity",
    "lineProfile",
    "surfaceProfile",
    "parallelism",
    "perpendicularity",
    "angularity",
    "position",
    "concentricity",
    "coaxiality",
    "symmetry",
    "circularRunout",
    "totalRunout",
]

ZEUGNISSE = [
    "EN10204-2.1",
    "EN10204-2.2",
    "EN10204-3.1",
    "EN10204-3.2",
    "RoHS",
    "REACH",
    "conflictMinerals",
    "origin",
    "EMPB",
    "PPAP",
    "other",
]

ANFORDERUNGEN = [
    "geometry",
    "drawing",
    "material",
    "generalTolerance",
    "treatment",
    "certificate",
    "inspectionPlan",
    "quantity",
    "delivery",
    "packaging",
    "marking",
]


def _objekt(eigenschaften: dict[str, Any], pflicht: list[str] | None = None, **mehr: Any) -> dict[str, Any]:
    o: dict[str, Any] = {"type": "object", "properties": eigenschaften, "additionalProperties": False}
    if pflicht:
        o["required"] = pflicht
    o.update(mehr)
    return o


def _liste(element: dict[str, Any], **mehr: Any) -> dict[str, Any]:
    return {"type": "array", "items": element, **mehr}


HERKUNFT = _objekt(
    {
        "kind": {"enum": ["pmi", "drawing", "step", "manual", "agent", "import"]},
        "page": {"type": "integer", "minimum": 1},
        "bbox": _liste({"type": "number"}, minItems=4, maxItems=4),
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "text": {"type": "string", "maxLength": 500},
    },
    ["kind"],
)

ORGANISATION = _objekt(
    {
        "organization": KURZTEXT,
        "email": EMAIL,
        "country": LAND,
        "reference": KURZTEXT,
    },
    ["organization"],
)

_MERKMAL_GEMEINSAM: dict[str, Any] = {
    "id": KENNUNG,
    "kind": {"enum": ["dimension", "thread", "geometric", "roughness", "other"]},
    "critical": {"type": "boolean"},
    "balloon": KURZTEXT,
    "note": TEXT,
    "source": {"$ref": "#/$defs/source"},
}

MERKMAL = {
    "type": "object",
    "required": ["id", "kind"],
    "properties": {
        **_MERKMAL_GEMEINSAM,
        "nominal": DEZIMAL,
        "unit": {"enum": ["mm", "in", "deg", "µm"]},
        "upper": DEZIMAL,
        "lower": DEZIMAL,
        "fitClass": {"type": "string", "pattern": r"^[A-Za-z]{1,2}[0-9]{1,2}$"},
        "diameter": {"type": "boolean"},
        "designation": KURZTEXT,
        "length": POSITIV,
        "characteristic": {"enum": GDT_MERKMALE},
        "tolerance": POSITIV,
        "datums": _liste({"type": "string", "pattern": r"^[A-Z]{1,2}$"}),
        "modifiers": _liste({"type": "string", "maxLength": 20}),
        "parameter": {"type": "string", "pattern": r"^R[a-z]{1,3}$"},
        "max": POSITIV,
        "min": DEZIMAL,
        "description": TEXT,
    },
    "additionalProperties": False,
    "allOf": [
        {
            "if": {"properties": {"kind": {"const": "dimension"}}},
            "then": {
                "required": ["nominal"],
                "dependentRequired": {"upper": ["lower"], "lower": ["upper"]},
                "not": {"anyOf": [{"required": k} for k in (["characteristic"], ["parameter"])]},
            },
        },
        {"if": {"properties": {"kind": {"const": "thread"}}}, "then": {"required": ["designation"]}},
        {
            "if": {"properties": {"kind": {"const": "geometric"}}},
            "then": {"required": ["characteristic", "tolerance"]},
        },
        {"if": {"properties": {"kind": {"const": "roughness"}}}, "then": {"required": ["parameter", "max"]}},
        {"if": {"properties": {"kind": {"const": "other"}}}, "then": {"required": ["description"]}},
    ],
}

BEHANDLUNG = _objekt(
    {
        "id": KENNUNG,
        "kind": {"enum": ["heat", "coating", "surface", "cleaning", "other"]},
        "designation": KURZTEXT,
        "standard": KURZTEXT,
        "parameters": _liste(
            _objekt(
                {"name": KURZTEXT, "min": DEZIMAL, "max": DEZIMAL, "unit": KURZTEXT},
                ["name"],
                anyOf=[{"required": ["min"]}, {"required": ["max"]}],
            )
        ),
        "order": {"type": "integer", "minimum": 1},
        "note": TEXT,
        "source": {"$ref": "#/$defs/source"},
    },
    ["id", "kind", "designation"],
)

ANHANG = _objekt(
    {
        "id": KENNUNG,
        "role": {"enum": ["geometry", "drawing", "inspectionPlan", "specification", "other"]},
        # Sicherheit des Pfads prüft die Regel RQ033 (paket.sicherer_pfad), nicht das Schema.
        "path": {"type": "string", "minLength": 1, "maxLength": 200},
        "mediaType": KURZTEXT,
        "sha256": SHA256,
        "size": {"type": "integer", "minimum": 0},
        "note": TEXT,
    },
    ["id", "role", "path", "sha256"],
)

_ERWEITERUNGEN = {"type": "object"}


def _defs() -> dict[str, Any]:
    return {"source": HERKUNFT, "organization": ORGANISATION}


def schema_teilbrief() -> dict[str, Any]:
    eigenschaften: dict[str, Any] = {
        "@context": {"anyOf": [{"const": KONTEXT_URL}, {"type": "array"}, {"type": "object"}]},
        "@type": {"const": "Request"},
        "specVersion": {"const": SPEC_VERSION},
        "id": URN_UUID,
        "issued": ZEITPUNKT,
        "status": {"enum": ["draft", "issued"]},
        "language": SPRACHE,
        "responseBy": DATUM,
        "requester": {"$ref": "#/$defs/organization"},
        "part": _objekt(
            {
                "designation": KURZTEXT,
                "partNumber": KURZTEXT,
                # Auf vielen Zeichnungen steht nur Teilenummer und Index; dann gibt es keine eigene Nummer.
                "drawing": _objekt(
                    {"number": KURZTEXT, "revision": KURZTEXT, "attachment": KENNUNG},
                    minProperties=1,
                ),
                "geometry": _objekt(
                    {
                        "attachment": KENNUNG,
                        "unit": {"enum": ["mm", "in"]},
                        "boundingBox": _objekt({"x": POSITIV, "y": POSITIV, "z": POSITIV}, ["x", "y", "z"]),
                        "approximate": {"type": "boolean"},
                    },
                    ["attachment"],
                ),
                "source": {"$ref": "#/$defs/source"},
            },
            ["designation"],
        ),
        "material": _objekt(
            {
                "standard": KURZTEXT,
                "designation": KURZTEXT,
                "condition": KURZTEXT,
                "form": KURZTEXT,
                "alternativesAllowed": {"type": "boolean"},
                "note": TEXT,
                "source": {"$ref": "#/$defs/source"},
            },
            ["designation"],
        ),
        "generalTolerance": _objekt(
            {"standard": KURZTEXT, "designation": KURZTEXT, "source": {"$ref": "#/$defs/source"}},
            ["standard"],
        ),
        "features": _liste(MERKMAL),
        "treatments": _liste(BEHANDLUNG),
        "quantities": _liste(
            _objekt(
                {
                    "quantity": POSITIV,
                    "unit": {"type": "string", "pattern": r"^[A-Z0-9]{2,3}$"},
                    "lots": {"type": "integer", "minimum": 1},
                    "callOff": {"type": "boolean"},
                    "note": TEXT,
                },
                ["quantity"],
            ),
            minItems=1,
        ),
        "delivery": _objekt({"firstDate": DATUM, "lastDate": DATUM, "note": TEXT}),
        "certificates": _liste(
            _objekt(
                {
                    "kind": {"enum": ZEUGNISSE},
                    "scope": {"enum": ["material", "part", "treatment"]},
                    "standard": KURZTEXT,
                    "level": {"type": "integer", "minimum": 0, "maximum": 5},
                    "note": TEXT,
                },
                ["kind"],
            )
        ),
        "inspectionPlan": _objekt(
            {
                "qif": _objekt({"attachment": KENNUNG}, ["attachment"]),
                "items": _liste(
                    _objekt(
                        {
                            "feature": KENNUNG,
                            "method": KURZTEXT,
                            "instrumentClass": KURZTEXT,
                            "sampling": KURZTEXT,
                            "frequency": KURZTEXT,
                            "note": TEXT,
                        },
                        ["feature"],
                    )
                ),
                "resultsFormat": {"enum": ["QIF", "PDF", "CSV", "other"]},
            },
            anyOf=[{"required": ["qif"]}, {"required": ["items"]}],
        ),
        "packaging": _objekt({"description": TEXT}, ["description"]),
        "marking": _objekt({"description": TEXT}, ["description"]),
        "attachments": _liste(ANHANG),
        "extensions": _ERWEITERUNGEN,
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://irot.com/partask/v{SPEC_VERSION}/request.schema.json",
        "title": "PartAsk Request",
        "description": "Request for a manufactured part: geometry (STEP AP242), material, tolerances, "
        "treatments, quantity, delivery, certificates, inspection plan (QIF). No price and no order.",
        "type": "object",
        "required": ["@context", "@type", "specVersion", "id", "issued", "status", "part"],
        "properties": eigenschaften,
        "additionalProperties": False,
        "$defs": _defs(),
    }


def schema_antwort() -> dict[str, Any]:
    urteil = {"enum": URTEILE}
    grund = {"enum": GRUENDE}
    eigenschaften: dict[str, Any] = {
        "@context": {"anyOf": [{"const": KONTEXT_URL}, {"type": "array"}, {"type": "object"}]},
        "@type": {"const": "Response"},
        "specVersion": {"const": SPEC_VERSION},
        "id": URN_UUID,
        "issued": ZEITPUNKT,
        "language": SPRACHE,
        "inResponseTo": _objekt({"id": URN_UUID, "sha256": SHA256}, ["id", "sha256"]),
        "responder": {"$ref": "#/$defs/organization"},
        "verdict": urteil,
        "perRequirement": _liste(
            _objekt(
                {
                    "requirement": {"enum": ANFORDERUNGEN},
                    "ref": KURZTEXT,
                    "verdict": urteil,
                    "reason": grund,
                    "proposedChange": TEXT,
                    "note": TEXT,
                },
                ["requirement", "verdict"],
            )
        ),
        "perFeature": _liste(
            _objekt(
                {
                    "feature": KENNUNG,
                    "verdict": urteil,
                    "reason": grund,
                    "proposedChange": _objekt(
                        {"upper": DEZIMAL, "lower": DEZIMAL, "text": TEXT},
                        dependentRequired={"upper": ["lower"], "lower": ["upper"]},
                        minProperties=1,
                    ),
                    "note": TEXT,
                },
                ["feature", "verdict"],
            )
        ),
        "questions": _liste(
            _objekt(
                {"id": KENNUNG, "text": TEXT, "feature": KENNUNG, "requirement": {"enum": ANFORDERUNGEN}},
                ["id", "text"],
            )
        ),
        "validUntil": DATUM,
        "nonBinding": {"const": True},
        "note": TEXT,
        "extensions": _ERWEITERUNGEN,
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://irot.com/partask/v{SPEC_VERSION}/response.schema.json",
        "title": "PartAsk Response",
        "description": "A shop's response to a PartAsk request: feasible / feasible with changes / not "
        "feasible / needs clarification, per requirement and per feature, with reason code. Non-binding, no price.",
        "type": "object",
        "required": ["@context", "@type", "specVersion", "id", "issued", "inResponseTo", "responder", "verdict",
                     "nonBinding"],
        "properties": eigenschaften,
        "additionalProperties": False,
        "$defs": {"organization": ORGANISATION},
    }


def _schluessel(schema: Any, sammlung: set[str]) -> None:
    """Alle Eigenschaftsnamen eines Schemas, rekursiv, ohne JSON-LD-Schlüsselwörter."""
    if isinstance(schema, dict):
        for name, wert in schema.get("properties", {}).items():
            if not name.startswith("@"):
                sammlung.add(name)
            _schluessel(wert, sammlung)
        for wort in ("items", "then", "if", "not"):
            if wort in schema:
                _schluessel(schema[wort], sammlung)
        for wort in ("allOf", "anyOf", "oneOf"):
            for teil in schema.get(wort, []):
                _schluessel(teil, sammlung)
        for teil in schema.get("$defs", {}).values():
            _schluessel(teil, sammlung)


# Schlüssel, deren Wert eine Referenz auf eine Kennung im selben Dokument ist.
VERWEISE = {"attachment", "feature"}
# Schlüssel mit Datumswert (für den Kontext typisiert).
DATUMSFELDER = {"responseBy", "firstDate", "lastDate", "validUntil"}


def kontext() -> dict[str, Any]:
    namen: set[str] = set()
    _schluessel(schema_teilbrief(), namen)
    _schluessel(schema_antwort(), namen)
    eintraege: dict[str, Any] = {
        "@version": 1.1,
        "pa": VOKABULAR,
        "xsd": "http://www.w3.org/2001/XMLSchema#",
        "Request": "pa:Request",
        "Response": "pa:Response",
        "id": "@id",
        "extensions": {"@id": "pa:extensions", "@type": "@json"},
    }
    for name in sorted(namen - {"id", "extensions"}):
        if name in DATUMSFELDER:
            eintraege[name] = {"@id": f"pa:{name}", "@type": "xsd:date"}
        elif name == "issued":
            eintraege[name] = {"@id": "pa:issued", "@type": "xsd:dateTime"}
        else:
            eintraege[name] = f"pa:{name}"
    return {"@context": eintraege}


# Beschriftungen für den Viewer. Fehlt ein Schlüssel hier, zeigt der Viewer den Schlüssel selbst;
# ein Test verlangt für jeden Schlüssel des Schemas alle drei Sprachen.
BESCHRIFTUNG: dict[str, dict[str, str]] = {
    "Request": {"de": "Teileanfrage", "en": "Part request", "es": "Petición de pieza"},
    "Response": {"de": "Antwort", "en": "Response", "es": "Respuesta"},
    "specVersion": {"de": "Formatversion", "en": "Format version", "es": "Versión del formato"},
    "issued": {"de": "Ausgestellt", "en": "Issued", "es": "Emitido"},
    "status": {"de": "Status", "en": "Status", "es": "Estado"},
    "language": {"de": "Sprache", "en": "Language", "es": "Idioma"},
    "responseBy": {"de": "Antwort erbeten bis", "en": "Response requested by", "es": "Respuesta antes de"},
    "requester": {"de": "Anfragender", "en": "Requester", "es": "Solicitante"},
    "responder": {"de": "Antwortender", "en": "Responder", "es": "Responde"},
    "organization": {"de": "Organisation", "en": "Organization", "es": "Organización"},
    "email": {"de": "E-Mail", "en": "Email", "es": "Correo"},
    "country": {"de": "Land", "en": "Country", "es": "País"},
    "reference": {"de": "Referenz", "en": "Reference", "es": "Referencia"},
    "part": {"de": "Teil", "en": "Part", "es": "Pieza"},
    "designation": {"de": "Bezeichnung", "en": "Designation", "es": "Designación"},
    "partNumber": {"de": "Teilenummer", "en": "Part number", "es": "Número de pieza"},
    "drawing": {"de": "Zeichnung", "en": "Drawing", "es": "Plano"},
    "number": {"de": "Nummer", "en": "Number", "es": "Número"},
    "revision": {"de": "Index", "en": "Revision", "es": "Revisión"},
    "attachment": {"de": "Anhang", "en": "Attachment", "es": "Adjunto"},
    "geometry": {"de": "Geometrie", "en": "Geometry", "es": "Geometría"},
    "unit": {"de": "Einheit", "en": "Unit", "es": "Unidad"},
    "boundingBox": {"de": "Hüllquader", "en": "Bounding box", "es": "Caja envolvente"},
    "approximate": {"de": "ungefähr", "en": "approximate", "es": "aproximado"},
    "x": {"de": "x", "en": "x", "es": "x"},
    "y": {"de": "y", "en": "y", "es": "y"},
    "z": {"de": "z", "en": "z", "es": "z"},
    "source": {"de": "Herkunft", "en": "Source", "es": "Origen"},
    "kind": {"de": "Art", "en": "Kind", "es": "Tipo"},
    "page": {"de": "Seite", "en": "Page", "es": "Página"},
    "bbox": {"de": "Bereich", "en": "Region", "es": "Zona"},
    "confidence": {"de": "Sicherheit", "en": "Confidence", "es": "Confianza"},
    "text": {"de": "Text", "en": "Text", "es": "Texto"},
    "material": {"de": "Werkstoff", "en": "Material", "es": "Material"},
    "standard": {"de": "Norm", "en": "Standard", "es": "Norma"},
    "condition": {"de": "Zustand", "en": "Condition", "es": "Estado"},
    "form": {"de": "Halbzeug", "en": "Stock form", "es": "Forma de suministro"},
    "alternativesAllowed": {"de": "Alternativen erlaubt", "en": "Alternatives allowed",
                            "es": "Se admiten alternativas"},
    "note": {"de": "Hinweis", "en": "Note", "es": "Nota"},
    "generalTolerance": {"de": "Allgemeintoleranz", "en": "General tolerance", "es": "Tolerancia general"},
    "features": {"de": "Merkmale", "en": "Features", "es": "Características"},
    "id": {"de": "Kennung", "en": "ID", "es": "Identificador"},
    "critical": {"de": "kritisch", "en": "critical", "es": "crítica"},
    "balloon": {"de": "Prüfnummer", "en": "Balloon", "es": "Globo"},
    "nominal": {"de": "Nennmaß", "en": "Nominal", "es": "Nominal"},
    "upper": {"de": "oberes Abmaß", "en": "Upper deviation", "es": "Desviación superior"},
    "lower": {"de": "unteres Abmaß", "en": "Lower deviation", "es": "Desviación inferior"},
    "fitClass": {"de": "Toleranzklasse", "en": "Tolerance class", "es": "Clase de tolerancia"},
    "diameter": {"de": "Durchmesser", "en": "Diameter", "es": "Diámetro"},
    "length": {"de": "Länge", "en": "Length", "es": "Longitud"},
    "characteristic": {"de": "Eigenschaft", "en": "Characteristic", "es": "Característica"},
    "tolerance": {"de": "Toleranz", "en": "Tolerance", "es": "Tolerancia"},
    "datums": {"de": "Bezüge", "en": "Datums", "es": "Referencias"},
    "modifiers": {"de": "Modifikatoren", "en": "Modifiers", "es": "Modificadores"},
    "parameter": {"de": "Kenngröße", "en": "Parameter", "es": "Parámetro"},
    "max": {"de": "Höchstwert", "en": "Maximum", "es": "Máximo"},
    "min": {"de": "Mindestwert", "en": "Minimum", "es": "Mínimo"},
    "description": {"de": "Beschreibung", "en": "Description", "es": "Descripción"},
    "treatments": {"de": "Behandlungen", "en": "Treatments", "es": "Tratamientos"},
    "parameters": {"de": "Kenngrößen", "en": "Parameters", "es": "Parámetros"},
    "name": {"de": "Name", "en": "Name", "es": "Nombre"},
    "order": {"de": "Reihenfolge", "en": "Order", "es": "Orden"},
    "quantities": {"de": "Mengen", "en": "Quantities", "es": "Cantidades"},
    "quantity": {"de": "Menge", "en": "Quantity", "es": "Cantidad"},
    "lots": {"de": "Lose", "en": "Lots", "es": "Lotes"},
    "callOff": {"de": "Abruf", "en": "Call-off", "es": "Entregas parciales"},
    "delivery": {"de": "Termin", "en": "Delivery", "es": "Plazo"},
    "firstDate": {"de": "erste Lieferung", "en": "First delivery", "es": "Primera entrega"},
    "lastDate": {"de": "letzte Lieferung", "en": "Last delivery", "es": "Última entrega"},
    "certificates": {"de": "Zeugnisse", "en": "Certificates", "es": "Certificados"},
    "scope": {"de": "Gilt für", "en": "Scope", "es": "Ámbito"},
    "level": {"de": "Stufe", "en": "Level", "es": "Nivel"},
    "inspectionPlan": {"de": "Prüfplan", "en": "Inspection plan", "es": "Plan de inspección"},
    "qif": {"de": "QIF", "en": "QIF", "es": "QIF"},
    "items": {"de": "Prüfpunkte", "en": "Items", "es": "Puntos"},
    "feature": {"de": "Merkmal", "en": "Feature", "es": "Característica"},
    "method": {"de": "Prüfmethode", "en": "Method", "es": "Método"},
    "instrumentClass": {"de": "Prüfmittel", "en": "Instrument", "es": "Instrumento"},
    "sampling": {"de": "Stichprobe", "en": "Sampling", "es": "Muestreo"},
    "frequency": {"de": "Häufigkeit", "en": "Frequency", "es": "Frecuencia"},
    "resultsFormat": {"de": "Ergebnisformat", "en": "Results format", "es": "Formato de resultados"},
    "packaging": {"de": "Verpackung", "en": "Packaging", "es": "Embalaje"},
    "marking": {"de": "Kennzeichnung", "en": "Marking", "es": "Marcado"},
    "attachments": {"de": "Anhänge", "en": "Attachments", "es": "Adjuntos"},
    "role": {"de": "Rolle", "en": "Role", "es": "Función"},
    "path": {"de": "Pfad", "en": "Path", "es": "Ruta"},
    "mediaType": {"de": "Medientyp", "en": "Media type", "es": "Tipo"},
    "sha256": {"de": "SHA-256", "en": "SHA-256", "es": "SHA-256"},
    "size": {"de": "Größe", "en": "Size", "es": "Tamaño"},
    "extensions": {"de": "Erweiterungen", "en": "Extensions", "es": "Extensiones"},
    "inResponseTo": {"de": "Antwort auf", "en": "In response to", "es": "En respuesta a"},
    "verdict": {"de": "Ergebnis", "en": "Verdict", "es": "Resultado"},
    "perRequirement": {"de": "Je Anforderung", "en": "Per requirement", "es": "Por requisito"},
    "requirement": {"de": "Anforderung", "en": "Requirement", "es": "Requisito"},
    "ref": {"de": "Bezug", "en": "Ref.", "es": "Ref."},
    "reason": {"de": "Grund", "en": "Reason", "es": "Motivo"},
    "proposedChange": {"de": "Vorschlag", "en": "Proposed change", "es": "Cambio propuesto"},
    "perFeature": {"de": "Je Merkmal", "en": "Per feature", "es": "Por característica"},
    "questions": {"de": "Rückfragen", "en": "Questions", "es": "Preguntas"},
    "validUntil": {"de": "gültig bis", "en": "Valid until", "es": "Válido hasta"},
    "nonBinding": {"de": "unverbindlich", "en": "non-binding", "es": "no vinculante"},
    # Werte
    "feasible": {"de": "machbar", "en": "feasible", "es": "factible"},
    "feasible_with_changes": {"de": "machbar mit Änderungen", "en": "feasible with changes",
                              "es": "factible con cambios"},
    "not_feasible": {"de": "nicht machbar", "en": "not feasible", "es": "no factible"},
    "needs_clarification": {"de": "Rückfrage nötig", "en": "needs clarification", "es": "falta aclarar"},
    "draft": {"de": "Entwurf", "en": "Draft", "es": "Borrador"},
    "dimension": {"de": "Maß", "en": "dimension", "es": "cota"},
    "thread": {"de": "Gewinde", "en": "thread", "es": "rosca"},
    "geometric": {"de": "Form/Lage", "en": "geometric", "es": "forma/posición"},
    "roughness": {"de": "Rauheit", "en": "roughness", "es": "rugosidad"},
    "other": {"de": "Sonstiges", "en": "other", "es": "otro"},
    "heat": {"de": "Wärmebehandlung", "en": "heat treatment", "es": "tratamiento térmico"},
    "coating": {"de": "Beschichtung", "en": "coating", "es": "recubrimiento"},
    "surface": {"de": "Oberfläche", "en": "surface", "es": "superficie"},
    "cleaning": {"de": "Reinigung", "en": "cleaning", "es": "limpieza"},
    "specification": {"de": "Spezifikation", "en": "specification", "es": "especificación"},
    "treatment": {"de": "Behandlung", "en": "treatment", "es": "tratamiento"},
}


def beschriftung(schluessel: str, sprache: str) -> str:
    eintrag = BESCHRIFTUNG.get(schluessel)
    if not eintrag:
        return schluessel
    return eintrag.get(sprache) or eintrag["de"]


def kopie(schema: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(schema)
