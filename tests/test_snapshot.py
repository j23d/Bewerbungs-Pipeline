# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import time
import zipfile

import pytest
from docx import Document

import profil_snapshot as ps

hat_soffice = pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice fehlt")


def cv_docx(pfad, name="Erika Musterfrau"):
    doc = Document()
    doc.add_paragraph(name)
    t = doc.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "2020-2026"
    t.cell(0, 1).text = "Muster AG, Entwicklerin"
    doc.add_paragraph("Ende")
    doc.save(str(pfad))


def profil(tmp_path, alt=False, mit_ergaenzung=True):
    p = tmp_path / "profil"
    (p / "nachweise").mkdir(parents=True)
    (p / "lebenslauf").mkdir()
    cv_docx(p / "lebenslauf.docx" if alt else p / "lebenslauf" / "cv_2026.docx")
    if mit_ergaenzung:
        e = Document()
        e.add_paragraph("Antwort: Docker seit 2021 produktiv eingesetzt")
        e.save(str(p / "ergaenzungen.docx"))
    return p


def setze_mtime(pfad, tage_zurueck):
    t = time.time() - tage_zurueck * 86400
    os.utime(pfad, (t, t))


def odt_von_hand(pfad, body):
    """Minimales, gueltiges ODT (ZIP mit mimetype + content.xml)."""
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">'
        f'<office:body><office:text>{body}</office:text></office:body></office:document-content>')
    with zipfile.ZipFile(pfad, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        z.writestr("content.xml", content)


# ----------------------------- Formate ------------------------------------- #
def test_docx_tabellen_in_reihenfolge(tmp_path):
    cv_docx(tmp_path / "cv.docx")
    assert ps.docx_text(str(tmp_path / "cv.docx")).splitlines() == [
        "Erika Musterfrau", "2020-2026 | Muster AG, Entwicklerin", "Ende"]


def test_odt_absaetze_tabellen_leerzeichen(tmp_path):
    odt_von_hand(tmp_path / "cv.odt",
                 '<text:h>Erika Musterfrau</text:h>'
                 '<text:p>Python<text:s text:c="3"/>Docker<text:line-break/>SQL</text:p>'
                 '<table:table><table:table-row>'
                 '<table:table-cell><text:p>2020-2026</text:p></table:table-cell>'
                 '<table:table-cell><text:p>Muster <text:span>AG</text:span></text:p></table:table-cell>'
                 '</table:table-row></table:table>')
    assert ps.odt_text(str(tmp_path / "cv.odt")).splitlines() == [
        "Erika Musterfrau", "Python   Docker", "SQL", "2020-2026 | Muster AG"]


@hat_soffice
def test_odt_echt_aus_libreoffice(tmp_path):
    cv_docx(tmp_path / "cv.docx")
    subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp_path}/lo", "--headless",
                    "--convert-to", "odt", "--outdir", str(tmp_path), str(tmp_path / "cv.docx")],
                   capture_output=True, check=True, timeout=120)
    text = ps.odt_text(str(tmp_path / "cv.odt"))
    assert "Erika Musterfrau" in text and "2020-2026 | Muster AG, Entwicklerin" in text


@hat_soffice
def test_soffice_txt_echt(tmp_path):
    cv_docx(tmp_path / "cv.docx")
    assert "Muster AG" in ps.soffice_txt(str(tmp_path / "cv.docx"))


def test_textdatei_mit_cp1252(tmp_path):
    (tmp_path / "cv.txt").write_bytes("Gr\xfc\xdfe aus M\xfcnchen".encode("latin-1"))
    assert ps.textdatei(str(tmp_path / "cv.txt")) == "Grüße aus München"


def test_pages_ueber_libreoffice(tmp_path, monkeypatch):
    (tmp_path / "cv.pages").write_bytes(b"PK-fake")
    monkeypatch.setattr(ps, "soffice_txt", lambda p: "Erika Musterfrau, Entwicklerin bei Muster AG")
    assert ps.pages_text(str(tmp_path / "cv.pages"), str(tmp_path / "c"))[1] == "LibreOffice"


def test_pages_faellt_auf_vorschau_pdf_zurueck(tmp_path, monkeypatch):
    with zipfile.ZipFile(tmp_path / "cv.pages", "w") as z:
        z.writestr("Index/Document.iwa", b"\x00")
        z.writestr("QuickLook/Preview.pdf", b"%PDF-fake")

    def kaputt(_):
        raise ps.KeinText("Import nicht moeglich")
    monkeypatch.setattr(ps, "soffice_txt", kaputt)
    monkeypatch.setattr(ps, "pdf_textebene", lambda _: "Erika Musterfrau, Seite 1 des Lebenslaufs")
    text, art = ps.pages_text(str(tmp_path / "cv.pages"), str(tmp_path / "c"))
    assert art == "Vorschau-PDF" and "Seite 1" in text


