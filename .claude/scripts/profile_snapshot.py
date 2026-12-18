# -*- coding: utf-8 -*-
"""Profile snapshot: makes the master profile readable for all stages.

Sources:
  profil/lebenslauf/*         CV versions (at least one required)
  profil/lebenslauf.docx      (old location, still read)
  profil/ergaenzungen.md      confirmed additions (optional; the old location
                              profil/ergaenzungen.docx is still read)
  profil/nachweise/*.pdf      certificates, references

Supported CV formats: .docx .odt .pages .pdf .txt .md .tex
  .docx/.odt   read directly (paragraphs and tables in document order)
  .pages       LibreOffice (soffice, import via libetonyek); otherwise the
               preview PDF embedded in the file (possibly incomplete, marked)
  .pdf         text layer (pdftotext, fallback pypdf); without text OCR with
               ocrmypdf -l deu+eng (marked "(OCR)")
  .txt/.md     as text (UTF-8, fallback cp1252)
  .tex         LaTeX source as text; comments (%, comment environment) are
               removed because they often hold old/discarded statements

Application photos in profil/Bilder/ (.jpg .jpeg .png) are only listed in the
snapshot (path + date), so stage 4 can pick one in the draft.

Several CV versions: each is a separate source with its modification date,
newest first. None takes precedence automatically. Stage 3 resolves
contradictions; the confirmed wording in ergaenzungen.md then prevails.

Expensive conversions (OCR, Pages) are cached per file hash in
profil/.cache/ (gitignored via profil/**).

Result: <run>/profil_text.md. Stages 2, 4 and 5 read ONLY this file.
Created at run start and again after stage 3.

Usage:
  uv run .claude/scripts/profile_snapshot.py --run runs/<run>
Exit: 0 = ok, 1 = no readable CV.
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

import photos

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MIN_CHARS = 20  # fewer non-whitespace characters count as "no text" (scan)
CV_FORMATS = (".docx", ".odt", ".pages", ".pdf", ".txt", ".md", ".tex")


class NoText(Exception):
    """File yields no usable text; message = reason."""


def has_text(text):
    return bool(text) and len("".join(text.split())) >= MIN_CHARS


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def cached(path, cache_dir, kind, produce):
    """Cache the result of produce() per file hash. produce -> text or NoText."""
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, f"{sha256(path)}.{kind}.txt")
    if os.path.isfile(cache_file):
        with open(cache_file, encoding="utf-8") as f:
            return f.read()
    text = produce()
    with open(cache_file, "w", encoding="utf-8") as f:
        f.write(text)
    return text


# --------------------------------------------------------------------------- #
# Formats
# --------------------------------------------------------------------------- #
def docx_text(path):
    """Paragraphs AND tables in document order (CVs often use tables)."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(path)
    lines = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            t = Paragraph(child, doc).text.strip()
            if t:
                lines.append(t)
        elif tag == "tbl":
            for row in Table(child, doc).rows:
                cells = []
                for c in row.cells:
                    t = c.text.strip()
                    if t and t not in cells:  # merged cells only once
                        cells.append(t)
                if cells:
                    lines.append(" | ".join(cells))
    return "\n".join(lines)


ODF_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
ODF_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"


def _odf_inline(elem):
    """Text of a paragraph including space, tab and line-break elements."""
    parts = [elem.text or ""]
    for child in elem:
        tag = child.tag
        if tag == ODF_TEXT + "s":
            parts.append(" " * int(child.get(ODF_TEXT + "c", "1")))
        elif tag == ODF_TEXT + "tab":
            parts.append("\t")
        elif tag == ODF_TEXT + "line-break":
            parts.append("\n")
        elif tag != ODF_TEXT + "note":  # skip footnotes
            parts.append(_odf_inline(child))
        parts.append(child.tail or "")
    return "".join(parts)


def _odf_blocks(elem, lines):
    for child in elem:
        if child.tag in (ODF_TEXT + "p", ODF_TEXT + "h"):
            t = _odf_inline(child).strip()
            if t:
                lines.append(t)
        elif child.tag == ODF_TABLE + "table":
            for row in child.iter(ODF_TABLE + "table-row"):
                cells = []
                for cell in row.findall(ODF_TABLE + "table-cell"):
                    inner = []
                    _odf_blocks(cell, inner)
                    t = " ".join(inner).strip()
                    if t:
                        cells.append(t)
                if cells:
                    lines.append(" | ".join(cells))
        else:
            _odf_blocks(child, lines)


