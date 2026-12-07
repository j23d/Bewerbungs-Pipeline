# -*- coding: utf-8 -*-
"""Profil-Snapshot: macht das Masterprofil fuer alle Stufen lesbar.

Extrahiert Text aus
  profil/lebenslauf.docx      (Pflicht)
  profil/ergaenzungen.docx    (optional)
  profil/nachweise/*.pdf      (Textebene; ohne Text -> OCR)
nach <run>/profil_text.md. Stufen 2, 4 und 5 (qa-reviewer) lesen NUR diese
Datei. Erzeugt bei Laufstart und erneut nach Stufe 3 (ergaenzungen.docx
hat sich dann geaendert).

PDF-Text: zuerst pdftotext (poppler), ersatzweise pypdf. Liefert das keinen
Text (Scan), laeuft OCR mit ocrmypdf -l deu+eng. OCR-Ergebnisse werden pro
PDF-Hash in profil/nachweise/.cache/ gespeichert (gitignored ueber profil/**)
und im Snapshot als "(OCR)" markiert: OCR kann Zahlen/Daten falsch lesen.

Aufruf:
  uv run .claude/scripts/profil_snapshot.py --run runs/<lauf>
Exit: 0 = ok, 1 = lebenslauf.docx fehlt.
"""
import argparse
import datetime
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MIN_ZEICHEN = 20  # weniger Nicht-Leerzeichen gilt als "kein Text" (Scan)


def docx_text(pfad):
    """Absaetze UND Tabellen in Dokumentreihenfolge (Lebenslaeufe nutzen oft Tabellen)."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(pfad)
    zeilen = []
    for kind in doc.element.body.iterchildren():
        tag = kind.tag.rsplit("}", 1)[-1]
        if tag == "p":
            t = Paragraph(kind, doc).text.strip()
            if t:
                zeilen.append(t)
        elif tag == "tbl":
            for reihe in Table(kind, doc).rows:
                zellen = []
                for z in reihe.cells:
                    t = z.text.strip()
                    if t and t not in zellen:  # verbundene Zellen nur einmal
                        zellen.append(t)
                if zellen:
                    zeilen.append(" | ".join(zellen))
    return "\n".join(zeilen)


def hat_text(text):
    return len("".join(text.split())) >= MIN_ZEICHEN


def pdf_textebene(pfad):
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", pfad, "-"],
                           capture_output=True, text=True, check=False)
        if r.returncode == 0:
            return r.stdout
    from pypdf import PdfReader
    return "\n".join((s.extract_text() or "") for s in PdfReader(pfad).pages)


def sha256(pfad):
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def tesseract_sprachen():
    if not shutil.which("tesseract"):
        return set()
    r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=False)
    return {z.strip() for z in r.stdout.splitlines()[1:] if z.strip()}


def ocr(pfad, cache_dir):
    """OCR mit Cache. Gibt (text, hinweis) zurueck; text None bei Fehler."""
    os.makedirs(cache_dir, exist_ok=True)
    cache = os.path.join(cache_dir, sha256(pfad) + ".txt")
    if os.path.isfile(cache):
        with open(cache, encoding="utf-8") as f:
            return f.read(), "aus Cache"
    fehlend = {"deu", "eng"} - tesseract_sprachen()
    if fehlend:
        return None, (f"OCR nicht moeglich: tesseract-Sprachpaket(e) fehlen: "
                      f"{', '.join(sorted(fehlend))} (z. B. 'sudo apt install tesseract-ocr-deu')")
    import ocrmypdf

    with tempfile.TemporaryDirectory() as tmp:
        sidecar = os.path.join(tmp, "text.txt")
        try:
            ocrmypdf.ocr(pfad, os.path.join(tmp, "out.pdf"), language=["deu", "eng"],
                         sidecar=sidecar, force_ocr=True, progress_bar=False)
        except Exception as e:  # noqa: BLE001
            return None, f"OCR fehlgeschlagen: {e}"
        with open(sidecar, encoding="utf-8") as f:
            text = f.read()
    with open(cache, "w", encoding="utf-8") as f:
        f.write(text)
    return text, "neu erkannt"


def pdf_abschnitt(pfad, cache_dir, warnungen):
    name = "nachweise/" + os.path.basename(pfad)
    text = pdf_textebene(pfad)
    if hat_text(text):
        return f"## Quelle: {name} (Textebene)\n\n{text.strip()}\n"
    text, hinweis = ocr(pfad, cache_dir)
    if text is None or not hat_text(text):
        grund = hinweis if text is None else "OCR fand keinen Text"
        warnungen.append(f"{name}: kein Text verfuegbar ({grund}). Gilt NICHT als Beleg.")
        return f"## Quelle: {name} (KEIN TEXT - gilt nicht als Beleg)\n\n{grund}\n"
    return (f"## Quelle: {name} (OCR)\n\n"
            f"> OCR-Text ({hinweis}): Zahlen, Daten und Namen koennen falsch erkannt sein. "
            f"Belege hieraus mit \"(OCR)\" kennzeichnen.\n\n{text.strip()}\n")


def erzeuge(run, profil_dir):
    lebenslauf = os.path.join(profil_dir, "lebenslauf.docx")
    if not os.path.isfile(lebenslauf):
        raise FileNotFoundError(f"Masterprofil fehlt: {lebenslauf}")
    warnungen = []
    teile = [
        "# Profil-Snapshot",
        "",
        f"Erzeugt: {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}",
        "Einzige Faktenquelle fuer Stufen 2, 4 und 5. Nichts darueber hinaus behaupten.",
        "",
        "## Quelle: lebenslauf.docx\n\n" + docx_text(lebenslauf) + "\n",
    ]
    ergaenzungen = os.path.join(profil_dir, "ergaenzungen.docx")
    if os.path.isfile(ergaenzungen):
        teile.append("## Quelle: ergaenzungen.docx\n\n" + docx_text(ergaenzungen) + "\n")
    cache_dir = os.path.join(profil_dir, "nachweise", ".cache")
    for pdf in sorted(glob.glob(os.path.join(profil_dir, "nachweise", "*.pdf"))):
        teile.append(pdf_abschnitt(pdf, cache_dir, warnungen))
    if warnungen:
        teile.append("## Warnungen\n\n" + "\n".join("- " + w for w in warnungen) + "\n")
    ziel = os.path.join(run, "profil_text.md")
    with open(ziel, "w", encoding="utf-8") as f:
        f.write("\n".join(teile))
    return ziel, warnungen


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--profil", default=os.path.join(ROOT, "profil"))
    args = ap.parse_args(argv)
    try:
        ziel, warnungen = erzeuge(args.run, args.profil)
    except FileNotFoundError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1
    print(f"Snapshot geschrieben: {ziel}")
    for w in warnungen:
        print("WARNUNG: " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
