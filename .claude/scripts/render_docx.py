# -*- coding: utf-8 -*-
"""Stufe 6: Rendert 04_entwurf.md in die DOCX-Vorlagen.

Prueft VOR dem Rendern selbst das Gate (gate_lib): QA bestanden fuer genau
diesen Entwurf und gueltige Freigabe des Menschen. Unabhaengig vom Hook.

Erwartetes Format von 04_entwurf.md:

  ---
  kopfdaten:
    absender_name: ...
    absender_kontakt: |
      Strasse, PLZ Ort
      Telefon, E-Mail
    firma_name: ...            # echter Firmenname, nicht der Slug
    firma_adresse: |
      ...
    ansprechpartner: ...       # optional; nur wenn in der Anzeige genannt
    ort: ...
    datum: ...
    betreff: ...
    anrede: ...
    gruss: ...
    foto: profil/Bilder/foto.jpg   # optional; nur aus profil/Bilder/
  ---
  # Entwurf
  ## Anschreiben
  (nur Brieftext; Absaetze durch Leerzeile getrennt)
  ## Lebenslauf
  ### Kurzprofil
  ### Berufserfahrung   (- Eintraege, eingerueckte Folgezeilen gehoeren dazu)
  ### Ausbildung        (- Eintraege)
  ### Skills
  ## Quellen            (wird nicht gerendert)

Bricht ab (Exit 1), wenn ein Pflichtfeld/Abschnitt fehlt oder irgendwo noch
ein Platzhalter in eckigen Klammern steht. Exit 2 = Gate verweigert.

Aufruf:
  uv run .claude/scripts/render_docx.py --entwurf runs/<lauf>/04_entwurf.md \
      --firma <firma-slug> --out runs/<lauf>
"""
import argparse
import os
import re
import sys

import yaml

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
import gate_lib  # noqa: E402
import fotos  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TPL_AN = os.path.join(ROOT, "vorlagen", "anschreiben.dotx")
TPL_LB = os.path.join(ROOT, "vorlagen", "lebenslauf.dotx")
PROFIL = os.path.join(ROOT, "profil")
FOTO_BREITE_MM = 35
# Bewusste, vom Menschen gewollte Ausnahme vom Verbot versteckten Textes (CLAUDE.md):
# ein Gruss unter ITlern, kein Keyword, keine Tatsachenbehauptung.
VULKANIER_GRUSS = "\U0001F596 Live Long and Prosper"

PFLICHT_KOPFDATEN = ["absender_name", "absender_kontakt", "firma_name", "firma_adresse",
                     "ort", "datum", "betreff", "anrede", "gruss"]
RE_PLATZHALTER = re.compile(r"\[[^\]\n]{1,80}\]")
RE_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class EntwurfFehler(Exception):
    pass


def teile_front_matter(md):
    m = re.match(r"\A---\n(.*?)\n---\n", md, re.DOTALL)
    if not m:
        raise EntwurfFehler("YAML-Front-Matter mit 'kopfdaten:' fehlt am Anfang von 04_entwurf.md.")
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:
        raise EntwurfFehler(f"Front-Matter ist kein gueltiges YAML: {e}") from e
    return meta, md[m.end():]


def abschnitt(md, titel, ebene):
    m = re.search(rf"^{'#' * ebene}\s*{re.escape(titel)}\s*$", md, re.MULTILINE | re.IGNORECASE)
    if not m:
        return None
    rest = md[m.end():]
    ende = re.search(rf"^#{{1,{ebene}}}\s", rest, re.MULTILINE)
    return (rest[:ende.start()] if ende else rest).strip()


def absaetze(text):
    """Leerzeilen trennen Absaetze (docxtpl: \\a), einfache Umbrueche bleiben (\\n)."""
    bloecke = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    return "\a".join(bloecke)


def eintraege(text):
    """'- ' beginnt einen Eintrag; eingerueckte Folgezeilen haengen sich an."""
    liste = []
    for zeile in text.splitlines():
        if not zeile.strip():
            continue
        if re.match(r"^\s*[-*]\s+", zeile) and not zeile.startswith((" " * 2, "\t")):
            liste.append(re.sub(r"^\s*[-*]\s+", "", zeile).strip())
        elif liste:
            liste[-1] += "\n" + zeile.strip().lstrip("-* ").strip()
        else:
            liste.append(zeile.strip())
    return liste


def text_wert(v):
    return str(v).strip() if v is not None else ""


