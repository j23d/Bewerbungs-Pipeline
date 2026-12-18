# -*- coding: utf-8 -*-
import json

import pytest

import ats_check as ats

ANALYSIS = """# Analyse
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

MATCHING = """# Profilabgleich
## Keyword-Abdeckung
- Abgedeckte Keywords: Python, Docker, SQL, CI/CD
- Fehlende Keywords: Kubernetes
"""


@pytest.mark.parametrize("term,text,expected", [
    ("Java", "erfahrung mit javascript", False),      # substring does not count
    ("Java", "erfahrung mit java und go", True),
    ("Team", "teamfaehigkeit", False),
    ("Projekt", "mehrere projekte geleitet", True),   # simple inflection
    ("C++", "c++ und rust", True),
    ("CI/CD", "aufbau von ci/cd-pipelines", True),
    ("Größe", "die groesse", True),                   # umlaut normalisation
    ("Machine Learning", "machine   learning", True),
])
def test_occurs(term, text, expected):
    assert ats.occurs(term, ats.norm(text)) is expected


def test_explicit_terms_from_brackets_and_keywords():
    terms, mode = ats.search_terms("Containerisierung (Docker, Kubernetes)", ["Python"])
    assert mode == "explizit"
    assert {"Docker", "Kubernetes"} <= terms


def test_fallback_needs_majority_and_ignores_stop_words():
    r = ats.rate_must_have("Abgeschlossenes Studium der Informatik", [], ats.norm("studium der biologie"))
    assert r["modus"] == "fallback"
    assert "Studium" not in r["terme"]          # stop word
    assert r["abgedeckt"] is False


def test_read_analysis_keeps_ci_cd_intact():
    must, kws = ats.read_analysis(ANALYSIS)
    assert len(must) == 3
    assert "CI/CD" in kws and "CI" not in kws


def test_draft_text_ignores_front_matter_and_sources():
    from conftest import DRAFT
    text = ats.draft_text(DRAFT)
    assert "Kubernetes" not in text
    assert "Musterweg" not in text
    assert "Docker" in text


def test_mode_draft_separates_backed_and_unbacked(run_dir):
    (run_dir / "01_analyse.md").write_text(ANALYSIS, encoding="utf-8")
    (run_dir / "02_abgleich.md").write_text(MATCHING, encoding="utf-8")
    assert ats.main(["--mode", "draft", "--run", str(run_dir)]) == 0
    res = json.loads((run_dir / "05_keywords.json").read_text(encoding="utf-8"))
    assert res["belegt_fehlend"] == ["CI/CD"]
    assert res["unbelegt_fehlend"] == ["Kubernetes"]
    assert len(res["entwurf_sha256"]) == 64
