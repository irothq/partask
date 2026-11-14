# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys

import pdfbau
from conftest import BEISPIELE, WURZEL


def _modul(name: str):
    spec = importlib.util.spec_from_file_location(name, WURZEL / "werkzeug" / f"{name}.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_piloto_zeigt_nur_zahlen(tmp_path):
    ein = tmp_path / "kunde_geheim"
    ein.mkdir()
    (ein / "Geheimkunde-Welle-4711.pdf").write_bytes(pdfbau.zeichnung_welle())
    (ein / "Geheimkunde-Welle-4711.stp").write_bytes((BEISPIELE / "buchse" / "buchse.stp").read_bytes())
    (ein / "scan.pdf").write_bytes(pdfbau.pdf([[]]))
    aus = tmp_path / "aus"
    lauf = subprocess.run([sys.executable, "-I", str(WURZEL / "werkzeug" / "piloto.py"), str(ein), str(aus)],
                          capture_output=True, text=True, check=True)
    for geheim in ("Geheimkunde", "Welle", "4711", "C45", "Z-100", "kunde_geheim"):
        assert geheim not in lauf.stdout
    zahlen = json.loads(lauf.stdout)
    assert zahlen["planos"] == 2 and zahlen["con_step"] == 1 and zahlen["sin_capa_de_texto"] == 1
    assert zahlen["borradores_validos"] == 2
    assert zahlen["cajetin_leido"]["material"] == "1/2"
    assert zahlen["caracteristicas_por_plano"] == {"min": 0, "max": 5, "total": 5}
    assert (aus / "01" / "request.json").exists() or (aus / "02" / "request.json").exists()


def test_piloto_verweigert_volle_ausgabe(tmp_path):
    aus = tmp_path / "aus"
    aus.mkdir()
    (aus / "alt.txt").write_text("x")
    lauf = subprocess.run([sys.executable, "-I", str(WURZEL / "werkzeug" / "piloto.py"), str(tmp_path), str(aus)],
                          capture_output=True, text=True)
    assert lauf.returncode == 2 and "no está vacía" in lauf.stderr


def test_messen_mit_eigener_wahrheit(tmp_path):
    """Das Messwerkzeug selbst: eine Zeichnung, deren Wahrheit hier von Hand steht (nicht vom Extraktor)."""
    (tmp_path / "w.pdf").write_bytes(pdfbau.zeichnung_welle())
    wahrheit = {
        "schriftfeld": {"benennung": "Welle", "index": "C", "werkstoff": "C45+N", "allgemeintoleranz": "ISO 2768-mK"},
        "merkmale": [
            {"seite": 1, "bbox": [300, 102, 400, 112], "text": "Ø25 -0,020/-0,041", "art": "durchmesser"},
            {"seite": 1, "bbox": [420, 202, 460, 212], "text": "120 ±0,1", "art": "laenge"},
            {"seite": 1, "bbox": [350, 402, 380, 412], "text": "Ø22,5", "art": "durchmesser"},
        ],
    }
    (tmp_path / "w.json").write_text(json.dumps(wahrheit))
    ergebnis = _modul("messen").messen(tmp_path)
    assert ergebnis["schriftfeld"] == {"allgemeintoleranz": "1/1", "benennung": "1/1", "index": "1/1",
                                       "werkstoff": "1/1"}
    assert ergebnis["abdeckung_toleriert"] == "2/2" and ergebnis["abdeckung_gesamt"] == "2/3"
    assert ergebnis["genauigkeit"] == "2/6"  # 5 Merkmale + 1 Härte gelesen, 2 davon in der Wahrheit
