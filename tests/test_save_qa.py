# -*- coding: utf-8 -*-
import json

import pytest

import save_qa as sq
from conftest import sha


def keywords(run_dir, backed_missing=(), hash_=None):
    (run_dir / "05_keywords.json").write_text(json.dumps({
        "ats_score_gemessen": 80,
        "belegt_fehlend": list(backed_missing),
        "unbelegt_fehlend": [],
        "entwurf_sha256": hash_ or sha(run_dir / "04_entwurf.md"),
    }), encoding="utf-8")


def qa_file(tmp_path, data):
    p = tmp_path / "qa_in.json"
    p.write_text("Ergebnis:\n```json\n" + json.dumps(data) + "\n```", encoding="utf-8")
    return str(p)


def run(run_dir, tmp_path, data):
    return sq.main(["--run", str(run_dir), "--qa-json", qa_file(tmp_path, data)])


OK = {"bestanden": True, "findings": []}


def test_pass_writes_round_and_copy(run_dir, tmp_path):
    keywords(run_dir)
    assert run(run_dir, tmp_path, OK) == 0
    qa = json.loads((run_dir / "05_qa.json").read_text(encoding="utf-8"))
    assert qa["bestanden"] and qa["runde"] == 1
    assert qa["entwurf_sha256"] == sha(run_dir / "04_entwurf.md")
    assert (run_dir / "05_qa_1.json").exists()


def test_backed_missing_keyword_fails(run_dir, tmp_path):
    keywords(run_dir, backed_missing=["Docker"])
    assert run(run_dir, tmp_path, OK) == 4
    qa = json.loads((run_dir / "05_qa.json").read_text(encoding="utf-8"))
    assert qa["bestanden"] is False
    assert qa["findings"][0]["kategorie"] == "ats"


def test_hallucination_overrides_passed_true(run_dir, tmp_path):
    keywords(run_dir)
    data = {"bestanden": True, "findings": [
        {"kategorie": "halluzination", "schwere": "mittel", "beschreibung": "x", "fix-vorschlag": "y"}]}
    assert run(run_dir, tmp_path, data) == 4


def test_three_failed_rounds_stop(run_dir, tmp_path):
    keywords(run_dir, backed_missing=["Docker"])
    assert [run(run_dir, tmp_path, OK) for _ in range(3)] == [4, 4, 5]
    assert (run_dir / "05_qa_3.json").exists()


def test_stale_keyword_measurement_rejected(run_dir, tmp_path):
    keywords(run_dir, hash_="0" * 64)
    assert run(run_dir, tmp_path, OK) == 1
    assert not (run_dir / "05_qa.json").exists()


@pytest.mark.parametrize("data", [
    {"findings": []},
    {"bestanden": True, "findings": [{"kategorie": "ats", "schwere": "hoch"}]},
    {"bestanden": True, "findings": [{"kategorie": "stil", "schwere": "kritisch"}]},
])
def test_invalid_qa_json(run_dir, tmp_path, data):
    keywords(run_dir)
    assert run(run_dir, tmp_path, data) == 1


def test_touch_up_after_passed_round_gets_fresh_allowance(run_dir, tmp_path):
    keywords(run_dir, backed_missing=["Docker"])
    assert run(run_dir, tmp_path, OK) == 4          # failed round before passing
    keywords(run_dir)
    assert run(run_dir, tmp_path, OK) == 0          # passed
    keywords(run_dir, backed_missing=["Docker"])
    assert [run(run_dir, tmp_path, OK) for _ in range(3)] == [4, 4, 5]
    qa = json.loads((run_dir / "05_qa.json").read_text(encoding="utf-8"))
    assert qa["runde"] == 5 and qa["fehlrunden"] == 3
