# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Die Fälle, die jede Regel einmal absichtlich auslösen – eine Quelle für Tests und Konformitätskorpus.

Jeder Fall verändert das gültige Beispiel »buchse« (Teilbrief) bzw. seine Antwort. Der erwartete Code
steht von Hand neben der Veränderung; ob das Dokument danach gültig ist, folgt aus der Stufe dieser
Regel in der Spezifikation (Anhang B). ``tests/test_regeln_*.py`` und ``konformitaet/bauen.py``
lesen beide von hier.
"""

from __future__ import annotations

from collections.abc import Callable

from partask import paket

STEP_AP214 = (
    b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('a.stp','',(''),(''),'','','');\n"
    b"FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n"
    b"#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\nENDSEC;\nEND-ISO-10303-21;\n"
)


def _anhang_ersetzen(dok: dict, anh: dict, kennung: str, daten: bytes) -> None:
    for a in dok["attachments"]:
        if a["id"] == kennung:
            anh[a["path"]] = daten
            a["sha256"] = paket.sha256_bytes(daten)
            a["size"] = len(daten)


# ---------------------------------------------------------------- Teilbrief: m(dokument, anhaenge)


def m_schema(d, a):
    d["part"]["designation"] = ""


def m_art(d, a):
    d["@type"] = "Rechnung"


def m_abmass(d, a):
    d["features"][0]["upper"], d["features"][0]["lower"] = "-0.1", "0.1"


def m_ohne_toleranz(d, a):
    del d["generalTolerance"]
    f = d["features"][1]
    del f["upper"], f["lower"]


def m_nur_klasse(d, a):
    f = d["features"][0]
    del f["upper"], f["lower"]


def m_min_max(d, a):
    d["features"][3]["min"] = "1.6"


def m_min_max_behandlung(d, a):
    d["treatments"][0]["parameters"] = [{"name": "HRC", "min": "62", "max": "58"}]


def m_doppelt(d, a):
    d["features"][1]["id"] = "B1"


def m_anhang_unbekannt(d, a):
    d["part"]["geometry"]["attachment"] = "fehlt"


def m_pruefpunkt_unbekannt(d, a):
    d["inspectionPlan"]["items"][0]["feature"] = "B99"


def m_rolle(d, a):
    d["attachments"][0]["role"] = "other"


def m_anhang_fehlt(d, a):
    a.clear()


def m_pruefsumme(d, a):
    a["buchse.stp"] = a["buchse.stp"] + b"\n"


def m_groesse(d, a):
    d["attachments"][0]["size"] = 1


def m_pfad(d, a):
    d["attachments"][0]["path"] = "a/../../geheim"


def m_step_kaputt(d, a):
    _anhang_ersetzen(d, a, "step", b"kein step")


def m_step_ap214(d, a):
    _anhang_ersetzen(d, a, "step", STEP_AP214)


def m_einheit(d, a):
    d["part"]["geometry"]["unit"] = "in"


def m_qif_kaputt(d, a):
    _anhang_ersetzen(d, a, "qif", b"<QIFDocument")


def m_qif_doctype(d, a):
    _anhang_ersetzen(d, a, "qif", b'<!DOCTYPE x [<!ENTITY a "b">]><QIFDocument versionQIF="3.0.0"/>')


def m_qif_version(d, a):
    _anhang_ersetzen(d, a, "qif", b'<QIFDocument xmlns="http://qifstandards.org/xsd/qif2" versionQIF="2.1"/>')


def m_werkstoffnummer(d, a):
    d["material"]["designation"] = "X5CrNi18-10"


def m_ohne_werkstoff(d, a):
    del d["material"]


def m_werkstoff_ohne_norm(d, a):
    del d["material"]["standard"]


def m_werkstoff_unscharf(d, a):
    d["material"] = {"designation": "Edelstahl", "standard": "Hausnorm"}


def m_datum(d, a):
    d["responseBy"] = "2026-02-30"


def m_issued_datum(d, a):
    d["issued"] = "2026-02-30T10:00:00+01:00"


def m_issued_stunde(d, a):
    d["issued"] = "2026-11-06T25:00:00Z"


def m_datum_vorher(d, a):
    d["delivery"]["firstDate"] = "2026-01-01"


def m_lieferfolge(d, a):
    d["delivery"]["lastDate"] = "2027-01-01"


def m_preis(d, a):
    d["quantities"][0]["unitPrice"] = "1.20"


def m_preis_in_erweiterung(d, a):
    d["extensions"] = {"erp": {"Zielpreis": "1.10"}}


def m_waehrung_ganz(d, a):
    d["extensions"] = {"amount": "600"}


def m_werkstatt(d, a):
    d["extensions"] = {"machines": ["Index C200"]}


def m_empb_ohne_plan(d, a):
    del d["inspectionPlan"]


def m_kritisch_ohne_punkt(d, a):
    d["features"][1]["critical"] = True


def m_ohne_menge(d, a):
    del d["quantities"]


def m_ohne_termin(d, a):
    del d["delivery"]


def m_entwurf(d, a):
    d["status"] = "draft"


def m_unbestaetigt(d, a):
    d["material"]["source"] = {"kind": "agent", "confidence": 0.5}


def m_agent_ohne_sicherheit(d, a):
    d["features"][0]["source"] = {"kind": "agent"}


def m_einheitscode(d, a):
    d["quantities"][0]["unit"] = "STK"


FAELLE_TB: list[tuple[str, Callable]] = [
    ("RQ001", m_schema),
    ("RQ002", m_art),
    ("RQ010", m_abmass),
    ("RQ011", m_ohne_toleranz),
    ("RQ012", m_nur_klasse),
    ("RQ013", m_min_max),
    ("RQ013", m_min_max_behandlung),
    ("RQ020", m_doppelt),
    ("RQ021", m_anhang_unbekannt),
    ("RQ022", m_pruefpunkt_unbekannt),
    ("RQ023", m_rolle),
    ("RQ030", m_anhang_fehlt),
    ("RQ031", m_pruefsumme),
    ("RQ032", m_groesse),
    ("RQ033", m_pfad),
    ("RQ040", m_step_kaputt),
    ("RQ041", m_step_ap214),
    ("RQ042", m_einheit),
    ("RQ045", m_qif_kaputt),
    ("RQ045", m_qif_doctype),
    ("RQ046", m_qif_version),
    ("RQ050", m_werkstoffnummer),
    ("RQ051", m_ohne_werkstoff),
    ("RQ052", m_werkstoff_ohne_norm),
    ("RQ053", m_werkstoff_unscharf),
    ("RQ060", m_datum),
    ("RQ060", m_issued_datum),
    ("RQ060", m_issued_stunde),
    ("RQ061", m_datum_vorher),
    ("RQ062", m_lieferfolge),
    ("RQ070", m_preis),
    ("RQ070", m_preis_in_erweiterung),
    ("RQ070", m_waehrung_ganz),
    ("RQ071", m_werkstatt),
    ("RQ080", m_empb_ohne_plan),
    ("RQ081", m_kritisch_ohne_punkt),
    ("RQ082", m_ohne_menge),
    ("RQ083", m_ohne_termin),
    ("RQ090", m_entwurf),
    ("RQ091", m_unbestaetigt),
    ("RQ091", m_agent_ohne_sicherheit),
    ("RQ092", m_einheitscode),
]


# ---------------------------------------------------------------- Antwort: m(antwort, teilbrief)
# Gibt eine Veränderung »ohne« zurück, wird die Antwort ohne Teilbrief geprüft.


def a_schema(d, t):
    d["nonBinding"] = False


def a_anderer_teilbrief(d, t):
    t["quantities"][0]["quantity"] = "501"


def a_andere_kennung(d, t):
    d["inResponseTo"]["id"] = "urn:uuid:00000000-0000-4000-8000-000000000000"


def a_ohne_teilbrief(d, t):
    return "ohne"


def a_merkmal_unbekannt(d, t):
    d["perFeature"][0]["feature"] = "B99"


def a_frage_merkmal_unbekannt(d, t):
    d["questions"] = [{"id": "Q1", "text": "Welche Fase?", "feature": "Z9"}]


def a_bezug_unbekannt(d, t):
    d["perRequirement"][3]["ref"] = "T9"


def a_zeugnis_unbekannt(d, t):
    d["perRequirement"][1]["ref"] = "EN10204-2.2"


def a_menge_unbekannt(d, t):
    d["perRequirement"][4]["ref"] = "2"


def a_anforderung_fehlt(d, t):
    del t["marking"]
    d["inResponseTo"]["sha256"] = paket.fingerabdruck(t)
    d["perRequirement"].append({"requirement": "marking", "verdict": "feasible"})


def a_teilbrief_ungueltig(d, t):
    t["features"][0]["upper"] = 0.021  # Zahl statt Dezimal-Zeichenkette


def a_zu_mild(d, t):
    d["verdict"] = "feasible"


def a_zu_streng(d, t):
    d["verdict"] = "not_feasible"


def a_aenderung_ohne_punkt(d, t):
    d["perFeature"][1] = {"feature": "B3", "verdict": "feasible"}


def a_rueckfrage_ohne_frage(d, t):
    d["verdict"] = "needs_clarification"


def a_ohne_grund(d, t):
    del d["perFeature"][1]["reason"]


def a_ohne_vorschlag(d, t):
    del d["perFeature"][1]["proposedChange"]


def a_vorschlag_abmass(d, t):
    d["perFeature"][1]["proposedChange"] = {"upper": "-0.01", "lower": "0.01"}


def a_doppelt(d, t):
    d["perFeature"].append({"feature": "B1", "verdict": "feasible"})


def a_datum(d, t):
    d["validUntil"] = "2026-13-01"


def a_issued_datum(d, t):
    d["issued"] = "2026-11-31T10:00:00+01:00"


def a_frage_doppelt(d, t):
    d["questions"] = [{"id": "Q1", "text": "Welche Fase?"}, {"id": "Q1", "text": "Welches Material?"}]


def a_gueltig_vorher(d, t):
    d["validUntil"] = "2026-11-01"


def a_aelter(d, t):
    d["issued"] = "2026-11-06T08:00:00+01:00"


def a_preis(d, t):
    d["perRequirement"][4]["unitPrice"] = "1.20"


def a_preis_erweiterung(d, t):
    d["extensions"] = {"Angebot": {"nr": "A-1"}}


def a_werkstatt(d, t):
    d["extensions"] = {"freeCapacity": "KW 3"}


FAELLE_AW: list[tuple[str, Callable]] = [
    ("RS001", a_schema),
    ("RS010", a_anderer_teilbrief),
    ("RS010", a_andere_kennung),
    ("RS011", a_ohne_teilbrief),
    ("RS012", a_merkmal_unbekannt),
    ("RS012", a_frage_merkmal_unbekannt),
    ("RS013", a_bezug_unbekannt),
    ("RS013", a_zeugnis_unbekannt),
    ("RS013", a_menge_unbekannt),
    ("RS014", a_anforderung_fehlt),
    ("RS015", a_teilbrief_ungueltig),
    ("RS020", a_zu_mild),
    ("RS021", a_zu_streng),
    ("RS022", a_aenderung_ohne_punkt),
    ("RS023", a_rueckfrage_ohne_frage),
    ("RS024", a_ohne_grund),
    ("RS025", a_ohne_vorschlag),
    ("RS026", a_vorschlag_abmass),
    ("RS027", a_doppelt),
    ("RS028", a_frage_doppelt),
    ("RS030", a_datum),
    ("RS030", a_issued_datum),
    ("RS031", a_gueltig_vorher),
    ("RS032", a_aelter),
    ("RS070", a_preis),
    ("RS070", a_preis_erweiterung),
    ("RS071", a_werkstatt),
]
