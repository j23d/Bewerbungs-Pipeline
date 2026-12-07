# -*- coding: utf-8 -*-
import pytest
from docx import Document

import render_docx as rd
from conftest import ENTWURF, setze_freigabe, setze_qa


def args(run_dir, firma="beispiel-gmbh"):
    return ["--entwurf", str(run_dir / "04_entwurf.md"), "--firma", firma, "--out", str(run_dir)]


def test_rendert_mit_gate(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir)) == 0
    an = Document(str(run_dir / "anschreiben_beispiel-gmbh.docx"))
    texte = [p.text for p in an.paragraphs]
    assert "Beispiel GmbH" in texte
    assert any(t.startswith("Frau Dr. Beispiel\nHauptstrasse 2") for t in texte)
    assert "Erster Absatz mit Python und Docker." in texte   # Absatz einzeln
    assert "Zweiter Absatz." in texte
    assert texte.count("Sehr geehrte Frau Dr. Beispiel,") == 1
    lb = "\n".join(p.text for p in Document(str(run_dir / "lebenslauf_beispiel-gmbh.docx")).paragraphs)
    assert "2020-2026 Muster AG: Entwicklerin\nSchwerpunkt Python" in lb
    assert "Kubernetes" not in lb                              # Quellen nicht gerendert


def test_ohne_freigabe_exit_2(run_dir):
    setze_qa(run_dir)
    assert rd.main(args(run_dir)) == 2
    assert not (run_dir / "anschreiben_beispiel-gmbh.docx").exists()


def bereit(run_dir, entwurf):
    (run_dir / "04_entwurf.md").write_text(entwurf, encoding="utf-8")
    setze_qa(run_dir)
    setze_freigabe(run_dir)


def test_platzhalter_bricht_ab(run_dir, capsys):
    bereit(run_dir, ENTWURF.replace("Zweiter Absatz.", "Ich bringe [X Jahre] Erfahrung mit."))
    assert rd.main(args(run_dir)) == 1
    assert "[X Jahre]" in capsys.readouterr().err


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
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir, firma)) == 1


# ----------------------------- Foto ---------------------------------------- #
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


def anzahl_bilder(docx_pfad):
    return len(Document(str(docx_pfad)).inline_shapes)


def test_foto_wird_eingebettet(run_dir, profil_mit_foto):
    ctx_an, ctx_lb = rd.baue_kontexte(mit_foto("profil/Bilder/foto.png"), str(profil_mit_foto))
    rd.rendere(ctx_an, ctx_lb, "beispiel-gmbh", str(run_dir))
    assert anzahl_bilder(run_dir / "lebenslauf_beispiel-gmbh.docx") == 1
    assert anzahl_bilder(run_dir / "anschreiben_beispiel-gmbh.docx") == 0


def test_ohne_foto_kein_bild(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir)) == 0
    doc = Document(str(run_dir / "lebenslauf_beispiel-gmbh.docx"))
    assert len(doc.inline_shapes) == 0
    assert doc.paragraphs[0].text == "Erika Musterfrau"      # kein leerer Foto-Absatz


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


def test_vulkanier_gruss_versteckt_in_beiden_dokumenten(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir)) == 0
    for name in ("anschreiben", "lebenslauf"):
        doc = Document(str(run_dir / f"{name}_beispiel-gmbh.docx"))
        assert all("Live Long" not in p.text for p in doc.paragraphs), name   # nicht im Fliesstext
        runs = [r for p in doc.sections[-1].footer.paragraphs
                for r in p.runs if "Live Long and Prosper" in r.text]
        assert len(runs) == 1, name
        assert "\U0001F596" in runs[0].text
        assert str(runs[0].font.color.rgb) == "FFFFFF" and runs[0].font.size.pt == 1


def test_gruss_loest_keine_fusszeilen_warnung_aus(run_dir):
    import ats_check

    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir)) == 0
    for name in ("anschreiben", "lebenslauf"):
        _, riskant, warnungen = ats_check.extrahiere(str(run_dir / f"{name}_beispiel-gmbh.docx"))
        assert not any("Kopf-/Fusszeile" in w for w in warnungen), name
        assert "Live Long" not in riskant


def test_vorlagen_sind_a4(run_dir):
    setze_qa(run_dir)
    setze_freigabe(run_dir)
    assert rd.main(args(run_dir)) == 0
    for name in ("anschreiben", "lebenslauf"):
        sec = Document(str(run_dir / f"{name}_beispiel-gmbh.docx")).sections[0]
        assert (round(sec.page_width.mm), round(sec.page_height.mm)) == (210, 297), name
