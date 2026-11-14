# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Erzeugt das Konformitätskorpus unter ``konformitaet/`` (Spezifikation § 9).

Aufruf: ``.venv/bin/python konformitaet/bauen.py``. Der Test ``test_korpus_reproduzierbar``
verlangt, dass ein erneuter Lauf dieselben Bytes schreibt.

* ``faelle.json`` – das Verzeichnis: je Fall Dokument, ggf. Teilbrief, erwartete Codes, gültig ja/nein.
* ``dokumente/`` – je Fall ein Ordner in Ordnerform (Dokument + Anhänge) oder ein Container.
* ``fingerabdruck/`` – Dokumente mit Grenzfällen der kanonischen Form; ihr SHA-256 steht im Verzeichnis.

Erwartet wird von Hand: der Code neben jeder Veränderung (``faelle.py``), »gültig« aus der Stufe
der Regel, und für die unveränderten Beispiele die vollständige Liste der Codes.
"""

from __future__ import annotations

import copy
import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
sys.path.insert(0, str(WURZEL))

from konformitaet.faelle import FAELLE_AW, FAELLE_TB  # noqa: E402
from partask import paket  # noqa: E402
from partask.pruefen import FEHLER, MELDUNGEN  # noqa: E402

BEISPIELE = WURZEL / "beispiele"

# Unveränderte Beispiele: vollständige Liste der Codes, die ein Prüfer melden muss – und keine weiteren.
GRUNDFAELLE = [
    ("OK-buchse", "buchse", "request.json", None, []),
    ("OK-welle-entwurf", "welle", "request.json", None, ["RQ090"]),
    ("OK-flansch", "flansch", "request.json", None, []),
    ("OK-buchse-antwort", "buchse", "response.json", "request.json", []),
]

# Eingaben, die ein Leser abweisen muss (§ 2, § 4): Name → Dateien des Falls.
_TB = b'{"@context": "https://irot.com/partask/v0.1/context.jsonld", "@type": "Request", '
UNLESBAR: dict[str, dict[str, bytes]] = {
    "L-nan": {"request.json": _TB + b'"x": NaN}\n'},
    "L-infinity": {"request.json": _TB + b'"x": -Infinity}\n'},
    "L-doppelter-schluessel": {"request.json": _TB + b'"@type": "Request"}\n'},
    "L-ganzzahl-zu-gross": {"request.json": _TB + b'"x": 9007199254740992}\n'},
    "L-kein-objekt": {"request.json": b"[]\n"},
    "L-kein-utf8": {"request.json": _TB + b'"x": "\xff"}\n'},
}


def _container(eintraege: dict[str, bytes]) -> bytes:
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as archiv:
        for name, daten in eintraege.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 12, 0, 0, 0))
            archiv.writestr(info, daten)
    return puffer.getvalue()


UNLESBARE_CONTAINER: dict[str, bytes] = {
    "L-container-pfad-hinaus": _container({"request.json": _TB + b'"x": 1}', "../boese.stp": b"x"}),
    "L-container-ohne-dokument": _container({"buchse.stp": b"ISO-10303-21;"}),
    "L-container-kaputt": b"PK\x03\x04 kein zip",
}

# Grenzfälle der kanonischen Form (RFC 8785): Sortierung nach UTF-16, Zahlen wie ECMAScript.
JCS_DOKUMENT = {
    "@type": "Request",
    "extensions": {
        "zahlen": [0.1, 1.0, -0.0, 1e21, 1e-7, 1.2345678901234568e20, 5e-324, 0.000001, 333333333.33333329],
        "€": 1, "\r": 2, "דּ": 3, "1": 4, "\U0001f600": 5, "\u0080": 6, "ö": 7,
        "text": "\u0000\u001f\"\\/ ",
    },
}


def _lesen(name: str, datei: str) -> tuple[dict, dict[str, bytes]]:
    ordner = BEISPIELE / name
    dok = json.loads((ordner / datei).read_text(encoding="utf-8"))
    anhaenge = {a["path"]: (ordner / a["path"]).read_bytes() for a in dok.get("attachments", [])}
    return copy.deepcopy(dok), anhaenge


def _json(wert: dict) -> bytes:
    return (json.dumps(wert, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _ordner(ziel: Path, dateien: dict[str, bytes]) -> None:
    ziel.mkdir(parents=True)
    for pfad, daten in sorted(dateien.items()):
        if paket.sicherer_pfad(pfad):
            datei = ziel / pfad
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_bytes(daten)


def bauen(ziel: Path = HIER) -> list[dict]:
    dokumente = ziel / "dokumente"
    if dokumente.exists():
        shutil.rmtree(dokumente)
    faelle: list[dict] = []

    for kennung, name, datei, zu, codes in GRUNDFAELLE:
        dok, anh = _lesen(name, datei)
        dateien = {datei: _json(dok)} | anh
        if zu:
            tb, _ = _lesen(name, zu)
            dateien[zu] = _json(tb)
        _ordner(dokumente / kennung, dateien)
        faelle.append({"id": kennung, "document": f"dokumente/{kennung}/{datei}",
                       "request": f"dokumente/{kennung}/{zu}" if zu else None,
                       "readable": True, "valid": True, "mustReport": codes, "onlyThese": True})

    for code, mutation in FAELLE_TB:
        kennung = f"{code}-{mutation.__name__.removeprefix('m_')}"
        dok, anh = _lesen("buchse", "request.json")
        mutation(dok, anh)
        _ordner(dokumente / kennung, {"request.json": _json(dok)} | anh)
        faelle.append({"id": kennung, "document": f"dokumente/{kennung}/request.json", "request": None,
                       "readable": True, "valid": MELDUNGEN[code][0] != FEHLER, "mustReport": [code],
                       "onlyThese": False})

    for code, mutation in FAELLE_AW:
        kennung = f"{code}-{mutation.__name__.removeprefix('a_')}"
        aw, _ = _lesen("buchse", "response.json")
        tb, _ = _lesen("buchse", "request.json")
        ohne = mutation(aw, tb) == "ohne"
        dateien = {"response.json": _json(aw)}
        if not ohne:
            dateien["request.json"] = _json(tb)
        _ordner(dokumente / kennung, dateien)
        faelle.append({"id": kennung, "document": f"dokumente/{kennung}/response.json",
                       "request": None if ohne else f"dokumente/{kennung}/request.json",
                       "readable": True, "valid": MELDUNGEN[code][0] != FEHLER, "mustReport": [code],
                       "onlyThese": False})

    for kennung, dateien in UNLESBAR.items():
        _ordner(dokumente / kennung, dateien)
        faelle.append({"id": kennung, "document": f"dokumente/{kennung}/request.json", "request": None,
                       "readable": False})
    for kennung, daten in UNLESBARE_CONTAINER.items():
        (dokumente / kennung).mkdir(parents=True)
        (dokumente / kennung / "anfrage.partask").write_bytes(daten)
        faelle.append({"id": kennung, "document": f"dokumente/{kennung}/anfrage.partask", "request": None,
                       "readable": False})

    # Derselbe gültige Teilbrief als Container: muss dasselbe Ergebnis geben wie in Ordnerform.
    dok, anh = _lesen("buchse", "request.json")
    (dokumente / "OK-buchse-container").mkdir(parents=True)
    paket.packen(dokumente / "OK-buchse-container" / "buchse.partask", dok, anh)
    _zeit_festlegen(dokumente / "OK-buchse-container" / "buchse.partask")
    faelle.append({"id": "OK-buchse-container", "document": "dokumente/OK-buchse-container/buchse.partask",
                   "request": None, "readable": True, "valid": True, "mustReport": [], "onlyThese": True})

    fingerabdruck = ziel / "fingerabdruck"
    fingerabdruck.mkdir(exist_ok=True)
    (fingerabdruck / "jcs-grenzfaelle.json").write_bytes(_json(JCS_DOKUMENT))
    abdruecke = [{"document": "fingerabdruck/jcs-grenzfaelle.json", "sha256": paket.fingerabdruck(JCS_DOKUMENT)}]
    for kennung, name, datei, _zu, _codes in GRUNDFAELLE:
        dok, _ = _lesen(name, datei)
        abdruecke.append({"document": f"dokumente/{kennung}/{datei}", "sha256": paket.fingerabdruck(dok)})

    verzeichnis = {"specVersion": "0.1", "cases": faelle, "fingerprints": abdruecke}
    (ziel / "faelle.json").write_bytes(_json(verzeichnis))
    return faelle


def _zeit_festlegen(container: Path) -> None:
    """``packen`` schreibt die aktuelle Zeit in den ZIP; für gleiche Bytes je Lauf wird sie festgelegt."""
    with zipfile.ZipFile(container) as alt:
        eintraege = {i.filename: alt.read(i) for i in alt.infolist()}
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", compression=zipfile.ZIP_DEFLATED) as neu:
        for name, daten in eintraege.items():
            neu.writestr(zipfile.ZipInfo(name, date_time=(2026, 11, 12, 0, 0, 0)), daten,
                         compress_type=zipfile.ZIP_DEFLATED)
    container.write_bytes(puffer.getvalue())


if __name__ == "__main__":
    print(f"{len(bauen())} Fälle")
