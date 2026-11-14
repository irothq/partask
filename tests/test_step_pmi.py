# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Semantische PMI aus STEP AP242 → Merkmale.

Die STEP-Datei unten ist von Hand geschrieben (erfundenes Teil) und deckt beide Schreibweisen ab, die
in der Praxis vorkommen: einfache und zusammengesetzte Instanzen, Maß als ``LENGTH_MEASURE_WITH_UNIT``
und als ``MEASURE_REPRESENTATION_ITEM``. Die erwarteten Merkmale stehen ebenfalls von Hand daneben.
Offen: Abgleich mit öffentlichen Prüfmodellen (NIST MBE PMI) – braucht die Erlaubnis zum Herunterladen.
"""

from __future__ import annotations

import pytest
from conftest import pruefe

from partask import step, step_pmi
from partask.erzeugen import erzeugen_aus_bytes

STEP_PMI = b"""ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('PMI-Probe'),'2;1');
FILE_NAME('pmi.stp','2026-11-12T09:00:00',(''),(''),'','handgeschrieben','');
FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }'));
ENDSEC;
DATA;
#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));
#2=(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.));
#3=(CONVERSION_BASED_UNIT('DEGREE',#4)NAMED_UNIT(*)PLANE_ANGLE_UNIT());
#4=PLANE_ANGLE_MEASURE_WITH_UNIT(PLANE_ANGLE_MEASURE(0.0174532925),#2);
#5=PRODUCT_DEFINITION_SHAPE('','',#6);
#6=PRODUCT_DEFINITION('pmi','',#7,#8);
#9=CARTESIAN_POINT('',(0.,0.,0.));
#10=CARTESIAN_POINT('',(40.,40.,60.));
#20=SHAPE_ASPECT('Bohrung','',#5,.T.);
#21=SHAPE_ASPECT('Absatz','',#5,.T.);
#22=SHAPE_ASPECT('Stirn A','',#5,.T.);
#23=SHAPE_ASPECT('Stirn B','',#5,.F.);
#24=SHAPE_ASPECT('Fase','',#5,.T.);
#25=SHAPE_ASPECT('Mantel','',#5,.T.);
/* P1: Durchmesser 20, nur Toleranzklasse H7 */
#100=DIMENSIONAL_SIZE(#20,'diameter');
#101=DIMENSIONAL_CHARACTERISTIC_REPRESENTATION(#100,#102);
#102=SHAPE_DIMENSION_REPRESENTATION('',(#103),#999);
#103=LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(20.),#1);
#104=PLUS_MINUS_TOLERANCE(#105,#100);
#105=LIMITS_AND_FITS('H','','7','ISO 286-1');
/* P2: Durchmesser 40, Abmasse 0/-0.025, Masse als zusammengesetzte Instanz */
#110=DIMENSIONAL_SIZE(#21,'diameter');
#111=DIMENSIONAL_CHARACTERISTIC_REPRESENTATION(#110,#112);
#112=SHAPE_DIMENSION_REPRESENTATION('',(#113),#999);
#113=(LENGTH_MEASURE_WITH_UNIT()MEASURE_REPRESENTATION_ITEM()MEASURE_WITH_UNIT(LENGTH_MEASURE(40.),#1)
  REPRESENTATION_ITEM('nominal value'));
#114=PLUS_MINUS_TOLERANCE(#115,#110);
#115=TOLERANCE_VALUE(#116,#117);
#116=(LENGTH_MEASURE_WITH_UNIT()MEASURE_REPRESENTATION_ITEM()MEASURE_WITH_UNIT(LENGTH_MEASURE(-0.025),#1)
  REPRESENTATION_ITEM('lower limit'));
#117=(LENGTH_MEASURE_WITH_UNIT()MEASURE_REPRESENTATION_ITEM()MEASURE_WITH_UNIT(LENGTH_MEASURE(0.),#1)
  REPRESENTATION_ITEM('upper limit'));
/* P3: Abstand 25 +/-0.1 zwischen zwei Stirnflaechen, Masse als MEASURE_REPRESENTATION_ITEM */
#120=DIMENSIONAL_LOCATION('linear distance','',#22,#23);
#121=DIMENSIONAL_CHARACTERISTIC_REPRESENTATION(#120,#122);
#122=SHAPE_DIMENSION_REPRESENTATION('',(#123),#999);
#123=MEASURE_REPRESENTATION_ITEM('nominal value',LENGTH_MEASURE(25.),#1);
#124=PLUS_MINUS_TOLERANCE(#125,#120);
#125=TOLERANCE_VALUE(#126,#127);
#126=MEASURE_REPRESENTATION_ITEM('lower limit',LENGTH_MEASURE(-0.1),#1);
#127=MEASURE_REPRESENTATION_ITEM('upper limit',LENGTH_MEASURE(0.1),#1);
/* P4: Fasenwinkel 45 Grad, ohne Toleranz */
#130=ANGULAR_SIZE(#24,'angle',.EQUAL.);
#131=DIMENSIONAL_CHARACTERISTIC_REPRESENTATION(#130,#132);
#132=SHAPE_DIMENSION_REPRESENTATION('',(#133),#999);
#133=PLANE_ANGLE_MEASURE_WITH_UNIT(PLANE_ANGLE_MEASURE(45.),#3);
/* ohne Nennwert: muss ausgelassen werden */
#140=DIMENSIONAL_SIZE(#25,'diameter');
/* Bezuege A und B */
#200=DATUM('','',#5,.F.,'A');
#201=DATUM('','',#5,.F.,'B');
#202=DATUM_REFERENCE_COMPARTMENT('','',#5,.F.,#200,$);
#203=DATUM_REFERENCE_COMPARTMENT('','',#5,.F.,#201,$);
#204=DATUM_SYSTEM('','',#5,.F.,(#202,#203));
/* P5: Zylinderform 0.005, einfache Instanz */
#300=CYLINDRICITY_TOLERANCE('Zylinderform.1','',#301,#25);
#301=LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.005),#1);
/* P6: Rechtwinkligkeit 0.02 zu A|B mit Maximum-Material, zusammengesetzte Instanz */
#310=(GEOMETRIC_TOLERANCE('','',#311,#21)GEOMETRIC_TOLERANCE_WITH_DATUM_REFERENCE((#204))
  GEOMETRIC_TOLERANCE_WITH_MODIFIERS((.MAXIMUM_MATERIAL_REQUIREMENT.))PERPENDICULARITY_TOLERANCE());
