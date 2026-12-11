# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Kommandozeile ``partask``.

Ausgangscodes: 0 gültig / erledigt, 1 ungültig (mindestens ein FEHLER), 2 nicht lesbar oder falsch aufgerufen.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import paket as paket_modul
from .machbarkeit import BewertungsFehler
from .pruefen import Ergebnis, pruefen


class AusgabeFehler(Exception):
    """Eine Ausgabedatei lässt sich nicht schreiben (Ordner fehlt, keine Rechte, Platte voll …)."""


@contextmanager
def _schreibend() -> Iterator[None]:
    try:
        yield
    except OSError as fehler:
        raise AusgabeFehler(f"{fehler.filename or ''}: {fehler.strerror or fehler}") from fehler


def _ausgeben(ergebnis: Ergebnis, sprache: str, als_json: bool, name: str) -> None:
    if als_json:
        print(json.dumps(ergebnis.als_dict(), ensure_ascii=False, indent=2))
        return
    zustand = {"de": ("gültig", "UNGÜLTIG"), "en": ("valid", "INVALID")}[sprache]
    print(f"{name}: {ergebnis.art or '?'} {zustand[0] if ergebnis.gueltig else zustand[1]}")
    for b in ergebnis.befunde:
        print(f"  {b.stufe_text(sprache):<7} {b.code} {b.pfad}  {b.de if sprache == 'de' else b.en}")


def _laden(pfad: str) -> paket_modul.Paket:
    return paket_modul.laden(pfad)


def befehl_pruefen(args: argparse.Namespace) -> int:
    teilbrief = _laden(args.zu).dokument if args.zu else None
    gesamt = 0
    for datei in args.dateien:
        try:
            geladen = _laden(datei)
        except paket_modul.PaketFehler as fehler:  # die übrigen Dateien werden trotzdem geprüft
            print(f"nicht lesbar: {fehler}", file=sys.stderr)
            gesamt = 2
            continue
        ergebnis = pruefen(geladen, teilbrief)
        _ausgeben(ergebnis, args.sprache, args.json, datei)
        if gesamt == 0 and not ergebnis.gueltig:
            gesamt = 1
    return gesamt


def befehl_fingerabdruck(args: argparse.Namespace) -> int:
    print(paket_modul.fingerabdruck(_laden(args.datei).dokument))
    return 0


def befehl_packen(args: argparse.Namespace) -> int:
    quelle = _laden(args.datei)
    anhaenge: dict[str, bytes] = {}
    for a in quelle.dokument.get("attachments", []):
        daten = quelle.lesen(a.get("path", ""))
        if daten is None:
            print(f"Anhang fehlt: {a.get('path')}", file=sys.stderr)
            return 2
        anhaenge[a["path"]] = daten
    with _schreibend():
        ziel = paket_modul.packen(args.ausgabe, quelle.dokument, anhaenge)
    print(ziel)
    return 0


def befehl_schema(args: argparse.Namespace) -> int:
    from . import schema_bauen

    ordner = Path(args.ordner) if args.ordner else schema_bauen.ORDNER
    with _schreibend():
        geschrieben = schema_bauen.schreiben(ordner)
    for p in geschrieben:
        print(p)
    return 0


def befehl_ansehen(args: argparse.Namespace) -> int:
    from . import viewer

    tb = _laden(args.datei)
    antwort = _laden(args.antwort) if args.antwort else None
    html = viewer.seite(tb, antwort, sprache=args.sprache)
    with _schreibend():
        Path(args.ausgabe).write_text(html, encoding="utf-8")
    print(args.ausgabe)
    return 0


