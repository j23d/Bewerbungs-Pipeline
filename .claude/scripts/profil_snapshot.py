# -*- coding: utf-8 -*-
"""Profil-Snapshot: macht das Masterprofil fuer alle Stufen lesbar.

Quellen:
  profil/lebenslauf/*         Lebenslauf-Versionen (mind. eine Pflicht)
  profil/lebenslauf.docx      (alter Ablageort, wird weiter gelesen)
  profil/ergaenzungen.md      bestaetigte Ergaenzungen (optional; alter Ablageort
                              profil/ergaenzungen.docx wird weiter gelesen)
  profil/nachweise/*.pdf      Zeugnisse, Zertifikate

Unterstuetzte Lebenslauf-Formate: .docx .odt .pages .pdf .txt .md .tex
  .docx/.odt   direkt gelesen (Absaetze und Tabellen in Dokumentreihenfolge)
  .pages       LibreOffice (soffice, Import ueber libetonyek); sonst das in der
               Datei eingebettete Vorschau-PDF (evtl. unvollstaendig, markiert)
  .pdf         Textebene (pdftotext, ersatzweise pypdf); ohne Text OCR mit
               ocrmypdf -l deu+eng (markiert "(OCR)")
  .txt/.md     als Text (UTF-8, ersatzweise cp1252)
  .tex         LaTeX-Quelltext als Text; Kommentare (%, comment-Umgebung) werden
               entfernt, weil dort oft alte/verworfene Angaben stehen

Bewerbungsfotos in profil/Bilder/ (.jpg .jpeg .png) werden im Snapshot nur
aufgelistet (Pfad + Datum), damit Stufe 4 eines im Entwurf waehlen kann.

Mehrere Lebenslauf-Versionen: jede ist eine eigene Quelle mit Aenderungsdatum,
neueste zuerst. Keine hat automatisch Vorrang. Widersprueche klaert Stufe 3;
die bestaetigte Fassung in ergaenzungen.md ist dann massgeblich.

Teure Umwandlungen (OCR, Pages) werden pro Datei-Hash in
profil/.cache/ gespeichert (gitignored ueber profil/**).

Ergebnis: <run>/profil_text.md. Stufen 2, 4 und 5 lesen NUR diese Datei.
Erzeugt bei Laufstart und erneut nach Stufe 3.

Aufruf:
  uv run .claude/scripts/profil_snapshot.py --run runs/<lauf>
Exit: 0 = ok, 1 = kein lesbarer Lebenslauf.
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
import xml.etree.ElementTree as ET
import re
import zipfile

import fotos

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MIN_ZEICHEN = 20  # weniger Nicht-Leerzeichen gilt als "kein Text" (Scan)
CV_FORMATE = (".docx", ".odt", ".pages", ".pdf", ".txt", ".md", ".tex")


class KeinText(Exception):
    """Datei liefert keinen verwertbaren Text; Nachricht = Grund."""


def hat_text(text):
    return bool(text) and len("".join(text.split())) >= MIN_ZEICHEN


def sha256(pfad):
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def gecacht(pfad, cache_dir, art, erzeuge):
    """Ergebnis von erzeuge() pro Datei-Hash cachen. erzeuge -> text oder KeinText."""
    os.makedirs(cache_dir, exist_ok=True)
    datei = os.path.join(cache_dir, f"{sha256(pfad)}.{art}.txt")
    if os.path.isfile(datei):
        with open(datei, encoding="utf-8") as f:
            return f.read()
    text = erzeuge()
    with open(datei, "w", encoding="utf-8") as f:
        f.write(text)
    return text


# --------------------------------------------------------------------------- #
# Formate
# --------------------------------------------------------------------------- #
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


ODF_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
ODF_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"


def _odf_inline(elem):
    """Text eines Absatzes inkl. Leerzeichen-, Tab- und Umbruch-Elementen."""
    teile = [elem.text or ""]
    for kind in elem:
        tag = kind.tag
        if tag == ODF_TEXT + "s":
            teile.append(" " * int(kind.get(ODF_TEXT + "c", "1")))
        elif tag == ODF_TEXT + "tab":
            teile.append("\t")
        elif tag == ODF_TEXT + "line-break":
            teile.append("\n")
        elif tag != ODF_TEXT + "note":  # Fussnoten auslassen
            teile.append(_odf_inline(kind))
        teile.append(kind.tail or "")
    return "".join(teile)


def _odf_bloecke(elem, zeilen):
    for kind in elem:
        if kind.tag in (ODF_TEXT + "p", ODF_TEXT + "h"):
            t = _odf_inline(kind).strip()
            if t:
                zeilen.append(t)
        elif kind.tag == ODF_TABLE + "table":
            for reihe in kind.iter(ODF_TABLE + "table-row"):
                zellen = []
                for zelle in reihe.findall(ODF_TABLE + "table-cell"):
                    innen = []
                    _odf_bloecke(zelle, innen)
                    t = " ".join(innen).strip()
                    if t:
                        zellen.append(t)
                if zellen:
                    zeilen.append(" | ".join(zellen))
        else:
            _odf_bloecke(kind, zeilen)


def odt_text(pfad):
    with zipfile.ZipFile(pfad) as z:
        wurzel = ET.fromstring(z.read("content.xml"))
    zeilen = []
    _odf_bloecke(wurzel, zeilen)
    return "\n".join(zeilen)


def textdatei(pfad):
    with open(pfad, "rb") as f:
        roh = f.read()
    try:
        return roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        return roh.decode("cp1252", errors="replace")


RE_TEX_COMMENT_ENV = re.compile(r"\\begin\{comment\}.*?\\end\{comment\}", re.DOTALL)


def tex_ohne_kommentare(text):
    """Entfernt LaTeX-Kommentare; escapte Prozentzeichen (\\%) bleiben."""
    text = RE_TEX_COMMENT_ENV.sub("", text)
    zeilen = []
    for zeile in text.splitlines():
        i = 0
        while True:
            i = zeile.find("%", i)
            if i < 0:
                break
            backslashes = len(zeile[:i]) - len(zeile[:i].rstrip("\\"))
            if backslashes % 2 == 0:      # nicht escaped -> Kommentarbeginn
                zeile = zeile[:i]
                break
            i += 1
        if zeile.strip() or not zeile:
            zeilen.append(zeile.rstrip())
    # mehrfache Leerzeilen (Reste entfernter Kommentarbloecke) zusammenfassen
    return re.sub(r"\n{3,}", "\n\n", "\n".join(zeilen)).strip() + "\n"


def pdf_textebene(pfad):
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", pfad, "-"],
                           capture_output=True, text=True, check=False)
        if r.returncode == 0:
            return r.stdout
    from pypdf import PdfReader
    return "\n".join((s.extract_text() or "") for s in PdfReader(pfad).pages)


def tesseract_sprachen():
    if not shutil.which("tesseract"):
        return set()
    r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=False)
    return {z.strip() for z in r.stdout.splitlines()[1:] if z.strip()}


def ocr_roh(pfad):
    fehlend = {"deu", "eng"} - tesseract_sprachen()
    if fehlend:
        raise KeinText(f"OCR nicht moeglich: tesseract-Sprachpaket(e) fehlen: "
                       f"{', '.join(sorted(fehlend))} (z. B. 'sudo apt install tesseract-ocr-deu')")
    import ocrmypdf

    with tempfile.TemporaryDirectory() as tmp:
        sidecar = os.path.join(tmp, "text.txt")
        try:
            ocrmypdf.ocr(pfad, os.path.join(tmp, "out.pdf"), language=["deu", "eng"],
                         sidecar=sidecar, force_ocr=True, progress_bar=False)
        except Exception as e:  # noqa: BLE001
            raise KeinText(f"OCR fehlgeschlagen: {e}") from e
        with open(sidecar, encoding="utf-8") as f:
            return f.read()


def pdf_text(pfad, cache_dir):
    """(text, art) mit art 'Textebene' oder 'OCR'."""
    text = pdf_textebene(pfad)
    if hat_text(text):
        return text, "Textebene"
    text = gecacht(pfad, cache_dir, "ocr", lambda: ocr_roh(pfad))
    if not hat_text(text):
        raise KeinText("OCR fand keinen Text")
    return text, "OCR"


def soffice_txt(pfad):
    """Umwandlung mit LibreOffice in Text; isoliertes Profil, damit eine offene
    LibreOffice-Instanz nicht stoert."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise KeinText("LibreOffice (soffice) nicht installiert")
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run(
            [soffice, f"-env:UserInstallation=file://{tmp}/profil", "--headless",
             "--convert-to", "txt:Text (encoded):UTF8", "--outdir", tmp, pfad],
            capture_output=True, text=True, timeout=120, check=False)
        ziel = os.path.join(tmp, os.path.splitext(os.path.basename(pfad))[0] + ".txt")
        if r.returncode != 0 or not os.path.isfile(ziel):
            raise KeinText(f"LibreOffice-Umwandlung fehlgeschlagen: {(r.stderr or r.stdout).strip()[:200]}")
        with open(ziel, encoding="utf-8-sig") as f:
            return f.read()


