# -*- coding: utf-8 -*-
"""Preview PDFs for touch-ups, without QA and approval.

Renders 04_entwurf.md (and the optional layout.yaml) with the same templates
as stage 6, but into <run>/vorschau/ and with a visible "ENTWURF" watermark.
The preview is therefore not fit to send and needs no gate; the final PDFs
are still produced only by render_pdf.py.

With --watch it re-renders whenever 04_entwurf.md, layout.yaml or a template
is saved (PDF viewers such as Okular/Evince reload the file themselves).
Stop with Ctrl+C.

Usage:
  uv run .claude/scripts/preview.py --run runs/<run> [--watch] [--open]

Exit (without --watch): 0 = preview created, 1 = draft invalid,
3 = LaTeX error, 4 = layout.yaml invalid.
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

PREVIEW_DIR = "vorschau"
INTERVAL = 1.0


def create(run_dir, profile_dir=None):
    """Renders the preview. Returns (exit_code, message, paths)."""
    draft = os.path.join(run_dir, "04_entwurf.md")
    if not os.path.isfile(draft):
        return 1, f"{draft} fehlt.", []
    with open(draft, encoding="utf-8") as f:
        md = f.read()
    try:
        ctx_letter, ctx_cv = rd.build_contexts(md, profile_dir or rd.PROFILE)
        layout = rd.load_layout(run_dir)
        paths = rd.render(ctx_letter, ctx_cv, "", os.path.join(run_dir, PREVIEW_DIR),
                          layout, preview=True)
    except rd.DraftError as e:
        return 1, f"Entwurf: {e}", []
    except rd.LayoutError as e:
        return 4, str(e), []
    except rd.LatexError as e:
        return 3, str(e), []
    return 0, "Vorschau erstellt:\n  " + "\n  ".join(paths), paths


def watched_files(run_dir):
    return [os.path.join(run_dir, "04_entwurf.md"), os.path.join(run_dir, rd.LAYOUT)] \
        + sorted(glob.glob(os.path.join(rd.TEMPLATES, "*.tex.j2")))


def snapshot(files):
    return tuple(os.path.getmtime(d) if os.path.exists(d) else None for d in files)


def open_files(paths):
    opener = shutil.which("xdg-open") or shutil.which("open")
    if not opener:
        print("Hinweis: kein xdg-open/open gefunden, PDFs bitte selbst oeffnen.")
        return
    for p in paths:
        subprocess.Popen([opener, p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def report(code, message):
    now = time.strftime("%H:%M:%S")
    stream = sys.stdout if code == 0 else sys.stderr
    print(f"[{now}] {'OK' if code == 0 else 'FEHLER'}: {message}", file=stream, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--watch", action="store_true",
                    help="re-render on every change (Ctrl+C stops)")
    ap.add_argument("--open", action="store_true", help="open the PDFs after the first render")
    args = ap.parse_args(argv)
    run_dir = os.path.abspath(args.run)

    code, message, paths = create(run_dir)
    report(code, message)
    if args.open and paths:
        open_files(paths)
    if not args.watch:
        return code

    files = watched_files(run_dir)
    last = snapshot(files)
    opened = bool(paths)
    print("Beobachte 04_entwurf.md, layout.yaml und die Vorlagen (Strg+C beendet) ...", flush=True)
    try:
        while True:
            time.sleep(INTERVAL)
            current = snapshot(files)
            if current == last:
                continue
            last = current
            code, message, paths = create(run_dir)
            report(code, message)
            if args.open and paths and not opened:
                open_files(paths)
                opened = True
    except KeyboardInterrupt:
        print("\nVorschau beendet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
