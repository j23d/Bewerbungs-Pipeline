# -*- coding: utf-8 -*-
import shutil

import pytest
from pypdf import PdfReader

import ats_check
import gate_lib
import photos
import preview
import render_pdf as rd
from conftest import DRAFT, set_approval, set_qa

latex = pytest.mark.skipif(not shutil.which(rd.LATEX), reason="LuaLaTeX fehlt")


def args(run_dir, company="beispiel-gmbh"):
    return ["--draft", str(run_dir / "04_entwurf.md"), "--company", company, "--out", str(run_dir)]


def ready(run_dir, draft=DRAFT):
    (run_dir / "04_entwurf.md").write_text(draft, encoding="utf-8")
    set_qa(run_dir)
    set_approval(run_dir)


def text(pdf):
    return ats_check.pdf_text(str(pdf))


# ----------------------------- Parsing the draft (no LaTeX) ---------------- #
@pytest.mark.parametrize("entry, expected", [
    ("2020-2026 Muster AG: Entwicklerin\nSchwerpunkt Python",
     {"period": "2020-2026", "org": "Muster AG", "title": "Entwicklerin", "bullets": ["Schwerpunkt Python"]}),
    ("seit 06/2026 Firma GmbH, Holding Ltd: IT-Coach",
     {"period": "seit 06/2026", "org": "Firma GmbH, Holding Ltd", "title": "IT-Coach", "bullets": []}),
    ("06/2013 – 05/2022 Bibliothek: Entwickler, DevOps",
     {"period": "06/2013 – 05/2022", "org": "Bibliothek", "title": "Entwickler, DevOps", "bullets": []}),
    ("2018 B.Sc. Informatik",
     {"period": "2018", "org": "", "title": "B.Sc. Informatik", "bullets": []}),
    ("Ohne Datum: Titel", {"period": "", "org": "Ohne Datum", "title": "Titel", "bullets": []}),
])
def test_split_entry(entry, expected):
    assert rd.split_entry(entry) == expected


def test_split_contact():
    c = rd.split_contact("Musterweg 1, 12345 Musterstadt\n0123 456789, erika@example.org, www.example.org")
    assert c == {"address": ["Musterweg 1", "12345 Musterstadt"], "phone": ["0123 456789"],
                 "email": ["erika@example.org"], "homepage": ["www.example.org"]}


def test_split_skills():
    assert rd.split_skills("Sprachen: Deutsch, Englisch\nPython, Docker") == [
        {"label": "Sprachen", "text": "Deutsch, Englisch"}, {"label": "", "text": "Python, Docker"}]


def test_tex_escapes_special_characters():
    assert rd.tex(r"A & B 100% $5 #1 a_b {x} ~ ^ \ ") == \
        r"A \& B 100\% \$5 \#1 a\_b \{x\} \textasciitilde{} \textasciicircum{} \textbackslash{} "


def test_placeholder_aborts(run_dir, capsys):
    ready(run_dir, DRAFT.replace("Zweiter Absatz.", "Ich bringe [X Jahre] Erfahrung mit."))
    assert rd.main(args(run_dir)) == 1
    assert "[X Jahre]" in capsys.readouterr().err


def test_placeholder_in_cv_entry_aborts(run_dir, capsys):
    ready(run_dir, DRAFT.replace("Schwerpunkt Python", "Schwerpunkt [Technologie]"))
    assert rd.main(args(run_dir)) == 1
    assert "[Technologie]" in capsys.readouterr().err


def test_missing_header_aborts(run_dir, capsys):
    ready(run_dir, DRAFT.replace("  ort: Musterstadt\n", ""))
    assert rd.main(args(run_dir)) == 1
    assert "ort" in capsys.readouterr().err


def test_without_front_matter_aborts(run_dir):
    ready(run_dir, DRAFT.split("---\n", 2)[2])
    assert rd.main(args(run_dir)) == 1


def test_missing_section_aborts(run_dir, capsys):
    ready(run_dir, DRAFT.replace("### Skills\nPython, Docker, SQL\n", ""))
    assert rd.main(args(run_dir)) == 1
    assert "Skills" in capsys.readouterr().err