#311=LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.02),#1);
/* kaputte Instanz: wird uebersprungen */
#400=FLATNESS_TOLERANCE('','',#401;
ENDSEC;
END-ISO-10303-21;
"""

ERWARTET = [
    {"kind": "dimension", "nominal": "20", "unit": "mm", "diameter": True, "fitClass": "H7"},
    {"kind": "dimension", "nominal": "40", "unit": "mm", "diameter": True, "upper": "0", "lower": "-0.025"},
    {"kind": "dimension", "nominal": "25", "unit": "mm", "upper": "0.1", "lower": "-0.1"},
    {"kind": "dimension", "nominal": "45", "unit": "deg"},
    {"kind": "geometric", "characteristic": "cylindricity", "tolerance": "0.005"},
    {"kind": "geometric", "characteristic": "perpendicularity", "tolerance": "0.02", "datums": ["A", "B"],
     "modifiers": ["Ⓜ"]},
]
QUELLEN = ["#100", "#110", "#120", "#130", "#300", "#310"]


def _ohne_kennung(m: dict) -> dict:
    return {k: v for k, v in m.items() if k not in ("id", "source")}


def test_pmi_merkmale_wie_von_hand_erwartet():
    e = step_pmi.lesen(STEP_PMI)
    assert [_ohne_kennung(m) for m in e.merkmale] == ERWARTET
    assert [m["id"] for m in e.merkmale] == ["P1", "P2", "P3", "P4", "P5", "P6"]
    assert [m["source"] for m in e.merkmale] == [{"kind": "pmi", "text": q} for q in QUELLEN]
    assert e.hinweise == ["1 PMI-Elemente ohne lesbaren Wert ausgelassen"]


def test_kopf_zaehlt_dieselben_elemente():
    assert step.lesen(STEP_PMI).pmi["DIMENSIONAL_SIZE"] == 3


def test_einheit_meter_wird_in_mm_umgerechnet():
    daten = STEP_PMI.replace(b"SI_UNIT(.MILLI.,.METRE.)", b"SI_UNIT($,.METRE.)").replace(
        b"LENGTH_MEASURE(20.)", b"LENGTH_MEASURE(0.02)")
    assert step_pmi.lesen(daten).merkmale[0]["nominal"] == "20"


def test_zoll_bleibt_zoll():
    daten = STEP_PMI.replace(b"(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))",
                             b"(CONVERSION_BASED_UNIT('INCH',#5)LENGTH_UNIT()NAMED_UNIT(*))")
    assert step_pmi.lesen(daten).merkmale[1]["unit"] == "in"


def test_einfache_toleranz_mit_bezug_in_der_instanz():
    daten = STEP_PMI.replace(b"#300=CYLINDRICITY_TOLERANCE('Zylinderform.1','',#301,#25);",
                             b"#300=PARALLELISM_TOLERANCE('','',#301,#25,(#204));")
    m = step_pmi.lesen(daten).merkmale[4]
    assert m["characteristic"] == "parallelism" and m["datums"] == ["A", "B"]


@pytest.mark.parametrize("kaputt", [b"", b"#1=;", b"#1=X(((;", b"#1=(A(1)B(;", b"#1=A('x);"])
def test_kaputte_instanzen_werden_uebersprungen(kaputt):
    daten = STEP_PMI.replace(b"#9=CARTESIAN_POINT('',(0.,0.,0.));", kaputt)
    with pytest.raises(step.StepFehler) if kaputt == b"#1=A('x);" else _nichts():
        assert len(step_pmi.lesen(daten).merkmale) == 6


class _nichts:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_konverter_nimmt_pmi_statt_zeichnung():
    entwurf = erzeugen_aus_bytes(step_datei=("pmi.stp", STEP_PMI), jetzt="2026-11-12T09:00:00+01:00",
                                 kennung="urn:uuid:00000000-0000-4000-8000-000000000042")
    merkmale = entwurf.dokument["features"]
    assert [_ohne_kennung(m) for m in merkmale] == ERWARTET
    assert any("6 Merkmale aus dem semantischen PMI" in h for h in entwurf.hinweise)
    e = pruefe(entwurf.dokument, entwurf.anhaenge)
    assert e.gueltig, e.als_dict()
    assert "RQ012" in e.codes()  # P1 nur mit Toleranzklasse
