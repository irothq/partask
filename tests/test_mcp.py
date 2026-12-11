# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Der MCP-Server von außen, über einen echten MCP-Client im Speicher (kein Netz)."""

from __future__ import annotations

import base64
import json

import anyio
import pdfbau
import pytest
from conftest import BEISPIELE, beispiel
from mcp.client.client import Client

from partask import mcp_server, paket

WERKZEUGE = {"partask_vorlage", "partask_aus_zeichnung", "partask_pruefen", "partask_zusammenfassen",
             "partask_bewerten", "antwort_erstellen", "antwort_pruefen"}


async def _rufen(name: str, argumente: dict):
    async with Client(mcp_server.server()) as c:
        return await c.call_tool(name, argumente)


def rufen(name: str, argumente: dict):
    return anyio.run(_rufen, name, argumente)


def test_werkzeuge_und_keine_geschaeftswerkzeuge():
    async def liste():
        async with Client(mcp_server.server()) as c:
            return await c.list_tools()

    namen = {t.name for t in anyio.run(liste).tools}
    assert namen == WERKZEUGE
    for n in namen:
        for wort in ("preis", "price", "order", "bestell", "quote", "angebot", "shop", "werkstatt_suche"):
            assert wort not in n


def test_vorlage_ist_gueltiger_entwurf():
    r = rufen("partask_vorlage", {"sprache": "es"})
    assert not r.is_error
    d = r.structured_content
    assert d["language"] == "es" and d["status"] == "draft"
    p = rufen("partask_pruefen", {"dokument": d}).structured_content
    assert p["valid"] is True


def test_aus_zeichnung_und_step():
    r = rufen("partask_aus_zeichnung", {
        "pdf_base64": base64.b64encode(pdfbau.zeichnung_welle()).decode(),
        "pdf_name": "welle.pdf",
        "step_base64": base64.b64encode((BEISPIELE / "buchse" / "buchse.stp").read_bytes()).decode(),
    })
    assert not r.is_error
    aus = r.structured_content
    assert aus["teilbrief"]["part"]["designation"] == "Welle"
    assert len(aus["teilbrief"]["features"]) == 5
    assert aus["pruefung"]["valid"] is True
    assert any("PMI" in h for h in aus["hinweise"])


@pytest.mark.parametrize(
    ("argumente", "satz"),
    [({}, "pdf_base64 oder step_base64"), ({"pdf_base64": "%%%"}, "kein gültiges Base64")],
)
def test_aus_zeichnung_fehler_lesbar(argumente, satz):
    r = rufen("partask_aus_zeichnung", argumente)
    assert r.is_error and satz in r.content[0].text


def test_pruefen_mit_anhaengen():
    dok, anh = beispiel("buchse")
    ok = rufen("partask_pruefen", {"dokument": dok,
                                      "anhaenge": {p: base64.b64encode(b).decode() for p, b in anh.items()}})
    assert ok.structured_content["valid"] is True and ok.structured_content["findings"] == []
    ohne = rufen("partask_pruefen", {"dokument": dok}).structured_content
    assert {f["code"] for f in ohne["findings"]} == {"RQ030"}


def test_pruefen_weist_preis_ab():
    dok, _ = beispiel("flansch")
    dok["quantities"][0]["price"] = "4.20"
    aus = rufen("partask_pruefen", {"dokument": dok}).structured_content
    assert aus["valid"] is False and "RQ070" in {f["code"] for f in aus["findings"]}


def test_zusammenfassen():
    dok, _ = beispiel("buchse")
    r = rufen("partask_zusammenfassen", {"dokument": dok, "sprache": "en"})
    text = r.content[0].text
    assert "Part: Buchse" in text and "- B1: Ø20 +0.021/0 (H7) mm [critical]" in text
    assert "Certificates: EN10204-3.1, EMPB, RoHS" in text
    assert "Delivery: 2027-01-15 … 2027-03-15" in text


