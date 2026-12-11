# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Machbarkeitsmotor: aus einer Anfrage (Request) eine Antwort (Response) machen.

Zwei Quellen für Urteile, streng getrennt:

* **Prüfungen der Anfrage selbst** (``Anfragepruefung``): brauchen nichts von einer Werkstatt. Fehlt etwas, ist
  etwas unbestätigt, widersprechen sich Maß und Modell, liegt der Termin vor der Antwort – dann kann *niemand* eine
  Zusage geben, und die Antwort ist eine Rückfrage an den Anfragenden.
* **Prüfer der Werkstatt** (``pruefer``): Objekte, die das Werkstattsystem (ERP, irot Order, später ein Prozessprofil)
  mitbringt. PartAsk liefert **kein Werkstattprofil** mit (Grenze des Formats, SPEC § 1): ein Prüfer sieht nur einen
  Punkt der Anfrage und gibt ein ``Punkt``-Urteil zurück oder ``None`` (»dazu sage ich nichts«). Er hat zwei
  optionale Methoden::

      merkmal(merkmal: dict, anfrage: dict) -> Punkt | None
      anforderung(art: str, ref: str | None, inhalt: Any, anfrage: dict) -> Punkt | None

Regeln, die der Motor einhält:

* Was kein Prüfer beurteilt hat, ist **offen**, nicht »machbar«. Ein »machbar« oder »machbar mit Änderungen« als
  Gesamturteil gibt es nur, wenn nichts offen ist (``Bewertung.antwort`` ist sonst ``None``). Ein »Rückfrage« oder
  »nicht machbar« darf auch mit offenen Punkten hinausgehen und sagt, wie viele offen sind.
* Je Punkt gewinnt das strengste Urteil; das Gesamturteil ist das strengste Einzelurteil (``antwort_aus_punkten``).
* Fällt ein Prüfer aus (Ausnahme), bricht der Motor ab. Ein Ausfall wird nie zur Zusage.
* Die Antwort wird vor der Rückgabe mit ``pruefen`` gegen die Anfrage geprüft; eine ungültige Antwort verlässt den
  Motor nicht.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from . import modell, paket
from .erp.antwort import antwort_aus_punkten
from .pruefen import STRENGE, UNSCHARFE_WERKSTOFFE, Ergebnis, pruefen, unbestaetigte_sicherheit
from .viewer import merkmal_text

HUELLE_SPIELRAUM = Decimal("1.2")  # der Hüllquader aus dem Modell ist »ungefähr« (step.py): 20 % Spielraum


class BewertungsFehler(ValueError):
    """Die Anfrage lässt sich nicht bewerten (kein Request, Schema verletzt, Sprache unbekannt …)."""


@dataclass(frozen=True)
class Punkt:
    """Das Urteil über einen Punkt der Anfrage. Verlangt, was die Regeln der Antwort verlangen (RS023–RS025)."""

    urteil: str
    grund: str | None = None
    vorschlag: str | None = None
    frage: str | None = None
    hinweis: str | None = None

    def __post_init__(self) -> None:
        if self.urteil not in STRENGE:
            raise ValueError(f"Urteil {self.urteil!r} unbekannt ({', '.join(STRENGE)})")
        if self.grund is not None and self.grund not in modell.GRUENDE:
            raise ValueError(f"Grundcode {self.grund!r} nicht in der geschlossenen Liste")
        if self.urteil in ("not_feasible", "feasible_with_changes") and not self.grund:
            raise ValueError(f"{self.urteil} verlangt einen Grundcode (RS024)")
        if self.urteil == "feasible_with_changes" and not self.vorschlag:
            raise ValueError("feasible_with_changes verlangt einen Änderungsvorschlag (RS025)")
        if self.urteil == "needs_clarification" and not self.frage:
            raise ValueError("needs_clarification verlangt eine Frage (RS023)")
        for text in (self.vorschlag, self.frage, self.hinweis):
            if text is not None and not 1 <= len(text) <= 2000:
                raise ValueError("Texte haben 1 bis 2000 Zeichen")


