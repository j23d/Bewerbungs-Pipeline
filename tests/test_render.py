# -*- coding: utf-8 -*-
import shutil

import pytest
from pypdf import PdfReader

import ats_check
import render_pdf as rd
from conftest import ENTWURF, setze_freigabe, setze_qa

latex = pytest.mark.skipif(not shutil.which(rd.LATEX), reason="LuaLaTeX fehlt")


def args(run_dir, firma="beispiel-gmbh"):
    return ["--entwurf", str(run_dir / "04_entwurf.md"), "--firma", firma, "--out", str(run_dir)]


def bereit(run_dir, entwurf=ENTWURF):
    (run_dir / "04_entwurf.md").write_text(entwurf, encoding="utf-8")
    setze_qa(run_dir)
    setze_freigabe(run_dir)


def text(pdf):
    return ats_check.pdf_text(str(pdf))


# ----------------------------- Entwurf parsen (ohne LaTeX) ----------------- #
@pytest.mark.parametrize("eintrag, erwartet", [
    ("2020-2026 Muster AG: Entwicklerin\nSchwerpunkt Python",
     {"zeit": "2020-2026", "ort": "Muster AG", "titel": "Entwicklerin", "punkte": ["Schwerpunkt Python"]}),
    ("seit 06/2026 Firma GmbH, Holding Ltd: IT-Coach",
     {"zeit": "seit 06/2026", "ort": "Firma GmbH, Holding Ltd", "titel": "IT-Coach", "punkte": []}),
    ("06/2013 – 05/2022 Bibliothek: Entwickler, DevOps",
     {"zeit": "06/2013 – 05/2022", "ort": "Bibliothek", "titel": "Entwickler, DevOps", "punkte": []}),
    ("2018 B.Sc. Informatik",
     {"zeit": "2018", "ort": "", "titel": "B.Sc. Informatik", "punkte": []}),
    ("Ohne Datum: Titel", {"zeit": "", "ort": "Ohne Datum", "titel": "Titel", "punkte": []}),
])
def test_zerlege_eintrag(eintrag, erwartet):
    assert rd.zerlege_eintrag(eintrag) == erwartet


def test_zerlege_kontakt():
    k = rd.zerlege_kontakt("Musterweg 1, 12345 Musterstadt\n0123 456789, erika@example.org, www.example.org")
    assert k == {"adresse": ["Musterweg 1", "12345 Musterstadt"], "telefon": ["0123 456789"],
                 "email": ["erika@example.org"], "homepage": ["www.example.org"]}


def test_zerlege_skills():
    assert rd.zerlege_skills("Sprachen: Deutsch, Englisch\nPython, Docker") == [
        {"label": "Sprachen", "text": "Deutsch, Englisch"}, {"label": "", "text": "Python, Docker"}]


def test_tex_escaped_sonderzeichen():
    assert rd.tex(r"A & B 100% $5 #1 a_b {x} ~ ^ \ ") == \
        r"A \& B 100\% \$5 \#1 a\_b \{x\} \textasciitilde{} \textasciicircum{} \textbackslash{} "


def test_platzhalter_bricht_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("Zweiter Absatz.", "Ich bringe [X Jahre] Erfahrung mit."))
    assert rd.main(args(run_dir)) == 1
    assert "[X Jahre]" in capsys.readouterr().err


def test_platzhalter_in_lebenslauf_eintrag_bricht_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("Schwerpunkt Python", "Schwerpunkt [Technologie]"))
    assert rd.main(args(run_dir)) == 1
    assert "[Technologie]" in capsys.readouterr().err


def test_fehlende_kopfdaten_brechen_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("  ort: Musterstadt\n", ""))
    assert rd.main(args(run_dir)) == 1
    assert "ort" in capsys.readouterr().err


def test_ohne_front_matter_bricht_ab(run_dir):
    bereit(run_dir, ENTWURF.split("---\n", 2)[2])
    assert rd.main(args(run_dir)) == 1


