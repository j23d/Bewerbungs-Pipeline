# -*- coding: utf-8 -*-
"""Gemeinsame Fixtures. Alle Daten sind fiktiv (Erika Musterfrau);
DOCX entstehen zur Laufzeit in tmp_path, nichts Binaeres liegt im Repo."""
import hashlib
import importlib.util
import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HOOKS = os.path.join(ROOT, ".claude", "hooks")
SCRIPTS = os.path.join(ROOT, ".claude", "scripts")
sys.path.insert(0, HOOKS)
sys.path.insert(0, SCRIPTS)

ENTWURF = """---
kopfdaten:
  absender_name: Erika Musterfrau
  absender_kontakt: |
    Musterweg 1, 12345 Musterstadt
    0123 456789, erika@example.org
  firma_name: Beispiel GmbH
  firma_adresse: |
    Hauptstrasse 2
    54321 Beispielstadt
  ansprechpartner: Frau Dr. Beispiel
  ort: Musterstadt
  datum: 4. Dezember 2026
  betreff: Bewerbung als Python-Entwicklerin
  anrede: Sehr geehrte Frau Dr. Beispiel,
  gruss: Mit freundlichen Grüßen
---
# Entwurf

## Anschreiben
Erster Absatz mit Python und Docker.

Zweiter Absatz.

## Lebenslauf
### Kurzprofil
Python-Entwicklerin mit Erfahrung in Docker.
### Berufserfahrung
- 2020-2026 Muster AG: Entwicklerin
  Schwerpunkt Python
- 2018-2020 Test GmbH: Werkstudentin
### Ausbildung
- 2018 B.Sc. Informatik
### Skills
Python, Docker, SQL

## Quellen
- Kubernetes erwähnt nur hier -> darf nicht zählen
"""


def lade_modul(name, pfad):
    spec = importlib.util.spec_from_file_location(name, pfad)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def run_dir(tmp_path):
    """Leerer Lauf unter <tmp>/runs/ (Pfad muss 'runs/' enthalten wie im Projekt)."""
    d = tmp_path / "runs" / "2026-12-04-1200-beispiel-gmbh"
    d.mkdir(parents=True)
    (d / "04_entwurf.md").write_text(ENTWURF, encoding="utf-8")
    return d


def sha(pfad):
    return hashlib.sha256(open(pfad, "rb").read()).hexdigest()


def setze_qa(run_dir, bestanden=True, hash_=None):
    (run_dir / "05_qa.json").write_text(json.dumps({
        "bestanden": bestanden,
        "entwurf_sha256": hash_ or sha(run_dir / "04_entwurf.md"),
        "findings": [],
    }), encoding="utf-8")


def setze_freigabe(run_dir, hash_=None):
    (run_dir / "freigabe.txt").write_text(
        f"entwurf_sha256: {hash_ or sha(run_dir / '04_entwurf.md')}\nquelle: test\n",
        encoding="utf-8")
