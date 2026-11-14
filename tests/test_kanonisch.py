# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Kanonische Form nach RFC 8785 (JCS) und Laden nach I-JSON (RFC 7493).

Die Erwartungen stammen aus dem RFC (Anhang B, § 3.2.3) und aus einem zweiten, unabhängigen
Rechner: ECMAScript selbst (node), dessen ``JSON.stringify`` und Standard-Sortierung die
Vorlage des RFC sind. Fehlt node, laufen nur die Fälle aus dem RFC.
"""

from __future__ import annotations

import json
import random
import shutil
import struct
import subprocess

import pytest
from conftest import beispiel, pruefe

from partask import paket
from partask.paket import PaketFehler, json_lesen, kanonisch

# RFC 8785 Anhang B: IEEE-754-Bitmuster → erwartete Darstellung.
RFC_ZAHLEN = [
    ("0000000000000000", "0"),
    ("8000000000000000", "0"),
    ("0000000000000001", "5e-324"),
    ("8000000000000001", "-5e-324"),
    ("7fefffffffffffff", "1.7976931348623157e+308"),
    ("ffefffffffffffff", "-1.7976931348623157e+308"),
    ("4340000000000000", "9007199254740992"),
    ("c340000000000000", "-9007199254740992"),
    ("4430000000000000", "295147905179352830000"),
    ("44b52d02c7e14af5", "9.999999999999997e+22"),
    ("44b52d02c7e14af6", "1e+23"),
    ("44b52d02c7e14af7", "1.0000000000000001e+23"),
    ("444b1ae4d6e2ef4e", "999999999999999700000"),
    ("444b1ae4d6e2ef4f", "999999999999999900000"),
    ("444b1ae4d6e2ef50", "1e+21"),
    ("3eb0c6f7a0b5ed8c", "9.999999999999997e-7"),
    ("3eb0c6f7a0b5ed8d", "0.000001"),
    ("41b3de4355555553", "333333333.3333332"),
    ("41b3de4355555554", "333333333.33333325"),
    ("41b3de4355555555", "333333333.3333333"),
    ("41b3de4355555556", "333333333.3333334"),
    ("41b3de4355555557", "333333333.33333343"),
    ("becbf647612f3696", "-0.0000033333333333333333"),
    ("43143ff3c1cb0959", "1424953923781206.2"),
]


def _aus_bits(hexa: str) -> float:
    return struct.unpack(">d", bytes.fromhex(hexa))[0]


@pytest.mark.parametrize(("bits", "text"), RFC_ZAHLEN)
def test_zahlen_wie_rfc_8785(bits, text):
    assert kanonisch(_aus_bits(bits)) == text.encode()


def test_beispiel_aus_rfc_8785():
    """RFC 8785 § 3.2.3: Eingabe und kanonische Ausgabe."""
    eingabe = (
        '{"numbers": [333333333.33333329, 1E30, 4.50, 2e-3, 0.000000000000000000000000001],'
        ' "string": "\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/",'
        ' "literals": [null, true, false]}'
    )
    erwartet = (
        '{"literals":[null,true,false],"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],'
        '"string":"€$\\u000f\\nA\'B\\"\\\\\\\\\\"/"}'
    )
    assert kanonisch(json_lesen(eingabe)).decode() == erwartet


def test_schluessel_nach_utf16_sortiert():
    """RFC 8785 § 3.2.3: 😀 (U+1F600, Ersatzpaar D83D …) steht vor U+FB33 – anders als nach Codepunkten."""
    schluessel = ["€", "\r", "דּ", "1", "\U0001f600", "\u0080", "ö"]
    reihenfolge = list(json.loads(kanonisch(dict.fromkeys(schluessel, 0))))
    assert reihenfolge == ["\r", "1", "\u0080", "ö", "€", "\U0001f600", "דּ"]


def test_ganze_zahlen_und_gleitzahlen_gleich():
    assert kanonisch({"a": 1, "b": 1.0, "c": -0.0, "d": 100.0}) == b'{"a":1,"b":1,"c":0,"d":100}'


@pytest.mark.parametrize("wert", [float("nan"), float("inf"), float("-inf")])
def test_kein_nan_in_kanonischer_form(wert):
    with pytest.raises(PaketFehler):
        kanonisch({"x": wert})


def test_einzelnes_ersatzzeichen_abgewiesen():
    with pytest.raises(PaketFehler):
        kanonisch({"x": "\ud800"})


@pytest.mark.parametrize(
    "text",
    ['{"a": NaN}', '{"a": Infinity}', '{"a": -Infinity}', '{"a": 1e400}', '{"a": 9007199254740992}',
     '{"a": -9007199254740992}', '{"a": 1, "a": 2}'],
)
def test_laden_nach_i_json(text):
    with pytest.raises(ValueError):
        json_lesen(text)


def test_laden_grenze_eingeschlossen():
    assert json_lesen('{"a": 9007199254740991}') == {"a": 2**53 - 1}


def test_paket_mit_nan_nicht_lesbar(tmp_path):
    datei = tmp_path / "t.json"
    datei.write_text('{"@type": "Request", "x": NaN}')
    with pytest.raises(PaketFehler):
        paket.laden(datei)


def test_pruefung_ohne_kanonische_form_stuerzt_nicht():
    """Über MCP oder ERP kommt das Dokument ohne Laden herein: NaN muss ein Befund sein, kein Absturz."""
    dok, anh = beispiel("buchse")
    dok["features"][0]["source"] = {"kind": "agent", "confidence": float("nan")}
    e = pruefe(dok, anh)
    assert not e.gueltig and "RQ001" in e.codes() and e.fingerabdruck is None


# ------------------------------------------------------------ zweiter Rechner: ECMAScript

NODE = shutil.which("node")
JCS_JS = """
const c = v => v === null || typeof v !== 'object' ? JSON.stringify(v)
  : Array.isArray(v) ? '[' + v.map(c).join(',') + ']'
  : '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + c(v[k])).join(',') + '}';
let roh = ''; process.stdin.on('data', d => roh += d).on('end', () => {
  const ein = JSON.parse(roh);
  const zahlen = ein.bits.map(h => { const b = Buffer.from(h, 'hex'); return b.readDoubleBE(0); });
  process.stdout.write(JSON.stringify({zahlen: zahlen.map(c), dok: c(ein.dok)}));
});
"""


@pytest.mark.skipif(NODE is None, reason="node fehlt")
def test_gegen_ecmascript():
    zufall = random.Random(8785)
    bits = []
    while len(bits) < 3000:
        b = zufall.getrandbits(64).to_bytes(8, "big")
        x = struct.unpack(">d", b)[0]
        if x == x and abs(x) != float("inf"):
            bits.append(b.hex())
    bits += [struct.pack(">d", float(n) / d).hex() for n in range(-50, 50) for d in (1, 3, 7, 10, 1000)]
    dok, _ = beispiel("welle")
    dok["extensions"] = {"Größe": 1.5, "äb": [1e21, 1e-7, 123456789012345680000], "\U0001f600": "x", "דּ": 0}
    lauf = subprocess.run([NODE, "-e", JCS_JS], input=json.dumps({"bits": bits, "dok": dok}),
                          capture_output=True, text=True, check=True, timeout=60)
    js = json.loads(lauf.stdout)
    unsere = [kanonisch(_aus_bits(h)).decode() for h in bits]
    abweichend = [(h, u, j) for h, u, j in zip(bits, unsere, js["zahlen"], strict=True) if u != j]
    assert abweichend == []
    assert kanonisch(dok).decode() == js["dok"]