@pytest.mark.parametrize("company", ["Beispiel GmbH", "beispiel_gmbh", "ä"])
def test_invalid_slug(run_dir, company):
    ready(run_dir)
    assert rd.main(args(run_dir, company)) == 1


def test_without_approval_exit_2(run_dir):
    set_qa(run_dir)
    assert rd.main(args(run_dir)) == 2
    assert not (run_dir / "anschreiben_beispiel-gmbh.pdf").exists()


# ----------------------------- Rendering (LuaLaTeX) ------------------------ #
@latex
def test_renders_pdfs_with_content(run_dir):
    ready(run_dir)
    assert rd.main(args(run_dir)) == 0
    letter = text(run_dir / "anschreiben_beispiel-gmbh.pdf")
    for expected in ("Beispiel GmbH", "Frau Dr. Beispiel", "Hauptstrasse 2", "Musterstadt, 4. Dezember 2026",
                     "Bewerbung als Python-Entwicklerin", "Erster Absatz mit Python und Docker.",
                     "Zweiter Absatz.", "Mit freundlichen Grüßen"):
        assert expected in letter, expected
    assert letter.count("Sehr geehrte Frau Dr. Beispiel,") == 1
    cv = text(run_dir / "lebenslauf_beispiel-gmbh.pdf")
    for expected in ("Erika", "Musterfrau", "erika@example.org", "Kurzprofil", "Berufserfahrung",
                     "Ausbildung", "Kenntnisse", "Entwicklerin", "Muster AG", "Schwerpunkt Python"):
        assert expected in cv, expected
    assert "Kubernetes" not in letter + cv                # sources are not rendered
    assert (run_dir / "latex" / "lebenslauf_beispiel-gmbh.tex").is_file()
    assert not list((run_dir / "latex").glob("*.aux"))   # auxiliary files cleaned up


@latex
def test_special_characters_compile(run_dir):
    ready(run_dir, DRAFT.replace("Zweiter Absatz.", "Zweiter Absatz: 100% C# & R&D_Team {ok} ~ ^."))
    assert rd.main(args(run_dir)) == 0
    assert "100% C# & R&D_Team {ok}" in text(run_dir / "anschreiben_beispiel-gmbh.pdf")


@latex
def test_pdfs_are_a4(run_dir):
    ready(run_dir)
    assert rd.main(args(run_dir)) == 0
    for name in ("anschreiben", "lebenslauf"):
        box = PdfReader(str(run_dir / f"{name}_beispiel-gmbh.pdf")).pages[0].mediabox
        assert (round(float(box.width) * 25.4 / 72), round(float(box.height) * 25.4 / 72)) == (210, 297), name


@latex
def test_vulcan_salute_in_both_pdfs_and_not_in_ats_extract(run_dir):
    ready(run_dir)
    assert rd.main(args(run_dir)) == 0
    for name in ("anschreiben", "lebenslauf"):
        pdf = run_dir / f"{name}_beispiel-gmbh.pdf"
        assert rd.VULCAN_SALUTE in text(pdf), name          # via ActualText with emoji
        safe, risky, warnings = ats_check.extract(str(pdf))
        assert "Live Long" not in safe + risky, name
        assert warnings == [], name


@latex
def test_attachments_are_listed(run_dir):
    ready(run_dir, DRAFT.replace("  gruss: Mit freundlichen Grüßen\n",
                                 "  gruss: Mit freundlichen Grüßen\n  anlagen:\n    - Lebenslauf\n"))
    assert rd.main(args(run_dir)) == 0
    letter = text(run_dir / "anschreiben_beispiel-gmbh.pdf")
    assert "Anlagen" in letter and "Lebenslauf" in letter


@latex
def test_render_keeps_baseline_copy(run_dir):
    ready(run_dir)
    assert rd.main(args(run_dir)) == 0
    assert (run_dir / rd.RENDERED_DRAFT).read_text(encoding="utf-8") == DRAFT


def test_latex_error_exit_3(run_dir, monkeypatch, capsys):
    ready(run_dir)

    def broken(_path):
        raise rd.LatexError("x.tex: LaTeX-Fehler (Exit 1).")
    monkeypatch.setattr(rd, "compile_tex", broken)
    assert rd.main(args(run_dir)) == 3
    assert "LaTeX-Fehler" in capsys.readouterr().err


