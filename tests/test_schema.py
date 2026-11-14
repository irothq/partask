# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import importlib.util
import json

import pytest
from conftest import BEISPIELE, beispiel, pruefe
from jsonschema import Draft202012Validator

import partask.pruefen as pruefen_modul
from partask import modell, schema_bauen


def test_schema_dateien_aktuell():
    """Die eingecheckten Dateien entsprechen dem Modell (eine Quelle, kein Handschreiben)."""
    for name, text in schema_bauen.dateien().items():
        datei = schema_bauen.ORDNER / name
        assert datei.read_text(encoding="utf-8") == text, f"{name} veraltet: partask schema ausführen"


@pytest.mark.parametrize("schema", [modell.schema_teilbrief(), modell.schema_antwort()])
def test_schema_ist_gueltiges_2020_12(schema):
    Draft202012Validator.check_schema(schema)


def _alle_schluessel() -> set[str]:
    namen: set[str] = set()
    modell._schluessel(modell.schema_teilbrief(), namen)
    modell._schluessel(modell.schema_antwort(), namen)
    return namen


def test_kontext_kennt_jeden_schluessel():
    kontext = modell.kontext()["@context"]
    fehlend = sorted(n for n in _alle_schluessel() if n not in kontext)
    assert fehlend == []


def test_kontext_iris_im_vokabular():
    for name, wert in modell.kontext()["@context"].items():
        if name.startswith("@") or name in ("pa", "xsd", "id"):
            continue
        iri = wert["@id"] if isinstance(wert, dict) else wert
        assert iri.startswith("pa:"), name


def test_beschriftung_vollstaendig_in_drei_sprachen():
    for name in sorted(_alle_schluessel()):
        eintrag = modell.BESCHRIFTUNG.get(name)
        assert eintrag, f"keine Beschriftung für {name}"
        assert set(eintrag) == {"de", "en", "es"}, name


def test_kein_schluessel_des_formats_ist_verboten():
    """Die Sperre für Preis/Werkstattprofil darf das eigene Format nicht treffen."""
    for name in _alle_schluessel():
        assert not pruefen_modul._GESCHAEFT_TEIL.search(name), name
        assert not pruefen_modul._GESCHAEFT_GANZ.match(name), name
        assert not pruefen_modul._WERKSTATT.search(name), name


def _ohne_beschreibung(wert):
    if isinstance(wert, dict):
        return {k: _ohne_beschreibung(v) for k, v in wert.items() if k != "description"}
    if isinstance(wert, list):
        return [_ohne_beschreibung(v) for v in wert]
    return wert


def test_schema_kennt_keinen_preis():
    """Außer im Beschreibungstext (»ohne Preis«) kommt kein Geschäfts- oder Werkstattwort vor."""
    text = json.dumps(_ohne_beschreibung([modell.schema_teilbrief(), modell.schema_antwort()]))
    for wort in ("price", "Preis", "currency", "machine", "capacity"):
        assert wort not in text


@pytest.mark.parametrize("name", ["buchse", "welle", "flansch"])
def test_beispiele_gueltig(name):
    dok, anhaenge = beispiel(name)
    e = pruefe(dok, anhaenge)
    assert e.gueltig, [b.als_dict() for b in e.befunde]
    assert not [b for b in e.befunde if b.stufe == "WARNUNG"], [b.als_dict() for b in e.befunde]


def test_beispiel_antwort_gueltig(antwort):
    aw, tb = antwort
    e = pruefe(aw, teilbrief=tb)
    assert e.gueltig and e.befunde == [], [b.als_dict() for b in e.befunde]


def test_beispiele_reproduzierbar(tmp_path):
    """Neu erzeugt (in einen leeren Ordner) = eingecheckt; sonst wurde ein Beispiel von Hand geändert."""
    spec = importlib.util.spec_from_file_location("bauen", BEISPIELE / "bauen.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    for p in modul.schreiben(tmp_path):
        rel = p.relative_to(tmp_path)
        assert p.read_bytes() == (BEISPIELE / rel).read_bytes(), rel