def pages_vorschau_pdf(pfad, tmp):
    """Eingebettetes Vorschau-PDF aus einer .pages-Datei (ZIP oder Paket-Ordner)."""
    kandidaten = ("QuickLook/Preview.pdf", "preview.pdf", "QuickLook/preview.pdf")
    ziel = os.path.join(tmp, "vorschau.pdf")
    if os.path.isdir(pfad):
        for k in kandidaten:
            if os.path.isfile(os.path.join(pfad, k)):
                shutil.copy(os.path.join(pfad, k), ziel)
                return ziel
        return None
    try:
        with zipfile.ZipFile(pfad) as z:
            namen = {n.lower(): n for n in z.namelist()}
            for k in kandidaten:
                if k.lower() in namen:
                    with open(ziel, "wb") as f:
                        f.write(z.read(namen[k.lower()]))
                    return ziel
    except zipfile.BadZipFile:
        return None
    return None


def pages_text(pfad, cache_dir):
    """(text, art) mit art 'LibreOffice' oder 'Vorschau-PDF[, OCR]'."""
    gruende = []
    if os.path.isfile(pfad):  # soffice kann keine Paket-Ordner
        try:
            text = gecacht(pfad, cache_dir, "pages", lambda: soffice_txt(pfad))
            if hat_text(text):
                return text, "LibreOffice"
            gruende.append("LibreOffice lieferte keinen Text")
        except (KeinText, subprocess.TimeoutExpired) as e:
            gruende.append(str(e) or "LibreOffice-Zeitlimit")
    with tempfile.TemporaryDirectory() as tmp:
        vorschau = pages_vorschau_pdf(pfad, tmp)
        if vorschau:
            text, art = pdf_text(vorschau, cache_dir)
            return text, "Vorschau-PDF" + (", OCR" if art == "OCR" else "")
    gruende.append("kein eingebettetes Vorschau-PDF")
    raise KeinText("; ".join(gruende))


