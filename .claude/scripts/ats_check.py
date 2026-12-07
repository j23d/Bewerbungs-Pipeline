# -*- coding: utf-8 -*-
"""ATS-Simulator: gemessene (nicht geschaetzte) Keyword-Abdeckung.

Zwei Modi:

  --modus entwurf   (Stufe 5, vor der QA)
      Misst Must-have-/Keyword-Abdeckung auf 04_entwurf.md (nur die Abschnitte
      "Anschreiben" und "Lebenslauf"; Front-Matter, Quellen und QA-Notizen
      zaehlen nicht). Gleicht fehlende Keywords mit 02_abgleich.md ab:
        belegt_fehlend   -> Keyword ist belegt, fehlt aber im Entwurf
                            (wird von qa_speichern.py zum Finding -> Schleife 5->4)
        unbelegt_fehlend -> nur Info fuer den Freigabe-Bericht, NIE erfinden.
      Schreibt <run>/05_keywords.json. Exit 0.

  --modus docx      (Stufe 7, nach dem Rendern)
      Liest anschreiben_*.docx und lebenslauf_*.docx so zurueck, wie ein ATS
      parst, misst die Abdeckung und meldet Parsing-Probleme (Tabellen,
      Kopf-/Fusszeilen, Textboxen, fehlende Standard-Ueberschriften, keine
      E-Mail im Fliesstext). Schreibt <run>/07_ats.json und
      <run>/ats_extrakt.txt. Exit 0 = ueber Schwelle, 3 = darunter.
      WARNUNG-UND-FREIGABE: blockiert nie.

Aufruf:
  uv run .claude/scripts/ats_check.py --modus entwurf --run runs/<lauf>
  uv run .claude/scripts/ats_check.py --modus docx --run runs/<lauf> [--schwelle 75]
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import unicodedata

# --------------------------------------------------------------------------- #
# Normalisierung und Matching
# --------------------------------------------------------------------------- #
UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
                         "Ä": "ae", "Ö": "oe", "Ü": "ue"})


def norm(s):
    s = s.translate(UMLAUTE).lower()
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


# Generische Woerter aus Anforderungen, die nichts ueber die Passung aussagen.
STOP = {norm(w) for w in """
oder und sowie eine einen einer eines einem mit der die das den dem des fuer
als bzw zum zur von vom bei im in an auf aus ihre ihr ihren sie du wir uns
abgeschlossenes abgeschlossene abgeschlossener abgeschlossen erfahrung erfahrungen
kenntnisse kenntnissen interesse sehr gute guter gutes fundierte fundiertes
fundierter mehrjaehrige mehrjaehriger mehrjaehrigen jahre jahren erste ersten
idealerweise vorzugsweise wuenschenswert bereich bereichen umgang sicherer
sicheres sichere sicher souveraener souveraene ausgepraegte ausgepraegter
ausgepraegtes hohe hohes hoher hohen faehigkeit bereitschaft vergleichbare
vergleichbarer vergleichbaren qualifikation ausbildung studium entsprechende
entsprechender entsprechendes relevante relevanter relevanten praxis
""".split()}


def term_regex(term):
    t = norm(term).strip()
    if not t:
        return None
    muster = re.escape(t).replace(r"\ ", r"\s+")
    # Einfache Flexion (Plural/Kasus) fuer laengere Woerter zulassen.
    if t[-1].isalpha() and len(t) >= 4:
        muster += r"(?:e|en|n|s|er|es)?"
    return re.compile(r"(?<![a-z0-9])" + muster + r"(?![a-z0-9])")


def kommt_vor(term, text_norm):
    rx = term_regex(term)
    return bool(rx and rx.search(text_norm))


def such_terme(anforderung, keywords):
    """Liefert (terme, modus). modus 'explizit': ein Treffer genuegt.
    modus 'fallback': mindestens die Haelfte der Woerter muss vorkommen."""
    terme = set()
    for gruppe in re.findall(r"\(([^)]*)\)", anforderung):
        for t in re.split(r"[,;/]", gruppe):
            if len(t.strip()) >= 2:
                terme.add(t.strip())
    basis = re.sub(r"\([^)]*\)", " ", anforderung)
    for akronym in re.findall(r"(?<![A-Za-z0-9])[A-ZÄÖÜ][A-ZÄÖÜ0-9+#]+(?![A-Za-z0-9])", basis):
        terme.add(akronym)
    anf_norm = norm(anforderung)
    for kw in keywords:
        if kommt_vor(kw, anf_norm):
            terme.add(kw)
    if terme:
        return terme, "explizit"
    woerter = {w for w in re.findall(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß\-]{4,}", basis)
               if norm(w) not in STOP}
    return woerter, "fallback"


def bewerte_must_have(anforderung, keywords, text_norm):
    terme, modus = such_terme(anforderung, keywords)
    treffer = sorted(t for t in terme if kommt_vor(t, text_norm))
    if modus == "explizit":
        abgedeckt = bool(treffer)
    else:
        abgedeckt = bool(terme) and len(treffer) >= math.ceil(len(terme) / 2)
    return {"anforderung": anforderung, "abgedeckt": abgedeckt,
            "modus": modus, "terme": sorted(terme), "treffer": treffer}


# --------------------------------------------------------------------------- #
# Markdown-Eingaben
# --------------------------------------------------------------------------- #
def abschnitt(md, titel, ebene=None):
    """Inhalt unter einer Ueberschrift bis zur naechsten gleicher/hoeherer Ebene."""
    hashes = "#" * ebene if ebene else "#+"
    m = re.search(rf"^({hashes})\s*{re.escape(titel)}[^\n]*$", md, re.MULTILINE | re.IGNORECASE)
    if not m:
        return ""
    tiefe = len(m.group(1))
    rest = md[m.end():]
    ende = re.search(rf"^#{{1,{tiefe}}}\s", rest, re.MULTILINE)
    return rest[:ende.start()] if ende else rest


def aufzaehlung(block):
    items = []
    for zeile in block.splitlines():
        zeile = re.sub(r"^\s*(?:\d+\.|[-*])\s*", "", zeile).strip()
        if zeile and not zeile.startswith("#"):
            items.append(zeile)
    return items


def lies_analyse(md):
    must = aufzaehlung(abschnitt(md, "Must-haves"))
    keywords = []
    for item in aufzaehlung(abschnitt(md, "Keywords")):
        keywords.extend(k.strip() for k in re.split(r",|;|\s/\s", item) if k.strip())
    return must, keywords


def lies_belegte_keywords(abgleich_md):
    m = re.search(r"Abgedeckte Keywords:\s*(.*)", abgleich_md, re.IGNORECASE)
    if not m:
        return []
    return [k.strip() for k in re.split(r"[,;]", m.group(1)) if k.strip() and k.strip() != "..."]


def entwurf_text(md):
    """Nur der Text, der spaeter in den Dokumenten steht."""
    md = re.sub(r"\A---\n.*?\n---\n", "", md, flags=re.DOTALL)
    teile = [abschnitt(md, "Anschreiben", 2), abschnitt(md, "Lebenslauf", 2)]
    return "\n".join(teile)


# --------------------------------------------------------------------------- #
# Messung
# --------------------------------------------------------------------------- #
def messe(must_haves, keywords, text_norm):
    mh = [bewerte_must_have(a, keywords, text_norm) for a in must_haves]
    kw = [{"keyword": k, "gefunden": kommt_vor(k, text_norm)} for k in keywords]
    mh_score = round(100 * sum(r["abgedeckt"] for r in mh) / len(mh)) if mh else 0
    kw_score = round(100 * sum(r["gefunden"] for r in kw) / len(kw)) if kw else 0
    gesamt = round((2 * mh_score + kw_score) / 3)  # Must-haves doppelt gewichtet
    return {"ats_score_gemessen": gesamt, "must_have_score": mh_score,
            "keyword_score": kw_score, "must_haves": mh, "keywords": kw}


def lies(pfad):
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def modus_entwurf(run):
    must, keywords = lies_analyse(lies(os.path.join(run, "01_analyse.md")))
    belegt = lies_belegte_keywords(lies(os.path.join(run, "02_abgleich.md")))
    entwurf_pfad = os.path.join(run, "04_entwurf.md")
    text_norm = norm(entwurf_text(lies(entwurf_pfad)))
    erg = messe(must, keywords, text_norm)

    belegt_norm = {norm(b) for b in belegt}
    fehlend = [r["keyword"] for r in erg["keywords"] if not r["gefunden"]]
    erg["belegt_fehlend"] = [k for k in fehlend if norm(k) in belegt_norm]
    erg["unbelegt_fehlend"] = [k for k in fehlend if norm(k) not in belegt_norm]
    with open(entwurf_pfad, "rb") as f:
        erg["entwurf_sha256"] = hashlib.sha256(f.read()).hexdigest()

    with open(os.path.join(run, "05_keywords.json"), "w", encoding="utf-8") as f:
        json.dump(erg, f, ensure_ascii=False, indent=2)
    print(f"Keyword-Messung Entwurf: {erg['ats_score_gemessen']}/100 "
          f"(Must-haves {erg['must_have_score']}%, Keywords {erg['keyword_score']}%)")
    if erg["belegt_fehlend"]:
        print("Belegt, aber im Entwurf fehlend: " + ", ".join(erg["belegt_fehlend"]))
    if erg["unbelegt_fehlend"]:
        print("Unbelegt fehlend (nur Info, nicht erfinden): " + ", ".join(erg["unbelegt_fehlend"]))
    return 0


# --------------------------------------------------------------------------- #
# DOCX-Extraktion (wie ein ATS parst)
# --------------------------------------------------------------------------- #
STANDARD_UEBERSCHRIFTEN = ["berufserfahrung", "erfahrung", "ausbildung", "kenntnisse",
                           "skills", "qualifikationen", "kurzprofil", "profil"]
# Gewollter, unsichtbarer Gruss in der Fusszeile (render_docx.py, CLAUDE.md):
# kein Parsing-Problem, daher keine Kopf-/Fusszeilen-Warnung.
VULKANIER_GRUSS = "\U0001F596 Live Long and Prosper"
RE_FINAL = re.compile(r"^(anschreiben|lebenslauf)_.+\.docx$", re.IGNORECASE)


def extrahiere(docx_pfad):
    from docx import Document  # erst hier: Modus 'entwurf' braucht kein python-docx

    doc = Document(docx_pfad)
    name = os.path.basename(docx_pfad)
    fliesstext = [p.text for p in doc.paragraphs if p.text.strip()]
    tabellen = [z.text.strip() for t in doc.tables for r in t.rows for z in r.cells if z.text.strip()]
    kopf_fuss = []
    for sec in doc.sections:
        for c in (sec.header, sec.footer, sec.first_page_header, sec.first_page_footer):
            kopf_fuss.extend(p.text.strip() for p in c.paragraphs
                             if p.text.strip() and p.text.strip() != VULKANIER_GRUSS)
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    boxen = []
    for tb in doc.element.body.iter(w + "txbxContent"):
        txt = "".join(n.text or "" for n in tb.iter(w + "t"))
        if txt.strip():
            boxen.append(txt.strip())

    warnungen = []
    if tabellen:
        warnungen.append(f"{name}: Text in Tabellen ({len(tabellen)} Zellen). Viele ATS lesen "
                         f"Tabellen fehlerhaft - kritische Inhalte besser als Fliesstext.")
    if kopf_fuss:
        warnungen.append(f"{name}: Text in Kopf-/Fusszeile. Kontaktdaten/kritische Infos "
                         f"gehoeren in den Fliesstext.")
    if boxen:
        warnungen.append(f"{name}: Text in Textboxen/Shapes - fuer ATS meist unsichtbar.")
    return "\n".join(fliesstext), "\n".join(tabellen + kopf_fuss + boxen), warnungen


def modus_docx(run, schwelle):
    must, keywords = lies_analyse(lies(os.path.join(run, "01_analyse.md")))
    dateien = sorted(os.path.join(run, f) for f in os.listdir(run) if RE_FINAL.match(f))
    if not dateien:
        print(f"FEHLER: keine anschreiben_*.docx / lebenslauf_*.docx in {run}.", file=sys.stderr)
        return 1

    sicher, riskant, warnungen = [], [], []
    for d in dateien:
        s, r, w = extrahiere(d)
        sicher.append(s)
        riskant.append(r)
        warnungen.extend(w)
    sicher_norm = norm("\n".join(sicher))
    riskant_norm = norm("\n".join(riskant))
    erg = messe(must, keywords, sicher_norm + "\n" + riskant_norm)

    for r in erg["must_haves"]:
        r["nur_in_risikozone"] = bool(r["treffer"]) and not any(
            kommt_vor(t, sicher_norm) for t in r["treffer"])
        if r["nur_in_risikozone"]:
            warnungen.append(f"Must-have '{r['anforderung'][:60]}' nur in Risiko-Zone "
                             f"(Tabelle/Kopfzeile/Textbox) - fuer ATS evtl. verloren.")
    for r in erg["keywords"]:
        r["nur_in_risikozone"] = r["gefunden"] and not kommt_vor(r["keyword"], sicher_norm)

    if not any(kommt_vor(h, sicher_norm) for h in STANDARD_UEBERSCHRIFTEN):
        warnungen.append("Keine Standard-Ueberschrift (Berufserfahrung/Ausbildung/Kenntnisse ...) "
                         "im Fliesstext - ATS erkennt die Abschnitte evtl. nicht.")
    if "@" not in "\n".join(sicher):
        warnungen.append("Keine E-Mail-Adresse im Fliesstext - Kontaktdaten evtl. nicht "
                         "ATS-lesbar (z. B. in Kopfzeile?).")

    with open(os.path.join(run, "ats_extrakt.txt"), "w", encoding="utf-8") as f:
        f.write("=== ATS-SICHT: Fliesstext (zuverlaessig geparst) ===\n")
        f.write("\n".join(sicher))
        f.write("\n\n=== RISIKO-ZONE: Tabellen/Kopfzeilen/Textboxen ===\n")
        f.write("\n".join(x for x in riskant if x) or "(keine)")

    ueber = erg["ats_score_gemessen"] >= schwelle
    erg.update({"schwelle": schwelle, "ueber_schwelle": ueber, "blockiert": False,
                "geprueft_dateien": [os.path.basename(d) for d in dateien],
                "parsing_warnungen": warnungen})
    with open(os.path.join(run, "07_ats.json"), "w", encoding="utf-8") as f:
        json.dump(erg, f, ensure_ascii=False, indent=2)

    print(f"ATS-Score (gemessen, DOCX): {erg['ats_score_gemessen']}/100 (Schwelle {schwelle})")
    print(f"  Must-haves {erg['must_have_score']}%, Keywords {erg['keyword_score']}%")
    for w in warnungen:
        print("  - " + w)
    if not ueber:
        print("WARNUNG: unter Schwelle. Blockiert NICHT - der Mensch entscheidet.")
    return 0 if ueber else 3


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--modus", choices=["entwurf", "docx"], required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--schwelle", type=int, default=75)
    args = ap.parse_args(argv)
    if args.modus == "entwurf":
        return modus_entwurf(args.run)
    return modus_docx(args.run, args.schwelle)


if __name__ == "__main__":
    sys.exit(main())