@dataclass(frozen=True)
class Urteil:
    """Das Endurteil über ein Ziel (``feature:B1``, ``requirement:material``, ``requirement:treatment:T1`` …)."""

    ziel: str
    urteil: str
    grund: str | None
    quellen: tuple[str, ...]


@dataclass
class Bewertung:
    antwort: dict[str, Any] | None
    urteile: list[Urteil] = field(default_factory=list)
    offen: list[str] = field(default_factory=list)
    pruefung: Ergebnis | None = None


@dataclass(frozen=True)
class _Ziel:
    art: str  # »feature« oder der Name der Anforderung (modell.ANFORDERUNGEN)
    ref: str | None
    inhalt: Any

    @property
    def schluessel(self) -> str:
        if self.art == "feature":
            return f"feature:{self.ref}"
        return f"requirement:{self.art}" + (f":{self.ref}" if self.ref else "")


# ---------------------------------------------------------------- Texte (eigene Formulierung, de/en/es)

_TEXT = {
    "unbestaetigt": {
        "de": "Bitte bestätigen: {text} (maschinell gelesen, Sicherheit {prozent} %)",
        "en": "Please confirm: {text} (read automatically, confidence {prozent} %)",
        "es": "Confirme por favor: {text} (leído automáticamente, confianza {prozent} %)",
    },
    "ohne_toleranz": {
        "de": "Für {text} fehlt die Toleranz: bitte Abmaße oder eine Allgemeintoleranz angeben",
        "en": "No tolerance for {text}: please give deviations or a general tolerance",
        "es": "Falta la tolerancia de {text}: indique las desviaciones o una tolerancia general",
    },
    "ueber_huelle": {
        "de": "{text} ist größer als der Hüllquader des Modells ({x} × {y} × {z}): stimmt die Zeichnung zum Modell?",
        "en": "{text} is larger than the model's bounding box ({x} × {y} × {z}): do drawing and model agree?",
        "es": "{text} es mayor que la caja envolvente del modelo ({x} × {y} × {z}): ¿coinciden plano y modelo?",
    },
    "werkstoff_unscharf": {
        "de": "Werkstoff »{text}« ist zu allgemein: bitte Norm und Bezeichnung angeben (z. B. 1.4305)",
        "en": "Material '{text}' is too general: please give standard and designation (e.g. 1.4305)",
        "es": "El material «{text}» es demasiado general: indique norma y designación (p. ej. 1.4305)",
    },
    "zeichnung_fehlt": {
        "de": "Zeichnung oder 3D-Modell fehlt: ohne eines von beiden ist keine Aussage möglich",
        "en": "Drawing or 3D model missing: no statement is possible without one of them",
        "es": "Falta el plano o el modelo 3D: sin uno de ellos no se puede decir nada",
    },
    "werkstoff_fehlt": {
        "de": "Werkstoff fehlt: bitte Norm und Bezeichnung angeben",
        "en": "Material missing: please give standard and designation",
        "es": "Falta el material: indique norma y designación",
    },
    "menge_fehlt": {
        "de": "Menge fehlt: bitte die gewünschte(n) Stückzahl(en) angeben",
        "en": "Quantity missing: please give the quantity or quantities wanted",
        "es": "Falta la cantidad: indique la(s) cantidad(es) deseada(s)",
    },
    "termin_vergangen": {
        "de": "Der Liefertermin {datum} liegt vor dem Datum dieser Antwort: welcher Termin ist gemeint?",
        "en": "The delivery date {datum} lies before the date of this response: which date is meant?",
        "es": "La fecha de entrega {datum} es anterior a la fecha de esta respuesta: ¿qué fecha se quiere?",
    },
    "pruefplan_fehlt": {
        "de": "Für {zeugnis} wird ein Prüfplan verlangt, es liegt keiner bei: bitte nachreichen",
        "en": "{zeugnis} requires an inspection plan and none is attached: please add one",
        "es": "{zeugnis} exige un plan de inspección y no hay ninguno: adjúntelo por favor",
    },
    "offen": {
        "de": "{n} Punkte der Anfrage sind noch nicht bewertet.",
        "en": "{n} items of the request are not yet assessed.",
        "es": "{n} puntos de la petición aún no están evaluados.",
    },
}


