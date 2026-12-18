# -*- coding: utf-8 -*-
import json
import os
import subprocess

import pytest

from conftest import HOOKS, lade_modul, setze_freigabe, setze_qa

import gate_lib

QG = os.path.join(HOOKS, "quality_gate.py")
freigabe_prompt = lade_modul("freigabe_prompt", os.path.join(HOOKS, "freigabe_prompt.py"))


def hook(payload, roh=None):
    eingabe = roh if roh is not None else json.dumps(payload)
    return subprocess.run(["python3", QG], input=eingabe, capture_output=True, text=True)


# ----------------------------- gate_lib ------------------------------------ #
def test_gate_ok_bei_qa_und_freigabe(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert gate_lib.pruefe_gate(str(run_dir)) == []


def test_gate_ohne_freigabe(run_dir):
    setze_qa(run_dir)
    assert any("Keine Freigabe" in f for f in gate_lib.pruefe_gate(str(run_dir)))


def test_gate_qa_nicht_bestanden(run_dir):
    setze_qa(run_dir, bestanden=False)
    setze_freigabe(run_dir)
    assert any("nicht bestanden" in f for f in gate_lib.pruefe_gate(str(run_dir)))


def test_entwurf_nach_freigabe_geaendert_macht_freigabe_ungueltig(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    with open(run_dir / "04_entwurf.md", "a", encoding="utf-8") as f:
        f.write("\nNachtraeglich ergaenzt.\n")
    fehler = gate_lib.pruefe_gate(str(run_dir))
    assert any("nach der Freigabe" in f for f in fehler)
    assert any("nach der QA" in f for f in fehler)


# ----------------------------- quality_gate -------------------------------- #
@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_write_auf_freigabe_blockiert(run_dir, tool):
    r = hook({"tool_name": tool, "tool_input": {"file_path": str(run_dir / "freigabe.txt")}})
    assert r.returncode == 2


def test_write_auf_qa_json_blockiert(run_dir):
    r = hook({"tool_name": "Write", "tool_input": {"file_path": str(run_dir / "05_qa_2.json")}})
    assert r.returncode == 2


def test_bash_mit_freigabe_blockiert(run_dir):
    r = hook({"tool_name": "Bash", "tool_input": {"command": f"echo ok > {run_dir}/freigabe.txt"}})
    assert r.returncode == 2


def test_bash_render_ohne_gate_blockiert(run_dir):
    cmd = f"uv run .claude/scripts/render_pdf.py --entwurf {run_dir}/04_entwurf.md --firma x --out {run_dir}"
    r = hook({"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert r.returncode == 2
    assert "QUALITY-GATE" in r.stderr


def test_bash_render_mit_gate_erlaubt(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    cmd = f"uv run .claude/scripts/render_pdf.py --entwurf {run_dir}/04_entwurf.md --firma x --out {run_dir}"
    assert hook({"tool_name": "Bash", "tool_input": {"command": cmd}}).returncode == 0


@pytest.mark.parametrize("cmd", [
    "uv run render_pdf.py",
    "python3 .claude/scripts/render_pdf.py --firma x",
    "cd /tmp && .venv/bin/python -u .claude/scripts/render_pdf.py",
    "uv run --quiet .claude/scripts/render_pdf.py",
])
def test_bash_render_ohne_pfad_blockiert(cmd):
    r = hook({"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert r.returncode == 2


@pytest.mark.parametrize("cmd", [
    "git add .claude/scripts/render_pdf.py",
    "grep -n Gate .claude/scripts/render_pdf.py",
])
def test_bash_erwaehnung_von_render_erlaubt(cmd):
    assert hook({"tool_name": "Bash", "tool_input": {"command": cmd}}).returncode == 0


@pytest.mark.parametrize("rel", ["lebenslauf_beispiel-gmbh.pdf",
                                 "anschreiben_beispiel-gmbh.pdf",
                                 "latex/anschreiben_beispiel-gmbh.tex"])
def test_write_finale_dokumente_ohne_gate_blockiert(run_dir, rel):
    r = hook({"tool_name": "Write", "tool_input": {"file_path": str(run_dir / rel)}})
    assert r.returncode == 2


def test_harmlose_aufrufe_frei(run_dir):
    assert hook({"tool_name": "Write", "tool_input": {"file_path": str(run_dir / "01_analyse.md")}}).returncode == 0
    assert hook({"tool_name": "Bash", "tool_input": {"command": "ls -la"}}).returncode == 0


def test_kaputter_payload_relevant_blockiert_sonst_frei():
    assert hook(None, roh="kein json freigabe.txt").returncode == 2
    assert hook(None, roh="kein json").returncode == 0


# ----------------------------- freigabe_prompt ----------------------------- #
def prompt(text):
    return json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": text})


def test_freigabe_wird_geschrieben(run_dir, capsys):
    setze_qa(run_dir)
    freigabe_prompt.main(prompt("Freigabe"), runs_dir=str(run_dir.parent))
    assert gate_lib.pruefe_freigabe(str(run_dir)) is None
    assert "FREIGABE ERTEILT" in capsys.readouterr().out


def test_freigabe_mit_firma(run_dir):
    setze_qa(run_dir)
    freigabe_prompt.main(prompt("freigabe andere-firma"), runs_dir=str(run_dir.parent))
    assert not (run_dir / "freigabe.txt").exists()
    freigabe_prompt.main(prompt("Freigabe beispiel-gmbh"), runs_dir=str(run_dir.parent))
    assert gate_lib.pruefe_freigabe(str(run_dir)) is None


@pytest.mark.parametrize("text", ["Freigabe? Moment noch", "keine Freigabe", "ok", "Freigabe erteilt bitte"])
def test_andere_nachrichten_geben_nicht_frei(run_dir, text):
    setze_qa(run_dir)
    freigabe_prompt.main(prompt(text), runs_dir=str(run_dir.parent))
    assert not (run_dir / "freigabe.txt").exists()


def test_keine_freigabe_ohne_bestandene_qa(run_dir, capsys):
    setze_qa(run_dir, bestanden=False)
    freigabe_prompt.main(prompt("Freigabe"), runs_dir=str(run_dir.parent))
    assert not (run_dir / "freigabe.txt").exists()
    assert "NICHTS freigegeben" in capsys.readouterr().out