def test_pages_ohne_alles_gilt_nicht_als_beleg(tmp_path, monkeypatch):
    with zipfile.ZipFile(tmp_path / "cv.pages", "w") as z:
        z.writestr("Index/Document.iwa", b"\x00")
    monkeypatch.setattr(ps, "soffice_txt", lambda _: (_ for _ in ()).throw(ps.KeinText("kaputt")))
    warnungen = []
    out, ok = ps.quelle_lesen(str(tmp_path / "cv.pages"), "lebenslauf/cv.pages", str(tmp_path), warnungen)
    assert not ok and "gilt nicht als Beleg" in out
    assert "kein eingebettetes Vorschau-PDF" in warnungen[0]


# ----------------------------- PDF / OCR ----------------------------------- #
def test_pdf_mit_textebene(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "pdf_textebene", lambda _: "Zeugnis: Note 1,3 im Jahr 2018")
    monkeypatch.setattr(ps, "ocr_roh", lambda _: pytest.fail("kein OCR erwartet"))
    assert ps.pdf_text(str(tmp_path / "z.pdf"), str(tmp_path)) == (
        "Zeugnis: Note 1,3 im Jahr 2018", "Textebene")


def test_scan_wird_ocr_markiert(tmp_path, monkeypatch):
    (tmp_path / "scan.pdf").write_bytes(b"%PDF-1")
    monkeypatch.setattr(ps, "pdf_textebene", lambda _: "  \n ")
    monkeypatch.setattr(ps, "ocr_roh", lambda _: "Arbeitszeugnis Muster AG 2020 bis 2026")
    out, ok = ps.quelle_lesen(str(tmp_path / "scan.pdf"), "nachweise/scan.pdf", str(tmp_path / "c"), [])
    assert ok and "(OCR)" in out and "falsch erkannt" in out


def test_scan_ohne_ocr_gilt_nicht_als_beleg(tmp_path, monkeypatch):
    (tmp_path / "scan.pdf").write_bytes(b"%PDF-2")
    monkeypatch.setattr(ps, "pdf_textebene", lambda _: "")
    monkeypatch.setattr(ps, "tesseract_sprachen", lambda: {"eng"})
    warnungen = []
    out, ok = ps.quelle_lesen(str(tmp_path / "scan.pdf"), "nachweise/scan.pdf", str(tmp_path / "c"), warnungen)
    assert not ok and "gilt nicht als Beleg" in out
    assert "deu" in warnungen[0]


def test_cache_verhindert_zweite_umwandlung(tmp_path):
    (tmp_path / "x.pdf").write_bytes(b"%PDF-3")
    aufrufe = []
    erzeuge = lambda: aufrufe.append(1) or "Text"  # noqa: E731
    for _ in range(2):
        assert ps.gecacht(str(tmp_path / "x.pdf"), str(tmp_path / "c"), "ocr", erzeuge) == "Text"
    assert len(aufrufe) == 1


# ----------------------------- Snapshot ------------------------------------ #
def test_snapshot_enthaelt_alle_quellen(tmp_path, run_dir):
    ziel, warnungen = ps.erzeuge(str(run_dir), str(profil(tmp_path)))
    inhalt = open(ziel, encoding="utf-8").read()
    assert "## Quelle: lebenslauf/cv_2026.docx (DOCX" in inhalt
    assert "Docker seit 2021" in inhalt
    assert "Lebenslauf-Versionen" not in inhalt     # nur eine Version
    assert warnungen == []


def test_ergaenzungen_markdown_wird_gelesen(tmp_path, run_dir):
    p = profil(tmp_path, mit_ergaenzung=False)
    (p / "ergaenzungen.md").write_text("**Antwort:** Kotti-Core mitentwickelt\n", encoding="utf-8")
    inhalt = open(ps.erzeuge(str(run_dir), str(p))[0], encoding="utf-8").read()
    assert "## Quelle: ergaenzungen.md (Markdown" in inhalt
    assert "Kotti-Core mitentwickelt" in inhalt


def test_alter_ablageort_funktioniert_weiter(tmp_path, run_dir):
    ziel, _ = ps.erzeuge(str(run_dir), str(profil(tmp_path, alt=True)))
    assert "## Quelle: lebenslauf.docx (DOCX" in open(ziel, encoding="utf-8").read()


