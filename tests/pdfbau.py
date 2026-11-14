# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Kleinster PDF-Schreiber für Testzeichnungen: Helvetica, WinAnsi, Text waagrecht oder um 90° gedreht.

Nur für Tests. Koordinaten wie pdfplumber: x von links, y von oben (Punkte, A4 quer 842×595).
"""

from __future__ import annotations

BREITE, HOEHE = 842, 595


def _zeichenkette(text: str) -> bytes:
    roh = text.encode("cp1252")
    return b"(" + roh.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def pdf(seiten: list[list[tuple[float, float, str, bool]]], groesse: int = 10) -> bytes:
    """``seiten``: je Seite eine Liste ``(x, y_oben, text, senkrecht)``. Leere Liste = Seite ohne Text."""
    objekte: list[bytes] = []
    seiten_ids = []
    schrift_id = 3
    objekte.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objekte.append(b"")  # Pages, später
    objekte.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    for inhalt in seiten:
        teile = []
        for x, y, text, senkrecht in inhalt:
            y_pdf = HOEHE - y - (0 if senkrecht else groesse)
            matrix = f"0 1 -1 0 {x:.2f} {y_pdf:.2f}" if senkrecht else f"1 0 0 1 {x:.2f} {y_pdf:.2f}"
            teile.append(b"BT /F1 " + str(groesse).encode() + b" Tf " + matrix.encode() + b" Tm "
                         + _zeichenkette(text) + b" Tj ET")
        strom = b"\n".join(teile)
        objekte.append(b"<< /Length " + str(len(strom)).encode() + b" >>\nstream\n" + strom + b"\nendstream")
        inhalt_id = len(objekte)
        objekte.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {BREITE} {HOEHE}] /Resources << /Font << /F1 "
            f"{schrift_id} 0 R >> >> /Contents {inhalt_id} 0 R >>".encode()
        )
        seiten_ids.append(len(objekte))
    kinder = " ".join(f"{i} 0 R" for i in seiten_ids)
    objekte[1] = f"<< /Type /Pages /Kids [{kinder}] /Count {len(seiten_ids)} >>".encode()
    aus = bytearray(b"%PDF-1.4\n")
    versatz = []
    for nr, obj in enumerate(objekte, start=1):
        versatz.append(len(aus))
        aus += f"{nr} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(aus)
    aus += f"xref\n0 {len(objekte) + 1}\n0000000000 65535 f \n".encode()
    for v in versatz:
        aus += f"{v:010d} 00000 n \n".encode()
    aus += f"trailer\n<< /Size {len(objekte) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(aus)


def zeichnung_welle() -> bytes:
    """Erfundene Welle: Schriftfeld rechts unten, Maße waagrecht und senkrecht, Härte, ein Hilfsmaß."""
    return pdf([[
        (545, 486, "Benennung", False), (694, 486, "Welle", False),
        (545, 501, "Zeichnungsnummer", False), (694, 501, "Z-100", False),
        (545, 516, "Index", False), (694, 516, "C", False),
        (545, 531, "Werkstoff", False), (694, 531, "C45+N", False),
        (545, 547, "Allgemeintoleranz", False), (694, 547, "ISO 2768-mK", False),
        (300, 100, "Ø25 -0,020/-0,041", False),
        (420, 200, "120 ±0,1", False),
        (200, 300, "M8x1-6g", False),
        (600, 120, "Ra 0,8", False),
        (100, 250, "Ø12 h6", True),
        (500, 300, "58-62 HRC", False),
        (350, 400, "Ø22,5", False),
        (360, 430, "1x45°", False),
    ]])