# ---------------------------------------------------------------- Prüfungen der Anfrage selbst


def _kurz_abschnitt(art: str, inhalt: Any) -> str:
    if art == "material" and isinstance(inhalt, dict):
        return " ".join(str(inhalt.get(k)) for k in ("designation", "condition") if inhalt.get(k))
    if art == "generalTolerance" and isinstance(inhalt, dict):
        return " ".join(str(inhalt.get(k)) for k in ("standard", "designation") if inhalt.get(k))
    if isinstance(inhalt, dict) and inhalt.get("designation"):
        return str(inhalt["designation"])
    return art


def _dez(wert: Any) -> Decimal | None:
    try:
        return Decimal(wert) if isinstance(wert, str) else None
    except InvalidOperation:
        return None


class Anfragepruefung:
    """Was sich allein aus der Anfrage entscheiden lässt. Immer dabei, braucht keine Werkstatt."""

    name = "anfrage"

    def __init__(self, sprache: str, heute: date) -> None:
        self.sprache = sprache
        self.heute = heute

    def _t(self, schluessel: str, **werte: Any) -> str:
        return _TEXT[schluessel][self.sprache].format(**werte)

    def _unbestaetigt(self, text: str, inhalt: Any) -> Punkt | None:
        sicher = unbestaetigte_sicherheit(inhalt)
        if sicher is None:
            return None
        return Punkt("needs_clarification", grund="CLARIFICATION_NEEDED",
                     frage=self._t("unbestaetigt", text=text, prozent=round(sicher * 100)))

    def merkmal(self, merkmal: dict[str, Any], anfrage: dict[str, Any]) -> Punkt | None:
        text = merkmal_text(merkmal)
        if punkt := self._unbestaetigt(text, merkmal):
            return punkt
        if merkmal.get("kind") != "dimension":
            return None
        if not merkmal.get("upper") and not merkmal.get("lower") and not merkmal.get("fitClass") \
                and "generalTolerance" not in anfrage:
            return Punkt("needs_clarification", grund="INFORMATION_MISSING", frage=self._t("ohne_toleranz", text=text))
        return self._huelle(merkmal, anfrage, text)

    def _huelle(self, merkmal: dict[str, Any], anfrage: dict[str, Any], text: str) -> Punkt | None:
        geometrie = anfrage.get("part", {}).get("geometry") or {}
        huelle = geometrie.get("boundingBox")
        einheit = merkmal.get("unit", "mm")
        if not huelle or einheit != geometrie.get("unit", "mm"):  # auch Winkel (»deg«) fallen hier heraus
            return None
        achsen = [_dez(huelle.get(k)) for k in ("x", "y", "z")]
        nenn = _dez(merkmal.get("nominal"))
        if nenn is None or any(a is None for a in achsen):
            return None
        diagonale = Decimal(str(math.sqrt(sum(float(a) ** 2 for a in achsen if a is not None))))
        if nenn > diagonale * HUELLE_SPIELRAUM:
            x, y, z = (huelle[k] for k in ("x", "y", "z"))
            return Punkt("needs_clarification", grund="DRAWING_INCONSISTENT",
                         frage=self._t("ueber_huelle", text=text, x=x, y=y, z=z))
        return None

    def anforderung(self, art: str, ref: str | None, inhalt: Any, anfrage: dict[str, Any]) -> Punkt | None:
        if art in ("material", "generalTolerance", "treatment") and isinstance(inhalt, dict) \
                and (punkt := self._unbestaetigt(_kurz_abschnitt(art, inhalt), inhalt)):
            return punkt
        if art == "material" and isinstance(inhalt, dict):
            bezeichnung = str(inhalt.get("designation", "")).strip()
            if bezeichnung.casefold() in UNSCHARFE_WERKSTOFFE:
                return Punkt("needs_clarification", grund="CLARIFICATION_NEEDED",
                             frage=self._t("werkstoff_unscharf", text=bezeichnung))
        if art == "delivery" and isinstance(inhalt, dict):
            return self._termin(inhalt)
        if art == "certificate" and ref in ("EMPB", "PPAP") and not anfrage.get("inspectionPlan"):
            return Punkt("needs_clarification", grund="INFORMATION_MISSING",
                         frage=self._t("pruefplan_fehlt", zeugnis=ref))
        return None

    def _termin(self, lieferung: dict[str, Any]) -> Punkt | None:
        for feld in ("firstDate", "lastDate"):
            try:
                tag = date.fromisoformat(lieferung[feld])
            except (KeyError, ValueError, TypeError):
                continue
            if tag < self.heute:
                return Punkt("needs_clarification", grund="DATE_NOT_ACHIEVABLE",
                             frage=self._t("termin_vergangen", datum=lieferung[feld]))
        return None

    def fehlendes(self, anfrage: dict[str, Any]) -> list[str]:
        """Rückfragen, die an keinem Punkt hängen, weil der Punkt in der Anfrage fehlt."""
        teil = anfrage.get("part", {})
        fragen = []
        if not teil.get("geometry") and not teil.get("drawing"):
            fragen.append(self._t("zeichnung_fehlt"))
        if not anfrage.get("material"):
            fragen.append(self._t("werkstoff_fehlt"))
        if not anfrage.get("quantities"):
            fragen.append(self._t("menge_fehlt"))
        return fragen