def odt_text(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("content.xml"))
    lines = []
    _odf_blocks(root, lines)
    return "\n".join(lines)


def text_file(path):
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


RE_TEX_COMMENT_ENV = re.compile(r"\\begin\{comment\}.*?\\end\{comment\}", re.DOTALL)


def tex_without_comments(text):
    """Removes LaTeX comments; escaped percent signs (\\%) stay."""
    text = RE_TEX_COMMENT_ENV.sub("", text)
    lines = []
    for line in text.splitlines():
        i = 0
        while True:
            i = line.find("%", i)
            if i < 0:
                break
            backslashes = len(line[:i]) - len(line[:i].rstrip("\\"))
            if backslashes % 2 == 0:      # not escaped -> comment starts
                line = line[:i]
                break
            i += 1
        if line.strip() or not line:
            lines.append(line.rstrip())
    # collapse multiple blank lines (leftovers of removed comment blocks)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def pdf_text_layer(path):
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", path, "-"],
                           capture_output=True, text=True, check=False)
        if r.returncode == 0:
            return r.stdout
    from pypdf import PdfReader
    return "\n".join((s.extract_text() or "") for s in PdfReader(path).pages)


def tesseract_languages():
    if not shutil.which("tesseract"):
        return set()
    r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=False)
    return {z.strip() for z in r.stdout.splitlines()[1:] if z.strip()}


def ocr_raw(path):
    missing = {"deu", "eng"} - tesseract_languages()
    if missing:
        raise NoText(f"OCR nicht moeglich: tesseract-Sprachpaket(e) fehlen: "
                     f"{', '.join(sorted(missing))} (z. B. 'sudo apt install tesseract-ocr-deu')")
    import ocrmypdf

    with tempfile.TemporaryDirectory() as tmp:
        sidecar = os.path.join(tmp, "text.txt")
        try:
            ocrmypdf.ocr(path, os.path.join(tmp, "out.pdf"), language=["deu", "eng"],
                         sidecar=sidecar, force_ocr=True, progress_bar=False)
        except Exception as e:  # noqa: BLE001
            raise NoText(f"OCR fehlgeschlagen: {e}") from e
        with open(sidecar, encoding="utf-8") as f:
            return f.read()


def pdf_text(path, cache_dir):
    """(text, kind) with kind 'Textebene' or 'OCR' (German labels: shown in the snapshot)."""
    text = pdf_text_layer(path)
    if has_text(text):
        return text, "Textebene"
    text = cached(path, cache_dir, "ocr", lambda: ocr_raw(path))
    if not has_text(text):
        raise NoText("OCR fand keinen Text")
    return text, "OCR"