def test_fehlender_abschnitt_bricht_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("### Skills\nPython, Docker, SQL\n", ""))
    assert rd.main(args(run_dir)) == 1
    assert "Skills" in capsys.readouterr().err


@pytest.mark.parametrize("firma", ["Beispiel GmbH", "beispiel_gmbh", "ä"])
def test_ungueltiger_slug(run_dir, firma):
    bereit(run_dir)
    assert rd.main(args(run_dir, firma)) == 1


def test_ohne_freigabe_exit_2(run_dir):
    setze_qa(run_dir)
    assert rd.main(args(run_dir)) == 2
    assert not (run_dir / "anschreiben_beispiel-gmbh.pdf").exists()


# ----------------------------- Rendern (LuaLaTeX) -------------------------- #
@latex
def test_rendert_pdfs_mit_inhalt(run_dir):
    bereit(run_dir)
    assert rd.main(args(run_dir)) == 0
    an = text(run_dir / "anschreiben_beispiel-gmbh.pdf")
    for erwartet in ("Beispiel GmbH", "Frau Dr. Beispiel", "Hauptstrasse 2", "Musterstadt, 4. Dezember 2026",
                     "Bewerbung als Python-Entwicklerin", "Erster Absatz mit Python und Docker.",
                     "Zweiter Absatz.", "Mit freundlichen Grüßen"):
        assert erwartet in an, erwartet
    assert an.count("Sehr geehrte Frau Dr. Beispiel,") == 1
    lb = text(run_dir / "lebenslauf_beispiel-gmbh.pdf")
    for erwartet in ("Erika", "Musterfrau", "erika@example.org", "Kurzprofil", "Berufserfahrung",
                     "Ausbildung", "Kenntnisse", "Entwicklerin", "Muster AG", "Schwerpunkt Python"):
        assert erwartet in lb, erwartet
    assert "Kubernetes" not in an + lb                    # Quellen nicht gerendert
    assert (run_dir / "latex" / "lebenslauf_beispiel-gmbh.tex").is_file()
    assert not list((run_dir / "latex").glob("*.aux"))   # Hilfsdateien aufgeraeumt


@latex
def test_sonderzeichen_kompilieren(run_dir):
    bereit(run_dir, ENTWURF.replace("Zweiter Absatz.", "Zweiter Absatz: 100% C# & R&D_Team {ok} ~ ^."))
    assert rd.main(args(run_dir)) == 0
    assert "100% C# & R&D_Team {ok}" in text(run_dir / "anschreiben_beispiel-gmbh.pdf")


@latex
def test_pdfs_sind_a4(run_dir):
    bereit(run_dir)
    assert rd.main(args(run_dir)) == 0
    for name in ("anschreiben", "lebenslauf"):
        box = PdfReader(str(run_dir / f"{name}_beispiel-gmbh.pdf")).pages[0].mediabox
        assert (round(float(box.width) * 25.4 / 72), round(float(box.height) * 25.4 / 72)) == (210, 297), name


@latex
def test_vulkanier_gruss_in_beiden_pdfs_und_nicht_im_ats_extrakt(run_dir):
    bereit(run_dir)
    assert rd.main(args(run_dir)) == 0
    for name in ("anschreiben", "lebenslauf"):
        pdf = run_dir / f"{name}_beispiel-gmbh.pdf"
        assert rd.VULKANIER_GRUSS in text(pdf), name          # per ActualText mit Emoji
        sicher, riskant, warnungen = ats_check.extrahiere(str(pdf))
        assert "Live Long" not in sicher + riskant, name
        assert warnungen == [], name


@latex
def test_anlagen_werden_gelistet(run_dir):
    bereit(run_dir, ENTWURF.replace("  gruss: Mit freundlichen Grüßen\n",
                                    "  gruss: Mit freundlichen Grüßen\n  anlagen:\n    - Lebenslauf\n"))
    assert rd.main(args(run_dir)) == 0
    an = text(run_dir / "anschreiben_beispiel-gmbh.pdf")
    assert "Anlagen" in an and "Lebenslauf" in an


