# -*- coding: utf-8 -*-
"""ATS simulator: measured (not estimated) keyword coverage.

Two modes:

  --mode draft   (stage 5, before QA)
      Measures must-have/keyword coverage on 04_entwurf.md (only the sections
      "Anschreiben" and "Lebenslauf"; front matter, sources and QA notes do
      not count). Compares missing keywords with 02_abgleich.md:
        belegt_fehlend   -> keyword is backed by evidence but missing in the draft
                            (save_qa.py turns it into a finding -> loop 5->4)
        unbelegt_fehlend -> info for the approval report only, NEVER invent.
      Writes <run>/05_keywords.json. Exit 0.

  --mode pdf     (stage 7, after rendering)
      Reads anschreiben_*.pdf and lebenslauf_*.pdf back via text extraction
      (pdftotext, otherwise pypdf) the way an ATS parses them, measures the
      coverage and reports parsing problems (no/little text, unreadable
      characters, missing standard headings, no e-mail in the text). Writes
      <run>/07_ats.json and <run>/ats_extrakt.txt. Exit 0 = above threshold,
      3 = below. WARN-AND-APPROVE: never blocks.

The JSON keys of the output files stay German (user-facing run data).

Usage:
  uv run .claude/scripts/ats_check.py --mode draft --run runs/<run>
  uv run .claude/scripts/ats_check.py --mode pdf --run runs/<run> [--threshold 75]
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
# Normalisation and matching
# --------------------------------------------------------------------------- #
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
                         "Ä": "ae", "Ö": "oe", "Ü": "ue"})


def norm(s):
    s = s.translate(UMLAUTS).lower()
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


# Generic (German) words from requirements that say nothing about the fit.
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
    pattern = re.escape(t).replace(r"\ ", r"\s+")
    # Allow simple inflection (plural/case) for longer words.
    if t[-1].isalpha() and len(t) >= 4:
        pattern += r"(?:e|en|n|s|er|es)?"
    return re.compile(r"(?<![a-z0-9])" + pattern + r"(?![a-z0-9])")


def occurs(term, text_norm):
    rx = term_regex(term)
    return bool(rx and rx.search(text_norm))


def search_terms(requirement, keywords):
    """Returns (terms, mode). mode 'explizit': one hit is enough.
    mode 'fallback': at least half of the words must occur."""
    terms = set()
    for group in re.findall(r"\(([^)]*)\)", requirement):
        for t in re.split(r"[,;/]", group):
            if len(t.strip()) >= 2:
                terms.add(t.strip())
    base = re.sub(r"\([^)]*\)", " ", requirement)
    for acronym in re.findall(r"(?<![A-Za-z0-9])[A-ZÄÖÜ][A-ZÄÖÜ0-9+#]+(?![A-Za-z0-9])", base):
        terms.add(acronym)
    req_norm = norm(requirement)
    for kw in keywords:
        if occurs(kw, req_norm):
            terms.add(kw)
    if terms:
        return terms, "explizit"
    words = {w for w in re.findall(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß\-]{4,}", base)
             if norm(w) not in STOP}
    return words, "fallback"


def rate_must_have(requirement, keywords, text_norm):
    terms, mode = search_terms(requirement, keywords)
    hits = sorted(t for t in terms if occurs(t, text_norm))
    if mode == "explizit":
        covered = bool(hits)
    else:
        covered = bool(terms) and len(hits) >= math.ceil(len(terms) / 2)
    return {"anforderung": requirement, "abgedeckt": covered,
            "modus": mode, "terme": sorted(terms), "treffer": hits}


# --------------------------------------------------------------------------- #
# Markdown inputs
# --------------------------------------------------------------------------- #
def section(md, title, level=None):
    """Content below a heading up to the next heading of the same/higher level."""
    hashes = "#" * level if level else "#+"
    m = re.search(rf"^({hashes})\s*{re.escape(title)}[^\n]*$", md, re.MULTILINE | re.IGNORECASE)
    if not m:
        return ""
    depth = len(m.group(1))
    rest = md[m.end():]
    end = re.search(rf"^#{{1,{depth}}}\s", rest, re.MULTILINE)
    return rest[:end.start()] if end else rest


def bullet_list(block):
    items = []
    for line in block.splitlines():
        line = re.sub(r"^\s*(?:\d+\.|[-*])\s*", "", line).strip()
        if line and not line.startswith("#"):
            items.append(line)
    return items


def read_analysis(md):
    must = bullet_list(section(md, "Must-haves"))
    keywords = []
    for item in bullet_list(section(md, "Keywords")):
        keywords.extend(k.strip() for k in re.split(r",|;|\s/\s", item) if k.strip())
    return must, keywords


def read_backed_keywords(matching_md):
    m = re.search(r"Abgedeckte Keywords:\s*(.*)", matching_md, re.IGNORECASE)
    if not m:
        return []
    return [k.strip() for k in re.split(r"[,;]", m.group(1)) if k.strip() and k.strip() != "..."]


def draft_text(md):
    """Only the text that will later appear in the documents."""
    md = re.sub(r"\A---\n.*?\n---\n", "", md, flags=re.DOTALL)
    parts = [section(md, "Anschreiben", 2), section(md, "Lebenslauf", 2)]
    return "\n".join(parts)


# --------------------------------------------------------------------------- #
# Measurement
# --------------------------------------------------------------------------- #
def measure(must_haves, keywords, text_norm):
    mh = [rate_must_have(a, keywords, text_norm) for a in must_haves]
    kw = [{"keyword": k, "gefunden": occurs(k, text_norm)} for k in keywords]
    mh_score = round(100 * sum(r["abgedeckt"] for r in mh) / len(mh)) if mh else 0
    kw_score = round(100 * sum(r["gefunden"] for r in kw) / len(kw)) if kw else 0
    total = round((2 * mh_score + kw_score) / 3)  # must-haves weigh double
    return {"ats_score_gemessen": total, "must_have_score": mh_score,
            "keyword_score": kw_score, "must_haves": mh, "keywords": kw}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def mode_draft(run):
    must, keywords = read_analysis(read(os.path.join(run, "01_analyse.md")))
    backed = read_backed_keywords(read(os.path.join(run, "02_abgleich.md")))
    draft_path = os.path.join(run, "04_entwurf.md")
    text_norm = norm(draft_text(read(draft_path)))
    res = measure(must, keywords, text_norm)

    backed_norm = {norm(b) for b in backed}
    missing = [r["keyword"] for r in res["keywords"] if not r["gefunden"]]
    res["belegt_fehlend"] = [k for k in missing if norm(k) in backed_norm]
    res["unbelegt_fehlend"] = [k for k in missing if norm(k) not in backed_norm]
    with open(draft_path, "rb") as f:
        res["entwurf_sha256"] = hashlib.sha256(f.read()).hexdigest()

    with open(os.path.join(run, "05_keywords.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(f"Keyword-Messung Entwurf: {res['ats_score_gemessen']}/100 "
          f"(Must-haves {res['must_have_score']}%, Keywords {res['keyword_score']}%)")
    if res["belegt_fehlend"]:
        print("Belegt, aber im Entwurf fehlend: " + ", ".join(res["belegt_fehlend"]))
    if res["unbelegt_fehlend"]:
        print("Unbelegt fehlend (nur Info, nicht erfinden): " + ", ".join(res["unbelegt_fehlend"]))
    return 0


# --------------------------------------------------------------------------- #
# PDF extraction (the way an ATS parses)
# --------------------------------------------------------------------------- #
STANDARD_HEADINGS = ["berufserfahrung", "erfahrung", "ausbildung", "kenntnisse",
                     "skills", "qualifikationen", "kurzprofil", "profil"]
# Intended invisible salute in the page footer (render_pdf.py, CLAUDE.md):
# not content, not a parsing problem -> removed from the extract.
VULCAN_SALUTE = "\U0001F596 Live Long and Prosper"
RE_VULCAN = re.compile(r"^\s*(?:\U0001F596|V)?\s*Live Long and Prosper\s*$", re.MULTILINE)
RE_FINAL = re.compile(r"^(anschreiben|lebenslauf)_.+\.pdf$", re.IGNORECASE)
MIN_TEXT = 200  # characters; below that the PDF is practically empty for an ATS


def pdf_text(pdf_path):
    """Text in reading order like a simple ATS parser (pdftotext, otherwise pypdf)."""
    import shutil
    import subprocess

    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-enc", "UTF-8", pdf_path, "-"],
                           capture_output=True, text=True, errors="replace", timeout=60)
        if r.returncode == 0:
            return r.stdout
    from pypdf import PdfReader  # imported here: mode 'draft' does not need pypdf

    return "\n".join(p.extract_text() or "" for p in PdfReader(pdf_path).pages)


def extract(pdf_path):
    """(text, risk zone, warnings). A PDF has no separate table/text-box zone;
    the risk zone stays empty here."""
    name = os.path.basename(pdf_path)
    raw = pdf_text(pdf_path).replace("\f", "\n")
    text = RE_VULCAN.sub("", raw)
    text = "\n".join(z.rstrip() for z in text.splitlines() if z.strip())
    warnings = []
    if len(text) < MIN_TEXT:
        warnings.append(f"{name}: kaum extrahierbarer Text ({len(text)} Zeichen) - "
                        f"Bild-PDF oder Schrift ohne Unicode-Zuordnung? ATS liest nichts.")
    if "�" in text:
        warnings.append(f"{name}: unlesbare Zeichen im Extrakt (U+FFFD) - Schrift-/"
                        f"Kodierungsproblem.")
    return text, "", warnings


def mode_pdf(run, threshold):
    must, keywords = read_analysis(read(os.path.join(run, "01_analyse.md")))
    files = sorted(os.path.join(run, f) for f in os.listdir(run) if RE_FINAL.match(f))
    if not files:
        print(f"FEHLER: keine anschreiben_*.pdf / lebenslauf_*.pdf in {run}.", file=sys.stderr)
        return 1

    safe, risky, warnings = [], [], []
    for d in files:
        s, r, w = extract(d)
        safe.append(s)
        risky.append(r)
        warnings.extend(w)
    safe_norm = norm("\n".join(safe))
    risky_norm = norm("\n".join(risky))
    res = measure(must, keywords, safe_norm + "\n" + risky_norm)

    for r in res["must_haves"]:
        r["nur_in_risikozone"] = bool(r["treffer"]) and not any(
            occurs(t, safe_norm) for t in r["treffer"])
        if r["nur_in_risikozone"]:
            warnings.append(f"Must-have '{r['anforderung'][:60]}' nur in Risiko-Zone "
                            f"- fuer ATS evtl. verloren.")
    for r in res["keywords"]:
        r["nur_in_risikozone"] = r["gefunden"] and not occurs(r["keyword"], safe_norm)

    if not any(occurs(h, safe_norm) for h in STANDARD_HEADINGS):
        warnings.append("Keine Standard-Ueberschrift (Berufserfahrung/Ausbildung/Kenntnisse ...) "
                        "im Fliesstext - ATS erkennt die Abschnitte evtl. nicht.")
    if "@" not in "\n".join(safe):
        warnings.append("Keine E-Mail-Adresse im extrahierten Text - Kontaktdaten evtl. "
                        "nicht ATS-lesbar.")

    with open(os.path.join(run, "ats_extrakt.txt"), "w", encoding="utf-8") as f:
        f.write("=== ATS-SICHT: extrahierter Text (pdftotext) ===\n")
        f.write("\n".join(safe))
        f.write("\n\n=== RISIKO-ZONE ===\n")
        f.write("\n".join(x for x in risky if x) or "(keine)")

    above = res["ats_score_gemessen"] >= threshold
    res.update({"schwelle": threshold, "ueber_schwelle": above, "blockiert": False,
                "geprueft_dateien": [os.path.basename(d) for d in files],
                "parsing_warnungen": warnings})
    with open(os.path.join(run, "07_ats.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)

    print(f"ATS-Score (gemessen, PDF): {res['ats_score_gemessen']}/100 (Schwelle {threshold})")
    print(f"  Must-haves {res['must_have_score']}%, Keywords {res['keyword_score']}%")
    for w in warnings:
        print("  - " + w)
    if not above:
        print("WARNUNG: unter Schwelle. Blockiert NICHT - der Mensch entscheidet.")
    return 0 if above else 3


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["draft", "pdf"], required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--threshold", type=int, default=75)
    args = ap.parse_args(argv)
    if args.mode == "draft":
        return mode_draft(args.run)
    return mode_pdf(args.run, args.threshold)


if __name__ == "__main__":
    sys.exit(main())
