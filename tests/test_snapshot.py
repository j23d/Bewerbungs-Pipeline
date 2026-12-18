# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import time
import zipfile

import pytest
from docx import Document

import profile_snapshot as ps

has_soffice = pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice fehlt")


def cv_docx(path, name="Erika Musterfrau"):
    doc = Document()
    doc.add_paragraph(name)
    t = doc.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "2020-2026"
    t.cell(0, 1).text = "Muster AG, Entwicklerin"
    doc.add_paragraph("Ende")
    doc.save(str(path))


def profile(tmp_path, legacy=False, with_addition=True):
    p = tmp_path / "profil"
    (p / "nachweise").mkdir(parents=True)
    (p / "lebenslauf").mkdir()
    cv_docx(p / "lebenslauf.docx" if legacy else p / "lebenslauf" / "cv_2026.docx")
    if with_addition:
        e = Document()
        e.add_paragraph("Antwort: Docker seit 2021 produktiv eingesetzt")
        e.save(str(p / "ergaenzungen.docx"))
    return p


def set_mtime(path, days_back):
    t = time.time() - days_back * 86400
    os.utime(path, (t, t))


def handmade_odt(path, body):
    """Minimal valid ODT (ZIP with mimetype + content.xml)."""
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">'
        f'<office:body><office:text>{body}</office:text></office:body></office:document-content>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        z.writestr("content.xml", content)


# ----------------------------- Formats ------------------------------------- #
def test_docx_tables_in_order(tmp_path):
    cv_docx(tmp_path / "cv.docx")
    assert ps.docx_text(str(tmp_path / "cv.docx")).splitlines() == [
        "Erika Musterfrau", "2020-2026 | Muster AG, Entwicklerin", "Ende"]


def test_odt_paragraphs_tables_spaces(tmp_path):
    handmade_odt(tmp_path / "cv.odt",
                 '<text:h>Erika Musterfrau</text:h>'
                 '<text:p>Python<text:s text:c="3"/>Docker<text:line-break/>SQL</text:p>'
                 '<table:table><table:table-row>'
                 '<table:table-cell><text:p>2020-2026</text:p></table:table-cell>'
                 '<table:table-cell><text:p>Muster <text:span>AG</text:span></text:p></table:table-cell>'
                 '</table:table-row></table:table>')
    assert ps.odt_text(str(tmp_path / "cv.odt")).splitlines() == [
        "Erika Musterfrau", "Python   Docker", "SQL", "2020-2026 | Muster AG"]


@has_soffice
def test_odt_real_from_libreoffice(tmp_path):
    cv_docx(tmp_path / "cv.docx")
    subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp_path}/lo", "--headless",
                    "--convert-to", "odt", "--outdir", str(tmp_path), str(tmp_path / "cv.docx")],
                   capture_output=True, check=True, timeout=120)
    text = ps.odt_text(str(tmp_path / "cv.odt"))
    assert "Erika Musterfrau" in text and "2020-2026 | Muster AG, Entwicklerin" in text


@has_soffice
def test_soffice_txt_real(tmp_path):
    cv_docx(tmp_path / "cv.docx")
    assert "Muster AG" in ps.soffice_txt(str(tmp_path / "cv.docx"))


def test_text_file_with_cp1252(tmp_path):
    (tmp_path / "cv.txt").write_bytes("Gr\xfc\xdfe aus M\xfcnchen".encode("latin-1"))
    assert ps.text_file(str(tmp_path / "cv.txt")) == "Grüße aus München"


def test_pages_via_libreoffice(tmp_path, monkeypatch):
    (tmp_path / "cv.pages").write_bytes(b"PK-fake")
    monkeypatch.setattr(ps, "soffice_txt", lambda p: "Erika Musterfrau, Entwicklerin bei Muster AG")
    assert ps.pages_text(str(tmp_path / "cv.pages"), str(tmp_path / "c"))[1] == "LibreOffice"


def test_pages_falls_back_to_preview_pdf(tmp_path, monkeypatch):
    with zipfile.ZipFile(tmp_path / "cv.pages", "w") as z:
        z.writestr("Index/Document.iwa", b"\x00")
        z.writestr("QuickLook/Preview.pdf", b"%PDF-fake")

    def broken(_):
        raise ps.NoText("Import nicht moeglich")
    monkeypatch.setattr(ps, "soffice_txt", broken)
    monkeypatch.setattr(ps, "pdf_text_layer", lambda _: "Erika Musterfrau, Seite 1 des Lebenslaufs")
    text, kind = ps.pages_text(str(tmp_path / "cv.pages"), str(tmp_path / "c"))
    assert kind == "Vorschau-PDF" and "Seite 1" in text


