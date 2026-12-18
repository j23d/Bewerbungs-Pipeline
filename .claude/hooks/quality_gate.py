# -*- coding: utf-8 -*-
"""Quality gate + approval protection (PreToolUse; standard library only).

Applies to Write/Edit/MultiEdit/NotebookEdit and Bash:

  * Final documents (runs/**/anschreiben_*.pdf|.tex, runs/**/lebenslauf_*.pdf|.tex)
    and every invocation of render_pdf.py: only with passed QA AND a valid
    approval for the current 04_entwurf.md (see gate_lib.py).
  * freigabe.txt: Claude may neither write it nor touch it via Bash. Only the
    UserPromptSubmit hook approval_prompt.py writes it, triggered by a message
    TYPED by the human.
  * 05_qa*.json: not via Write/Edit; only via .claude/scripts/save_qa.py.

Exit 2 = hard stop (reason on stderr is passed to Claude).
Fail-closed: on an unexpected error the call is blocked, but only if it looks
gate-relevant. Everything else stays allowed so a broken hook does not block
its own repair.

Limit: the hook is a guard rail against mistakes and model drift, not a
sandbox. Deliberate obfuscation (e.g. assembling file names) gets past pattern
matching. render_pdf.py therefore checks the gate itself as well.
"""
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib  # noqa: E402

RELEVANT_PATTERNS = ("freigabe", "approval_prompt", "render_pdf", "05_qa",
                     "anschreiben_", "lebenslauf_")
WRITE_PATTERNS = (">", "tee ", "cp ", "mv ", "sed -i", "rm ", "truncate", "dd ")
# Hook script names (current and former) that Bash must not touch.
APPROVAL_HOOK_NAMES = ("approval_prompt", "freigabe_prompt")
# Execution of render_pdf.py (python/python3/uv run/direct), not a mere
# mention as in 'git add' or 'grep'.
RE_RENDER_CALL = re.compile(
    r"(?:^|[;&|(]\s*|\s)(?:\S*python3?\s+(?:-\S+\s+)*|uv\s+run\s+(?:-\S+\s+)*|\./|/)"
    r"\S*render_pdf\.py\b")


def block(msg):
    sys.stderr.write("QUALITY-GATE BLOCKIERT: " + msg + "\n")
    sys.exit(2)


def norm(path):
    return path.replace("\\", "/")


def absolute(path, cwd):
    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(cwd or os.getcwd(), path))


def check_file_tool(path, cwd):
    n = norm(path)
    if gate_lib.RE_APPROVAL.search(n):
        block("freigabe.txt wird ausschliesslich vom Freigabe-Hook geschrieben. "
              "Bitte den Menschen, im Chat 'Freigabe' zu tippen.")
    if gate_lib.RE_QA.search(n):
        block("05_qa*.json nicht direkt schreiben. Nutze "
              "'uv run .claude/scripts/save_qa.py --run <lauf> --qa-json <datei>'.")
    if gate_lib.RE_FINAL.search(n):
        run_dir = os.path.dirname(absolute(path, cwd))
        errors = gate_lib.check_gate(run_dir)
        if errors:
            block(" | ".join(errors))


def run_dir_from_render_call(cmd, cwd):
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return None
    for flag in ("--draft", "--out"):
        for i, t in enumerate(parts):
            value = None
            if t == flag and i + 1 < len(parts):
                value = parts[i + 1]
            elif t.startswith(flag + "="):
                value = t.split("=", 1)[1]
            if value is not None:
                path = absolute(value, cwd)
                return os.path.dirname(path) if flag == "--draft" else path
    return None


def check_bash(cmd, cwd):
    if "freigabe.txt" in cmd or any(n in cmd for n in APPROVAL_HOOK_NAMES):
        block("freigabe.txt bzw. der Freigabe-Hook darf nicht per Bash angefasst "
              "werden (auch nicht lesend; zum Lesen das Read-Tool nutzen). "
              "Die Freigabe erteilt der Mensch durch Tippen von 'Freigabe' im Chat.")
    if "05_qa" in cmd and "save_qa.py" not in cmd \
            and any(m in cmd for m in WRITE_PATTERNS):
        block("05_qa*.json nicht per Bash veraendern. Nutze save_qa.py.")
    if RE_RENDER_CALL.search(cmd):
        run_dir = run_dir_from_render_call(cmd, cwd)
        if not run_dir:
            block("render_pdf.py ohne erkennbares --draft/--out aufgerufen; "
                  "Gate kann nicht geprueft werden.")
        errors = gate_lib.check_gate(run_dir)
        if errors:
            block(" | ".join(errors))


def main(raw):
    payload = json.loads(raw)
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or os.getcwd()
    if tool == "Bash":
        check_bash(ti.get("command", "") or "", cwd)
    else:
        path = ti.get("file_path") or ti.get("notebook_path") or ti.get("path") or ""
        if path:
            check_file_tool(path, cwd)
    sys.exit(0)


if __name__ == "__main__":
    raw = sys.stdin.read()
    try:
        main(raw)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001  (fail-closed only for relevant calls)
        if any(m in raw for m in RELEVANT_PATTERNS):
            block(f"Interner Hook-Fehler bei gate-relevantem Aufruf ({e!r}). "
                  f"Aus Sicherheitsgruenden blockiert.")
        sys.exit(0)
