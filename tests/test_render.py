# -*- coding: utf-8 -*-
import pytest
from docx import Document

import render_docx as rd
from conftest import ENTWURF, setze_freigabe, setze_qa


def args(run_dir, firma="beispiel-gmbh"):
    return ["--entwurf", str(run_dir / "04_entwurf.md"), "--firma", firma, "--out", str(run_dir)]


def test_rendert_mit_gate(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir)) == 0
    an = Document(str(run_dir / "anschreiben_beispiel-gmbh.docx"))
    texte = [p.text for p in an.paragraphs]
    assert "Beispiel GmbH" in texte
    assert any(t.startswith("Frau Dr. Beispiel\nHauptstrasse 2") for t in texte)
    assert "Erster Absatz mit Python und Docker." in texte   # Absatz einzeln
    assert "Zweiter Absatz." in texte
    assert texte.count("Sehr geehrte Frau Dr. Beispiel,") == 1
    lb = "\n".join(p.text for p in Document(str(run_dir / "lebenslauf_beispiel-gmbh.docx")).paragraphs)
    assert "2020-2026 Muster AG: Entwicklerin\nSchwerpunkt Python" in lb
    assert "Kubernetes" not in lb                              # Quellen nicht gerendert


def test_ohne_freigabe_exit_2(run_dir):
    setze_qa(run_dir)
    assert rd.main(args(run_dir)) == 2
    assert not (run_dir / "anschreiben_beispiel-gmbh.docx").exists()


def bereit(run_dir, entwurf):
    (run_dir / "04_entwurf.md").write_text(entwurf, encoding="utf-8")
    setze_qa(run_dir)
    setze_freigabe(run_dir)


def test_platzhalter_bricht_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("Zweiter Absatz.", "Ich bringe [X Jahre] Erfahrung mit."))
    assert rd.main(args(run_dir)) == 1
    assert "[X Jahre]" in capsys.readouterr().err


def test_fehlende_kopfdaten_brechen_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("  ort: Musterstadt\n", ""))
    assert rd.main(args(run_dir)) == 1
    assert "ort" in capsys.readouterr().err


def test_ohne_front_matter_bricht_ab(run_dir):
    bereit(run_dir, ENTWURF.split("---\n", 2)[2])
    assert rd.main(args(run_dir)) == 1


def test_fehlender_abschnitt_bricht_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("### Skills\nPython, Docker, SQL\n", ""))
    assert rd.main(args(run_dir)) == 1
    assert "Skills" in capsys.readouterr().err


@pytest.mark.parametrize("firma", ["Beispiel GmbH", "beispiel_gmbh", "ä"])
def test_ungueltiger_slug(run_dir, firma):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir, firma)) == 1
