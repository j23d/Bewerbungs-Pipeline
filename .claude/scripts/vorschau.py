# -*- coding: utf-8 -*-
"""Vorschau-PDFs zum Nachbessern, ohne QA und Freigabe.

Rendert 04_entwurf.md (und die optionale layout.yaml) mit denselben Vorlagen
wie Stufe 6, aber nach <run>/vorschau/ und mit sichtbarem Wasserzeichen
"ENTWURF". Die Vorschau ist damit nicht versandfaehig und braucht kein Gate;
die finalen PDFs entstehen weiterhin nur ueber render_pdf.py.

Mit --beobachten wird bei jedem Speichern von 04_entwurf.md, layout.yaml oder
einer Vorlage neu gerendert (PDF-Betrachter wie Okular/Evince laden die Datei
dann selbst neu). Beenden mit Strg+C.

Aufruf:
  uv run .claude/scripts/vorschau.py --run runs/<lauf> [--beobachten] [--oeffnen]

Exit (ohne --beobachten): 0 = Vorschau erstellt, 1 = Entwurf fehlerhaft,
3 = LaTeX-Fehler, 4 = layout.yaml fehlerhaft.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_pdf as rd  # noqa: E402

VORSCHAU = "vorschau"
INTERVALL = 1.0


def erstelle(run_dir, profil_dir=None):
    """Rendert die Vorschau. Liefert (exit_code, meldung, pfade)."""
    entwurf = os.path.join(run_dir, "04_entwurf.md")
    if not os.path.isfile(entwurf):
        return 1, f"{entwurf} fehlt.", []
    with open(entwurf, encoding="utf-8") as f:
        md = f.read()
    try:
        ctx_an, ctx_lb = rd.baue_kontexte(md, profil_dir or rd.PROFIL)
        layout = rd.lade_layout(run_dir)
        pfade = rd.rendere(ctx_an, ctx_lb, "", os.path.join(run_dir, VORSCHAU),
                           layout, vorschau=True)
    except rd.EntwurfFehler as e:
        return 1, f"Entwurf: {e}", []
    except rd.LayoutFehler as e:
        return 4, str(e), []
    except rd.LatexFehler as e:
        return 3, str(e), []
    return 0, "Vorschau erstellt:\n  " + "\n  ".join(pfade), pfade


def beobachtete_dateien(run_dir):
    return [os.path.join(run_dir, "04_entwurf.md"), os.path.join(run_dir, rd.LAYOUT)] \
        + sorted(glob.glob(os.path.join(rd.VORLAGEN, "*.tex.j2")))


def stand(dateien):
    return tuple(os.path.getmtime(d) if os.path.exists(d) else None for d in dateien)


def oeffne(pfade):
    befehl = shutil.which("xdg-open") or shutil.which("open")
    if not befehl:
        print("Hinweis: kein xdg-open/open gefunden, PDFs bitte selbst oeffnen.")
        return
    for p in pfade:
        subprocess.Popen([befehl, p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def melde(code, meldung):
    zeit = time.strftime("%H:%M:%S")
    ziel = sys.stdout if code == 0 else sys.stderr
    print(f"[{zeit}] {'OK' if code == 0 else 'FEHLER'}: {meldung}", file=ziel, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--beobachten", action="store_true",
                    help="bei jeder Aenderung neu rendern (Strg+C beendet)")
    ap.add_argument("--oeffnen", action="store_true", help="PDFs nach dem ersten Rendern oeffnen")
    args = ap.parse_args(argv)
    run_dir = os.path.abspath(args.run)

    code, meldung, pfade = erstelle(run_dir)
    melde(code, meldung)
    if args.oeffnen and pfade:
        oeffne(pfade)
    if not args.beobachten:
        return code

    dateien = beobachtete_dateien(run_dir)
    letzter = stand(dateien)
    geoeffnet = bool(pfade)
    print("Beobachte 04_entwurf.md, layout.yaml und die Vorlagen (Strg+C beendet) ...", flush=True)
    try:
        while True:
            time.sleep(INTERVALL)
            aktuell = stand(dateien)
            if aktuell == letzter:
                continue
            letzter = aktuell
            code, meldung, pfade = erstelle(run_dir)
            melde(code, meldung)
            if args.oeffnen and pfade and not geoeffnet:
                oeffne(pfade)
                geoeffnet = True
    except KeyboardInterrupt:
        print("\nVorschau beendet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
