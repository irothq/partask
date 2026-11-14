# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Anbindung an Systeme der Werkstatt und an Nachbarformate.

* ``order``   – Teilbrief → Vorgang »Anfrage« mit Positionen in den Feldnamen von irot Order (Werkrail).
* ``antwort`` – aus Einzelentscheidungen der Werkstatt eine Antwort bauen; das Gesamturteil wird gerechnet.
* ``cx0129``  – Abbildung auf Catena-X CX-0129 (Request for Quotation) und zurück.
* ``aas``     – Entwurf eines Teilmodells der Verwaltungsschale (AAS, Metamodell v3, JSON).

Der Code von irot Order wird nicht importiert und nicht angefasst: die Abbildung liefert ein
einfaches ``dict``, das irot Order selbst übernimmt.
"""
