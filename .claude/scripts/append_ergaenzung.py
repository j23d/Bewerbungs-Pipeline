# -*- coding: utf-8 -*-
"""Stufe 3: Schreibt eine im Luecken-Dialog gesicherte Antwort dauerhaft nach
profil/ergaenzungen.md zurueck, damit dieselbe Luecke kuenftig nicht erneut
abgefragt wird. (Der alte Ablageort profil/ergaenzungen.docx wird vom
Snapshot weiter gelesen, aber nicht mehr beschrieben.)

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

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ERG = os.path.join(ROOT, "profil", "ergaenzungen.md")

KOPF = (
    "# Ergänzungen zum Masterprofil\n\n"
    "Vom Menschen im Lücken-Dialog (Stufe 3) ausdrücklich bestätigte Angaben.\n"
    "Maßgeblich bei Widersprüchen zwischen Lebenslauf-Versionen.\n"
)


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

    neu = not os.path.exists(ERG)
    with open(ERG, "a", encoding="utf-8") as f:
        if neu:
            f.write(KOPF)
        f.write(f"\n## [{args.datum} | Lauf: {args.lauf}]\n\n")
        f.write(f"**Frage:** {args.frage.strip()}\n\n")
        f.write(f"**Antwort:** {args.antwort.strip()}\n")
    print(f"Ergaenzung gespeichert in {ERG}")


if __name__ == "__main__":
    main()