def test_pages_without_anything_is_no_evidence(tmp_path, monkeypatch):
    with zipfile.ZipFile(tmp_path / "cv.pages", "w") as z:
        z.writestr("Index/Document.iwa", b"\x00")
    monkeypatch.setattr(ps, "soffice_txt", lambda _: (_ for _ in ()).throw(ps.NoText("kaputt")))
    warnings = []
    out, ok = ps.read_source(str(tmp_path / "cv.pages"), "lebenslauf/cv.pages", str(tmp_path), warnings)
    assert not ok and "gilt nicht als Beleg" in out
    assert "kein eingebettetes Vorschau-PDF" in warnings[0]


# ----------------------------- PDF / OCR ----------------------------------- #
def test_pdf_with_text_layer(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "pdf_text_layer", lambda _: "Zeugnis: Note 1,3 im Jahr 2018")
    monkeypatch.setattr(ps, "ocr_raw", lambda _: pytest.fail("kein OCR erwartet"))
    assert ps.pdf_text(str(tmp_path / "z.pdf"), str(tmp_path)) == (
        "Zeugnis: Note 1,3 im Jahr 2018", "Textebene")


def test_scan_is_marked_ocr(tmp_path, monkeypatch):
    (tmp_path / "scan.pdf").write_bytes(b"%PDF-1")
    monkeypatch.setattr(ps, "pdf_text_layer", lambda _: "  \n ")
    monkeypatch.setattr(ps, "ocr_raw", lambda _: "Arbeitszeugnis Muster AG 2020 bis 2026")
    out, ok = ps.read_source(str(tmp_path / "scan.pdf"), "nachweise/scan.pdf", str(tmp_path / "c"), [])
    assert ok and "(OCR)" in out and "falsch erkannt" in out


def test_scan_without_ocr_is_no_evidence(tmp_path, monkeypatch):
    (tmp_path / "scan.pdf").write_bytes(b"%PDF-2")
    monkeypatch.setattr(ps, "pdf_text_layer", lambda _: "")
    monkeypatch.setattr(ps, "tesseract_languages", lambda: {"eng"})
    warnings = []
    out, ok = ps.read_source(str(tmp_path / "scan.pdf"), "nachweise/scan.pdf", str(tmp_path / "c"), warnings)
    assert not ok and "gilt nicht als Beleg" in out
    assert "deu" in warnings[0]


def test_cache_prevents_second_conversion(tmp_path):
    (tmp_path / "x.pdf").write_bytes(b"%PDF-3")
    calls = []
    produce = lambda: calls.append(1) or "Text"  # noqa: E731
    for _ in range(2):
        assert ps.cached(str(tmp_path / "x.pdf"), str(tmp_path / "c"), "ocr", produce) == "Text"
    assert len(calls) == 1


# ----------------------------- Snapshot ------------------------------------ #
def test_snapshot_contains_all_sources(tmp_path, run_dir):
    target, warnings = ps.build(str(run_dir), str(profile(tmp_path)))
    content = open(target, encoding="utf-8").read()
    assert "## Quelle: lebenslauf/cv_2026.docx (DOCX" in content
    assert "Docker seit 2021" in content
    assert "Lebenslauf-Versionen" not in content     # only one version
    assert warnings == []


def test_additions_markdown_is_read(tmp_path, run_dir):
    p = profile(tmp_path, with_addition=False)
    (p / "ergaenzungen.md").write_text("**Antwort:** Kotti-Core mitentwickelt\n", encoding="utf-8")
    content = open(ps.build(str(run_dir), str(p))[0], encoding="utf-8").read()
    assert "## Quelle: ergaenzungen.md (Markdown" in content
    assert "Kotti-Core mitentwickelt" in content


def test_legacy_location_still_works(tmp_path, run_dir):
    target, _ = ps.build(str(run_dir), str(profile(tmp_path, legacy=True)))
    assert "## Quelle: lebenslauf.docx (DOCX" in open(target, encoding="utf-8").read()


