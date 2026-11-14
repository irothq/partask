# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""docs/SPEC.md: der erzeugte Anhang ist aktuell, der Fließtext nennt nur Regeln, die es gibt."""

from __future__ import annotations

import re

from partask import modell, pruefen, spec_bauen


def _text() -> str:
    return spec_bauen.SPEC.read_text(encoding="utf-8")


def test_spec_aktuell():
    text = _text()
    assert spec_bauen.einsetzen(text) == text, "docs/SPEC.md veraltet: python -m partask.spec_bauen"


def test_fliesstext_nennt_nur_bestehende_regeln():
    fliesstext = _text().split(spec_bauen.ANFANG)[0]
    genannt = set(re.findall(r"\b(?:RQ|RS)\d{3}\b", fliesstext))
    assert genannt, "der Fließtext sollte Regeln nennen"
    assert sorted(genannt - set(pruefen.MELDUNGEN)) == []


def test_jede_regel_im_anhang():
    anhang = _text().split(spec_bauen.ANFANG)[1]
    assert [c for c in pruefen.MELDUNGEN if f"| {c} |" not in anhang] == []


def test_verweise_auf_abschnitte_bestehen():
    text = _text()
    for abschnitt in set(re.findall(r"§ (B\.\d+a?)", text)):
        assert f"### {abschnitt} " in text, abschnitt


def test_grundtexte_vollstaendig():
    assert list(modell.GRUND_TEXT) == modell.GRUENDE
    for code, texte in modell.GRUND_TEXT.items():
        assert set(texte) == {"de", "en", "es"} and all(texte.values()), code


def test_schwelle_im_text_wie_im_code():
    """Die Zahl im Fließtext (§ 6) ist von Hand geschrieben – sie muss zur Prüfung passen."""
    fliesstext = _text().split(spec_bauen.ANFANG)[0]
    assert f"below {pruefen.BESTAETIGT_AB}" in fliesstext