def baue_kontexte(md, profil_dir=PROFIL):
    meta, rumpf = teile_front_matter(md)
    kopf = meta.get("kopfdaten")
    if not isinstance(kopf, dict):
        raise EntwurfFehler("Front-Matter enthaelt keinen Block 'kopfdaten:'.")
    fehlend = [k for k in PFLICHT_KOPFDATEN if not text_wert(kopf.get(k))]
    if fehlend:
        raise EntwurfFehler("Kopfdaten fehlen oder sind leer: " + ", ".join(fehlend))
    k = {key: text_wert(kopf.get(key)) for key in PFLICHT_KOPFDATEN + ["ansprechpartner"]}

    anschreiben = abschnitt(rumpf, "Anschreiben", 2)
    lebenslauf = abschnitt(rumpf, "Lebenslauf", 2) or ""
    teile = {
        "Anschreiben": anschreiben,
        "Kurzprofil": abschnitt(lebenslauf, "Kurzprofil", 3),
        "Berufserfahrung": abschnitt(lebenslauf, "Berufserfahrung", 3),
        "Ausbildung": abschnitt(lebenslauf, "Ausbildung", 3),
        "Skills": abschnitt(lebenslauf, "Skills", 3),
    }
    leer = [n for n, v in teile.items() if not v]
    if leer:
        raise EntwurfFehler("Abschnitte fehlen oder sind leer: " + ", ".join(leer))

    firma_block = k["firma_adresse"]
    if k["ansprechpartner"]:
        firma_block = k["ansprechpartner"] + "\n" + firma_block

    ctx_an = {
        "absender_name": k["absender_name"],
        "absender_kontakt": k["absender_kontakt"],
        "firma_name": k["firma_name"],
        "firma_adresse": firma_block,
        "ort": k["ort"],
        "datum": k["datum"],
        "betreff": k["betreff"],
        "anrede": k["anrede"],
        "anschreiben_text": absaetze(teile["Anschreiben"]),
        "gruss": k["gruss"],
    }
    ctx_lb = {
        "name": k["absender_name"],
        "kontakt": k["absender_kontakt"],
        "kurzprofil": absaetze(teile["Kurzprofil"]),
        "erfahrung": eintraege(teile["Berufserfahrung"]),
        "ausbildung": eintraege(teile["Ausbildung"]),
        "skills": absaetze(teile["Skills"]),
    }
    pruefe_platzhalter(ctx_an, ctx_lb)
    foto = text_wert(kopf.get("foto"))
    if foto:
        try:
            ctx_lb["foto_pfad"] = fotos.pruefe_foto(foto, ROOT, profil_dir)
        except ValueError as e:
            raise EntwurfFehler(str(e)) from e
    return ctx_an, ctx_lb


def pruefe_platzhalter(*kontexte):
    funde = []
    for ctx in kontexte:
        for feld, wert in ctx.items():
            for w in (wert if isinstance(wert, list) else [wert]):
                funde.extend(f"{feld}: {m}" for m in RE_PLATZHALTER.findall(w))
    if funde:
        raise EntwurfFehler("Platzhalter im Entwurf gefunden (echte Werte eintragen): "
                            + "; ".join(funde))


def fuege_vulkanier_gruss_ein(doc):
    """Setzt den Gruss weiss in 1 pt in die Fusszeile (nicht in den Fliesstext,
    keine Layout-Wirkung). Bleibt auch bei PDF-Export als Text erhalten."""
    from docx.shared import Pt, RGBColor

    fuss = doc.sections[-1].footer
    absatz = fuss.paragraphs[0] if fuss.paragraphs else fuss.add_paragraph()
    run = absatz.add_run(VULKANIER_GRUSS)
    run.font.size = Pt(1)
    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def rendere(ctx_an, ctx_lb, firma, out):
    from docx.shared import Mm
    from docxtpl import DocxTemplate, InlineImage

    pfade = []
    for tpl, ctx, praefix in ((TPL_AN, ctx_an, "anschreiben"), (TPL_LB, ctx_lb, "lebenslauf")):
        d = DocxTemplate(tpl)
        ctx = dict(ctx)
        foto_pfad = ctx.pop("foto_pfad", None)
        ctx["foto"] = InlineImage(d, foto_pfad, width=Mm(FOTO_BREITE_MM)) if foto_pfad else ""
        d.render(ctx)
        fuege_vulkanier_gruss_ein(d)
        ziel = os.path.join(out, f"{praefix}_{firma}.docx")
        d.save(ziel)
        pfade.append(ziel)
    return pfade


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--entwurf", required=True)
    p.add_argument("--firma", required=True, help="Slug, z. B. acme-gmbh")
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)

    if not RE_SLUG.match(args.firma):
        print(f"FEHLER: --firma '{args.firma}' ist kein gueltiger Slug (klein, ohne "
              f"Leer-/Sonderzeichen).", file=sys.stderr)
        return 1
    run_dir = os.path.dirname(os.path.abspath(args.entwurf))
    if os.path.abspath(args.out) != run_dir:
        print("FEHLER: --out muss das Run-Verzeichnis des Entwurfs sein.", file=sys.stderr)
        return 1

    gate = gate_lib.pruefe_gate(run_dir)
    if gate:
        print("QUALITY-GATE BLOCKIERT: " + " | ".join(gate), file=sys.stderr)
        return 2

    with open(args.entwurf, encoding="utf-8") as f:
        md = f.read()
    try:
        ctx_an, ctx_lb = baue_kontexte(md)
    except EntwurfFehler as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1

    pfade = rendere(ctx_an, ctx_lb, args.firma, args.out)
    print("Erstellt:\n  " + "\n  ".join(pfade))
    return 0


if __name__ == "__main__":
    sys.exit(main())