# ----------------------------- Photo / signature --------------------------- #
def png(path, w=2, h=2):
    """Minimal valid PNG (RGB), created at runtime."""
    import struct
    import zlib

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture
def profile_with_photo(tmp_path, monkeypatch):
    p = tmp_path / "profil"
    (p / "Bilder").mkdir(parents=True)
    png(p / "Bilder" / "foto.png")
    monkeypatch.setattr(rd, "PROFILE", str(p))
    monkeypatch.setattr(rd, "ROOT", str(tmp_path))
    return p


def with_photo(path):
    return DRAFT.replace("  gruss: Mit freundlichen Grüßen\n",
                         f"  gruss: Mit freundlichen Grüßen\n  foto: {path}\n")


def image_count(pdf):
    return sum(len(s.images) for s in PdfReader(str(pdf)).pages)


@latex
def test_photo_only_in_cv(run_dir, profile_with_photo):
    ctx_letter, ctx_cv = rd.build_contexts(with_photo("profil/Bilder/foto.png"), str(profile_with_photo))
    rd.render(ctx_letter, ctx_cv, "beispiel-gmbh", str(run_dir))
    assert image_count(run_dir / "lebenslauf_beispiel-gmbh.pdf") == 1
    assert image_count(run_dir / "anschreiben_beispiel-gmbh.pdf") == 0


@latex
def test_signature_only_in_letter_and_not_a_photo(run_dir, profile_with_photo):
    png(profile_with_photo / "Bilder" / "Unterschrift.png")
    assert [n for n in photos.photo_files(str(profile_with_photo))[0] if "Unterschrift" in n] == []
    ctx_letter, ctx_cv = rd.build_contexts(DRAFT, str(profile_with_photo))
    rd.render(ctx_letter, ctx_cv, "beispiel-gmbh", str(run_dir))
    assert image_count(run_dir / "anschreiben_beispiel-gmbh.pdf") == 1
    assert image_count(run_dir / "lebenslauf_beispiel-gmbh.pdf") == 0


@pytest.mark.parametrize("path, reason", [
    ("profil/Bilder/fehlt.png", "existiert nicht"),
    ("profil/geheim.png", "nicht direkt in"),
    ("profil/Bilder/../geheim.png", "nicht direkt in"),
    ("profil/Bilder/foto.gif", "Format"),
])
def test_invalid_photo_aborts(run_dir, profile_with_photo, path, reason):
    (profile_with_photo / "geheim.png").write_bytes(b"x")
    (profile_with_photo / "Bilder" / "foto.gif").write_bytes(b"x")
    with pytest.raises(rd.DraftError, match=reason):
        rd.build_contexts(with_photo(path), str(profile_with_photo))


# ----------------------------- Layout (layout.yaml) ------------------------ #
def sources(run_dir, layout=None, is_preview=False):
    ctx_letter, ctx_cv = rd.build_contexts(DRAFT)
    return rd.tex_sources(ctx_letter, ctx_cv, str(run_dir), layout, is_preview)


def layout(run_dir, content):
    (run_dir / "layout.yaml").write_text(content, encoding="utf-8")
    return rd.load_layout(str(run_dir))


def test_without_layout_defaults(run_dir):
    letter, cv = sources(run_dir, rd.load_layout(str(run_dir)))
    assert r"\documentclass[11pt,a4paper]{article}" in letter
    assert "top=1.5cm,bottom=1.5cm,left=2.5cm,right=2cm" in letter
    assert r"\setlength{\parskip}{0.6em}" in letter
    assert "scale=0.8" in cv and r"\cvitem[.25em]" in cv
    assert r"\clearpage" not in cv and "ENTWURF" not in letter + cv


