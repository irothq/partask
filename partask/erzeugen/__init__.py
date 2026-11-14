# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Konverter Zeichnung → Teilbrief: ein **Entwurf**, den ein Mensch im Viewer bestätigt.

Quellen, in dieser Rangfolge (die erste, die einen Wert hat, gewinnt):

1. Merkmale von Hand (CSV) – Herkunft ``manual``,
2. Extraktoren für die Zeichnung (Standard: eigener Vektor-PDF-Extraktor; Werk24 nur, wenn
   ausdrücklich eingeschaltet) – Herkunft ``drawing``,
3. STEP: Einheit und ungefährer Hüllquader – Herkunft ``step``; semantische PMI (``step_pmi``) – Herkunft
   ``pmi``. Liefert das Modell PMI-Merkmale, ersetzen sie die aus der Zeichnung gelesenen (die von Hand bleiben).

Was keine Quelle liefert, bleibt leer. Der Entwurf hat immer ``status: draft``; ausgestellt
wird er erst nach Bestätigung (Menge, Termin, Zeugnisse kommen vom Anfragenden, nicht aus der
Zeichnung).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from .. import paket, step, step_pmi
from ..modell import KONTEXT_URL, SPEC_VERSION
from . import csvdatei
from .fund import Extraktor, Fund
from .pdf import PdfExtraktor

__all__ = ["Entwurf", "Extraktor", "Fund", "erzeugen", "erzeugen_aus_bytes"]


@dataclass
class Entwurf:
    dokument: dict[str, Any]
    anhaenge: dict[str, bytes] = field(default_factory=dict)
    hinweise: list[str] = field(default_factory=list)


def _jetzt() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _anhangname(name: str, ersatz: str, belegt: Collection[str] = ()) -> str:
    """Dateiname → zulässiger Anhangpfad. Windows-Pfade (``C:\\x\\a.pdf``), Doppelpunkte und Steuerzeichen kommen
    von Aufrufern auf anderen Systemen; ein Name, der schon vergeben ist, bekommt ``-2``, ``-3`` …"""
    rest = re.split(r"[\\/]", name)[-1]
    rest = re.sub(r"[:\x00-\x1f]", "_", rest).strip()[:190]
    if rest in ("", ".", ".."):
        rest = ersatz
    kandidat, n = rest, 1
    while kandidat in belegt:
        n += 1
        p = PurePosixPath(rest)
        kandidat = f"{p.stem}-{n}{p.suffix}"
    return kandidat


def _zusammenfuehren(funde: Sequence[Fund]) -> dict[str, Any]:
    teil: dict[str, Any] = {}
    zeichnung: dict[str, Any] = {}
    werkstoff = allgemein = None
    merkmale: list[dict] = []
    behandlungen: list[dict] = []
    for f in funde:
        for k, v in f.teil.items():
            teil.setdefault(k, v)
        for k, v in f.zeichnung.items():
            zeichnung.setdefault(k, v)
        werkstoff = werkstoff or f.werkstoff
        allgemein = allgemein or f.allgemeintoleranz
        merkmale.extend(dict(m) for m in f.merkmale)
        behandlungen.extend(dict(b) for b in f.behandlungen)
    vergeben = {m["id"] for m in merkmale if "id" in m}
    n = 0
    for m in merkmale:
        if "id" not in m:
            n += 1
            while f"F{n}" in vergeben:
                n += 1
            m["id"] = f"F{n}"
            vergeben.add(m["id"])
    for i, b in enumerate(behandlungen, start=1):
        b["id"] = f"T{i}"
    return {"teil": teil, "zeichnung": zeichnung, "werkstoff": werkstoff, "allgemein": allgemein,
            "merkmale": merkmale, "behandlungen": behandlungen}


def _pmi_uebernehmen(pmi: step_pmi.PmiErgebnis, z: dict[str, Any], hinweise: list[str]) -> None:
    """Semantische PMI schlagen die aus der Zeichnung gelesenen Merkmale; Merkmale von Hand bleiben."""
    hinweise.extend(pmi.hinweise)
    if not pmi.merkmale:
        return
    von_hand = [m for m in z["merkmale"] if m.get("source", {}).get("kind") == "manual"]
    verworfen = len(z["merkmale"]) - len(von_hand)
    vergeben = {m["id"] for m in von_hand}
    for m in pmi.merkmale:
        while m["id"] in vergeben:
            m["id"] = "P" + m["id"]
        vergeben.add(m["id"])
    z["merkmale"] = von_hand + pmi.merkmale
    hinweise.append(f"{len(pmi.merkmale)} Merkmale aus dem semantischen PMI des STEP-Modells übernommen"
                    + (f"; {verworfen} aus der Zeichnung gelesene verworfen" if verworfen else ""))


