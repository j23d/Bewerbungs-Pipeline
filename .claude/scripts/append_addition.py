# -*- coding: utf-8 -*-
"""Stage 3: Permanently appends an answer confirmed in the gap dialog to
profil/ergaenzungen.md, so the same gap is not asked again in later runs.
(The old location profil/ergaenzungen.docx is still read by the snapshot,
but no longer written.)

Only call AFTER the human has confirmed the exact wording
(--confirmed is mandatory and documents exactly that).

Usage:
  uv run .claude/scripts/append_addition.py \
    --date 2026-07-01 --run runs/2026-07-01-1200-acme \
    --question "..." --answer "<wording confirmed by the human>" --confirmed
"""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ADDITIONS = os.path.join(ROOT, "profil", "ergaenzungen.md")

HEADER = (
    "# Ergänzungen zum Masterprofil\n\n"
    "Vom Menschen im Lücken-Dialog (Stufe 3) ausdrücklich bestätigte Angaben.\n"
    "Maßgeblich bei Widersprüchen zwischen Lebenslauf-Versionen.\n"
)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--date", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--question", required=True)
    p.add_argument("--answer", required=True)
    p.add_argument("--confirmed", action="store_true",
                   help="the human explicitly confirmed the wording")
    args = p.parse_args()
    if not args.confirmed:
        sys.exit("FEHLER: Formulierung erst vom Menschen bestaetigen lassen, "
                 "dann mit --confirmed aufrufen.")

    new = not os.path.exists(ADDITIONS)
    with open(ADDITIONS, "a", encoding="utf-8") as f:
        if new:
            f.write(HEADER)
        f.write(f"\n## [{args.date} | Lauf: {args.run}]\n\n")
        f.write(f"**Frage:** {args.question.strip()}\n\n")
        f.write(f"**Antwort:** {args.answer.strip()}\n")
    print(f"Ergaenzung gespeichert in {ADDITIONS}")


if __name__ == "__main__":
    main()