def datei_text(pfad, cache_dir):
    """(text, art) fuer jedes unterstuetzte Format; KeinText bei Misserfolg."""
    endung = os.path.splitext(pfad)[1].lower()
    if endung == ".docx":
        return docx_text(pfad), "DOCX"
    if endung == ".odt":
        return odt_text(pfad), "ODT"
    if endung in (".txt", ".md"):
        return textdatei(pfad), "Text"
    if endung == ".tex":
        return tex_ohne_kommentare(textdatei(pfad)), "LaTeX"
    if endung == ".pdf":
        return pdf_text(pfad, cache_dir)
    if endung == ".pages":
        return pages_text(pfad, cache_dir)
    raise KeinText(f"Format {endung} nicht unterstuetzt")


# --------------------------------------------------------------------------- #
# Snapshot
# --------------------------------------------------------------------------- #
HINWEISE = {
    "OCR": "OCR-Text: Zahlen, Daten und Namen koennen falsch erkannt sein. "
           "Belege hieraus mit \"(OCR)\" kennzeichnen.",
    "LaTeX": "LaTeX-Quelltext (Kommentare entfernt). Inhalte stehen in Makro-Argumenten, "
             "z. B. moderncv \\cventry{Zeitraum}{Titel}{Arbeitgeber}{Ort}{}{Beschreibung}; "
             "Kontaktdaten in \\name, \\address, \\phone, \\email, \\homepage. "
             "Layout-/Praeambel-Befehle sind keine Fakten.",
    "Vorschau-PDF": "Nur das eingebettete Vorschau-PDF war lesbar; es kann unvollstaendig "
                    "sein (oft nur die erste Seite).",
}


def abschnitt(titel, text, art, zusatz=""):
    kopf = f"## Quelle: {titel} ({art}{zusatz})"
    hinweise = [f"> {h}" for k, h in HINWEISE.items() if k in art]
    return "\n".join([kopf, ""] + hinweise + ([""] if hinweise else []) + [text.strip(), ""])


def quelle_lesen(pfad, titel, cache_dir, warnungen, zusatz=""):
    try:
        text, art = datei_text(pfad, cache_dir)
        if not hat_text(text):
            raise KeinText("kein Text gefunden")
    except KeinText as e:
        warnungen.append(f"{titel}: kein Text verfuegbar ({e}). Gilt NICHT als Beleg.")
        return f"## Quelle: {titel} (KEIN TEXT - gilt nicht als Beleg)\n\n{e}\n", False
    return abschnitt(titel, text, art, zusatz), True


def lebenslauf_dateien(profil_dir, warnungen):
    dateien = []
    alt = os.path.join(profil_dir, "lebenslauf.docx")
    if os.path.isfile(alt):
        dateien.append(alt)
    ordner = os.path.join(profil_dir, "lebenslauf")
    if os.path.isdir(ordner):
        for name in sorted(os.listdir(ordner)):
            pfad = os.path.join(ordner, name)
            if name.startswith((".", "~$")) or name in ("HINWEIS.md", "README.md"):
                continue
            if os.path.splitext(name)[1].lower() in CV_FORMATE:
                dateien.append(pfad)  # .pages kann auch ein Paket-Ordner sein
            elif os.path.isfile(pfad):
                warnungen.append(f"lebenslauf/{name}: Format nicht unterstuetzt, uebersprungen.")
    # neueste zuerst
    return sorted(dateien, key=os.path.getmtime, reverse=True)


