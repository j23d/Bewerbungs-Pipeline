# -*- coding: utf-8 -*-
import json

import pytest

import ats_check as ats

ANALYSE = """# Analyse
## Must-haves
- Mehrjährige Erfahrung mit Python
- Containerisierung (Docker, Kubernetes)
- Abgeschlossenes Studium der Informatik
## Nice-to-haves
- Go
## Keywords (ATS)
- Python, Docker, Kubernetes, SQL
- CI/CD
## Ton & Stil
- Sie
"""

ABGLEICH = """# Profilabgleich
## Keyword-Abdeckung
- Abgedeckte Keywords: Python, Docker, SQL, CI/CD
- Fehlende Keywords: Kubernetes
"""


@pytest.mark.parametrize("term,text,erwartet", [
    ("Java", "erfahrung mit javascript", False),      # Teilstring zaehlt nicht
    ("Java", "erfahrung mit java und go", True),
    ("Team", "teamfaehigkeit", False),
    ("Projekt", "mehrere projekte geleitet", True),   # einfache Flexion
    ("C++", "c++ und rust", True),
    ("CI/CD", "aufbau von ci/cd-pipelines", True),
    ("Größe", "die groesse", True),                   # Umlaut-Normalisierung
    ("Machine Learning", "machine   learning", True),
])
def test_kommt_vor(term, text, erwartet):
    assert ats.kommt_vor(term, ats.norm(text)) is erwartet


def test_explizite_terme_aus_klammern_und_keywords():
    terme, modus = ats.such_terme("Containerisierung (Docker, Kubernetes)", ["Python"])
    assert modus == "explizit"
    assert {"Docker", "Kubernetes"} <= terme


def test_fallback_braucht_mehrheit_und_ignoriert_stoppwoerter():
    r = ats.bewerte_must_have("Abgeschlossenes Studium der Informatik", [], ats.norm("studium der biologie"))
    assert r["modus"] == "fallback"
    assert "Studium" not in r["terme"]          # Stoppwort
    assert r["abgedeckt"] is False


def test_lies_analyse_trennt_keywords_ohne_ci_cd_zu_zerlegen():
    must, kws = ats.lies_analyse(ANALYSE)
    assert len(must) == 3
    assert "CI/CD" in kws and "CI" not in kws


def test_entwurf_text_ignoriert_front_matter_und_quellen():
    from conftest import ENTWURF
    text = ats.entwurf_text(ENTWURF)
    assert "Kubernetes" not in text
    assert "Musterweg" not in text
    assert "Docker" in text


def test_modus_entwurf_unterscheidet_belegt_und_unbelegt(run_dir):
    (run_dir / "01_analyse.md").write_text(ANALYSE, encoding="utf-8")
    (run_dir / "02_abgleich.md").write_text(ABGLEICH, encoding="utf-8")
    assert ats.main(["--modus", "entwurf", "--run", str(run_dir)]) == 0
    erg = json.loads((run_dir / "05_keywords.json").read_text(encoding="utf-8"))
    assert erg["belegt_fehlend"] == ["CI/CD"]
    assert erg["unbelegt_fehlend"] == ["Kubernetes"]
    assert len(erg["entwurf_sha256"]) == 64
