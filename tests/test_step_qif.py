# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from decimal import Decimal

import pytest
from conftest import BEISPIELE

from partask import qif, step


def test_step_buchse():
    k = step.lesen((BEISPIELE / "buchse" / "buchse.stp").read_bytes())
    assert k.protokoll == "AP242"
    assert k.einheit == "mm"
    assert k.huelle == (Decimal(40), Decimal(40), Decimal(25))
    assert k.dateiname == "buchse.stp"
    assert k.pmi == {"DATUM": 1, "DIMENSIONAL_SIZE": 2, "CYLINDRICITY_TOLERANCE": 1}
    assert k.pmi_anzahl == 4


def _step(schema: str, daten: str = "") -> bytes:
    return (
        "ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\n"
        f"FILE_NAME('x.stp','2026-01-01',(''),(''),'','Sys A','');\nFILE_SCHEMA(('{schema}'));\nENDSEC;\n"
        f"DATA;\n{daten}\nENDSEC;\nEND-ISO-10303-21;\n"
    ).encode()


@pytest.mark.parametrize(
    ("schema", "erwartet"),
    [
        ("AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }", "AP242"),
        ("AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }", "AP214"),
        ("CONFIG_CONTROL_DESIGN", "AP203"),
        ("IFC4", None),
    ],
)
def test_step_protokoll(schema, erwartet):
    assert step.lesen(_step(schema)).protokoll == erwartet


@pytest.mark.parametrize(
    ("einheit", "erwartet"),
    [
        ("#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));", "mm"),
        ("#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT($,.METRE.));", "m"),
        ("#1=(CONVERSION_BASED_UNIT('INCH',#2)LENGTH_UNIT()NAMED_UNIT(#3));", "in"),
        ("#1=(PLANE_ANGLE_UNIT()NAMED_UNIT(*)SI_UNIT($,.RADIAN.));", None),
    ],
)
def test_step_einheit(einheit, erwartet):
    assert step.lesen(_step("AP242", einheit)).einheit == erwartet


def test_step_kommentar_und_zeichenkette_mit_semikolon():
    daten = "/* ; im Kommentar */\n#1=CARTESIAN_POINT('a;b''c',(1.5E1,-2.,3.));\n#2=CARTESIAN_POINT('',(0.,0.,0.));"
    k = step.lesen(_step("AP242", daten))
    assert k.huelle == (Decimal("15"), Decimal("2"), Decimal("3"))
    assert k.entitaeten == 2


def test_step_ohne_kopf():
    with pytest.raises(step.StepFehler, match="ISO-10303-21"):
        step.lesen(b"HEADER;")


def test_step_abgeschnitten():
    with pytest.raises(step.StepFehler, match="abgeschnitten"):
        step.lesen(b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=CARTESIAN_POINT('',(0.,0.,0.));")


def test_step_offene_zeichenkette():
    with pytest.raises(step.StepFehler, match="Zeichenkette"):
        step.lesen(b"ISO-10303-21;\nHEADER;\nFILE_NAME('offen);\nEND-ISO-10303-21;")


@pytest.mark.parametrize(
    ("wert", "text"),
    [(Decimal("40.000"), "40"), (Decimal("0.0204"), "0.02"), (Decimal("-0"), "0"), (Decimal("12.3456"), "12.346")],
)
def test_dezimal_text(wert, text):
    assert step.dezimal_text(wert) == text


def test_qif_buchse():
    k = qif.lesen((BEISPIELE / "buchse" / "buchse.qif").read_bytes())
    assert k.version == "3.0.0" and qif.hauptversion(k.version) == 3
    assert k.merkmale == 3 and k.merkmal_kennungen == ["1", "2", "3"]


@pytest.mark.parametrize(
    ("daten", "teil"),
    [
        (b"<Other/>", "Wurzel"),
        (b"<QIFDocument", "wohlgeformt"),
        (b'<?xml version="1.0"?><!DOCTYPE QIFDocument SYSTEM "x.dtd"><QIFDocument/>', "DOCTYPE"),
    ],
)
def test_qif_abgewiesen(daten, teil):
    with pytest.raises(qif.QifFehler, match=teil):
        qif.lesen(daten)


@pytest.mark.parametrize(("v", "h"), [("3.0.0", 3), ("2.1", 2), (None, None), ("x", None)])
def test_qif_hauptversion(v, h):
    assert qif.hauptversion(v) == h