def erzeuge(run, profil_dir):
    warnungen = []
    cache_dir = os.path.join(profil_dir, ".cache")
    cvs = lebenslauf_dateien(profil_dir, warnungen)
    if not cvs:
        raise FileNotFoundError(
            f"Kein Lebenslauf gefunden. Lege ihn in {os.path.join(profil_dir, 'lebenslauf')}/ ab "
            f"({', '.join(CV_FORMATE)}).")

    cv_teile, lesbar = [], 0
    for i, pfad in enumerate(cvs):
        titel = os.path.relpath(pfad, profil_dir)
        datum = datetime.date.fromtimestamp(os.path.getmtime(pfad)).isoformat()
        zusatz = f", geaendert {datum}" + (", neueste Version" if i == 0 and len(cvs) > 1 else "")
        teil, ok = quelle_lesen(pfad, titel, cache_dir, warnungen, zusatz)
        cv_teile.append(teil)
        lesbar += ok
    if not lesbar:
        raise FileNotFoundError("Kein Lebenslauf lesbar: " + " | ".join(warnungen))

    teile = [
        "# Profil-Snapshot",
        "",
        f"Erzeugt: {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}",
        "Einzige Faktenquelle fuer Stufen 2, 4 und 5. Nichts darueber hinaus behaupten.",
        "",
    ]
    if len(cvs) > 1:
        teile += [
            f"**{len(cvs)} Lebenslauf-Versionen** (neueste zuerst). Keine hat automatisch Vorrang:",
            "Widersprueche zwischen Versionen (Zeitraeume, Titel, Kontaktdaten ...) sind Luecken",
            "fuer Stufe 3. Bereits geklaerte Fassungen stehen in ergaenzungen.md und sind",
            "massgeblich. Kontaktdaten ohne Widerspruch: aus der neuesten Version.",
            "",
        ]
    teile += cv_teile
    ergaenzungen_md = os.path.join(profil_dir, "ergaenzungen.md")
    if os.path.isfile(ergaenzungen_md):
        with open(ergaenzungen_md, encoding="utf-8") as f:
            teile.append(abschnitt("ergaenzungen.md", f.read(),
                                   "Markdown, bestaetigt, massgeblich bei Widerspruechen"))
    ergaenzungen_docx = os.path.join(profil_dir, "ergaenzungen.docx")
    if os.path.isfile(ergaenzungen_docx):  # alter Ablageort, wird weiter gelesen
        teile.append(abschnitt("ergaenzungen.docx", docx_text(ergaenzungen_docx),
                               "DOCX, bestaetigt, massgeblich bei Widerspruechen"))
    for pdf in sorted(glob.glob(os.path.join(profil_dir, "nachweise", "*.pdf"))):
        teil, _ = quelle_lesen(pdf, os.path.relpath(pdf, profil_dir), cache_dir, warnungen)
        teile.append(teil)
    teile.append(foto_abschnitt(profil_dir, warnungen))
    if warnungen:
        teile.append("## Warnungen\n\n" + "\n".join("- " + w for w in warnungen) + "\n")

    ziel = os.path.join(run, "profil_text.md")
    with open(ziel, "w", encoding="utf-8") as f:
        f.write("\n".join(teile))
    return ziel, warnungen


def foto_abschnitt(profil_dir, warnungen):
    liste, uebersprungen = fotos.foto_dateien(profil_dir)
    for name in uebersprungen:
        warnungen.append(f"Bilder/{name}: Format nicht unterstuetzt "
                         f"({', '.join(fotos.FOTO_FORMATE)}), uebersprungen.")
    zeilen = ["## Bewerbungsfotos", ""]
    if not liste:
        zeilen.append("Keins vorhanden. Im Entwurf kein Feld `foto` setzen.")
        return "\n".join(zeilen) + "\n"
    for i, pfad in enumerate(liste):
        datum = datetime.date.fromtimestamp(os.path.getmtime(pfad)).isoformat()
        rel = os.path.relpath(pfad, os.path.dirname(profil_dir))
        zeilen.append(f"- `{rel}` (geaendert {datum}" + (", neuestes" if i == 0 else "") + ")")
    zeilen += ["", "Im Entwurf als `foto:` in den Kopfdaten angeben (Standard: neuestes, "
                   "ausser der Mensch hat ein anderes gewaehlt). Nur Bild, kein Beleg."]
    return "\n".join(zeilen) + "\n"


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
