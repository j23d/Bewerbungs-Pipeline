# -*- coding: utf-8 -*-
"""Shared gate logic (standard library only).

Used by the hooks (quality_gate.py, approval_prompt.py) and by render_pdf.py.
Deliberately free of third-party dependencies so the hooks run with the
system python3 even when the venv is missing.

Gate conditions for final output (stage 6):
  1) 05_qa.json exists, "bestanden": true, and "entwurf_sha256" matches the
     current 04_entwurf.md (QA checked exactly this draft).
  2) freigabe.txt exists and "entwurf_sha256" matches the current
     04_entwurf.md (the human approved exactly this draft).
"""
import hashlib
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNS = os.path.join(ROOT, "runs")

# File names inside a run directory (German on purpose: user-facing data).
DRAFT = "04_entwurf.md"
QA = "05_qa.json"
APPROVAL = "freigabe.txt"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def draft_hash(run_dir):
    path = os.path.join(run_dir, DRAFT)
    if not os.path.isfile(path):
        return None
    return sha256_file(path)


def check_qa(run_dir):
    """None if QA passed for the current draft, otherwise an error message."""
    path = os.path.join(run_dir, QA)
    if not os.path.isfile(path):
        return f"{QA} fehlt in {run_dir}. Stufe 5 (QA) muss zuerst laufen."
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:  # noqa: BLE001
        return f"{QA} nicht lesbar: {e}"
    if data.get("bestanden") is not True:
        return "QA nicht bestanden (bestanden != true). Zurueck zu Stufe 4."
    current = draft_hash(run_dir)
    if current is None:
        return f"{DRAFT} fehlt in {run_dir}."
    if data.get("entwurf_sha256") != current:
        return (f"{QA} gehoert nicht zum aktuellen {DRAFT} (Hash abweichend). "
                f"Der Entwurf wurde nach der QA geaendert -> QA erneut ausfuehren.")
    return None


def read_approval(run_dir):
    """Reads the approval file as 'key: value' lines. None if missing."""
    path = os.path.join(run_dir, APPROVAL)
    if not os.path.isfile(path):
        return None
    values = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if ":" in line:
                k, v = line.split(":", 1)
                values[k.strip()] = v.strip()
    return values


def check_approval(run_dir):
    """None if a valid approval exists for the current draft."""
    values = read_approval(run_dir)
    if values is None:
        return ("Keine Freigabe. Der Mensch erteilt sie, indem er im Chat "
                "'Freigabe' (oder 'Freigabe <firma>') tippt.")
    current = draft_hash(run_dir)
    if current is None:
        return f"{DRAFT} fehlt in {run_dir}."
    if values.get("entwurf_sha256") != current:
        return (f"Freigabe gilt nicht fuer den aktuellen {DRAFT} (Hash abweichend). "
                f"Der Entwurf wurde nach der Freigabe geaendert -> neue Freigabe noetig.")
    return None


def check_gate(run_dir):
    """List of all gate violations (empty = output allowed)."""
    errors = []
    for check in (check_qa, check_approval):
        msg = check(run_dir)
        if msg:
            errors.append(msg)
    return errors


def approvable_runs(runs_dir=RUNS, company=None):
    """Runs with passed QA for the current draft and without a valid approval,
    newest first (directory names start with the timestamp)."""
    if not os.path.isdir(runs_dir):
        return []
    hits = []
    for name in sorted(os.listdir(runs_dir), reverse=True):
        run_dir = os.path.join(runs_dir, name)
        if not os.path.isdir(run_dir):
            continue
        if company and not name.lower().endswith("-" + company.lower()):
            continue
        if check_qa(run_dir) is None and check_approval(run_dir) is not None:
            hits.append(run_dir)
    return hits


# Path patterns protected by the gate.
# Final documents: PDFs in the run and the generated LaTeX sources in <run>/latex/.
RE_FINAL = re.compile(r"(^|/)runs/.+/(anschreiben|lebenslauf)_[^/]+\.(pdf|tex)$")
RE_APPROVAL = re.compile(r"(^|/)freigabe\.txt$")
RE_QA = re.compile(r"(^|/)05_qa(_\d+)?\.json$")
