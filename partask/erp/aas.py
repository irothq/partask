# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Entwurf eines AAS-Teilmodells »Teilbrief« (Metamodell v3, JSON-Serialisierung).

Gedacht als Grundlage einer späteren IDTA-Teilmodellvorlage (Public Track). Abbildung, allgemein und
ohne Sonderfälle:

* Objekt → ``SubmodelElementCollection`` (idShort = Schlüssel),
* Liste → ``SubmodelElementList``; ihre Elemente tragen **kein** idShort (Regel des Metamodells),
* Zeichenkette / Zahl / Wahrheitswert → ``Property`` mit ``xs:string`` / ``xs:int`` / ``xs:double`` /
  ``xs:boolean``; die Dezimalzeichenketten des Formats bleiben ``xs:string`` (verlustfrei),
* jede Eigenschaft bekommt als ``semanticId`` die IRI aus dem Teilbrief-Vokabular.

Nicht geprüft gegen die Werkzeuge der IDTA (AASX Package Explorer, aas-test-engines): das ist
der nächste Schritt vor einer Einreichung.
"""

from __future__ import annotations

from typing import Any

from ..modell import VOKABULAR

ID_SHORT_ERSATZ = {"@type": "type"}


def _semantik(name: str) -> dict[str, Any]:
    return {"type": "ExternalReference", "keys": [{"type": "GlobalReference", "value": f"{VOKABULAR}{name}"}]}


def _element(name: str | None, wert: Any) -> dict[str, Any]:
    e: dict[str, Any]
    if isinstance(wert, dict):
        e = {"modelType": "SubmodelElementCollection",
             "value": [_element(k, v) for k, v in wert.items() if not k.startswith("@")]}
    elif isinstance(wert, list):
        e = {"modelType": "SubmodelElementList", "orderRelevant": True, "value": [_element(None, v) for v in wert]}
        if wert:
            erstes = _element(None, wert[0])
            e["typeValueListElement"] = erstes["modelType"]
            if erstes["modelType"] == "Property":
                e["valueTypeListElement"] = erstes["valueType"]
    else:
        if isinstance(wert, bool):
            typ, text = "xs:boolean", "true" if wert else "false"
        elif isinstance(wert, int):
            typ, text = "xs:int", str(wert)
        elif isinstance(wert, float):
            typ, text = "xs:double", repr(wert)
        else:
            typ, text = "xs:string", str(wert)
        e = {"modelType": "Property", "valueType": typ, "value": text}
    if name is not None:
        e["idShort"] = name
        e["semanticId"] = _semantik(name)
    return e


def submodell(tb: dict[str, Any]) -> dict[str, Any]:
    return {
        "modelType": "Submodel",
        "id": tb["id"],
        "idShort": "Request",
        "kind": "Instance",
        "semanticId": _semantik("Request"),
        "submodelElements": [_element(k, v) for k, v in tb.items() if not k.startswith("@")],
    }
