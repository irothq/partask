# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Misst den eigenen PDF-Extraktor gegen einen Ordner mit Wahrheitsdateien.

Aufruf: ``.venv/bin/python werkzeug/messen.py <ordner>``. Der Ordner enthält Paare
``name.pdf`` + ``name.json`` im Wahrheitsformat von Erstmuster (``schriftfeld``, ``merkmale``
mit ``seite``/``bbox``/``text``/``art``). Gelesen wird nur; nichts wird kopiert.

Ausgabe je Feld: richtig/gesamt. Für Merkmale:

* **Abdeckung gesamt** – gefundene Wahrheitsmerkmale / alle (auch untolerierte Maße, die der
  Extraktor absichtlich nicht übernimmt),
* **Abdeckung toleriert** – nur die Merkmale mit Toleranzangabe (das Ziel des Extraktors),
* **Genauigkeit** – Funde, die auf ein Wahrheitsmerkmal fallen / alle Funde.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from partask.erzeugen import erzeugen


def _ueberlappt(a: list[float], b: list[float]) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


TOLERIERTE_ARTEN = {"form_lage", "gewinde", "rauheit", "haerte", "schicht"}


def _ist_toleriert(wahr: dict) -> bool:
    """Aus der Wahrheit entschieden, nicht aus dem Extraktor (die Erwartung darf nicht vom Prüfling kommen)."""
    text = wahr["text"]
    return (
        wahr.get("art") in TOLERIERTE_ARTEN
        or "±" in text
        or bool(re.search(r"\d\s*/\s*[-+]?\d", text))
        or "max" in text.lower()
        or bool(re.search(r"\s[A-Za-z]{1,2}\d{1,2}$", text))
    )


def messen(ordner: Path) -> dict:
    felder = Counter()
    gesamt = 0
    wahr_alle = wahr_tol = treffer_alle = treffer_tol = 0
    funde = funde_treffer = 0
    fehlend: Counter[str] = Counter()
    for js in sorted(ordner.glob("*.json")):
        pdf = js.with_suffix(".pdf")
        if not pdf.exists():
            continue
        wahr = json.loads(js.read_text(encoding="utf-8"))
        gesamt += 1
        dok = erzeugen(zeichnung=pdf, jetzt="2026-11-06T00:00:00+01:00").dokument
        sf = wahr.get("schriftfeld", {})
        teil = dok.get("part", {})
        w = dok.get("material", {})
        g = dok.get("generalTolerance", {})
        gelesen = {
            "benennung": teil.get("designation"),
            "teilenummer": teil.get("partNumber"),
            "index": teil.get("drawing", {}).get("revision"),
            "werkstoff": (w.get("designation", "") + w.get("condition", "")) or None,
            "allgemeintoleranz": f"{g['standard']}-{g['designation']}" if g.get("designation") else None,
        }
        for k, soll in sf.items():
            felder[(k, gelesen.get(k) == soll)] += 1
        gelesen_alle = dok.get("features", []) + dok.get("treatments", [])
        eigene = [(x["source"]["page"], x["source"]["bbox"]) for x in gelesen_alle]
        funde += len(eigene)
        getroffen: set[int] = set()
        for m in wahr.get("merkmale", []):
            tol = _ist_toleriert(m)
            wahr_alle += 1
            wahr_tol += tol
            hit = [i for i, (s, b) in enumerate(eigene) if s == m["seite"] and _ueberlappt(b, m["bbox"])]
            if hit:
                treffer_alle += 1
                treffer_tol += tol
                getroffen.update(hit)
            elif tol:
                fehlend[m["text"]] += 1
        funde_treffer += len(getroffen)
    return {
        "zeichnungen": gesamt,
        "schriftfeld": {k: f"{felder[(k, True)]}/{felder[(k, True)] + felder[(k, False)]}"
                        for k in sorted({k for k, _ in felder})},
        "abdeckung_gesamt": f"{treffer_alle}/{wahr_alle}",
        "abdeckung_toleriert": f"{treffer_tol}/{wahr_tol}",
        "genauigkeit": f"{funde_treffer}/{funde}",
        "toleriert_nicht_gefunden": dict(fehlend.most_common(10)),
    }


if __name__ == "__main__":
    print(json.dumps(messen(Path(sys.argv[1])), ensure_ascii=False, indent=2))
