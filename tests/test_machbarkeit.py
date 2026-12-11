# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Der Machbarkeitsmotor: Anfrage → Antwort aus eigenen Prüfungen der Anfrage und Urteilen der Werkstatt.

Die Erwartungen stehen von Hand hier (Zählungen am Beispiel »buchse«, Schwellen aus der Hüllquader-Diagonale),
nicht im Motor. Die Prüfer der Werkstatt sind erfundene Testdoppel: PartAsk liefert kein Werkstattprofil mit.
"""

from __future__ import annotations

import pytest
from conftest import beispiel, pruefe

from partask import paket
from partask.machbarkeit import BewertungsFehler, Punkt, bewerten

JETZT = "2026-11-10T12:00:00+01:00"
ANTWORTENDER = {"organization": "Beispiel Drehteile", "email": "anfrage@example.org", "country": "DE"}


class Alles:
    """Werkstatt, die jeden Punkt als machbar bewertet."""

    def merkmal(self, merkmal, anfrage):
        return Punkt("feasible")

    def anforderung(self, art, ref, inhalt, anfrage):
        return Punkt("feasible")


class NurMerkmale:
    def merkmal(self, merkmal, anfrage):
        return Punkt("feasible")


def _bewerte(anfrage, *pruefer, **kwargs):
    kwargs.setdefault("jetzt", JETZT)
    return bewerten(anfrage, ANTWORTENDER, pruefer, **kwargs)


def _ziele(b) -> dict[str, str]:
    return {u.ziel: u.urteil for u in b.urteile}


# ---------------------------------------------------------------- ohne Werkstatt: nichts wird erfunden


def test_ohne_pruefer_und_ohne_fund_bleibt_alles_offen():
    tb, _ = beispiel("buchse")
    b = _bewerte(tb)
    assert b.antwort is None
    assert b.urteile == []
    # 5 Merkmale + 13 Abschnitte (Geometrie, Zeichnung, Werkstoff, Allgemeintoleranz, Behandlung T1, 3 Zeugnisse,
    # Prüfplan, Menge 1, Termin, Verpackung, Kennzeichnung)
    assert len(b.offen) == 18
    assert "feature:B1" in b.offen
    assert "requirement:certificate:EMPB" in b.offen
    assert "requirement:quantity:1" in b.offen


def test_werkstatt_urteilt_alles_machbar():
    tb, _ = beispiel("buchse")
    b = _bewerte(tb, Alles())
    assert b.offen == []
    aw = b.antwort
    assert aw["verdict"] == "feasible"
    assert aw["nonBinding"] is True
    assert len(aw["perFeature"]) == 5
    assert len(aw["perRequirement"]) == 13
    assert aw["inResponseTo"] == {"id": tb["id"], "sha256": paket.fingerabdruck(tb)}
    e = pruefe(aw, teilbrief=tb)
    assert e.gueltig and e.befunde == [], [x.als_dict() for x in e.befunde]
    assert b.pruefung.gueltig


def test_nur_merkmale_beurteilt_dann_keine_antwort_machbar():
    tb, _ = beispiel("buchse")
    b = _bewerte(tb, NurMerkmale())
    assert b.antwort is None
    assert len(b.offen) == 13
    assert all(not o.startswith("feature:") for o in b.offen)


class Zylinder:
    def merkmal(self, merkmal, anfrage):
        if merkmal["id"] == "B3":
            return Punkt("feasible_with_changes", grund="TOLERANCE_NOT_ACHIEVABLE",
                         vorschlag="Zylinderform 0,01 statt 0,005")
        return Punkt("feasible")

    def anforderung(self, art, ref, inhalt, anfrage):
        return Punkt("feasible")


def test_aenderungsvorschlag_der_werkstatt_kommt_in_die_antwort():
    tb, _ = beispiel("buchse")
    aw = _bewerte(tb, Zylinder()).antwort
    assert aw["verdict"] == "feasible_with_changes"
    b3 = next(f for f in aw["perFeature"] if f["feature"] == "B3")
    assert b3["verdict"] == "feasible_with_changes"
    assert b3["reason"] == "TOLERANCE_NOT_ACHIEVABLE"
    assert b3["proposedChange"] == {"text": "Zylinderform 0,01 statt 0,005"}
    e = pruefe(aw, teilbrief=tb)
    assert e.gueltig and e.befunde == []


class Behandlung:
    def anforderung(self, art, ref, inhalt, anfrage):
        if (art, ref) == ("treatment", "T1"):
            return Punkt("feasible_with_changes", grund="TREATMENT_NOT_OFFERED",
                         vorschlag="Mikroglaskugelstrahlen statt Glasperlstrahlen")
        return Punkt("feasible")

    def merkmal(self, merkmal, anfrage):
        return Punkt("feasible")


def test_vorschlag_zu_einer_anforderung_ist_ein_text_zu_einem_merkmal_ein_objekt():
    tb, _ = beispiel("buchse")
    aw = _bewerte(tb, Behandlung(), Zylinder()).antwort
    assert aw["verdict"] == "feasible_with_changes"
    t1 = next(x for x in aw["perRequirement"] if x.get("ref") == "T1")
    assert t1["proposedChange"] == "Mikroglaskugelstrahlen statt Glasperlstrahlen"
    b3 = next(f for f in aw["perFeature"] if f["feature"] == "B3")
    assert isinstance(b3["proposedChange"], dict)
    e = pruefe(aw, teilbrief=tb)
    assert e.gueltig and e.befunde == []


class KeineBehandlung:
    def anforderung(self, art, ref, inhalt, anfrage):
        if (art, ref) == ("treatment", "T1"):
            return Punkt("not_feasible", grund="TREATMENT_NOT_OFFERED", hinweis="Glasperlstrahlen nicht im Haus.")
        return None


def test_nicht_machbar_ist_auch_mit_offenen_punkten_eine_antwort_und_sagt_es():
    tb, _ = beispiel("buchse")
    b = _bewerte(tb, KeineBehandlung())
    assert b.antwort["verdict"] == "not_feasible"
    assert len(b.offen) == 17  # 5 Merkmale + 12 Abschnitte ohne die Behandlung
    assert "17" in b.antwort["note"]
    t1 = next(x for x in b.antwort["perRequirement"] if x["ref"] == "T1")
    assert t1["reason"] == "TREATMENT_NOT_OFFERED"
    assert t1["note"] == "Glasperlstrahlen nicht im Haus."
    assert pruefe(b.antwort, teilbrief=tb).gueltig


class Unsicher:
    def merkmal(self, merkmal, anfrage):
        if merkmal["id"] == "B1":
            return Punkt("needs_clarification", grund="CLARIFICATION_NEEDED", frage="H7 nach ISO 286 gemeint?")
        return None


def test_strengstes_urteil_gewinnt_und_die_frage_haengt_am_merkmal():
    tb, _ = beispiel("buchse")
    b = _bewerte(tb, Alles(), Unsicher())
    assert _ziele(b)["feature:B1"] == "needs_clarification"
    assert b.antwort["verdict"] == "needs_clarification"
    assert [(f["id"], f.get("feature")) for f in b.antwort["questions"]] == [("Q1", "B1")]
    assert b.antwort["questions"][0]["text"] == "H7 nach ISO 286 gemeint?"
    assert pruefe(b.antwort, teilbrief=tb).gueltig


# ---------------------------------------------------------------- Prüfungen der Anfrage selbst


def test_unbestaetigte_werte_werden_zur_rueckfrage_statt_zur_zusage():
    tb, _ = beispiel("welle")  # Entwurf, spanisch; W1 mit 71 %, Werkstoff mit 82 %, der Rest über 90 %
    b = _bewerte(tb)
    ziele = _ziele(b)
    assert ziele == {"feature:W1": "needs_clarification", "requirement:material": "needs_clarification"}
    aw = b.antwort
    assert aw["verdict"] == "needs_clarification"
    assert aw["language"] == "es"
    assert [q["id"] for q in aw["questions"]] == ["Q1", "Q2"]
    assert aw["questions"][0]["feature"] == "W1"
    assert aw["questions"][1]["requirement"] == "material"
    assert aw["questions"][0]["text"].startswith("Confirme por favor")
    assert "71" in aw["questions"][0]["text"]
    assert pruefe(aw, teilbrief=tb).gueltig


def test_sprache_der_fragen_laesst_sich_waehlen():
    tb, _ = beispiel("welle")
    aw = _bewerte(tb, sprache="en").antwort
    assert aw["language"] == "en"
    assert aw["questions"][0]["text"].startswith("Please confirm")
    aw = _bewerte(tb, sprache="de").antwort
    assert aw["questions"][0]["text"].startswith("Bitte bestätigen")


def test_unbekannte_sprache_ist_ein_fehler():
    tb, _ = beispiel("welle")
    with pytest.raises(BewertungsFehler, match="de, en, es"):
        _bewerte(tb, sprache="fr")


def test_mass_ohne_toleranz_und_ohne_allgemeintoleranz():
    tb, _ = beispiel("buchse")
    del tb["generalTolerance"]
    del tb["features"][1]["upper"], tb["features"][1]["lower"]
    b = _bewerte(tb)
    assert _ziele(b) == {"feature:B2": "needs_clarification"}
    assert "Toleranz" in b.antwort["questions"][0]["text"]
    assert b.antwort["perFeature"][0]["reason"] == "INFORMATION_MISSING"


@pytest.mark.parametrize(("nenn", "gefunden"), [("74", False), ("75", True)])
def test_mass_groesser_als_der_huellquader_des_modells(nenn, gefunden):
    tb, _ = beispiel("buchse")  # Hüllquader 40 × 40 × 25, Diagonale ≈ 61,85, Schwelle ×1,2 ≈ 74,2
    tb["features"][1]["nominal"] = nenn
    b = _bewerte(tb)
    assert ("feature:B2" in _ziele(b)) is gefunden
    if gefunden:
        assert b.antwort["perFeature"][0]["reason"] == "DRAWING_INCONSISTENT"


def test_ohne_zeichnung_und_ohne_modell_fehlt_der_boden_fuer_jede_zusage():
    tb, _ = beispiel("buchse")
    del tb["part"]["geometry"], tb["part"]["drawing"]
    b = _bewerte(tb)
    assert b.antwort["verdict"] == "needs_clarification"
    frage = b.antwort["questions"][0]
    assert "Zeichnung" in frage["text"] and "feature" not in frage and "requirement" not in frage
    assert pruefe(b.antwort, teilbrief=tb).gueltig


@pytest.mark.parametrize(
    ("loeschen", "wort"),
    [(("material",), "Werkstoff"), (("quantities",), "Menge")],
)
def test_fehlender_werkstoff_und_fehlende_menge_werden_erfragt(loeschen, wort):
    tb, _ = beispiel("buchse")
    for k in loeschen:
        del tb[k]
    b = _bewerte(tb)
    assert any(wort in q["text"] for q in b.antwort["questions"])
    assert b.antwort["verdict"] == "needs_clarification"


def test_werkstoff_als_allgemeines_wort_wird_erfragt():
    tb, _ = beispiel("buchse")
    tb["material"] = {"designation": "Edelstahl", "standard": "Hausnorm"}
    b = _bewerte(tb)
    assert _ziele(b) == {"requirement:material": "needs_clarification"}


def test_liefertermin_vor_dem_antwortdatum_ist_nicht_zu_halten():
    tb, _ = beispiel("buchse")  # erster Termin 2027-01-15
    assert "requirement:delivery" not in _ziele(_bewerte(tb))
    b = _bewerte(tb, jetzt="2027-02-01T09:00:00+01:00")
    assert _ziele(b)["requirement:delivery"] == "needs_clarification"
    assert b.antwort["perRequirement"][0]["reason"] == "DATE_NOT_ACHIEVABLE"


def test_erstmusterbericht_ohne_pruefplan_wird_erfragt():
    tb, _ = beispiel("buchse")
    del tb["inspectionPlan"]
    b = _bewerte(tb)
    assert _ziele(b) == {"requirement:certificate:EMPB": "needs_clarification"}
    assert "Prüfplan" in b.antwort["questions"][0]["text"]


# ---------------------------------------------------------------- Grenzen und Fehler


def test_winkelmass_wird_nicht_mit_dem_huellquader_verglichen():
    tb, _ = beispiel("buchse")  # Hüllquader 40 × 40 × 25: 90 wäre als Länge zu groß, als Winkel in Grad ist es normal
    tb["features"][1].update({"nominal": "90", "unit": "deg", "diameter": False})
    assert "feature:B2" not in _ziele(_bewerte(tb))


@pytest.mark.parametrize(("sicherheit", "gefragt"), [(0.9, False), (0.89, True), (1.0, False)])
def test_schwelle_der_bestaetigung_liegt_bei_90_prozent(sicherheit, gefragt):
    tb, _ = beispiel("buchse")
    tb["features"][1]["source"] = {"kind": "drawing", "confidence": sicherheit}
    assert ("feature:B2" in _ziele(_bewerte(tb))) is gefragt


def test_ungueltige_angaben_zum_antwortenden_werden_benannt():
    tb, _ = beispiel("buchse")
    with pytest.raises(BewertungsFehler, match="Antwortenden"):
        bewerten(tb, {"email": "a@example.org"}, [Alles()], jetzt=JETZT)  # »organization« fehlt


def test_anfrage_die_dem_schema_nicht_entspricht():
    tb, _ = beispiel("buchse")
    tb["part"]["designation"] = ""
    with pytest.raises(BewertungsFehler, match="Schema"):
        _bewerte(tb)


def test_kein_dokument_vom_typ_anfrage():
    aw, _ = beispiel("buchse", "response.json")
    with pytest.raises(BewertungsFehler):
        _bewerte(aw)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"urteil": "vielleicht"},
        {"urteil": "not_feasible"},
        {"urteil": "feasible_with_changes", "grund": "TOLERANCE_NOT_ACHIEVABLE"},
        {"urteil": "feasible_with_changes", "vorschlag": "x"},
        {"urteil": "needs_clarification"},
        {"urteil": "feasible", "grund": "ERFUNDEN"},
    ],
)
def test_punkt_ohne_das_was_die_regeln_verlangen_ist_ein_fehler(kwargs):
    with pytest.raises(ValueError):
        Punkt(**kwargs)


def test_ausfall_eines_pruefers_wird_nicht_zur_zusage():
    class Kaputt:
        def merkmal(self, merkmal, anfrage):
            raise RuntimeError("Werkstattsystem nicht erreichbar")

    tb, _ = beispiel("buchse")
    with pytest.raises(RuntimeError, match="nicht erreichbar"):
        _bewerte(tb, Kaputt())


def test_gleiche_eingabe_gleiche_antwort():
    tb, _ = beispiel("buchse")
    a = _bewerte(tb, Zylinder(), kennung="urn:uuid:11111111-1111-4111-8111-111111111111").antwort
    b = _bewerte(tb, Zylinder(), kennung="urn:uuid:11111111-1111-4111-8111-111111111111").antwort
    assert a == b


def test_antwort_gilt_bis():
    tb, _ = beispiel("buchse")
    aw = _bewerte(tb, Alles(), gueltig_bis="2026-12-10").antwort
    assert aw["validUntil"] == "2026-12-10"
    assert pruefe(aw, teilbrief=tb).gueltig
