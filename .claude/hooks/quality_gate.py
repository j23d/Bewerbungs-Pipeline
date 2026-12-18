# -*- coding: utf-8 -*-
"""Quality-Gate + Freigabe-Schutz (PreToolUse; nur Standardbibliothek).

Greift bei Write/Edit/MultiEdit/NotebookEdit und Bash:

  * Finale Dokumente (runs/**/anschreiben_*.pdf|.tex, runs/**/lebenslauf_*.pdf|.tex)
    und jeder Aufruf von render_pdf.py: nur bei bestandener QA UND gueltiger
    Freigabe fuer den aktuellen 04_entwurf.md (siehe gate_lib.py).
  * freigabe.txt: darf Claude weder schreiben noch per Bash anfassen. Nur der
    UserPromptSubmit-Hook freigabe_prompt.py schreibt sie, ausgeloest durch
    eine vom Menschen GETIPPTE Nachricht.
  * 05_qa*.json: nicht per Write/Edit; nur ueber .claude/scripts/qa_speichern.py.

Exit 2 = harter Stop (Begruendung auf stderr geht an Claude).
Fail-closed: Bei unerwartetem Fehler wird blockiert, aber nur, wenn der
Aufruf gate-relevant aussieht. Alles andere bleibt frei, damit ein defekter
Hook nicht die Reparatur blockiert.

Grenze: Der Hook ist eine Leitplanke gegen Versehen und Modell-Drift, keine
Sandbox. Wer absichtlich verschleiert (z. B. Dateinamen zusammensetzt), kommt
an einer Mustererkennung vorbei. render_pdf.py prueft das Gate deshalb
zusaetzlich selbst.
"""
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib  # noqa: E402

RELEVANTE_MUSTER = ("freigabe", "render_pdf", "05_qa", "anschreiben_", "lebenslauf_")
SCHREIB_MUSTER = (">", "tee ", "cp ", "mv ", "sed -i", "rm ", "truncate", "dd ")
# Ausfuehrung von render_pdf.py (python/python3/uv run/direkt), nicht blosse
# Erwaehnung wie in 'git add' oder 'grep'.
RE_RENDER_AUFRUF = re.compile(
    r"(?:^|[;&|(]\s*|\s)(?:\S*python3?\s+(?:-\S+\s+)*|uv\s+run\s+(?:-\S+\s+)*|\./|/)"
    r"\S*render_pdf\.py\b")


def blockiere(msg):
    sys.stderr.write("QUALITY-GATE BLOCKIERT: " + msg + "\n")
    sys.exit(2)


def norm(pfad):
    return pfad.replace("\\", "/")


def absolut(pfad, cwd):
    if os.path.isabs(pfad):
        return pfad
    return os.path.normpath(os.path.join(cwd or os.getcwd(), pfad))


def pruefe_datei_tool(pfad, cwd):
    n = norm(pfad)
    if gate_lib.RE_FREIGABE.search(n):
        blockiere("freigabe.txt wird ausschliesslich vom Freigabe-Hook geschrieben. "
                  "Bitte den Menschen, im Chat 'Freigabe' zu tippen.")
    if gate_lib.RE_QA.search(n):
        blockiere("05_qa*.json nicht direkt schreiben. Nutze "
                  "'uv run .claude/scripts/qa_speichern.py --run <lauf> --qa-json <datei>'.")
    if gate_lib.RE_FINAL.search(n):
        run_dir = os.path.dirname(absolut(pfad, cwd))
        fehler = gate_lib.pruefe_gate(run_dir)
        if fehler:
            blockiere(" | ".join(fehler))


def run_dir_aus_render_aufruf(cmd, cwd):
    try:
        teile = shlex.split(cmd)
    except ValueError:
        return None
    for flag in ("--entwurf", "--out"):
        for i, t in enumerate(teile):
            if t == flag and i + 1 < len(teile):
                wert = teile[i + 1]
                pfad = absolut(wert, cwd)
                return os.path.dirname(pfad) if flag == "--entwurf" else pfad
            if t.startswith(flag + "="):
                wert = t.split("=", 1)[1]
                pfad = absolut(wert, cwd)
                return os.path.dirname(pfad) if flag == "--entwurf" else pfad
    return None


def pruefe_bash(cmd, cwd):
    if "freigabe.txt" in cmd or "freigabe_prompt" in cmd:
        blockiere("freigabe.txt bzw. der Freigabe-Hook darf nicht per Bash angefasst "
                  "werden (auch nicht lesend; zum Lesen das Read-Tool nutzen). "
                  "Die Freigabe erteilt der Mensch durch Tippen von 'Freigabe' im Chat.")
    if "05_qa" in cmd and "qa_speichern.py" not in cmd \
            and any(m in cmd for m in SCHREIB_MUSTER):
        blockiere("05_qa*.json nicht per Bash veraendern. Nutze qa_speichern.py.")
    if RE_RENDER_AUFRUF.search(cmd):
        run_dir = run_dir_aus_render_aufruf(cmd, cwd)
        if not run_dir:
            blockiere("render_pdf.py ohne erkennbares --entwurf/--out aufgerufen; "
                      "Gate kann nicht geprueft werden.")
        fehler = gate_lib.pruefe_gate(run_dir)
        if fehler:
            blockiere(" | ".join(fehler))


def main(raw):
    payload = json.loads(raw)
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or os.getcwd()
    if tool == "Bash":
        pruefe_bash(ti.get("command", "") or "", cwd)
    else:
        pfad = ti.get("file_path") or ti.get("notebook_path") or ti.get("path") or ""
        if pfad:
            pruefe_datei_tool(pfad, cwd)
    sys.exit(0)


if __name__ == "__main__":
    roh = sys.stdin.read()
    try:
        main(roh)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001  (fail-closed nur fuer relevante Aufrufe)
        if any(m in roh for m in RELEVANTE_MUSTER):
            blockiere(f"Interner Hook-Fehler bei gate-relevantem Aufruf ({e!r}). "
                      f"Aus Sicherheitsgruenden blockiert.")
        sys.exit(0)
