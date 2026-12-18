# -*- coding: utf-8 -*-
import json

import pytest

import qa_speichern as qs
from conftest import sha


def keywords(run_dir, belegt_fehlend=(), hash_=None):
    (run_dir / "05_keywords.json").write_text(json.dumps({
        "ats_score_gemessen": 80,
        "belegt_fehlend": list(belegt_fehlend),
        "unbelegt_fehlend": [],
        "entwurf_sha256": hash_ or sha(run_dir / "04_entwurf.md"),
    }), encoding="utf-8")


def qa_datei(tmp_path, daten):
    p = tmp_path / "qa_in.json"
    p.write_text("Ergebnis:\n```json\n" + json.dumps(daten) + "\n```", encoding="utf-8")
    return str(p)


def lauf(run_dir, tmp_path, daten):
    return qs.main(["--run", str(run_dir), "--qa-json", qa_datei(tmp_path, daten)])


OK = {"bestanden": True, "findings": []}


def test_bestanden_schreibt_runde_und_kopie(run_dir, tmp_path):
    keywords(run_dir)
    assert lauf(run_dir, tmp_path, OK) == 0
    qa = json.loads((run_dir / "05_qa.json").read_text(encoding="utf-8"))
    assert qa["bestanden"] and qa["runde"] == 1
    assert qa["entwurf_sha256"] == sha(run_dir / "04_entwurf.md")
    assert (run_dir / "05_qa_1.json").exists()


def test_belegtes_fehlendes_keyword_laesst_durchfallen(run_dir, tmp_path):
    keywords(run_dir, belegt_fehlend=["Docker"])
    assert lauf(run_dir, tmp_path, OK) == 4
    qa = json.loads((run_dir / "05_qa.json").read_text(encoding="utf-8"))
    assert qa["bestanden"] is False
    assert qa["findings"][0]["kategorie"] == "ats"


def test_halluzination_ueberstimmt_bestanden_true(run_dir, tmp_path):
    keywords(run_dir)
    daten = {"bestanden": True, "findings": [
        {"kategorie": "halluzination", "schwere": "mittel", "beschreibung": "x", "fix-vorschlag": "y"}]}
    assert lauf(run_dir, tmp_path, daten) == 4


def test_drei_fehlrunden_stoppen(run_dir, tmp_path):
    keywords(run_dir, belegt_fehlend=["Docker"])
    assert [lauf(run_dir, tmp_path, OK) for _ in range(3)] == [4, 4, 5]
    assert (run_dir / "05_qa_3.json").exists()


def test_veraltete_keyword_messung_wird_abgelehnt(run_dir, tmp_path):
    keywords(run_dir, hash_="0" * 64)
    assert lauf(run_dir, tmp_path, OK) == 1
    assert not (run_dir / "05_qa.json").exists()


@pytest.mark.parametrize("daten", [
    {"findings": []},
    {"bestanden": True, "findings": [{"kategorie": "ats", "schwere": "hoch"}]},
    {"bestanden": True, "findings": [{"kategorie": "stil", "schwere": "kritisch"}]},
])
def test_ungueltiges_qa_json(run_dir, tmp_path, daten):
    keywords(run_dir)
    assert lauf(run_dir, tmp_path, daten) == 1


def test_nachbesserung_nach_bestandener_runde_hat_neues_kontingent(run_dir, tmp_path):
    keywords(run_dir, belegt_fehlend=["Docker"])
    assert lauf(run_dir, tmp_path, OK) == 4          # Fehlrunde vor dem Bestehen
    keywords(run_dir)
    assert lauf(run_dir, tmp_path, OK) == 0          # bestanden
    keywords(run_dir, belegt_fehlend=["Docker"])
    assert [lauf(run_dir, tmp_path, OK) for _ in range(3)] == [4, 4, 5]
    qa = json.loads((run_dir / "05_qa.json").read_text(encoding="utf-8"))
    assert qa["runde"] == 5 and qa["fehlrunden"] == 3