def erzeugen_aus_bytes(
    zeichnung: tuple[str, bytes] | None = None,
    step_datei: tuple[str, bytes] | None = None,
    merkmale_csv: bytes | None = None,
    sprache: str = "de",
    extraktoren: Sequence[Extraktor] | None = None,
    jetzt: str | None = None,
    kennung: str | None = None,
) -> Entwurf:
    """Wie ``erzeugen``, aber ohne Dateisystem (MCP, ERP). Namen sind nur Anhangpfade."""
    if zeichnung is None and step_datei is None and merkmale_csv is None:
        raise ValueError("mindestens Zeichnung, STEP oder Merkmalliste angeben")
    hinweise: list[str] = []
    funde: list[Fund] = []
    anhaenge: dict[str, bytes] = {}
    eintraege: list[dict] = []
    if merkmale_csv is not None:
        funde.append(csvdatei.lesen(merkmale_csv))
    if zeichnung is not None:
        name, daten = zeichnung
        pfad = _anhangname(name, "zeichnung.pdf", anhaenge)
        for ex in extraktoren if extraktoren is not None else [PdfExtraktor()]:
            try:
                funde.append(ex.lesen(daten))
            except Exception as fehler:  # ein Extraktor darf ausfallen, der Entwurf entsteht trotzdem
                hinweise.append(f"{ex.name}: {fehler}")
        anhaenge[pfad] = daten
        eintraege.append(paket.anhang_eintrag("zeichnung", "drawing", pfad, daten, "application/pdf"))
    for f in funde:
        hinweise.extend(f.hinweise)
    z = _zusammenfuehren(funde)

    teil: dict[str, Any] = {}
    if "designation" in z["teil"]:
        teil["designation"] = z["teil"]["designation"]
        if "source" in z["teil"]:
            teil["source"] = z["teil"]["source"]
    if "partNumber" in z["teil"]:
        teil["partNumber"] = z["teil"]["partNumber"]
    zeichnungsblock = dict(z["zeichnung"])
    if zeichnung is not None:
        zeichnungsblock["attachment"] = "zeichnung"
    if zeichnungsblock:
        teil["drawing"] = zeichnungsblock

    if step_datei is not None:
        name, daten = step_datei
        pfad = _anhangname(name, "teil.stp", anhaenge)
        anhaenge[pfad] = daten
        eintraege.append(paket.anhang_eintrag("step", "geometry", pfad, daten, "model/step"))
        geometrie: dict[str, Any] = {"attachment": "step"}
        try:
            kopf = step.lesen(daten)
        except step.StepFehler as fehler:
            hinweise.append(f"STEP nicht lesbar: {fehler}")
        else:
            if kopf.einheit in ("mm", "in"):
                geometrie["unit"] = kopf.einheit
            elif kopf.einheit:
                hinweise.append(f"STEP-Einheit {kopf.einheit} – nicht übernommen (Format kennt mm und in)")
            if kopf.huelle and all(v > 0 for v in kopf.huelle):
                x, y, zz = (step.dezimal_text(v) for v in kopf.huelle)
                geometrie["boundingBox"] = {"x": x, "y": y, "z": zz}
                geometrie["approximate"] = True
            if kopf.protokoll != "AP242":
                hinweise.append(f"STEP ist {kopf.protokoll or 'unbekannt'}, nicht AP242")
            if kopf.pmi_anzahl:
                _pmi_uebernehmen(step_pmi.lesen(daten, kopf), z, hinweise)
        teil["geometry"] = geometrie

    if "designation" not in teil:
        stamm = Path((zeichnung or step_datei or ("Teil", b""))[0]).stem or "Teil"
        teil = {"designation": stamm, "source": {"kind": "import", "confidence": 0.0, "text": "Dateiname"}, **teil}
        hinweise.append("Benennung nicht gelesen – vorläufig der Dateiname")

    dok: dict[str, Any] = {
        "@context": KONTEXT_URL,
        "@type": "Request",
        "specVersion": SPEC_VERSION,
        "id": kennung or f"urn:uuid:{uuid.uuid4()}",
        "issued": jetzt or _jetzt(),
        "status": "draft",
        "language": sprache,
        "part": teil,
    }
    if z["werkstoff"]:
        dok["material"] = z["werkstoff"]
    if z["allgemein"]:
        dok["generalTolerance"] = z["allgemein"]
    if z["merkmale"]:
        dok["features"] = z["merkmale"]
    if z["behandlungen"]:
        dok["treatments"] = z["behandlungen"]
    if eintraege:
        dok["attachments"] = eintraege
    return Entwurf(dok, anhaenge, hinweise)


def erzeugen(
    zeichnung: Path | None = None,
    step: Path | None = None,
    merkmale: Path | None = None,
    sprache: str = "de",
    extraktoren: Sequence[Extraktor] | None = None,
    jetzt: str | None = None,
) -> Entwurf:
    return erzeugen_aus_bytes(
        zeichnung=(zeichnung.name, zeichnung.read_bytes()) if zeichnung else None,
        step_datei=(step.name, step.read_bytes()) if step else None,
        merkmale_csv=merkmale.read_bytes() if merkmale else None,
        sprache=sprache,
        extraktoren=extraktoren,
        jetzt=jetzt,
    )