# ---------------------------------------------------------------- Ziele der Anfrage


def _ziele(anfrage: dict[str, Any]) -> list[_Ziel]:
    ziele = [_Ziel("feature", m["id"], m) for m in anfrage.get("features", [])]
    teil = anfrage.get("part", {})
    for art, inhalt in (("geometry", teil.get("geometry")), ("drawing", teil.get("drawing")),
                        ("material", anfrage.get("material")), ("generalTolerance", anfrage.get("generalTolerance"))):
        if inhalt:
            ziele.append(_Ziel(art, None, inhalt))
    ziele += [_Ziel("treatment", b["id"], b) for b in anfrage.get("treatments", [])]
    gesehen: set[str] = set()
    for z in anfrage.get("certificates", []):
        if z["kind"] not in gesehen:
            gesehen.add(z["kind"])
            ziele.append(_Ziel("certificate", z["kind"], z))
    if anfrage.get("inspectionPlan"):
        ziele.append(_Ziel("inspectionPlan", None, anfrage["inspectionPlan"]))
    ziele += [_Ziel("quantity", str(i), q) for i, q in enumerate(anfrage.get("quantities", []), start=1)]
    for art in ("delivery", "packaging", "marking"):
        if anfrage.get(art):
            ziele.append(_Ziel(art, None, anfrage[art]))
    return ziele


def _punkte_fuer(ziel: _Ziel, anfrage: dict[str, Any], pruefer: Sequence[Any]) -> list[tuple[str, Punkt]]:
    punkte = []
    for p in pruefer:
        name = getattr(p, "name", type(p).__name__)
        if ziel.art == "feature":
            methode = getattr(p, "merkmal", None)
            punkt = methode(ziel.inhalt, anfrage) if methode else None
        else:
            methode = getattr(p, "anforderung", None)
            punkt = methode(ziel.art, ziel.ref, ziel.inhalt, anfrage) if methode else None
        if punkt is not None:
            punkte.append((name, punkt))
    return punkte


# ---------------------------------------------------------------- der Motor


def _schema_pruefen(anfrage: Any) -> None:
    if not isinstance(anfrage, dict) or anfrage.get("@type") != "Request":
        raise BewertungsFehler("kein Dokument vom Typ Request")
    schema = [b for b in pruefen(paket.aus_dokument(anfrage)).befunde if b.code in ("RQ001", "RQ002")]
    if schema:
        erste = "; ".join(f"{b.pfad}: {b.de}" for b in schema[:3])
        raise BewertungsFehler(f"Anfrage entspricht nicht dem Schema ({len(schema)} Befunde): {erste}")


