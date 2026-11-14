# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Abbildung Teilbrief ↔ Catena-X CX-0129 »Request for Quotation Exchange«.

Grundlage: CX-0129 v2.0.1 und das Aspektmodell ``urn:samm:io.catenax.request_for_quotation:3.0.0``
(CC-BY-4.0; Feldnamen aus dem erzeugten Beispiel im Repository eclipse-tractusx/sldt-semantic-models,
gelesen am 06.11.2026).

**Was CX-0129 nicht kennt, geht beim Export verloren:** Merkmale mit Toleranzen, Form/Lage,
Rauheit, Prüfplan, Zeugnisse als Liste, Prüfsummen der Anhänge, Herkunft der Werte. Damit der
Empfänger das merkt, nennt ``additionalComments`` Kennung und Fingerabdruck des Teilbriefs und
die Zahl der nicht übertragenen Merkmale. Ein ``billOfProcess`` wird nie geschrieben: Prozesse
sind Sache der Werkstatt, nicht der Anfrage (SPEC § 1).

Die Catena-X-Kopfdaten (BPN von Absender und Empfänger) kennt ein Teilbrief nicht; sie fehlen
im Export und werden vom Konnektor bzw. Absender gesetzt.

Import: aus einer CX-Anfrage wird ein **Entwurf** (alle Werte Herkunft ``import``); Anhänge
werden nicht übernommen, weil CX-0129 nur Pfade und keine Prüfsummen trägt.
"""

from __future__ import annotations

import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from ..erzeugen.text import allgemeintoleranz_aus_text, werkstoff_aus_text
from ..modell import KONTEXT_URL, SPEC_VERSION
from ..paket import fingerabdruck

KONTEXT_CX = "urn:samm:io.catenax.request_for_quotation:3.0.0"
EINHEITEN = {"C62": "unit:piece", "H87": "unit:piece", "KGM": "unit:kilogram", "MTR": "unit:metre",
             "LTR": "unit:litre", "SET": "unit:set"}
EINHEITEN_ZURUECK = {"unit:piece": "C62", "unit:kilogram": "KGM", "unit:metre": "MTR", "unit:litre": "LTR",
                     "unit:set": "SET"}
NAMENSRAUM = uuid.UUID("7e1b2c90-0000-4000-8000-0000000000c0")
SICHERHEIT_IMPORT = 0.5


def _zahl(text: str) -> int | float:
    d = Decimal(text)
    return int(d) if d == d.to_integral_value() else float(d)


def _menge(q: dict[str, Any]) -> dict[str, Any]:
    menge: dict[str, Any] = {"quantityNumber": _zahl(q["quantity"])}
    einheit = EINHEITEN.get(q.get("unit", "C62"))
    if einheit:
        menge["measurementUnit"] = einheit
    return menge


def _datei(anhang: dict[str, Any], typ: str) -> dict[str, Any]:
    return {"fileName": anhang["path"], "fileType": typ, "filePath": anhang["path"]}


def nach_cx(tb: dict[str, Any]) -> dict[str, Any]:
    teil = tb.get("part", {})
    anhaenge = {a["id"]: a for a in tb.get("attachments", [])}
    anfragender = tb.get("requester", {})
    mengen = tb.get("quantities", [])
    lieferung = tb.get("delivery", {})

    kopf: dict[str, Any] = {
        "messageId": str(uuid.uuid5(NAMENSRAUM, tb["id"])),
        "context": KONTEXT_CX,
        "sentDateTime": tb["issued"],
        "version": "2.0.0",
    }
    if tb.get("responseBy"):
        kopf["expectedResponseBy"] = f"{tb['responseBy']}T23:59:59Z"

    kennung = {"rfqId": anfragender.get("reference") or tb["id"], "rfqName": teil.get("designation"),
               "rfqDateTime": tb["issued"], "rfqSource": tb["id"], "rfqVersion": "1.0.0"}

    absender: dict[str, Any] = {}
    if anfragender.get("organization"):
        absender["senderCompanyName"] = anfragender["organization"]
    if anfragender.get("email"):
        absender["senderEMail"] = anfragender["email"]
    if tb.get("packaging"):
        absender["deliveryRequirements"] = tb["packaging"]["description"]

    teile: dict[str, Any] = {"partName": teil.get("designation"),
                             "partId": teil.get("partNumber") or teil.get("designation")}
    if g := tb.get("generalTolerance"):
        teile["generalTolerance"] = f"{g['standard']}-{g['designation']}" if g.get("designation") else g["standard"]
    if w := tb.get("material"):
        familie = w["designation"] + (w.get("condition") or "")
        if w.get("standard"):
            familie += f" ({w['standard']})"
        teile["material"] = {"materialFamily": familie}
    zusaetze = [z["kind"] + (f" {z['standard']}" if z.get("standard") else "") for z in tb.get("certificates", [])]
    zusaetze += [b["designation"] for b in tb.get("treatments", [])]
    if zusaetze:
        teile["additionalRequirements"] = ", ".join(zusaetze)
    if mengen:
        teile["partQuantity"] = _menge(mengen[0])

    konfig: dict[str, Any] = {"parts": teile}
    if lieferung.get("firstDate"):
        konfig["firstDeliveryDate"] = lieferung["firstDate"]
    if lieferung.get("lastDate"):
        konfig["lastDeliveryDate"] = lieferung["lastDate"]
    if mengen:
        konfig["orderQuantity"] = _menge(mengen[0])
    geo = teil.get("geometry", {}).get("attachment")
    if geo in anhaenge:
        konfig["cadFile"] = _datei(anhaenge[geo], "STEP")
    zeich = teil.get("drawing", {}).get("attachment")
    if zeich in anhaenge:
        konfig["additionalFiles"] = _datei(anhaenge[zeich], "PDF")
    nicht = len(tb.get("features", []))
    hinweis = f"PartAsk-Anfrage {tb['id']} sha256 {fingerabdruck(tb)}"
    if nicht or tb.get("inspectionPlan") or len(mengen) > 1:
        teile_text = []
        if nicht:
            teile_text.append(f"{nicht} Merkmale")
        if tb.get("inspectionPlan"):
            teile_text.append("Prüfplan")
        if len(mengen) > 1:
            teile_text.append(f"{len(mengen) - 1} weitere Mengen")
        hinweis += "; nicht in CX-0129 übertragen: " + ", ".join(teile_text) + " – siehe PartAsk-Anfrage"
    konfig["additionalComments"] = hinweis
    return {"cxHeader": kopf, "rfqIdentification": kennung, "rfqSender": absender, "rfqConfiguration": konfig}


def _herkunft(text: str | None = None) -> dict[str, Any]:
    h: dict[str, Any] = {"kind": "import", "confidence": SICHERHEIT_IMPORT}
    if text:
        h["text"] = text[:500]
    return h


def _menge_zurueck(m: dict[str, Any]) -> dict[str, Any] | None:
    try:
        wert = Decimal(str(m["quantityNumber"]))
    except (KeyError, InvalidOperation):
        return None
    # NaN und Unendlich sind keine Mengen; ein Exponent über 15 (Billiarden) ist keine Bestellmenge, sondern ein
    # Versuch, eine riesige Zeichenkette zu erzwingen – die Nachricht kommt von einem fremden Absender.
    if not wert.is_finite() or wert <= 0 or wert.adjusted() > 15:
        return None
    q: dict[str, Any] = {"quantity": format(wert.normalize(), "f")}
    einheit = EINHEITEN_ZURUECK.get(m.get("measurementUnit", ""))
    if einheit:
        q["unit"] = einheit
    return q


def aus_cx(cx: dict[str, Any], sprache: str = "de") -> dict[str, Any]:
    kennung = cx.get("rfqIdentification", {})
    konfig = cx.get("rfqConfiguration", {})
    teile = konfig.get("parts", {})
    if isinstance(teile, list):  # das Modell erlaubt mehrere Teile; ein Teilbrief beschreibt eines
        teile = teile[0] if teile else {}
    absender = cx.get("rfqSender", {})
    rfq_id = kennung.get("rfqId") or cx.get("cxHeader", {}).get("messageId") or "ohne-kennung"
    name = teile.get("partName") or kennung.get("rfqName") or rfq_id
    teil: dict[str, Any] = {"designation": name, "source": _herkunft(name)}
    if teile.get("partId"):
        teil["partNumber"] = teile["partId"]
    dok: dict[str, Any] = {
        "@context": KONTEXT_URL,
        "@type": "Request",
        "specVersion": SPEC_VERSION,
        "id": f"urn:uuid:{uuid.uuid5(NAMENSRAUM, str(rfq_id))}",
        "issued": kennung.get("rfqDateTime") or cx.get("cxHeader", {}).get("sentDateTime"),
        "status": "draft",
        "language": sprache,
        "part": teil,
    }
    anfragender: dict[str, Any] = {}
    if absender.get("senderCompanyName"):
        anfragender["organization"] = absender["senderCompanyName"]
    if absender.get("senderEMail"):
        anfragender["email"] = absender["senderEMail"]
    if anfragender.get("organization"):
        anfragender["reference"] = str(rfq_id)
        dok["requester"] = anfragender
    material = teile.get("material", {})
    if familie := material.get("materialFamily"):
        # Unser eigener Export schreibt »1.4305+AT (EN 10027-2)«; fremde Anfragen oft nur »steel«.
        m = re.fullmatch(r"(.*?)\s*\(([^()]+)\)", familie.strip())
        text, norm = (m.group(1), m.group(2)) if m else (familie, None)
        w = werkstoff_aus_text(text) or {"designation": text}
        if norm:
            w["standard"] = norm
        dok["material"] = {**w, "source": _herkunft(familie)}
    if teile.get("generalTolerance") and (g := allgemeintoleranz_aus_text(teile["generalTolerance"])):
        dok["generalTolerance"] = {**g, "source": _herkunft(teile["generalTolerance"])}
    menge = konfig.get("orderQuantity") or teile.get("partQuantity")
    if menge and (q := _menge_zurueck(menge)):
        dok["quantities"] = [q]
    lieferung = {k: konfig[v] for k, v in (("firstDate", "firstDeliveryDate"), ("lastDate", "lastDeliveryDate"))
                 if konfig.get(v)}
    if lieferung:
        dok["delivery"] = lieferung
    if absender.get("deliveryRequirements"):
        dok["packaging"] = {"description": absender["deliveryRequirements"]}
    erweiterung = {k: teile[k] for k in ("additionalRequirements", "manufacturingDomain") if teile.get(k)}
    if konfig.get("additionalComments"):
        erweiterung["additionalComments"] = konfig["additionalComments"]
    erweiterung["rfqId"] = str(rfq_id)
    dok["extensions"] = {"cx0129": erweiterung}
    return dok
