# -*- coding: utf-8 -*-
import json
import os
import subprocess

import pytest

from conftest import HOOKS, load_module, set_approval, set_qa

import gate_lib

QG = os.path.join(HOOKS, "quality_gate.py")
approval_prompt = load_module("approval_prompt", os.path.join(HOOKS, "approval_prompt.py"))


def hook(payload, raw=None):
    data = raw if raw is not None else json.dumps(payload)
    return subprocess.run(["python3", QG], input=data, capture_output=True, text=True)


# ----------------------------- gate_lib ------------------------------------ #
def test_gate_ok_with_qa_and_approval(run_dir):
    set_qa(run_dir)
    set_approval(run_dir)
    assert gate_lib.check_gate(str(run_dir)) == []


def test_gate_without_approval(run_dir):
    set_qa(run_dir)
    assert any("Keine Freigabe" in f for f in gate_lib.check_gate(str(run_dir)))


def test_gate_qa_failed(run_dir):
    set_qa(run_dir, passed=False)
    set_approval(run_dir)
    assert any("nicht bestanden" in f for f in gate_lib.check_gate(str(run_dir)))


def test_draft_changed_after_approval_invalidates_it(run_dir):
    set_qa(run_dir)
    set_approval(run_dir)
    with open(run_dir / "04_entwurf.md", "a", encoding="utf-8") as f:
        f.write("\nNachtraeglich ergaenzt.\n")
    errors = gate_lib.check_gate(str(run_dir))
    assert any("nach der Freigabe" in f for f in errors)
    assert any("nach der QA" in f for f in errors)


# ----------------------------- quality_gate -------------------------------- #
@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_write_to_approval_blocked(run_dir, tool):
    r = hook({"tool_name": tool, "tool_input": {"file_path": str(run_dir / "freigabe.txt")}})
    assert r.returncode == 2


def test_write_to_qa_json_blocked(run_dir):
    r = hook({"tool_name": "Write", "tool_input": {"file_path": str(run_dir / "05_qa_2.json")}})
    assert r.returncode == 2


def test_bash_with_approval_file_blocked(run_dir):
    r = hook({"tool_name": "Bash", "tool_input": {"command": f"echo ok > {run_dir}/freigabe.txt"}})
    assert r.returncode == 2


@pytest.mark.parametrize("name", ["approval_prompt.py", "freigabe_prompt.py"])
def test_bash_touching_approval_hook_blocked(name):
    r = hook({"tool_name": "Bash", "tool_input": {"command": f"cat .claude/hooks/{name}"}})
    assert r.returncode == 2


def test_bash_render_without_gate_blocked(run_dir):
    cmd = f"uv run .claude/scripts/render_pdf.py --draft {run_dir}/04_entwurf.md --company x --out {run_dir}"
    r = hook({"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert r.returncode == 2
    assert "QUALITY-GATE" in r.stderr


def test_bash_render_with_gate_allowed(run_dir):
    set_qa(run_dir)
    set_approval(run_dir)
    cmd = f"uv run .claude/scripts/render_pdf.py --draft {run_dir}/04_entwurf.md --company x --out {run_dir}"
    assert hook({"tool_name": "Bash", "tool_input": {"command": cmd}}).returncode == 0


@pytest.mark.parametrize("cmd", [
    "uv run render_pdf.py",
    "python3 .claude/scripts/render_pdf.py --company x",
    "cd /tmp && .venv/bin/python -u .claude/scripts/render_pdf.py",
    "uv run --quiet .claude/scripts/render_pdf.py",
])
def test_bash_render_without_path_blocked(cmd):
    r = hook({"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert r.returncode == 2


@pytest.mark.parametrize("cmd", [
    "git add .claude/scripts/render_pdf.py",
    "grep -n Gate .claude/scripts/render_pdf.py",
])
def test_bash_mentioning_render_allowed(cmd):
    assert hook({"tool_name": "Bash", "tool_input": {"command": cmd}}).returncode == 0


@pytest.mark.parametrize("rel", ["lebenslauf_beispiel-gmbh.pdf",
                                 "anschreiben_beispiel-gmbh.pdf",
                                 "latex/anschreiben_beispiel-gmbh.tex"])
def test_write_final_documents_without_gate_blocked(run_dir, rel):
    r = hook({"tool_name": "Write", "tool_input": {"file_path": str(run_dir / rel)}})
    assert r.returncode == 2


def test_harmless_calls_allowed(run_dir):
    assert hook({"tool_name": "Write", "tool_input": {"file_path": str(run_dir / "01_analyse.md")}}).returncode == 0
    assert hook({"tool_name": "Bash", "tool_input": {"command": "ls -la"}}).returncode == 0


def test_broken_payload_blocked_if_relevant_else_allowed():
    assert hook(None, raw="kein json freigabe.txt").returncode == 2
    assert hook(None, raw="kein json").returncode == 0


# ----------------------------- approval_prompt ----------------------------- #
def prompt(text):
    return json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": text})


def test_approval_is_written(run_dir, capsys):
    set_qa(run_dir)
    approval_prompt.main(prompt("Freigabe"), runs_dir=str(run_dir.parent))
    assert gate_lib.check_approval(str(run_dir)) is None
    assert "FREIGABE ERTEILT" in capsys.readouterr().out


def test_approval_with_company(run_dir):
    set_qa(run_dir)
    approval_prompt.main(prompt("freigabe andere-firma"), runs_dir=str(run_dir.parent))
    assert not (run_dir / "freigabe.txt").exists()
    approval_prompt.main(prompt("Freigabe beispiel-gmbh"), runs_dir=str(run_dir.parent))
    assert gate_lib.check_approval(str(run_dir)) is None


@pytest.mark.parametrize("text", ["Freigabe? Moment noch", "keine Freigabe", "ok", "Freigabe erteilt bitte"])
def test_other_messages_do_not_approve(run_dir, text):
    set_qa(run_dir)
    approval_prompt.main(prompt(text), runs_dir=str(run_dir.parent))
    assert not (run_dir / "freigabe.txt").exists()


def test_no_approval_without_passed_qa(run_dir, capsys):
    set_qa(run_dir, passed=False)
    approval_prompt.main(prompt("Freigabe"), runs_dir=str(run_dir.parent))
    assert not (run_dir / "freigabe.txt").exists()
    assert "NICHTS freigegeben" in capsys.readouterr().out
