# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Das Konformitätskorpus (Spezifikation § 9): aktuell, vollständig, und die Referenzprüfung besteht es.

Anders als die Regeltests geht hier alles über Dateien: Ordnerform, Container und Leser.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import WURZEL

from konformitaet import bauen
from partask import cli, paket
from partask.pruefen import MELDUNGEN, pruefen

KORPUS = WURZEL / "konformitaet"
VERZEICHNIS = json.loads((KORPUS / "faelle.json").read_text(encoding="utf-8"))
FAELLE = VERZEICHNIS["cases"]


def _dateien(ordner: Path) -> dict[str, bytes]:
    teile = [ordner / "faelle.json", *sorted((ordner / "dokumente").rglob("*")),
             *sorted((ordner / "fingerabdruck").rglob("*"))]
    return {str(p.relative_to(ordner)): p.read_bytes() for p in teile if p.is_file()}


def test_korpus_reproduzierbar(tmp_path):
    bauen.bauen(tmp_path)
    neu, alt = _dateien(tmp_path), _dateien(KORPUS)
    assert sorted(neu) == sorted(alt), "konformitaet/bauen.py ausführen"
    assert [n for n in neu if neu[n] != alt[n]] == []


def test_jede_regel_im_korpus():
    gemeldet = {c for f in FAELLE for c in f.get("mustReport", [])}
    assert sorted(set(MELDUNGEN) - gemeldet) == []


@pytest.mark.parametrize("fall", FAELLE, ids=[f["id"] for f in FAELLE])
def test_referenzpruefung_besteht_korpus(fall):
    datei = KORPUS / fall["document"]
    if not fall["readable"]:
        with pytest.raises(paket.PaketFehler):
            paket.laden(datei)
        assert cli.main(["pruefen", str(datei)]) == 2
        return
    tb = paket.laden(KORPUS / fall["request"]).dokument if fall["request"] else None
    e = pruefen(paket.laden(datei), tb)
    codes = set(e.codes())
    assert set(fall["mustReport"]) <= codes, e.als_dict()
    if fall["onlyThese"]:
        assert codes == set(fall["mustReport"]), e.als_dict()
    assert e.gueltig is fall["valid"], e.als_dict()


@pytest.mark.parametrize("eintrag", VERZEICHNIS["fingerprints"], ids=lambda e: e["document"])
def test_fingerabdruecke(eintrag):
    assert paket.fingerabdruck(paket.laden(KORPUS / eintrag["document"]).dokument) == eintrag["sha256"]


NODE = shutil.which("node")
JS = """
const fs = require('fs'), crypto = require('crypto');
const c = v => v === null || typeof v !== 'object' ? JSON.stringify(v)
  : Array.isArray(v) ? '[' + v.map(c).join(',') + ']'
  : '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + c(v[k])).join(',') + '}';
const aus = process.argv.slice(1).map(p => crypto.createHash('sha256')
  .update(Buffer.from(c(JSON.parse(fs.readFileSync(p, 'utf8'))), 'utf8')).digest('hex'));
process.stdout.write(JSON.stringify(aus));
"""


@pytest.mark.skipif(NODE is None, reason="node fehlt")
def test_fingerabdruecke_gegen_ecmascript():
    """Zweiter, unabhängiger Rechner: dieselben SHA-256 aus ECMAScript (Vorlage von RFC 8785)."""
    eintraege = VERZEICHNIS["fingerprints"]
    lauf = subprocess.run([NODE, "-e", JS, *[str(KORPUS / e["document"]) for e in eintraege]],
                          capture_output=True, text=True, check=True, timeout=60)
    assert json.loads(lauf.stdout) == [e["sha256"] for e in eintraege]