def test_mehrere_versionen_neueste_zuerst(tmp_path, run_dir):
    p = profil(tmp_path)
    (p / "lebenslauf" / "alt_2019.txt").write_text("Erika Musterfrau, Werkstudentin 2018-2020", encoding="utf-8")
    odt_von_hand(p / "lebenslauf" / "cv_2023.odt", "<text:p>Erika Musterfrau, Entwicklerin seit 2020</text:p>")
    setze_mtime(p / "lebenslauf" / "alt_2019.txt", 2000)
    setze_mtime(p / "lebenslauf" / "cv_2023.odt", 700)
    setze_mtime(p / "lebenslauf" / "cv_2026.docx", 1)
    inhalt = open(ps.erzeuge(str(run_dir), str(p))[0], encoding="utf-8").read()
    assert "3 Lebenslauf-Versionen" in inhalt
    pos = [inhalt.index(n) for n in ("cv_2026.docx", "cv_2023.odt", "alt_2019.txt")]
    assert pos == sorted(pos)
    assert "neueste Version" in inhalt.split("cv_2023.odt")[0]
    assert "massgeblich bei Widerspruechen" in inhalt


def test_unbekanntes_format_wird_uebersprungen(tmp_path, run_dir):
    p = profil(tmp_path)
    (p / "lebenslauf" / "foto.jpg").write_bytes(b"\xff\xd8")
    (p / "lebenslauf" / "HINWEIS.md").write_text("Hinweis", encoding="utf-8")
    _, warnungen = ps.erzeuge(str(run_dir), str(p))
    assert warnungen == ["lebenslauf/foto.jpg: Format nicht unterstuetzt, uebersprungen."]


def test_kein_lebenslauf(tmp_path, run_dir):
    (tmp_path / "leer").mkdir()
    assert ps.main(["--run", str(run_dir), "--profil", str(tmp_path / "leer")]) == 1


def test_nur_unlesbare_lebenslaeufe(tmp_path, run_dir):
    p = tmp_path / "profil"
    (p / "lebenslauf").mkdir(parents=True)
    (p / "lebenslauf" / "leer.txt").write_text("   ", encoding="utf-8")
    assert ps.main(["--run", str(run_dir), "--profil", str(p)]) == 1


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


def test_tex_kommentare_entfernt():
    text = ps.tex_ohne_kommentare(TEX)
    assert "Alter Job" not in text and "Geheim" not in text and "privat" not in text
    assert r"\email{erika@example.org}" in text
    assert r"100\% Python" in text                      # escaptes % bleibt
    assert ps.tex_ohne_kommentare("a \\\\% weg\n") == "a \\\\\n"   # \\ = Umbruch, dann Kommentar


def test_tex_im_snapshot(tmp_path, run_dir):
    p = profil(tmp_path)
    (p / "lebenslauf" / "cv.tex").write_text(TEX, encoding="utf-8")
    inhalt = open(ps.erzeuge(str(run_dir), str(p))[0], encoding="utf-8").read()
    assert "## Quelle: lebenslauf/cv.tex (LaTeX" in inhalt
    assert "LaTeX-Quelltext (Kommentare entfernt)" in inhalt
    assert "Muster AG" in inhalt and "Verworfen GmbH" not in inhalt


# ----------------------------- Fotos --------------------------------------- #
def test_fotos_aufgelistet_neuestes_zuerst(tmp_path, run_dir):
    p = profil(tmp_path)
    (p / "Bilder").mkdir()
    (p / "Bilder" / "alt.jpg").write_bytes(b"x")
    (p / "Bilder" / "neu.png").write_bytes(b"x")
    (p / "Bilder" / "roh.heic").write_bytes(b"x")
    (p / "Bilder" / "HINWEIS.md").write_text("h", encoding="utf-8")
    setze_mtime(p / "Bilder" / "alt.jpg", 100)
    ziel, warnungen = ps.erzeuge(str(run_dir), str(p))
    inhalt = open(ziel, encoding="utf-8").read()
    teil = inhalt.split("## Bewerbungsfotos")[1]
    assert teil.index("profil/Bilder/neu.png") < teil.index("profil/Bilder/alt.jpg")
    assert "neuestes" in teil.split("alt.jpg")[0]
    assert warnungen == ["Bilder/roh.heic: Format nicht unterstuetzt (.jpg, .jpeg, .png), uebersprungen."]


def test_ohne_fotos(tmp_path, run_dir):
    inhalt = open(ps.erzeuge(str(run_dir), str(profil(tmp_path)))[0], encoding="utf-8").read()
    assert "Keins vorhanden" in inhalt
