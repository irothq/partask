# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Eigener Extraktor für Vektor-PDF-Zeichnungen (pdfplumber, MIT-Lizenz).

Ablauf: Wörter je Seite → Textstücke (waagrecht: gleiche Zeile, kleiner Abstand; senkrecht:
gleiche Spalte, von unten nach oben gelesen) → ``text.py`` macht daraus Merkmale, Behandlungen
und Schriftfeld. Bereiche (``bbox``) sind PDF-Punkte, Ursprung oben links: [x0, oben, x1, unten].

Gescannte Zeichnungen (keine Textebene) liefern einen leeren Fund mit Hinweis; OCR ist nicht
Teil dieser Referenzimplementierung (Erstmuster hat sie; Werk24 kann es).

Senkrechter Text: pdfplumber liefert die Zeichen eines um 90° gegen den Uhrzeigersinn
gedrehten Worts in umgekehrter Reihenfolge (»7H« für »H7«). Das wird hier zurückgedreht.
Für im Uhrzeigersinn gedrehten Text stimmt die Reihenfolge schon (``_senkrecht_umkehren``).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any

from . import text as t
from .fund import Fund

SICHERHEIT_MERKMAL = 0.8
SICHERHEIT_SCHRIFTFELD = 0.85
LUECKE = 12.0  # Punkte: größerer Abstand trennt Textstücke
ZEILE = 2.5  # Punkte: so weit dürfen Oberkanten in einer Zeile auseinanderliegen


@dataclass
class Stueck:
    text: str
    seite: int
    bbox: tuple[float, float, float, float]
    senkrecht: bool

    def herkunft(self, sicherheit: float) -> dict[str, Any]:
        return {
            "kind": "drawing",
            "page": self.seite,
            "bbox": [round(v, 1) for v in self.bbox],
            "confidence": sicherheit,
            "text": self.text[:500],
        }


def _vereinigen(woerter: list[dict]) -> tuple[float, float, float, float]:
    return (
        min(w["x0"] for w in woerter),
        min(w["top"] for w in woerter),
        max(w["x1"] for w in woerter),
        max(w["bottom"] for w in woerter),
    )


def _gruppieren(werte: list[dict], schluessel: str, toleranz: float) -> list[list[dict]]:
    gruppen: list[list[dict]] = []
    for w in sorted(werte, key=lambda w: w[schluessel]):
        if gruppen and abs(gruppen[-1][0][schluessel] - w[schluessel]) <= toleranz:
            gruppen[-1].append(w)
        else:
            gruppen.append([w])
    return gruppen


def _senkrecht_umkehren(wort: dict) -> str:
    zeichen = wort.get("chars") or []
    if len(zeichen) >= 2 and zeichen[0]["top"] < zeichen[-1]["top"]:
        # Zeichen laufen von oben nach unten, gelesen wird von unten nach oben
        return wort["text"][::-1]
    return wort["text"]


def stuecke(seite_nr: int, woerter: list[dict]) -> list[Stueck]:
    ergebnis: list[Stueck] = []
    waagrecht = [w for w in woerter if w.get("upright", True)]
    for zeile in _gruppieren(waagrecht, "top", ZEILE):
        zeile.sort(key=lambda w: w["x0"])
        aktuell = [zeile[0]]
        for w in zeile[1:]:
            if w["x0"] - aktuell[-1]["x1"] > LUECKE:
                ergebnis.append(Stueck(" ".join(x["text"] for x in aktuell), seite_nr, _vereinigen(aktuell), False))
                aktuell = [w]
            else:
                aktuell.append(w)
        ergebnis.append(Stueck(" ".join(x["text"] for x in aktuell), seite_nr, _vereinigen(aktuell), False))
    senkrecht = [w for w in woerter if not w.get("upright", True)]
    for spalte in _gruppieren(senkrecht, "x0", ZEILE):
        spalte.sort(key=lambda w: -w["bottom"])  # unten zuerst
        aktuell = [spalte[0]]
        for w in spalte[1:]:
            if aktuell[-1]["top"] - w["bottom"] > LUECKE:
                ergebnis.append(Stueck(" ".join(_senkrecht_umkehren(x) for x in aktuell), seite_nr,
                                       _vereinigen(aktuell), True))
                aktuell = [w]
            else:
                aktuell.append(w)
        ergebnis.append(Stueck(" ".join(_senkrecht_umkehren(x) for x in aktuell), seite_nr,
                               _vereinigen(aktuell), True))
    return ergebnis


