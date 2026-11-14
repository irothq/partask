# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Zwei weitere erfundene Aufträge aus dem Gewerk: Blechteil (Laser, Biegen, Pulver) und gefrästes Aluteil mit GD&T
(spanisch). Die Erwartungen stehen von Hand hier, nicht im Erzeuger."""

from __future__ import annotations

import pytest
from conftest import BEISPIELE, beispiel, pruefe

from partask import paket, viewer
from partask.erp import aas, cx0129

NAMEN = ["blech", "soporte"]


@pytest.mark.parametrize("name", NAMEN)
def test_anfrage_gueltig_ohne_befund(name):
    dok, anh = beispiel(name)
    e = pruefe(dok, anh)
    assert e.gueltig
    assert [b.code for b in e.befunde] == [], [b.als_dict() for b in e.befunde]


@pytest.mark.parametrize(
    ("name", "urteil", "grund"),
    [("blech", "needs_clarification", "CLARIFICATION_NEEDED"), ("soporte", "not_feasible", "TREATMENT_NOT_OFFERED")],
)
def test_antwort_gueltig_gegen_ihre_anfrage(name, urteil, grund):
    tb, _ = beispiel(name)
    aw, _ = beispiel(name, "response.json")
    e = pruefe(aw, teilbrief=tb)
    assert e.gueltig
    assert e.befunde == [], [b.als_dict() for b in e.befunde]
    assert aw["verdict"] == urteil
    gruende = {x.get("reason") for x in aw.get("perRequirement", []) + aw.get("perFeature", [])}
    assert grund in gruende


def test_blech_hat_biegewinkel_und_staffelmenge():
    dok, _ = beispiel("blech")
    winkel = [m for m in dok["features"] if m.get("unit") == "deg"]
    assert len(winkel) == 1
    assert winkel[0]["nominal"] == "90"
    assert [q["quantity"] for q in dok["quantities"]] == ["200", "1000"]
    assert dok["treatments"][0]["kind"] == "coating"


def test_blech_antwort_stellt_die_rueckfrage_zur_beschichtung():
    aw, _ = beispiel("blech", "response.json")
    assert [(f["id"], f["requirement"]) for f in aw["questions"]] == [("Q1", "treatment")]


def test_soporte_ist_spanisch_mit_bezug_und_form_lage():
    dok, _ = beispiel("soporte")
    assert dok["language"] == "es"
    lage = [m for m in dok["features"] if m["kind"] == "geometric"]
    assert {m["characteristic"] for m in lage} == {"flatness", "perpendicularity"}
    assert any(m.get("datums") == ["A"] for m in lage)
    assert any(m["kind"] == "thread" for m in dok["features"])


@pytest.mark.parametrize("sprache", ["de", "en", "es"])
@pytest.mark.parametrize("name", NAMEN)
def test_ansicht_zeigt_anfrage_und_antwort(name, sprache):
    tb = paket.laden(BEISPIELE / name / "request.json")
    aw = paket.laden(BEISPIELE / name / "response.json")
    html = viewer.seite(tb, aw, sprache=sprache)
    assert tb.dokument["part"]["designation"] in html
    assert any(g in html for g in ("CLARIFICATION_NEEDED", "TREATMENT_NOT_OFFERED"))
    assert "<script" not in html


@pytest.mark.parametrize("name", NAMEN)
def test_abbildungen_stuerzen_nicht(name):
    dok, _ = beispiel(name)
    cx = cx0129.nach_cx(dok)
    assert "rfqConfiguration" in cx
    assert aas.submodell(dok)["modelType"] == "Submodel"
    zurueck = cx0129.aus_cx(cx)
    assert zurueck["part"]["designation"]
