# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""MCP-Werkzeuge und Viewer mit Eingaben, die ein Agent oder ein Skript wirklich schickt."""

from __future__ import annotations

import base64

import pytest
from conftest import BEISPIELE, beispiel
from test_mcp import rufen

from partask import mcp_server, paket, viewer


def _text(r) -> str:
    return " ".join(getattr(c, "text", "") for c in r.content)


def test_base64_mit_zeilenumbruechen_wird_gelesen():
    # `base64 datei` auf Linux bricht nach 76 Zeichen um; so kommt der Text oft beim Agenten an.
    assert mcp_server._bytes("QUJD\nREVG\r\nR0g=\n", "x") == b"ABCDEFGH"
    assert mcp_server._bytes("QUJD REVG", "x") == b"ABCDEF"


def test_umgebrochenes_base64_bei_aus_zeichnung():
    roh = (BEISPIELE / "buchse" / "buchse.stp").read_bytes()
    kodiert = base64.encodebytes(roh).decode()  # mit Zeilenumbruch alle 76 Zeichen
    assert "\n" in kodiert[:-1]
    r = rufen("partask_aus_zeichnung", {"step_base64": kodiert})
    assert not r.is_error, _text(r)
    assert r.structured_content["pruefung"]["valid"] is True


def test_base64_mit_fremdem_zeichen_bleibt_fehler():
    with pytest.raises(mcp_server.WerkzeugFehler, match="Base64"):
        mcp_server._bytes("QUJD!REVG", "x")


def test_vorlage_mit_unbrauchbarem_sprachkuerzel():
    r = rufen("partask_vorlage", {"sprache": "klingon"})
    assert r.is_error
    assert "sprache" in _text(r)


def test_vorlage_mit_regionskuerzel_bleibt_gueltig():
    r = rufen("partask_vorlage", {"sprache": "pt-BR"})
    assert not r.is_error
    assert rufen("partask_pruefen", {"dokument": r.structured_content}).structured_content["valid"] is True


def test_zusammenfassen_in_nicht_unterstuetzter_sprache_sagt_es():
    dok, _ = beispiel("buchse")
    r = rufen("partask_zusammenfassen", {"dokument": dok, "sprache": "fr"})
    assert r.is_error
    assert "de, en, es" in _text(r)


def test_antwort_erstellen_mit_unbrauchbarem_sprachkuerzel():
    dok, _ = beispiel("buchse")
    r = rufen("antwort_erstellen", {"teilbrief": dok, "verdict": "feasible", "responder": {"organization": "W"},
                                    "sprache": "klingon"})
    assert r.is_error
    assert "sprache" in _text(r)


def test_viewer_mit_nicht_unterstuetzter_sprache_sagt_es():
    p = paket.laden(BEISPIELE / "buchse" / "request.json")
    with pytest.raises(ValueError, match="de, en, es"):
        viewer.seite(p, sprache="fr")