def test_antwort_erstellen_hat_richtigen_bezug():
    tb, _ = beispiel("buchse")
    r = rufen("antwort_erstellen", {
        "teilbrief": tb,
        "verdict": "feasible_with_changes",
        "responder": {"organization": "Werkstatt"},
        "per_feature": [{"feature": "B3", "verdict": "feasible_with_changes", "reason": "TOLERANCE_NOT_ACHIEVABLE",
                         "proposedChange": {"text": "0,01"}}],
        "valid_until": "2099-01-01",
    }).structured_content
    a = r["antwort"]
    assert a["inResponseTo"] == {"id": tb["id"], "sha256": paket.fingerabdruck(tb)}
    assert a["nonBinding"] is True
    assert r["pruefung"]["valid"] is True and r["pruefung"]["findings"] == []
    gegen = rufen("antwort_pruefen", {"antwort": a, "teilbrief": tb}).structured_content
    assert gegen["valid"] is True


def test_antwort_erstellen_meldet_widerspruch():
    tb, _ = beispiel("buchse")
    r = rufen("antwort_erstellen", {
        "teilbrief": tb, "verdict": "feasible", "responder": {"organization": "W"},
        "per_feature": [{"feature": "B9", "verdict": "not_feasible", "reason": "OTHER"}],
    }).structured_content
    codes = {f["code"] for f in r["pruefung"]["findings"]}
    assert {"RS020", "RS012"} <= codes and r["pruefung"]["valid"] is False


def test_ressourcen():
    async def lesen():
        async with Client(mcp_server.server()) as c:
            uris = {str(r.uri) for r in (await c.list_resources()).resources}
            schema = json.loads((await c.read_resource("partask://schema/request")).contents[0].text)
            gruende = json.loads((await c.read_resource("partask://gruende")).contents[0].text)
            return uris, schema, gruende

    uris, schema, gruende = anyio.run(lesen)
    assert uris == {"partask://schema/request", "partask://schema/response", "partask://context",
                    "partask://gruende"}
    assert schema["title"] == "PartAsk Request" and "TOLERANCE_NOT_ACHIEVABLE" in gruende


def test_stdio_ende_zu_ende():
    """Echter Prozess über stdio: Entwurf erzeugen, Menge setzen, ausstellen, prüfen – wie ein Agent."""
    import sys

    from conftest import WURZEL
    from mcp.client.stdio import StdioServerParameters

    parameter = StdioServerParameters(command=sys.executable, args=["-m", "partask.cli", "mcp"], cwd=str(WURZEL))

    async def ablauf():
        async with Client(parameter) as c:
            r = await c.call_tool("partask_aus_zeichnung", {
                "pdf_base64": base64.b64encode(pdfbau.zeichnung_welle()).decode(), "pdf_name": "welle.pdf"})
            tb = r.structured_content["teilbrief"]
            tb["quantities"] = [{"quantity": "200", "unit": "C62"}]
            tb["delivery"] = {"firstDate": "2099-01-15"}
            for m in tb["features"]:
                m["source"]["confidence"] = 1.0  # ein Mensch hat bestätigt
            for teil in (tb["part"], tb["material"], tb["generalTolerance"], *tb["treatments"]):
                teil["source"]["confidence"] = 1.0
            tb["status"] = "issued"
            return (await c.call_tool("partask_pruefen", {"dokument": tb})).structured_content

    aus = anyio.run(ablauf)
    assert aus["valid"] is True
    assert {f["code"] for f in aus["findings"]} == {"RQ012", "RQ030"}  # Klasse h6 ungelöst; PDF nicht mitgeschickt


def test_zu_grosser_anhang(monkeypatch):
    monkeypatch.setattr(mcp_server, "HOECHSTE_ANHANG", 10)
    r = rufen("partask_aus_zeichnung", {"pdf_base64": base64.b64encode(b"x" * 11).decode()})
    assert r.is_error and "größer" in r.content[0].text


@pytest.mark.parametrize("werkzeug", ["partask_zusammenfassen", "antwort_erstellen"])
@pytest.mark.parametrize("dok", [{"@type": "Request", "features": [{"id": 1}]}, {"x": float("nan")}, {}])
def test_ungueltiger_teilbrief_gibt_lesbaren_fehler(werkzeug, dok):
    argumente = {"dokument": dok} if werkzeug == "partask_zusammenfassen" else {
        "teilbrief": dok, "verdict": "feasible", "responder": {"organization": "W"}}
    r = rufen(werkzeug, argumente)
    assert r.is_error and "Schema" in r.content[0].text