def soffice_txt(path):
    """Converts to text with LibreOffice; isolated profile so that a running
    LibreOffice instance does not interfere."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise NoText("LibreOffice (soffice) nicht installiert")
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run(
            [soffice, f"-env:UserInstallation=file://{tmp}/profile", "--headless",
             "--convert-to", "txt:Text (encoded):UTF8", "--outdir", tmp, path],
            capture_output=True, text=True, timeout=120, check=False)
        target = os.path.join(tmp, os.path.splitext(os.path.basename(path))[0] + ".txt")
        if r.returncode != 0 or not os.path.isfile(target):
            raise NoText(f"LibreOffice-Umwandlung fehlgeschlagen: {(r.stderr or r.stdout).strip()[:200]}")
        with open(target, encoding="utf-8-sig") as f:
            return f.read()


def pages_preview_pdf(path, tmp):
    """Embedded preview PDF from a .pages file (ZIP or package folder)."""
    candidates = ("QuickLook/Preview.pdf", "preview.pdf", "QuickLook/preview.pdf")
    target = os.path.join(tmp, "preview.pdf")
    if os.path.isdir(path):
        for c in candidates:
            if os.path.isfile(os.path.join(path, c)):
                shutil.copy(os.path.join(path, c), target)
                return target
        return None
    try:
        with zipfile.ZipFile(path) as z:
            names = {n.lower(): n for n in z.namelist()}
            for c in candidates:
                if c.lower() in names:
                    with open(target, "wb") as f:
                        f.write(z.read(names[c.lower()]))
                    return target
    except zipfile.BadZipFile:
        return None
    return None


def pages_text(path, cache_dir):
    """(text, kind) with kind 'LibreOffice' or 'Vorschau-PDF[, OCR]'."""
    reasons = []
    if os.path.isfile(path):  # soffice cannot read package folders
        try:
            text = cached(path, cache_dir, "pages", lambda: soffice_txt(path))
            if has_text(text):
                return text, "LibreOffice"
            reasons.append("LibreOffice lieferte keinen Text")
        except (NoText, subprocess.TimeoutExpired) as e:
            reasons.append(str(e) or "LibreOffice-Zeitlimit")
    with tempfile.TemporaryDirectory() as tmp:
        preview = pages_preview_pdf(path, tmp)
        if preview:
            text, kind = pdf_text(preview, cache_dir)
            return text, "Vorschau-PDF" + (", OCR" if kind == "OCR" else "")
    reasons.append("kein eingebettetes Vorschau-PDF")
    raise NoText("; ".join(reasons))


def file_text(path, cache_dir):
    """(text, kind) for every supported format; NoText on failure."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return docx_text(path), "DOCX"
    if ext == ".odt":
        return odt_text(path), "ODT"
    if ext in (".txt", ".md"):
        return text_file(path), "Text"
    if ext == ".tex":
        return tex_without_comments(text_file(path)), "LaTeX"
    if ext == ".pdf":
        return pdf_text(path, cache_dir)
    if ext == ".pages":
        return pages_text(path, cache_dir)
    raise NoText(f"Format {ext} nicht unterstuetzt")


# --------------------------------------------------------------------------- #
# Snapshot
# --------------------------------------------------------------------------- #
HINTS = {
    "OCR": "OCR-Text: Zahlen, Daten und Namen koennen falsch erkannt sein. "
           "Belege hieraus mit \"(OCR)\" kennzeichnen.",
    "LaTeX": "LaTeX-Quelltext (Kommentare entfernt). Inhalte stehen in Makro-Argumenten, "
             "z. B. moderncv \\cventry{Zeitraum}{Titel}{Arbeitgeber}{Ort}{}{Beschreibung}; "
             "Kontaktdaten in \\name, \\address, \\phone, \\email, \\homepage. "
             "Layout-/Praeambel-Befehle sind keine Fakten.",
    "Vorschau-PDF": "Nur das eingebettete Vorschau-PDF war lesbar; es kann unvollstaendig "
                    "sein (oft nur die erste Seite).",
}


def source_section(title, text, kind, suffix=""):
    head = f"## Quelle: {title} ({kind}{suffix})"
    hints = [f"> {h}" for k, h in HINTS.items() if k in kind]
    return "\n".join([head, ""] + hints + ([""] if hints else []) + [text.strip(), ""])


def read_source(path, title, cache_dir, warnings, suffix=""):
    try:
        text, kind = file_text(path, cache_dir)
        if not has_text(text):
            raise NoText("kein Text gefunden")
    except NoText as e:
        warnings.append(f"{title}: kein Text verfuegbar ({e}). Gilt NICHT als Beleg.")
        return f"## Quelle: {title} (KEIN TEXT - gilt nicht als Beleg)\n\n{e}\n", False
    return source_section(title, text, kind, suffix), True


def cv_files(profile_dir, warnings):
    files = []
    legacy = os.path.join(profile_dir, "lebenslauf.docx")
    if os.path.isfile(legacy):
        files.append(legacy)
    folder = os.path.join(profile_dir, "lebenslauf")
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.startswith((".", "~$")) or name in ("HINWEIS.md", "README.md"):
                continue
            if os.path.splitext(name)[1].lower() in CV_FORMATS:
                files.append(path)  # .pages may also be a package folder
            elif os.path.isfile(path):
                warnings.append(f"lebenslauf/{name}: Format nicht unterstuetzt, uebersprungen.")
    # newest first
    return sorted(files, key=os.path.getmtime, reverse=True)