def bewerten(
    anfrage: dict[str, Any],
    antwortender: dict[str, Any],
    pruefer: Sequence[Any] = (),
    *,
    sprache: str | None = None,
    jetzt: str | None = None,
    gueltig_bis: str | None = None,
    kennung: str | None = None,
) -> Bewertung:
    """Eine Anfrage bewerten. Siehe Modulbeschreibung für die Regeln; ``jetzt`` ist ein ISO-Zeitpunkt mit Offset."""
    _schema_pruefen(anfrage)
    if sprache is not None and sprache not in modell.SPRACHEN:
        raise BewertungsFehler(f"Sprache {sprache!r} wird nicht unterstützt ({', '.join(modell.SPRACHEN)})")
    sprache = sprache or (anfrage.get("language") if anfrage.get("language") in modell.SPRACHEN else "en")
    jetzt = jetzt or datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        heute = datetime.fromisoformat(jetzt).date()
    except ValueError as fehler:
        raise BewertungsFehler(f"jetzt={jetzt!r} ist kein ISO-Zeitpunkt") from fehler

    eigene = Anfragepruefung(sprache, heute)
    urteile: list[Urteil] = []
    offen: list[str] = []
    je_merkmal: list[dict[str, Any]] = []
    je_anforderung: list[dict[str, Any]] = []
    fragen: list[dict[str, Any]] = []

    for ziel in _ziele(anfrage):
        punkte = _punkte_fuer(ziel, anfrage, [eigene, *pruefer])
        if not punkte:
            offen.append(ziel.schluessel)
            continue
        namen = tuple(dict.fromkeys(n for n, _ in punkte))
        beste = max((p for _, p in punkte), key=lambda p: STRENGE[p.urteil])  # bei Gleichstand der erste
        urteile.append(Urteil(ziel.schluessel, beste.urteil, beste.grund, namen))
        eintrag: dict[str, Any] = {"verdict": beste.urteil}
        if beste.grund:
            eintrag["reason"] = beste.grund
        if beste.vorschlag:
            # Im Schema ist der Vorschlag zu einem Merkmal ein Objekt (Abmaße, Text), zu einer Anforderung ein Text.
            eintrag["proposedChange"] = {"text": beste.vorschlag} if ziel.art == "feature" else beste.vorschlag
        if beste.hinweis:
            eintrag["note"] = beste.hinweis
        if ziel.art == "feature":
            je_merkmal.append({"feature": ziel.ref, **eintrag})
        else:
            je_anforderung.append({"requirement": ziel.art, **({"ref": ziel.ref} if ziel.ref else {}), **eintrag})
        gestellt: set[str] = set()
        for _, p in punkte:
            if p.urteil == "needs_clarification" and p.frage not in gestellt:
                gestellt.add(p.frage)
                fragen.append({"text": p.frage, **({"feature": ziel.ref} if ziel.art == "feature"
                                                   else {"requirement": ziel.art})})
    fragen += [{"text": t} for t in eigene.fehlendes(anfrage)]
    for i, f in enumerate(fragen, start=1):
        f["id"] = f"Q{i}"

    hinweis = _TEXT["offen"][sprache].format(n=len(offen)) if offen else None
    antwort = antwort_aus_punkten(anfrage, antwortender, je_anforderung, je_merkmal, fragen or None, gueltig_bis,
                                  hinweis, sprache, jetzt, kennung)
    if offen and antwort["verdict"] in ("feasible", "feasible_with_changes"):
        return Bewertung(None, urteile, offen, None)
    pruefung = pruefen(paket.aus_dokument(antwort), anfrage)
    if not pruefung.gueltig:
        fehler = [b for b in pruefung.befunde if b.stufe == "FEHLER"]
        eigene_angabe = next((b for b in fehler if b.pfad.startswith("/responder")), None)
        if eigene_angabe:
            raise BewertungsFehler(f"Angaben zum Antwortenden ungültig: {eigene_angabe.pfad}: {eigene_angabe.de}")
        codes = ", ".join(sorted({b.code for b in fehler}))
        raise BewertungsFehler(f"interner Fehler: die erzeugte Antwort ist ungültig ({codes})")
    return Bewertung(antwort, urteile, offen, pruefung)
