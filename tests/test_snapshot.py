# -*- coding: utf-8 -*-
from docx import Document

import profil_snapshot as ps


def profil(tmp_path, mit_ergaenzung=True):
    p = tmp_path / "profil"
    (p / "nachweise").mkdir(parents=True)
    doc = Document()
    doc.add_paragraph("Erika Musterfrau")
    t = doc.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "2020-2026"
    t.cell(0, 1).text = "Muster AG, Entwicklerin"
    doc.add_paragraph("Ende")
    doc.save(str(p / "lebenslauf.docx"))
    if mit_ergaenzung:
        e = Document()
        e.add_paragraph("Antwort: Docker seit 2021 produktiv eingesetzt")
        e.save(str(p / "ergaenzungen.docx"))
    return p


def test_docx_tabellen_in_reihenfolge(tmp_path):
    p = profil(tmp_path)
    text = ps.docx_text(str(p / "lebenslauf.docx"))
    assert text.splitlines() == ["Erika Musterfrau", "2020-2026 | Muster AG, Entwicklerin", "Ende"]


def test_snapshot_enthaelt_alle_quellen(tmp_path, run_dir):
    p = profil(tmp_path)
    ziel, warnungen = ps.erzeuge(str(run_dir), str(p))
    inhalt = open(ziel, encoding="utf-8").read()
    assert "## Quelle: lebenslauf.docx" in inhalt
    assert "Docker seit 2021" in inhalt
    assert warnungen == []


def test_fehlender_lebenslauf(tmp_path, run_dir):
    (tmp_path / "leer").mkdir()
    assert ps.main(["--run", str(run_dir), "--profil", str(tmp_path / "leer")]) == 1


def test_pdf_mit_textebene(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "pdf_textebene", lambda _: "Zeugnis: Note 1,3 im Jahr 2018")
    monkeypatch.setattr(ps, "ocr", lambda *a: (_ for _ in ()).throw(AssertionError("kein OCR")))
    out = ps.pdf_abschnitt(str(tmp_path / "z.pdf"), str(tmp_path), [])
    assert "(Textebene)" in out and "Note 1,3" in out


def test_scan_wird_ocr_markiert(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "pdf_textebene", lambda _: "  \n ")
    monkeypatch.setattr(ps, "ocr", lambda *a: ("Arbeitszeugnis Muster AG 2020 bis 2026", "neu erkannt"))
    out = ps.pdf_abschnitt(str(tmp_path / "scan.pdf"), str(tmp_path), [])
    assert "(OCR)" in out and "falsch erkannt" in out


def test_scan_ohne_ocr_gilt_nicht_als_beleg(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "pdf_textebene", lambda _: "")
    monkeypatch.setattr(ps, "ocr", lambda *a: (None, "tesseract-Sprachpaket(e) fehlen: deu"))
    warnungen = []
    out = ps.pdf_abschnitt(str(tmp_path / "scan.pdf"), str(tmp_path), warnungen)
    assert "gilt nicht als Beleg" in out
    assert warnungen and "deu" in warnungen[0]


def test_ocr_cache_wird_genutzt(tmp_path, monkeypatch):
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-fake")
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / (ps.sha256(str(pdf)) + ".txt")).write_text("gecachter Text", encoding="utf-8")
    monkeypatch.setattr(ps, "tesseract_sprachen", lambda: (_ for _ in ()).throw(AssertionError))
    assert ps.ocr(str(pdf), str(cache)) == ("gecachter Text", "aus Cache")