def test_layout_takes_effect(run_dir):
    lay = layout(run_dir, "anschreiben:\n  schriftgroesse: 10\n  absatzabstand: eng\n  raender: eng\n"
                          "lebenslauf:\n  schriftgroesse: 12\n  raender: weit\n  eintragsabstand: eng\n")
    letter, cv = sources(run_dir, lay)
    assert r"\documentclass[10pt,a4paper]{article}" in letter
    assert r"\setlength{\parskip}{0.3em}" in letter and "left=2cm,right=1.5cm" in letter
    assert r"\documentclass[12pt,a4paper,sans]{moderncv}" in cv
    assert "scale=0.75" in cv and r"\cvitem[0em]" in cv


@pytest.mark.parametrize("wish, before", [
    ("Ausbildung", r"\section{Ausbildung}"),
    ("test gmbh", r"\cvitem[.25em]{2018-2020}"),     # part of the company, case-insensitive
])
def test_page_break(run_dir, wish, before):
    lay = layout(run_dir, f"lebenslauf:\n  seitenumbruch_vor:\n    - {wish}\n")
    _, cv = sources(run_dir, lay)
    assert cv.count(r"\clearpage") == 1
    assert cv.index(r"\clearpage") < cv.index(before) < cv.index(r"\clearpage") + 60


@pytest.mark.parametrize("content, reason", [
    ("anschreiben:\n  schriftgroese: 10\n", "unbekannter Schalter"),
    ("briefkopf:\n  x: 1\n", "unbekannter Bereich"),
    ("anschreiben:\n  schriftgroesse: 14\n", "nicht erlaubt"),
    ("lebenslauf:\n  foto_hoehe_cm: 9\n", "zwischen"),
    ("lebenslauf:\n  foto_hoehe_cm: ja\n", "zwischen"),
    ("lebenslauf: [x\n", "kein gueltiges YAML"),
])
def test_layout_errors(run_dir, content, reason):
    with pytest.raises(rd.LayoutError, match=reason):
        layout(run_dir, content)


@pytest.mark.parametrize("wish, reason", [("Kubernetes", "keinen"), ("in", "Eintraege, bitte genauer")])
def test_page_break_unknown_or_ambiguous(run_dir, wish, reason):
    lay = layout(run_dir, f"lebenslauf:\n  seitenumbruch_vor: {wish}\n")
    with pytest.raises(rd.LayoutError, match=reason):
        sources(run_dir, lay)


def test_layout_error_exit_4(run_dir):
    ready(run_dir)
    (run_dir / "layout.yaml").write_text("anschreiben:\n  farbe: rot\n", encoding="utf-8")
    assert rd.main(args(run_dir)) == 4


def test_layout_does_not_touch_approval(run_dir):
    ready(run_dir)
    layout(run_dir, "anschreiben:\n  schriftgroesse: 10\n")
    assert gate_lib.check_gate(str(run_dir)) == []


# ----------------------------- Preview ------------------------------------- #
def test_preview_sources_have_watermark(run_dir):
    letter, cv = sources(run_dir, is_preview=True)
    assert "ENTWURF" in letter and "ENTWURF" in cv


@latex
def test_preview_without_gate_with_watermark(run_dir):
    # no QA, no approval
    assert preview.main(["--run", str(run_dir)]) == 0
    v = run_dir / "vorschau"
    for name in ("anschreiben", "lebenslauf"):          # rotated text: pypdf instead of pdftotext
        assert "ENTWURF" in PdfReader(str(v / f"{name}.pdf")).pages[0].extract_text(), name
    assert "Schwerpunkt Python" in text(v / "lebenslauf.pdf")
    assert not list(run_dir.glob("anschreiben_*.pdf"))   # nothing final
    assert not gate_lib.RE_FINAL.search(str(v / "anschreiben.pdf"))
    assert not gate_lib.RE_FINAL.search(str(v / "latex" / "anschreiben.tex"))


def test_preview_reports_errors(run_dir):
    (run_dir / "04_entwurf.md").write_text(DRAFT.replace("Zweiter Absatz.", "[X]"), encoding="utf-8")
    assert preview.main(["--run", str(run_dir)]) == 1
    (run_dir / "04_entwurf.md").write_text(DRAFT, encoding="utf-8")
    (run_dir / "layout.yaml").write_text("x: 1\n", encoding="utf-8")
    assert preview.main(["--run", str(run_dir)]) == 4
