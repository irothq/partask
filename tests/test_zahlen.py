# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Zahlen aus fremden Quellen (CSV, Zeichnungstext, CX-0129-Nachricht): nie NaN, nie Unendlich, nie ein Riese."""

from __future__ import annotations

import pytest

from partask.erp import cx0129
from partask.erzeugen import csvdatei
from partask.erzeugen.text import zahl


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [("0,02", "0.02"), ("−0,03", "-0.03"), ("+0,1", "0.1"), ("-.5", "-0.5"), ("0.", "0"), ("12", "12"),
     ("-0", "0"), ("007", "7"), ("0,000", "0")],
)
def test_zahl_gueltig(text, erwartet):
    assert zahl(text) == erwartet


@pytest.mark.parametrize(
    "text",
    ["NaN", "nan", "sNaN", "Infinity", "-Infinity", "inf", "1E5", "1e3", "1E5000000", "٣", "1 000", "1.234,5",
     "1,234.5", "5mm", "", "+", "-", ".", ",", "1.2.3", "0x10"],
)
def test_zahl_ungueltig(text):
    with pytest.raises(ValueError):  # jede Fassung von ValueError genügt, nur kein anderer Fehler
        zahl(text)


@pytest.mark.parametrize("wert", ["NaN", "sNaN", "Infinity", "1E5000000"])
def test_csv_nimmt_keine_nichtzahlen(wert):
    with pytest.raises(csvdatei.CsvFehler, match="keine Zahl"):
        csvdatei.lesen(f"kind;nominal\ndimension;{wert}\n".encode())


@pytest.mark.parametrize("menge", ["NaN", "sNaN", "Infinity", "-Infinity", "1E5000000", "1E16", "-1", "0", True, None])
def test_cx_menge_unbrauchbar_wird_ausgelassen(menge):
    d = cx0129.aus_cx({"rfqConfiguration": {"orderQuantity": {"quantityNumber": menge}}})
    assert "quantities" not in d


@pytest.mark.parametrize(("menge", "erwartet"), [("500", "500"), (1000, "1000"), ("2.50", "2.5"), ("1E3", "1000")])
def test_cx_menge_brauchbar(menge, erwartet):
    d = cx0129.aus_cx({"rfqConfiguration": {"orderQuantity": {"quantityNumber": menge}}})
    assert d["quantities"][0]["quantity"] == erwartet