def _rechts_daneben(label: Stueck, alle: list[Stueck]) -> Stueck | None:
    kandidaten = [
        s for s in alle
        if not s.senkrecht and s.seite == label.seite and s is not label
        and abs(s.bbox[1] - label.bbox[1]) <= ZEILE and s.bbox[0] > label.bbox[2]
    ]
    return min(kandidaten, key=lambda s: s.bbox[0], default=None)


def fund_aus_stuecken(alle: list[Stueck]) -> Fund:
    fund = Fund()
    verbraucht: set[int] = set()
    for s in alle:
        feld = t.schriftfeld_feld(s.text)
        if not feld:
            continue
        wert = _rechts_daneben(s, alle)
        if wert is None:
            continue
        verbraucht.update({id(s), id(wert)})
        herkunft = wert.herkunft(SICHERHEIT_SCHRIFTFELD)
        if feld == "designation" and "designation" not in fund.teil:
            fund.teil.update({"designation": wert.text, "source": herkunft})
        elif feld == "partNumber" and "partNumber" not in fund.teil:
            fund.teil["partNumber"] = wert.text
        elif feld == "drawing.number" and "number" not in fund.zeichnung:
            fund.zeichnung["number"] = wert.text
        elif feld == "drawing.revision" and "revision" not in fund.zeichnung:
            fund.zeichnung["revision"] = wert.text
        elif feld == "material" and fund.werkstoff is None:
            w = t.werkstoff_aus_text(wert.text)
            if w:
                fund.werkstoff = {**w, "source": herkunft}
        elif feld == "generalTolerance" and fund.allgemeintoleranz is None:
            a = t.allgemeintoleranz_aus_text(wert.text)
            if a:
                fund.allgemeintoleranz = {**a, "source": herkunft}
    for s in alle:
        if id(s) in verbraucht:
            continue
        if fund.allgemeintoleranz is None and (a := t.allgemeintoleranz_aus_text(s.text)):
            fund.allgemeintoleranz = {**a, "source": s.herkunft(SICHERHEIT_SCHRIFTFELD)}
            continue
        if m := t.merkmal_aus_text(s.text):
            fund.merkmale.append({**m, "source": s.herkunft(SICHERHEIT_MERKMAL)})
        elif b := t.behandlung_aus_text(s.text):
            fund.behandlungen.append({**b, "source": s.herkunft(SICHERHEIT_MERKMAL)})
    fund.merkmale.sort(key=lambda m: (m["source"]["page"], m["source"]["bbox"][1], m["source"]["bbox"][0]))
    return fund


class PdfExtraktor:
    name = "pdf-vektor"

    def lesen(self, daten: bytes) -> Fund:
        try:
            import pdfplumber
        except ImportError as fehler:  # pragma: no cover - Abhängigkeit fehlt
            raise RuntimeError("pdfplumber fehlt: pip install 'partask[pdf]'") from fehler
        alle: list[Stueck] = []
        with pdfplumber.open(io.BytesIO(daten)) as pdf:
            for nr, seite in enumerate(pdf.pages, start=1):
                woerter = seite.extract_words(extra_attrs=["upright"], return_chars=True)
                alle.extend(stuecke(nr, woerter))
        if not alle:
            fund = Fund()
            fund.hinweise.append("PDF ohne Textebene (Scan?): nichts gelesen – Merkmale von Hand oder über Werk24")
            return fund
        return fund_aus_stuecken(alle)
