# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
from html.parser import HTMLParser

import pytest
from conftest import BEISPIELE, beispiel

from partask import paket, viewer
from partask.viewer import merkmal_text


class _Pruefer(HTMLParser):
    """Wohlgeformt genug: jedes geöffnete Element (außer leeren) wird geschlossen."""

    LEER = frozenset({"meta", "br", "link", "img", "hr", "input"})

    def __init__(self) -> None:
        super().__init__()
        self.stapel: list[str] = []
        self.fehler: list[str] = []
        self.texte: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.LEER:
            self.stapel.append(tag)

    def handle_endtag(self, tag):
        if not self.stapel or self.stapel[-1] != tag:
            self.fehler.append(f"</{tag}> erwartet </{self.stapel[-1] if self.stapel else '-'}>")
        else:
            self.stapel.pop()

    def handle_data(self, data):
        self.texte.append(data)


def _html(name: str, mit_antwort: bool = False, sprache: str = "de") -> str:
    tb = paket.laden(BEISPIELE / name / "request.json")
    aw = paket.laden(BEISPIELE / name / "response.json") if mit_antwort else None
    return viewer.seite(tb, aw, sprache)


def _pruefe(html: str) -> _Pruefer:
    p = _Pruefer()
    p.feed(html)
    p.close()
    return p


@pytest.mark.parametrize("sprache", ["de", "en", "es"])
@pytest.mark.parametrize(("name", "mit"), [("buchse", True), ("buchse", False), ("welle", False), ("flansch", False)])
def test_seite_wohlgeformt(name, mit, sprache):
    html = _html(name, mit, sprache)
    p = _pruefe(html)
    assert p.fehler == [] and p.stapel == []
    assert f'<html lang="{sprache}">' in html


def test_seite_ohne_netz_und_ohne_skript():
    html = _html("buchse", True)
    assert "<script" not in html
    assert not re.search(r"(src|href)\s*=", html)
    assert "url(" not in html and "@import" not in html


def test_seite_ohne_marke():
    """Das Blatt wird unter fremdem Namen weitergegeben (Hausregel 20)."""
    assert "irot" not in _html("buchse", True).lower().replace("irot.com/partask", "")


def test_seite_zeigt_inhalt_und_urteil():
    html = _html("buchse", True)
    for erwartet in ("Buchse", "1.4305", "Ø20 +0.021/0 (H7) mm", "⌭ 0.005", "Ra ≤ 0.8 µm", "M6-6H × 10",
                     "machbar mit Änderungen", "TOLERANCE_NOT_ACHIEVABLE", "Zylinderform 0,01 statt 0,005",
                     "Prüfsumme stimmt", "Unverbindliche Auskunft", "<td>Maß</td>", "<td>Gewinde</td>",
                     "<td>Oberfläche</td>", "<td>Geometrie</td>", "<td>Werkstoff</td>"):
        assert erwartet in html, erwartet


def test_grund_mit_bedeutung():
    assert "<code>TOLERANCE_NOT_ACHIEVABLE</code> (Toleranz mit dem verfügbaren Verfahren" in _html("buchse", True)
    assert "(la tolerancia no se puede mantener" in _html("buchse", True, "es")


def test_seite_englisch_und_spanisch():
    assert "feasible with changes" in _html("buchse", True, "en")
    assert "factible con cambios" in _html("buchse", True, "es")
    assert "Información no vinculante" in _html("buchse", True, "es")


def test_entwurf_zeigt_herkunft():
    html = _html("welle", sprache="es")
    assert "Borrador" in html and "agent · Página 1 · 71%" in html


def test_fremde_eingabe_wird_maskiert():
    dok, anh = beispiel("buchse")
    dok["part"]["designation"] = '<script>alert(1)</script>"'
    dok["features"][4]["designation"] = "<img src=x onerror=alert(1)>"
    html = viewer.seite(paket.aus_dokument(dok, anh))
    assert "<script>alert" not in html and "<img" not in html
    assert "&lt;script&gt;" in html and "&lt;img src=x" in html


def test_feste_texte_ohne_html_zeichen():
    """Die festen Texte des Viewers enthalten nichts, was maskiert werden müsste (Mutation dort ist gleichwertig)."""
    for eintrag in viewer.TEXTE.values():
        for text in eintrag.values():
            assert not set(text) & set("<>&\"'"), text


def test_falsche_pruefsumme_sichtbar():
    dok, anh = beispiel("buchse")
    anh["buchse.stp"] += b" "
    html = viewer.seite(paket.aus_dokument(dok, anh))
    assert "Prüfsumme falsch" in html and "ungültig" in html and "RQ031" in html


@pytest.mark.parametrize(
    ("merkmal", "text"),
    [
        ({"kind": "dimension", "nominal": "20", "upper": "0", "lower": "-0.021", "diameter": True, "unit": "mm"},
         "Ø20 0/−0.021 mm"),
        ({"kind": "dimension", "nominal": "120"}, "120"),
        ({"kind": "geometric", "characteristic": "position", "tolerance": "0.05", "datums": ["A", "B"],
          "modifiers": ["Ⓜ"]}, "⌖ 0.05 Ⓜ | A | B"),
        ({"kind": "roughness", "parameter": "Rz", "max": "6.3", "min": "1"}, "1 ≤ Rz ≤ 6.3 µm"),
        ({"kind": "thread", "designation": "M8x1-6g"}, "M8x1-6g"),
        ({"kind": "other", "description": "Fase 0,5×45°"}, "Fase 0,5×45°"),
    ],
)
def test_merkmal_text(merkmal, text):
    assert merkmal_text(merkmal) == text


def test_cli_ansehen(tmp_path):
    from partask import cli

    ziel = tmp_path / "b.html"
    assert cli.main(["ansehen", str(BEISPIELE / "buchse" / "request.json"), "--antwort",
                     str(BEISPIELE / "buchse" / "response.json"), "--sprache", "en", "-o", str(ziel)]) == 0
    assert "Shop response" in ziel.read_text()


def test_ungueltiger_teilbrief_wird_roh_gezeigt():
    dok, anh = beispiel("buchse")
    dok["features"] = "<b>kaputt</b>"
    html = viewer.seite(paket.aus_dokument(dok, anh))
    p = _pruefe(html)
    assert p.fehler == [] and "<pre>" in html and "&lt;b&gt;kaputt&lt;/b&gt;" in html and "<b>" not in html
    assert "entspricht nicht dem Schema" in html and "RQ001" in html


def test_ungueltige_antwort_unter_geordnetem_teilbrief():
    tb = paket.laden(BEISPIELE / "buchse" / "request.json")
    aw, _ = beispiel("buchse", "response.json")
    aw["perFeature"] = [None]
    html = viewer.seite(tb, paket.aus_dokument(aw), "en")
    assert "Ø20 +0.021/0 (H7) mm" in html and "RS001" in html and "<pre>" in html
    assert _pruefe(html).fehler == []