# ----------------------------- Foto / Unterschrift ------------------------- #
def png(pfad, w=2, h=2):
    """Minimales gueltiges PNG (RGB), zur Laufzeit erzeugt."""
    import struct
    import zlib

    def chunk(typ, daten):
        return (struct.pack(">I", len(daten)) + typ + daten
                + struct.pack(">I", zlib.crc32(typ + daten) & 0xFFFFFFFF))
    roh = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    pfad.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(roh)) + chunk(b"IEND", b""))


@pytest.fixture
def profil_mit_foto(tmp_path, monkeypatch):
    p = tmp_path / "profil"
    (p / "Bilder").mkdir(parents=True)
    png(p / "Bilder" / "foto.png")
    monkeypatch.setattr(rd, "PROFIL", str(p))
    monkeypatch.setattr(rd, "ROOT", str(tmp_path))
    return p


def mit_foto(pfad):
    return ENTWURF.replace("  gruss: Mit freundlichen Grüßen\n",
                           f"  gruss: Mit freundlichen Grüßen\n  foto: {pfad}\n")


def anzahl_bilder(pdf):
    return sum(len(s.images) for s in PdfReader(str(pdf)).pages)


@latex
def test_foto_nur_im_lebenslauf(run_dir, profil_mit_foto):
    ctx_an, ctx_lb = rd.baue_kontexte(mit_foto("profil/Bilder/foto.png"), str(profil_mit_foto))
    rd.rendere(ctx_an, ctx_lb, "beispiel-gmbh", str(run_dir))
    assert anzahl_bilder(run_dir / "lebenslauf_beispiel-gmbh.pdf") == 1
    assert anzahl_bilder(run_dir / "anschreiben_beispiel-gmbh.pdf") == 0


@latex
def test_unterschrift_nur_im_anschreiben_und_kein_foto(run_dir, profil_mit_foto):
    png(profil_mit_foto / "Bilder" / "Unterschrift.png")
    import fotos
    assert [n for n in fotos.foto_dateien(str(profil_mit_foto))[0] if "Unterschrift" in n] == []
    ctx_an, ctx_lb = rd.baue_kontexte(ENTWURF, str(profil_mit_foto))
    rd.rendere(ctx_an, ctx_lb, "beispiel-gmbh", str(run_dir))
    assert anzahl_bilder(run_dir / "anschreiben_beispiel-gmbh.pdf") == 1
    assert anzahl_bilder(run_dir / "lebenslauf_beispiel-gmbh.pdf") == 0


@pytest.mark.parametrize("pfad, grund", [
    ("profil/Bilder/fehlt.png", "existiert nicht"),
    ("profil/geheim.png", "nicht direkt in"),
    ("profil/Bilder/../geheim.png", "nicht direkt in"),
    ("profil/Bilder/foto.gif", "Format"),
])
def test_ungueltiges_foto_bricht_ab(run_dir, profil_mit_foto, pfad, grund):
    (profil_mit_foto / "geheim.png").write_bytes(b"x")
    (profil_mit_foto / "Bilder" / "foto.gif").write_bytes(b"x")
    with pytest.raises(rd.EntwurfFehler, match=grund):
        rd.baue_kontexte(mit_foto(pfad), str(profil_mit_foto))


def test_latex_fehler_exit_3(run_dir, monkeypatch, capsys):
    bereit(run_dir)

    def kaputt(_pfad):
        raise rd.LatexFehler("x.tex: LaTeX-Fehler (Exit 1).")
    monkeypatch.setattr(rd, "kompiliere", kaputt)
    assert rd.main(args(run_dir)) == 3
    assert "LaTeX-Fehler" in capsys.readouterr().err
