# -*- coding: utf-8 -*-
"""Stufe 3: Schreibt eine im Luecken-Dialog gesicherte Antwort dauerhaft nach
profil/ergaenzungen.docx zurueck, damit dieselbe Luecke kuenftig nicht erneut
abgefragt wird.

Nur aufrufen, NACHDEM der Mensch die konkrete Formulierung bestaetigt hat
(--bestaetigt ist Pflicht und dokumentiert genau das).

Aufruf:
  uv run .claude/scripts/append_ergaenzung.py \
    --datum 2026-07-01 --lauf runs/2026-07-01-1200-acme \
    --frage "..." --antwort "<vom Menschen bestaetigte Formulierung>" --bestaetigt
"""
import argparse
import os
import sys

from docx import Document

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ERG = os.path.join(ROOT, "profil", "ergaenzungen.docx")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--datum", required=True)
    p.add_argument("--lauf", required=True)
    p.add_argument("--frage", required=True)
    p.add_argument("--antwort", required=True)
    p.add_argument("--bestaetigt", action="store_true",
                   help="Mensch hat die Formulierung ausdruecklich bestaetigt")
    args = p.parse_args()
    if not args.bestaetigt:
        sys.exit("FEHLER: Formulierung erst vom Menschen bestaetigen lassen, "
                 "dann mit --bestaetigt aufrufen.")

    doc = Document(ERG) if os.path.exists(ERG) else Document()
    doc.add_paragraph("")
    h = doc.add_paragraph()
    r = h.add_run(f"[{args.datum} | Lauf: {args.lauf}]")
    r.bold = True
    doc.add_paragraph(f"Frage: {args.frage}")
    doc.add_paragraph(f"Antwort: {args.antwort}")
    doc.save(ERG)
    print(f"Ergaenzung gespeichert in {ERG}")


if __name__ == "__main__":
    main()
