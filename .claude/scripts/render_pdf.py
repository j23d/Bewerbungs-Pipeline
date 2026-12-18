# -*- coding: utf-8 -*-
"""Stufe 6: Rendert 04_entwurf.md ueber LaTeX-Vorlagen in PDF.

Prueft VOR dem Rendern selbst das Gate (gate_lib): QA bestanden fuer genau
diesen Entwurf und gueltige Freigabe des Menschen. Unabhaengig vom Hook.

Vorlagen (Jinja2 mit LaTeX-freundlichen Begrenzern, siehe Kopf der Dateien):
  vorlagen/anschreiben.tex.j2   Brief (article, Layout nach eigenem Muster)
  vorlagen/lebenslauf.tex.j2    Lebenslauf (moderncv classic/blue)

Ablauf: Kontexte aus dem Entwurf bauen (alle Werte LaTeX-escaped) ->
<run>/latex/<art>_<firma>.tex schreiben -> mit LuaLaTeX kompilieren ->
<run>/<art>_<firma>.pdf. Die .tex-Dateien bleiben in <run>/latex/ liegen
(Nachbearbeitung von Hand moeglich; das PDF entsteht aber nur hier).

Erwartetes Format von 04_entwurf.md:

  ---
  kopfdaten:
    absender_name: ...
    absender_kontakt: |
      Strasse, PLZ Ort
      Telefon, E-Mail[, Homepage]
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
    anlagen:                       # optional; Liste fuer den Anlagen-Block
      - Lebenslauf
  ---
  # Entwurf
  ## Anschreiben
  (nur Brieftext; Absaetze durch Leerzeile getrennt)
  ## Lebenslauf
  ### Kurzprofil
  ### Berufserfahrung   (- Zeitraum Firma: Rolle; eingerueckte Folgezeilen = Stichpunkte)
  ### Ausbildung        (- Zeitraum Einrichtung: Abschluss; wie oben)
  ### Skills            (je Zeile "Kategorie: Werte" oder Freitext)
  ## Quellen            (wird nicht gerendert)

Unterschrift: liegt in profil/Bilder/ eine Datei "Unterschrift.(png|jpg|jpeg)",
wird sie unter dem Gruss eingesetzt (kein Beleg, nur Bild).

Layout (optional): <run>/layout.yaml mit wenigen Schaltern (Schriftgroesse,
Abstaende, Raender, Fotogroesse, Seitenumbrueche), siehe LAYOUT_SCHALTER.
Enthaelt keinen Text, der gedruckt wird; unterliegt daher nicht QA/Freigabe.
Unbekannte Schluessel oder Werte brechen ab (Exit 4), damit Tippfehler
nicht still ignoriert werden.

Nach erfolgreichem Rendern liegt eine Kopie des Entwurfs als
04_entwurf_gerendert.md im Lauf (Vergleichsbasis fuer Nachbesserungen).

Exit: 0 = beide PDFs erstellt, 1 = Entwurf unvollstaendig/ungueltig,
2 = Gate verweigert, 3 = LaTeX-Fehler (Log-Auszug auf stderr),
4 = layout.yaml fehlerhaft.

Aufruf:
  uv run .claude/scripts/render_pdf.py --entwurf runs/<lauf>/04_entwurf.md \
      --firma <firma-slug> --out runs/<lauf>
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

import yaml

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
import gate_lib  # noqa: E402
import fotos  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VORLAGEN = os.path.join(ROOT, "vorlagen")
TPL_AN = "anschreiben.tex.j2"
TPL_LB = "lebenslauf.tex.j2"
PROFIL = os.path.join(ROOT, "profil")
LATEX = "lualatex"
LATEX_TIMEOUT = 180

# Bewusste, vom Menschen gewollte Ausnahme vom Verbot versteckten Textes (CLAUDE.md):
# ein Gruss unter ITlern, kein Keyword, keine Tatsachenbehauptung. Weiss, 1 pt, am
# Fuss jeder Seite. Der Emoji-Glyph fehlt in den Textschriften; per ActualText
# liefert die Text-Extraktion (pdftotext) trotzdem "\U0001F596".
VULKANIER_GRUSS = "\U0001F596 Live Long and Prosper"
VULKANIER_LATEX = (
    r"\AddToHook{shipout/foreground}{\put(0.5\paperwidth,-\dimexpr\paperheight-6mm\relax)"
    r"{\makebox[0pt]{\color{white}\fontsize{1pt}{1pt}\selectfont"
    r"\BeginAccSupp{method=hex,ActualText=FEFFD83DDD96}V\EndAccSupp{} Live Long and Prosper}}}"
)

# Sichtbares Wasserzeichen fuer Vorschau-PDFs (vorschau.py); nie in finalen Dokumenten.
VORSCHAU_LATEX = (
    r"\AddToHook{shipout/background}{\put(0.5\paperwidth,-0.55\paperheight)"
    r"{\makebox[0pt]{\rotatebox{45}{\color{black!12}\fontsize{80pt}{80pt}\selectfont"
    r"\bfseries ENTWURF}}}}"
)

LAYOUT = "layout.yaml"
GERENDERT = "04_entwurf_gerendert.md"
# Erlaubte Schalter: Name -> (Standard, erlaubte Werte bzw. (min, max)).
LAYOUT_SCHALTER = {
    "anschreiben": {
        "schriftgroesse": (11, [10, 11, 12]),
        "absatzabstand": ("normal", ["eng", "normal", "weit"]),
        "raender": ("normal", ["eng", "normal", "weit"]),
    },
    "lebenslauf": {
        "schriftgroesse": (11, [10, 11, 12]),
        "raender": ("normal", ["eng", "normal", "weit"]),
        "eintragsabstand": ("normal", ["eng", "normal", "weit"]),
        "foto_hoehe_cm": (4.2, (2.5, 5.5)),
        "seitenumbruch_vor": ([], None),
    },
}
AN_ABSATZ = {"eng": "0.3em", "normal": "0.6em", "weit": "0.9em"}
AN_RAENDER = {"eng": "top=1cm,bottom=1cm,left=2cm,right=1.5cm",
              "normal": "top=1.5cm,bottom=1.5cm,left=2.5cm,right=2cm",
              "weit": "top=2cm,bottom=2cm,left=2.5cm,right=2.5cm"}
LB_RAENDER = {"eng": "0.85", "normal": "0.8", "weit": "0.75"}
LB_EINTRAG = {"eng": "0em", "normal": ".25em", "weit": ".6em"}
LB_ABSCHNITTE = ["Kurzprofil", "Berufserfahrung", "Ausbildung", "Kenntnisse"]

PFLICHT_KOPFDATEN = ["absender_name", "absender_kontakt", "firma_name", "firma_adresse",
                     "ort", "datum", "betreff", "anrede", "gruss"]
RE_PLATZHALTER = re.compile(r"\[[^\]\n]{1,80}\]")
RE_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RE_ZEIT = re.compile(
    r"^(?P<zeit>(?:seit|ab|bis)?\s*(?:\d{1,2}[./])?\d{4}"
    r"(?:\s*[–—-]\s*(?:(?:\d{1,2}[./])?\d{4}|heute|jetzt|laufend))?)\s+(?P<rest>\S.*)$",
    re.IGNORECASE)
RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RE_WEB = re.compile(r"^(?:https?://|www\.)\S+$", re.IGNORECASE)
RE_TELEFON = re.compile(r"^\+?[\d][\d\s/().-]{5,}$")

TEX_ZEICHEN = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
               "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
               "^": r"\textasciicircum{}"}
RE_TEX_ZEICHEN = re.compile(r"[\\&%$#_{}~^]")


class EntwurfFehler(Exception):
    pass


class LatexFehler(Exception):
    pass


class LayoutFehler(Exception):
    pass


# --------------------------------------------------------------------------- #
# Entwurf lesen
# --------------------------------------------------------------------------- #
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
    """Leerzeilen trennen Absaetze; einfache Umbrueche werden zu Leerzeichen."""
    return [" ".join(z.strip() for z in b.splitlines() if z.strip())
            for b in re.split(r"\n\s*\n", text) if b.strip()]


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


def zerlege_eintrag(eintrag):
    """'Zeitraum Ort: Titel' + Folgezeilen -> dict(zeit, ort, titel, punkte)."""
    kopf, *punkte = eintrag.split("\n")
    zeit, rest = "", kopf.strip()
    m = RE_ZEIT.match(rest)
    if m:
        zeit, rest = m.group("zeit").strip(), m.group("rest").strip()
    if ": " in rest:
        ort, titel = (t.strip() for t in rest.split(": ", 1))
    else:
        ort, titel = "", rest
    return {"zeit": zeit, "ort": ort, "titel": titel, "punkte": [p for p in punkte if p.strip()]}


def zerlege_skills(text):
    """Je Zeile 'Kategorie: Werte' (kurze Kategorie) oder Freitext."""
    liste = []
    for zeile in (z.strip() for z in text.splitlines()):
        if not zeile:
            continue
        zeile = re.sub(r"^[-*]\s+", "", zeile)
        label, sep, wert = zeile.partition(": ")
        if sep and 0 < len(label) <= 40:
            liste.append({"label": label.strip(), "text": wert.strip()})
        else:
            liste.append({"label": "", "text": zeile})
    return liste


def zerlege_kontakt(kontakt):
    """Kontaktblock -> Adresse (2 Teile), Telefon, E-Mail, Homepage, Rest."""
    adresse, telefon, email, web = [], [], [], []
    for zeile in kontakt.splitlines():
        for teil in (t.strip() for t in zeile.split(",")):
            if not teil:
                continue
            if RE_EMAIL.match(teil):
                email.append(teil)
            elif RE_WEB.match(teil):
                web.append(teil)
            elif RE_TELEFON.match(teil):
                telefon.append(teil)
            else:
                adresse.append(teil)
    paar = [adresse[0], ", ".join(adresse[1:])] if adresse else []
    return {"adresse": paar, "telefon": telefon, "email": email, "homepage": web}


def text_wert(v):
    return str(v).strip() if v is not None else ""


def baue_kontexte(md, profil_dir=PROFIL):
    """Rohwerte (unescaped) fuer Anschreiben und Lebenslauf."""
    meta, rumpf = teile_front_matter(md)
    kopf = meta.get("kopfdaten")
    if not isinstance(kopf, dict):
        raise EntwurfFehler("Front-Matter enthaelt keinen Block 'kopfdaten:'.")
    fehlend = [k for k in PFLICHT_KOPFDATEN if not text_wert(kopf.get(k))]
    if fehlend:
        raise EntwurfFehler("Kopfdaten fehlen oder sind leer: " + ", ".join(fehlend))
    k = {key: text_wert(kopf.get(key)) for key in PFLICHT_KOPFDATEN + ["ansprechpartner"]}
    anlagen = kopf.get("anlagen") or []
    if not isinstance(anlagen, list):
        raise EntwurfFehler("Kopfdaten 'anlagen' muss eine Liste sein.")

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

    empfaenger = [k["firma_name"]]
    if k["ansprechpartner"]:
        empfaenger.append(k["ansprechpartner"])
    empfaenger += [z.strip() for z in k["firma_adresse"].splitlines() if z.strip()]
    kontakt_zeilen = [z.strip() for z in k["absender_kontakt"].splitlines() if z.strip()]
    name_teile = k["absender_name"].split()

    ctx_an = {
        "absender_name": k["absender_name"],
        "absender_kontakt": kontakt_zeilen,
        "ruecksendezeile": ", ".join([k["absender_name"]] + kontakt_zeilen[:1]),
        "empfaenger": empfaenger,
        "ort": k["ort"],
        "datum": k["datum"],
        "betreff": k["betreff"],
        "anrede": k["anrede"],
        "anschreiben_text": absaetze(teile["Anschreiben"]),
        "gruss": k["gruss"],
        "anlagen": [text_wert(a) for a in anlagen if text_wert(a)],
    }
    ctx_lb = {
        "vorname": " ".join(name_teile[:-1]),
        "nachname": name_teile[-1],
        **zerlege_kontakt(k["absender_kontakt"]),
        "kurzprofil": absaetze(teile["Kurzprofil"]),
        "erfahrung": [zerlege_eintrag(e) for e in eintraege(teile["Berufserfahrung"])],
        "ausbildung": [zerlege_eintrag(e) for e in eintraege(teile["Ausbildung"])],
        "skills": zerlege_skills(teile["Skills"]),
    }
    pruefe_platzhalter(ctx_an, ctx_lb)
    foto = text_wert(kopf.get("foto"))
    if foto:
        try:
            ctx_lb["foto_pfad"] = fotos.pruefe_foto(foto, ROOT, profil_dir)
        except ValueError as e:
            raise EntwurfFehler(str(e)) from e
    unterschrift = fotos.unterschrift_datei(profil_dir)
    if unterschrift:
        ctx_an["unterschrift_pfad"] = unterschrift
    return ctx_an, ctx_lb


def _texte(wert):
    if isinstance(wert, str):
        yield wert
    elif isinstance(wert, dict):
        for v in wert.values():
            yield from _texte(v)
    elif isinstance(wert, list):
        for v in wert:
            yield from _texte(v)


def pruefe_platzhalter(*kontexte):
    funde = []
    for ctx in kontexte:
        for feld, wert in ctx.items():
            funde.extend(f"{feld}: {m}" for t in _texte(wert) for m in RE_PLATZHALTER.findall(t))
    if funde:
        raise EntwurfFehler("Platzhalter im Entwurf gefunden (echte Werte eintragen): "
                            + "; ".join(funde))


# --------------------------------------------------------------------------- #
# Layout (layout.yaml)
# --------------------------------------------------------------------------- #
def layout_standard():
    return {art: {k: (list(v[0]) if isinstance(v[0], list) else v[0])
                  for k, v in schalter.items()}
            for art, schalter in LAYOUT_SCHALTER.items()}


def lade_layout(run_dir):
    """Liest <run>/layout.yaml (optional) und prueft jeden Schalter.
    Liefert {"anschreiben": {...}, "lebenslauf": {...}} mit Standardwerten."""
    ergebnis = layout_standard()
    pfad = os.path.join(run_dir, LAYOUT)
    if not os.path.isfile(pfad):
        return ergebnis
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise LayoutFehler(f"{LAYOUT} ist kein gueltiges YAML: {e}") from e
    if not isinstance(daten, dict):
        raise LayoutFehler(f"{LAYOUT}: erwartet 'anschreiben:' und/oder 'lebenslauf:'.")
    fehler = []
    for art, werte in daten.items():
        if art not in LAYOUT_SCHALTER:
            fehler.append(f"unbekannter Bereich '{art}' (erlaubt: anschreiben, lebenslauf)")
            continue
        if werte is None:
            continue
        if not isinstance(werte, dict):
            fehler.append(f"'{art}' muss Schalter enthalten")
            continue
        for name, wert in werte.items():
            if name not in LAYOUT_SCHALTER[art]:
                fehler.append(f"{art}.{name}: unbekannter Schalter (erlaubt: "
                              + ", ".join(LAYOUT_SCHALTER[art]) + ")")
                continue
            _, erlaubt = LAYOUT_SCHALTER[art][name]
            if name == "seitenumbruch_vor":
                liste = [wert] if isinstance(wert, str) else wert
                if not isinstance(liste, list) or not all(isinstance(x, str) and x.strip() for x in liste):
                    fehler.append(f"{art}.{name}: Liste von Abschnitts- oder Eintragsnamen erwartet")
                    continue
                wert = [x.strip() for x in liste]
            elif isinstance(erlaubt, tuple):
                if isinstance(wert, bool) or not isinstance(wert, (int, float)) \
                        or not erlaubt[0] <= wert <= erlaubt[1]:
                    fehler.append(f"{art}.{name}: Zahl zwischen {erlaubt[0]} und {erlaubt[1]} erwartet")
                    continue
            elif wert not in erlaubt:
                fehler.append(f"{art}.{name}: '{wert}' nicht erlaubt (erlaubt: "
                              + ", ".join(str(x) for x in erlaubt) + ")")
                continue
            ergebnis[art][name] = wert
    if fehler:
        raise LayoutFehler(f"{LAYOUT}: " + "; ".join(fehler))
    return ergebnis


def passt_zu_eintrag(suche, e):
    s = suche.casefold()
    return s in e["ort"].casefold() or s in e["titel"].casefold()


def seitenumbrueche(ctx_lb, wuensche):
    """Ordnet jeden Wunsch einem Abschnitt oder Eintrag zu.
    Liefert (abschnitte, {(liste, index)}); Unbekanntes -> LayoutFehler."""
    abschnitte, eintraege_, fehlend = set(), set(), []
    for w in wuensche:
        treffer = [a for a in LB_ABSCHNITTE if a.casefold() == w.casefold()]
        if treffer:
            abschnitte.add(treffer[0])
            continue
        gefunden = [(liste, i) for liste in ("erfahrung", "ausbildung")
                    for i, e in enumerate(ctx_lb[liste]) if passt_zu_eintrag(w, e)]
        if len(gefunden) == 1:
            eintraege_.add(gefunden[0])
        elif gefunden:
            fehlend.append(f"'{w}' passt auf {len(gefunden)} Eintraege, bitte genauer")
        else:
            fehlend.append(f"'{w}' passt auf keinen Abschnitt und keinen Eintrag")
    if fehlend:
        raise LayoutFehler(f"{LAYOUT} lebenslauf.seitenumbruch_vor: " + "; ".join(fehlend))
    return abschnitte, eintraege_


# --------------------------------------------------------------------------- #
# LaTeX erzeugen und kompilieren
# --------------------------------------------------------------------------- #
def tex(s):
    """Text LaTeX-sicher machen (Sonderzeichen escapen)."""
    return RE_TEX_ZEICHEN.sub(lambda m: TEX_ZEICHEN[m.group()], s)


def escape_tief(wert):
    if isinstance(wert, str):
        return tex(wert)
    if isinstance(wert, dict):
        return {k: escape_tief(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [escape_tief(v) for v in wert]
    return wert


def jinja_umgebung():
    import jinja2

    return jinja2.Environment(
        loader=jinja2.FileSystemLoader(VORLAGEN),
        block_start_string="((*", block_end_string="*))",
        variable_start_string="(((", variable_end_string=")))",
        comment_start_string="((=", comment_end_string="=))",
        trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True,
        undefined=jinja2.StrictUndefined, autoescape=False)


def kopiere_bild(quelle, build_dir, name):
    if not quelle:
        return ""
    ziel = name + os.path.splitext(quelle)[1].lower()
    shutil.copyfile(quelle, os.path.join(build_dir, ziel))
    return ziel


def tex_quellen(ctx_an, ctx_lb, build_dir, layout=None, vorschau=False):
    """Erzeugt die beiden LaTeX-Quelltexte (Bilder werden nach build_dir kopiert)."""
    layout = layout or layout_standard()
    la, ll = layout["anschreiben"], layout["lebenslauf"]
    umbruch_abschnitte, umbruch_eintraege = seitenumbrueche(ctx_lb, ll["seitenumbruch_vor"])
    env = jinja_umgebung()
    an = escape_tief({k: v for k, v in ctx_an.items() if k != "unterschrift_pfad"})
    an["absender_kontakt"] = r"\newline ".join(an["absender_kontakt"])
    an["empfaenger"] = r"\newline ".join(an["empfaenger"])
    an["anschreiben_text"] = "\n\n".join(an["anschreiben_text"])
    an["unterschrift"] = kopiere_bild(ctx_an.get("unterschrift_pfad"), build_dir, "unterschrift")
    an["vulkanier_gruss"] = VULKANIER_LATEX
    an["vorschau"] = VORSCHAU_LATEX if vorschau else ""
    an["layout"] = {"schriftgroesse": la["schriftgroesse"],
                    "absatzabstand": AN_ABSATZ[la["absatzabstand"]],
                    "raender": AN_RAENDER[la["raender"]]}

    lb = escape_tief({k: v for k, v in ctx_lb.items() if k != "foto_pfad"})
    lb["sonstiges"] = ""
    lb["foto"] = kopiere_bild(ctx_lb.get("foto_pfad"), build_dir, "foto")
    lb["vulkanier_gruss"] = VULKANIER_LATEX
    lb["vorschau"] = VORSCHAU_LATEX if vorschau else ""
    for liste in ("erfahrung", "ausbildung"):
        for i, e in enumerate(lb[liste]):
            e["umbruch"] = (liste, i) in umbruch_eintraege
    lb["layout"] = {"schriftgroesse": ll["schriftgroesse"],
                    "raender": LB_RAENDER[ll["raender"]],
                    "eintragsabstand": LB_EINTRAG[ll["eintragsabstand"]],
                    "foto_hoehe": f"{ll['foto_hoehe_cm']}cm",
                    "umbruch_vor": sorted(umbruch_abschnitte)}
    return env.get_template(TPL_AN).render(**an), env.get_template(TPL_LB).render(**lb)


def kompiliere(tex_pfad):
    """LuaLaTeX im Verzeichnis der .tex-Datei; liefert den PDF-Pfad."""
    if not shutil.which(LATEX):
        raise LatexFehler(f"{LATEX} nicht gefunden (TeX Live mit LuaLaTeX und moderncv installieren).")
    build_dir, datei = os.path.split(tex_pfad)
    try:
        r = subprocess.run([LATEX, "-interaction=nonstopmode", "-halt-on-error", datei],
                           cwd=build_dir, capture_output=True, text=True,
                           errors="replace", timeout=LATEX_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise LatexFehler(f"{datei}: {LATEX} nach {LATEX_TIMEOUT} s abgebrochen.") from e
    pdf = os.path.splitext(tex_pfad)[0] + ".pdf"
    if r.returncode != 0 or not os.path.isfile(pdf):
        log = os.path.splitext(tex_pfad)[0] + ".log"
        auszug = ""
        if os.path.isfile(log):
            with open(log, encoding="utf-8", errors="replace") as f:
                zeilen = f.read().splitlines()
            treffer = [i for i, z in enumerate(zeilen) if z.startswith("!")]
            start = treffer[0] if treffer else max(0, len(zeilen) - 15)
            auszug = "\n".join(zeilen[start:start + 12])
        raise LatexFehler(f"{datei}: LaTeX-Fehler (Exit {r.returncode}).\n{auszug}")
    return pdf


def aufraeumen(build_dir):
    for name in os.listdir(build_dir):
        if os.path.splitext(name)[1] in (".aux", ".log", ".out", ".pdf"):
            os.remove(os.path.join(build_dir, name))


def rendere(ctx_an, ctx_lb, firma, out, layout=None, vorschau=False):
    """Final: <out>/<art>_<firma>.pdf (Quellen in <out>/latex/).
    Vorschau: <out>/<art>.pdf mit Wasserzeichen (Quellen in <out>/latex/);
    out ist dann das Vorschau-Verzeichnis."""
    build_dir = os.path.join(out, "latex")
    os.makedirs(build_dir, exist_ok=True)
    quelle_an, quelle_lb = tex_quellen(ctx_an, ctx_lb, build_dir, layout, vorschau)
    pfade = []
    for quelle, praefix in ((quelle_an, "anschreiben"), (quelle_lb, "lebenslauf")):
        name = praefix if vorschau else f"{praefix}_{firma}"
        tex_pfad = os.path.join(build_dir, f"{name}.tex")
        with open(tex_pfad, "w", encoding="utf-8") as f:
            f.write(quelle)
        pdf = kompiliere(tex_pfad)
        ziel = os.path.join(out, f"{name}.pdf")
        shutil.move(pdf, ziel)
        pfade.append(ziel)
    aufraeumen(build_dir)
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

    try:
        layout = lade_layout(run_dir)
        pfade = rendere(ctx_an, ctx_lb, args.firma, run_dir, layout)
    except LayoutFehler as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 4
    except LatexFehler as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 3
    with open(os.path.join(run_dir, GERENDERT), "w", encoding="utf-8") as f:
        f.write(md)
    print("Erstellt:\n  " + "\n  ".join(pfade))
    return 0


if __name__ == "__main__":
    sys.exit(main())