def befehl_erzeugen(args: argparse.Namespace) -> int:
    from .erzeugen import csvdatei, erzeugen

    if not (args.zeichnung or args.step or args.merkmale):
        print("mindestens --zeichnung, --step oder --merkmale angeben", file=sys.stderr)
        return 2
    try:
        entwurf = erzeugen(
            zeichnung=Path(args.zeichnung) if args.zeichnung else None,
            step=Path(args.step) if args.step else None,
            merkmale=Path(args.merkmale) if args.merkmale else None,
            sprache=args.sprache,
        )
    except csvdatei.CsvFehler as fehler:
        raise paket_modul.PaketFehler(f"{args.merkmale}: {fehler}") from fehler
    ziel = Path(args.ausgabe)
    with _schreibend():
        if ziel.suffix == ".partask":
            paket_modul.packen(ziel, entwurf.dokument, entwurf.anhaenge)
        else:
            for pfad, daten in entwurf.anhaenge.items():
                neben = ziel.parent / pfad
                if neben.exists() and neben.read_bytes() != daten:
                    print(f"{neben} existiert mit anderem Inhalt – nichts geschrieben", file=sys.stderr)
                    return 2
            ziel.write_text(json.dumps(entwurf.dokument, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            for pfad, daten in entwurf.anhaenge.items():
                neben = ziel.parent / pfad
                if not neben.exists():
                    neben.write_bytes(daten)
    for h in entwurf.hinweise:
        print(f"Hinweis: {h}", file=sys.stderr)
    ergebnis = pruefen(paket_modul.laden(ziel))
    _ausgeben(ergebnis, "en" if args.sprache == "en" else "de", False, str(ziel))
    return 0 if ergebnis.gueltig else 1


def befehl_cx0129(args: argparse.Namespace) -> int:
    from .erp import cx0129

    export = args.richtung == "export"
    _json_ausgeben(cx0129.nach_cx(_laden(args.datei).dokument) if export else _cx_lesen(args.datei, cx0129),
                   args.ausgabe)
    return 0


def _cx_lesen(datei: str, cx0129) -> dict:
    """Eine CX-0129-Nachricht lesen; was keine ist, wird benannt statt als leeres Dokument durchgewinkt."""
    try:
        text = Path(datei).read_bytes().decode("utf-8-sig")
    except OSError as fehler:
        raise paket_modul.PaketFehler(f"{datei}: {fehler.strerror or fehler}") from fehler
    except UnicodeDecodeError as fehler:
        raise paket_modul.PaketFehler(f"{datei}: kein UTF-8") from fehler
    try:
        roh = paket_modul.json_lesen(text)
    except ValueError as fehler:
        raise paket_modul.PaketFehler(f"{datei}: kein gültiges JSON ({fehler})") from fehler
    if not isinstance(roh, dict) or not any(k in roh for k in ("rfqIdentification", "rfqConfiguration")):
        raise paket_modul.PaketFehler(
            f"{datei}: keine CX-0129-Anfrage (erwartet ein Objekt mit »rfqIdentification« und »rfqConfiguration«)")
    try:
        return cx0129.aus_cx(roh)
    except (AttributeError, TypeError, KeyError) as fehler:
        raise paket_modul.PaketFehler(f"{datei}: Aufbau entspricht nicht CX-0129 ({fehler})") from fehler


def _json_ausgeben(wert: object, ausgabe: str | None) -> None:
    text = json.dumps(wert, ensure_ascii=False, indent=2) + "\n"
    if ausgabe:
        with _schreibend():
            Path(ausgabe).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def befehl_aas(args: argparse.Namespace) -> int:
    from .erp import aas

    _json_ausgeben(aas.submodell(_laden(args.datei).dokument), args.ausgabe)
    return 0


def befehl_bewerten(args: argparse.Namespace) -> int:
    from .machbarkeit import bewerten

    antwortender = {"organization": args.antwortender}
    if args.email:
        antwortender["email"] = args.email
    if args.land:
        antwortender["country"] = args.land
    anfrage = _laden(args.datei).dokument
    b = bewerten(anfrage, antwortender, sprache=args.sprache, gueltig_bis=args.gueltig_bis)
    if b.antwort is None:
        print(f"keine Antwort möglich: {len(b.offen)} Punkte der Anfrage sind noch nicht bewertet – das Urteil über "
              "sie kommt von der Werkstatt (der Motor erfindet kein »machbar«)", file=sys.stderr)
        return 1
    _json_ausgeben(b.antwort, args.ausgabe)
    print(f"Gesamturteil: {b.antwort['verdict']} · {len(b.antwort.get('questions', []))} Rückfragen · "
          f"{len(b.offen)} Punkte offen", file=sys.stderr)
    return 0


def befehl_mcp(args: argparse.Namespace) -> int:
    try:
        from .mcp_server import server
    except ImportError as fehler:  # Zusatz »mcp« nicht installiert
        print(f"Der MCP-Server braucht das Paket »mcp«: pip install 'partask[mcp]' ({fehler})", file=sys.stderr)
        return 2
    server().run(args.transport)
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="partask", description="PartAsk: Anfrage und Antwort für Fertigungsteile")
    u = p.add_subparsers(dest="befehl", required=True)

    a = u.add_parser("pruefen", help="Anfrage oder Antwort prüfen")
    a.add_argument("dateien", nargs="+")
    a.add_argument("--zu", help="Anfrage, auf die sich die Antwort bezieht")
    a.add_argument("--sprache", choices=["de", "en"], default="de")
    a.add_argument("--json", action="store_true")
    a.set_defaults(f=befehl_pruefen)

    a = u.add_parser("fingerabdruck", help="SHA-256 der kanonischen Form")
    a.add_argument("datei")
    a.set_defaults(f=befehl_fingerabdruck)

    a = u.add_parser("packen", help="Ordnerform in einen .partask-Container packen")
    a.add_argument("datei")
    a.add_argument("-o", "--ausgabe", required=True)
    a.set_defaults(f=befehl_packen)

    a = u.add_parser("schema", help="Schema und Kontext aus dem Modell schreiben")
    a.add_argument("--ordner")
    a.set_defaults(f=befehl_schema)

    a = u.add_parser("ansehen", help="HTML-Ansicht schreiben")
    a.add_argument("datei")
    a.add_argument("--antwort")
    a.add_argument("--sprache", choices=["de", "en", "es"], default="de")
    a.add_argument("-o", "--ausgabe", required=True)
    a.set_defaults(f=befehl_ansehen)

    a = u.add_parser("erzeugen", help="Entwurf aus Zeichnung (PDF) und/oder STEP")
    a.add_argument("--zeichnung")
    a.add_argument("--step")
    a.add_argument("--merkmale", help="CSV mit Merkmalen von Hand")
    a.add_argument("--sprache", choices=["de", "en", "es"], default="de")
    a.add_argument("-o", "--ausgabe", required=True)
    a.set_defaults(f=befehl_erzeugen)

    a = u.add_parser("cx0129", help="Abbildung auf Catena-X CX-0129 (RFQ)")
    a.add_argument("richtung", choices=["export", "import"])
    a.add_argument("datei")
    a.add_argument("-o", "--ausgabe")
    a.set_defaults(f=befehl_cx0129)

    a = u.add_parser("aas", help="Entwurf eines AAS-Teilmodells (JSON)")
    a.add_argument("datei")
    a.add_argument("-o", "--ausgabe")
    a.set_defaults(f=befehl_aas)

    a = u.add_parser("bewerten", help="Anfrage prüfen und die Antwort bauen, die sich aus ihr allein ergibt")
    a.add_argument("datei")
    a.add_argument("--antwortender", required=True, help="Name der Organisation, die antwortet")
    a.add_argument("--email")
    a.add_argument("--land", help="Ländercode, z. B. DE")
    a.add_argument("--sprache", choices=["de", "en", "es"], help="Sprache der Rückfragen (Standard: die der Anfrage)")
    a.add_argument("--gueltig-bis", help="JJJJ-MM-TT")
    a.add_argument("-o", "--ausgabe")
    a.set_defaults(f=befehl_bewerten)

    a = u.add_parser("mcp", help="MCP-Server starten")
    a.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    a.set_defaults(f=befehl_mcp)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.f(args)
    except paket_modul.PaketFehler as fehler:
        print(f"nicht lesbar: {fehler}", file=sys.stderr)
        return 2
    except AusgabeFehler as fehler:
        print(f"nicht schreibbar: {fehler}", file=sys.stderr)
        return 2
    except BewertungsFehler as fehler:
        print(f"nicht bewertbar: {fehler}", file=sys.stderr)
        return 2
    except OSError as fehler:  # Eingabe fehlt, keine Leserechte …
        print(f"nicht lesbar: {fehler.filename or ''}: {fehler.strerror or fehler}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