def build(run, profile_dir):
    warnings = []
    cache_dir = os.path.join(profile_dir, ".cache")
    cvs = cv_files(profile_dir, warnings)
    if not cvs:
        raise FileNotFoundError(
            f"Kein Lebenslauf gefunden. Lege ihn in {os.path.join(profile_dir, 'lebenslauf')}/ ab "
            f"({', '.join(CV_FORMATS)}).")

    cv_parts, readable = [], 0
    for i, path in enumerate(cvs):
        title = os.path.relpath(path, profile_dir)
        date = datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()
        suffix = f", geaendert {date}" + (", neueste Version" if i == 0 and len(cvs) > 1 else "")
        part, ok = read_source(path, title, cache_dir, warnings, suffix)
        cv_parts.append(part)
        readable += ok
    if not readable:
        raise FileNotFoundError("Kein Lebenslauf lesbar: " + " | ".join(warnings))

    parts = [
        "# Profil-Snapshot",
        "",
        f"Erzeugt: {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}",
        "Einzige Faktenquelle fuer Stufen 2, 4 und 5. Nichts darueber hinaus behaupten.",
        "",
    ]
    if len(cvs) > 1:
        parts += [
            f"**{len(cvs)} Lebenslauf-Versionen** (neueste zuerst). Keine hat automatisch Vorrang:",
            "Widersprueche zwischen Versionen (Zeitraeume, Titel, Kontaktdaten ...) sind Luecken",
            "fuer Stufe 3. Bereits geklaerte Fassungen stehen in ergaenzungen.md und sind",
            "massgeblich. Kontaktdaten ohne Widerspruch: aus der neuesten Version.",
            "",
        ]
    parts += cv_parts
    additions_md = os.path.join(profile_dir, "ergaenzungen.md")
    if os.path.isfile(additions_md):
        with open(additions_md, encoding="utf-8") as f:
            parts.append(source_section("ergaenzungen.md", f.read(),
                                        "Markdown, bestaetigt, massgeblich bei Widerspruechen"))
    additions_docx = os.path.join(profile_dir, "ergaenzungen.docx")
    if os.path.isfile(additions_docx):  # old location, still read
        parts.append(source_section("ergaenzungen.docx", docx_text(additions_docx),
                                    "DOCX, bestaetigt, massgeblich bei Widerspruechen"))
    for pdf in sorted(glob.glob(os.path.join(profile_dir, "nachweise", "*.pdf"))):
        part, _ = read_source(pdf, os.path.relpath(pdf, profile_dir), cache_dir, warnings)
        parts.append(part)
    parts.append(photo_section(profile_dir, warnings))
    if warnings:
        parts.append("## Warnungen\n\n" + "\n".join("- " + w for w in warnings) + "\n")

    target = os.path.join(run, "profil_text.md")
    with open(target, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return target, warnings


def photo_section(profile_dir, warnings):
    found, skipped = photos.photo_files(profile_dir)
    for name in skipped:
        warnings.append(f"Bilder/{name}: Format nicht unterstuetzt "
                        f"({', '.join(photos.PHOTO_FORMATS)}), uebersprungen.")
    lines = ["## Bewerbungsfotos", ""]
    if not found:
        lines.append("Keins vorhanden. Im Entwurf kein Feld `foto` setzen.")
        return "\n".join(lines) + "\n"
    for i, path in enumerate(found):
        date = datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()
        rel = os.path.relpath(path, os.path.dirname(profile_dir))
        lines.append(f"- `{rel}` (geaendert {date}" + (", neuestes" if i == 0 else "") + ")")
    lines += ["", "Im Entwurf als `foto:` in den Kopfdaten angeben (Standard: neuestes, "
                  "ausser der Mensch hat ein anderes gewaehlt). Nur Bild, kein Beleg."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--profile", default=os.path.join(ROOT, "profil"))
    args = ap.parse_args(argv)
    try:
        target, warnings = build(args.run, args.profile)
    except FileNotFoundError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1
    print(f"Snapshot geschrieben: {target}")
    for w in warnings:
        print("WARNUNG: " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