def test_several_versions_newest_first(tmp_path, run_dir):
    p = profile(tmp_path)
    (p / "lebenslauf" / "alt_2019.txt").write_text("Erika Musterfrau, Werkstudentin 2018-2020", encoding="utf-8")
    handmade_odt(p / "lebenslauf" / "cv_2023.odt", "<text:p>Erika Musterfrau, Entwicklerin seit 2020</text:p>")
    set_mtime(p / "lebenslauf" / "alt_2019.txt", 2000)
    set_mtime(p / "lebenslauf" / "cv_2023.odt", 700)
    set_mtime(p / "lebenslauf" / "cv_2026.docx", 1)
    content = open(ps.build(str(run_dir), str(p))[0], encoding="utf-8").read()
    assert "3 Lebenslauf-Versionen" in content
    pos = [content.index(n) for n in ("cv_2026.docx", "cv_2023.odt", "alt_2019.txt")]
    assert pos == sorted(pos)
    assert "neueste Version" in content.split("cv_2023.odt")[0]
    assert "massgeblich bei Widerspruechen" in content


def test_unknown_format_is_skipped(tmp_path, run_dir):
    p = profile(tmp_path)
    (p / "lebenslauf" / "foto.jpg").write_bytes(b"\xff\xd8")
    (p / "lebenslauf" / "HINWEIS.md").write_text("Hinweis", encoding="utf-8")
    _, warnings = ps.build(str(run_dir), str(p))
    assert warnings == ["lebenslauf/foto.jpg: Format nicht unterstuetzt, uebersprungen."]


def test_no_cv(tmp_path, run_dir):
    (tmp_path / "empty").mkdir()
    assert ps.main(["--run", str(run_dir), "--profile", str(tmp_path / "empty")]) == 1


def test_only_unreadable_cvs(tmp_path, run_dir):
    p = tmp_path / "profil"
    (p / "lebenslauf").mkdir(parents=True)
    (p / "lebenslauf" / "leer.txt").write_text("   ", encoding="utf-8")
    assert ps.main(["--run", str(run_dir), "--profile", str(p)]) == 1


# ----------------------------- LaTeX --------------------------------------- #
TEX = r"""\documentclass{moderncv}
% \cventry{2010--2012}{Alter Job}{Verworfen GmbH}{}{}{}
\name{Erika}{Musterfrau}
\email{erika@example.org} % privat
\begin{comment}
\cventry{2005}{Geheim}{X}{}{}{}
\end{comment}
\begin{document}
\cventry{2020--2026}{Entwicklerin}{Muster AG}{Musterstadt}{}{100\% Python}
\end{document}
"""


def test_tex_comments_removed():
    text = ps.tex_without_comments(TEX)
    assert "Alter Job" not in text and "Geheim" not in text and "privat" not in text
    assert r"\email{erika@example.org}" in text
    assert r"100\% Python" in text                      # escaped % stays
    assert ps.tex_without_comments("a \\\\% weg\n") == "a \\\\\n"   # \\ = line break, then comment


def test_tex_in_snapshot(tmp_path, run_dir):
    p = profile(tmp_path)
    (p / "lebenslauf" / "cv.tex").write_text(TEX, encoding="utf-8")
    content = open(ps.build(str(run_dir), str(p))[0], encoding="utf-8").read()
    assert "## Quelle: lebenslauf/cv.tex (LaTeX" in content
    assert "LaTeX-Quelltext (Kommentare entfernt)" in content
    assert "Muster AG" in content and "Verworfen GmbH" not in content


# ----------------------------- Photos -------------------------------------- #
def test_photos_listed_newest_first(tmp_path, run_dir):
    p = profile(tmp_path)
    (p / "Bilder").mkdir()
    (p / "Bilder" / "alt.jpg").write_bytes(b"x")
    (p / "Bilder" / "neu.png").write_bytes(b"x")
    (p / "Bilder" / "roh.heic").write_bytes(b"x")
    (p / "Bilder" / "HINWEIS.md").write_text("h", encoding="utf-8")
    set_mtime(p / "Bilder" / "alt.jpg", 100)
    target, warnings = ps.build(str(run_dir), str(p))
    content = open(target, encoding="utf-8").read()
    part = content.split("## Bewerbungsfotos")[1]
    assert part.index("profil/Bilder/neu.png") < part.index("profil/Bilder/alt.jpg")
    assert "neuestes" in part.split("alt.jpg")[0]
    assert warnings == ["Bilder/roh.heic: Format nicht unterstuetzt (.jpg, .jpeg, .png), uebersprungen."]


def test_without_photos(tmp_path, run_dir):
    content = open(ps.build(str(run_dir), str(profile(tmp_path)))[0], encoding="utf-8").read()
    assert "Keins vorhanden" in content
