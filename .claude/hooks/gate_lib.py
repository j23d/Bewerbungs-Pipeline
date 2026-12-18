# -*- coding: utf-8 -*-
"""Gemeinsame Gate-Logik (nur Standardbibliothek).

Wird von den Hooks (quality_gate.py, freigabe_prompt.py) und von
render_pdf.py genutzt. Bewusst ohne Fremdabhaengigkeiten, damit die Hooks
mit dem System-python3 laufen, auch wenn die venv fehlt.

Gate-Bedingungen fuer finalen Output (Stufe 6):
  1) 05_qa.json existiert, "bestanden": true, und "entwurf_sha256" passt zum
     aktuellen 04_entwurf.md (QA hat genau diesen Entwurf geprueft).
  2) freigabe.txt existiert und "entwurf_sha256" passt zum aktuellen
     04_entwurf.md (der Mensch hat genau diesen Entwurf freigegeben).
"""
import hashlib
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNS = os.path.join(ROOT, "runs")

ENTWURF = "04_entwurf.md"
QA = "05_qa.json"
FREIGABE = "freigabe.txt"


def sha256_datei(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def entwurf_hash(run_dir):
    pfad = os.path.join(run_dir, ENTWURF)
    if not os.path.isfile(pfad):
        return None
    return sha256_datei(pfad)


def pruefe_qa(run_dir):
    """Gibt None zurueck, wenn die QA fuer den aktuellen Entwurf bestanden ist,
    sonst eine Fehlermeldung."""
    pfad = os.path.join(run_dir, QA)
    if not os.path.isfile(pfad):
        return f"{QA} fehlt in {run_dir}. Stufe 5 (QA) muss zuerst laufen."
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
    except Exception as e:  # noqa: BLE001
        return f"{QA} nicht lesbar: {e}"
    if daten.get("bestanden") is not True:
        return "QA nicht bestanden (bestanden != true). Zurueck zu Stufe 4."
    aktuell = entwurf_hash(run_dir)
    if aktuell is None:
        return f"{ENTWURF} fehlt in {run_dir}."
    if daten.get("entwurf_sha256") != aktuell:
        return (f"{QA} gehoert nicht zum aktuellen {ENTWURF} (Hash abweichend). "
                f"Der Entwurf wurde nach der QA geaendert -> QA erneut ausfuehren.")
    return None


def lies_freigabe(run_dir):
    """Liest freigabe.txt als 'schluessel: wert'-Zeilen. None, wenn nicht da."""
    pfad = os.path.join(run_dir, FREIGABE)
    if not os.path.isfile(pfad):
        return None
    werte = {}
    with open(pfad, encoding="utf-8") as f:
        for zeile in f:
            if ":" in zeile:
                k, v = zeile.split(":", 1)
                werte[k.strip()] = v.strip()
    return werte


def pruefe_freigabe(run_dir):
    """None, wenn eine gueltige Freigabe fuer den aktuellen Entwurf vorliegt."""
    werte = lies_freigabe(run_dir)
    if werte is None:
        return ("Keine Freigabe. Der Mensch erteilt sie, indem er im Chat "
                "'Freigabe' (oder 'Freigabe <firma>') tippt.")
    aktuell = entwurf_hash(run_dir)
    if aktuell is None:
        return f"{ENTWURF} fehlt in {run_dir}."
    if werte.get("entwurf_sha256") != aktuell:
        return (f"Freigabe gilt nicht fuer den aktuellen {ENTWURF} (Hash abweichend). "
                f"Der Entwurf wurde nach der Freigabe geaendert -> neue Freigabe noetig.")
    return None


def pruefe_gate(run_dir):
    """Liste aller Gate-Verstoesse (leer = Output erlaubt)."""
    fehler = []
    for pruefung in (pruefe_qa, pruefe_freigabe):
        msg = pruefung(run_dir)
        if msg:
            fehler.append(msg)
    return fehler


def freigabefaehige_laeufe(runs_dir=RUNS, firma=None):
    """Laeufe mit bestandener QA fuer den aktuellen Entwurf und ohne gueltige
    Freigabe, neueste zuerst (Verzeichnisnamen beginnen mit dem Zeitstempel)."""
    if not os.path.isdir(runs_dir):
        return []
    treffer = []
    for name in sorted(os.listdir(runs_dir), reverse=True):
        run_dir = os.path.join(runs_dir, name)
        if not os.path.isdir(run_dir):
            continue
        if firma and not name.lower().endswith("-" + firma.lower()):
            continue
        if pruefe_qa(run_dir) is None and pruefe_freigabe(run_dir) is not None:
            treffer.append(run_dir)
    return treffer


# Pfadmuster, die das Gate schuetzt.
# Finale Dokumente: PDFs im Lauf und die erzeugten LaTeX-Quellen in <lauf>/latex/.
RE_FINAL = re.compile(r"(^|/)runs/.+/(anschreiben|lebenslauf)_[^/]+\.(pdf|tex)$")
RE_FREIGABE = re.compile(r"(^|/)freigabe\.txt$")
RE_QA = re.compile(r"(^|/)05_qa(_\d+)?\.json$")
