# -*- coding: utf-8 -*-
"""Stage 6: Renders 04_entwurf.md into PDF via LaTeX templates.

Checks the gate itself BEFORE rendering (gate_lib): QA passed for exactly
this draft and a valid approval by the human. Independent of the hook.

Templates (Jinja2 with LaTeX-friendly delimiters, see the file headers):
  vorlagen/anschreiben.tex.j2   letter (article, layout after the user's own sample)
  vorlagen/lebenslauf.tex.j2    CV (moderncv classic/blue)

Flow: build contexts from the draft (all values LaTeX-escaped) ->
write <run>/latex/<kind>_<company>.tex -> compile with LuaLaTeX ->
<run>/<kind>_<company>.pdf. The .tex files stay in <run>/latex/.

Expected format of 04_entwurf.md (keys and headings are German on purpose:
the human edits this file):

  ---
  kopfdaten:
    absender_name: ...
    absender_kontakt: |
      Street, ZIP City
      Phone, e-mail[, homepage]
    firma_name: ...            # real company name, not the slug
    firma_adresse: |
      ...
    ansprechpartner: ...       # optional; only if named in the job ad
    ort: ...
    datum: ...
    betreff: ...
    anrede: ...
    gruss: ...
    foto: profil/Bilder/foto.jpg   # optional; only from profil/Bilder/
    anlagen:                       # optional; list for the enclosures block
      - Lebenslauf
  ---
  # Entwurf
  ## Anschreiben
  (letter body only; paragraphs separated by a blank line)
  ## Lebenslauf
  ### Kurzprofil
  ### Berufserfahrung   (- Period Company: Role; indented follow-up lines = bullet points)
  ### Ausbildung        (- Period Institution: Degree; as above)
  ### Skills            (one "Category: values" or free text per line)
  ## Quellen            (not rendered)

Signature: if profil/Bilder/ holds a file "Unterschrift.(png|jpg|jpeg)", it is
placed below the closing (no evidence, just an image).

Layout (optional): <run>/layout.yaml with a few switches (font size, spacing,
margins, photo height, page breaks), see LAYOUT_SWITCHES. Contains no printed
text, hence not subject to QA/approval. Unknown keys or values abort (exit 4)
so typos are not silently ignored.

After a successful render a copy of the draft is kept as
04_entwurf_gerendert.md in the run (baseline for touch-ups).

Exit: 0 = both PDFs created, 1 = draft incomplete/invalid,
2 = gate refused, 3 = LaTeX error (log excerpt on stderr),
4 = layout.yaml invalid.

Usage:
  uv run .claude/scripts/render_pdf.py --draft runs/<run>/04_entwurf.md \
      --company <company-slug> --out runs/<run>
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
import photos  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEMPLATES = os.path.join(ROOT, "vorlagen")
TPL_LETTER = "anschreiben.tex.j2"
TPL_CV = "lebenslauf.tex.j2"
PROFILE = os.path.join(ROOT, "profil")
LATEX = "lualatex"
LATEX_TIMEOUT = 180

# Deliberate exception to the ban on hidden text, explicitly wanted by the human
# (CLAUDE.md): a greeting among IT people, no keyword, no factual claim. White,
# 1 pt, at the foot of every page. The emoji glyph is missing from the text
# fonts; via ActualText the text extraction (pdftotext) still yields "\U0001F596".
VULCAN_SALUTE = "\U0001F596 Live Long and Prosper"
VULCAN_LATEX = (
    r"\AddToHook{shipout/foreground}{\put(0.5\paperwidth,-\dimexpr\paperheight-6mm\relax)"
    r"{\makebox[0pt]{\color{white}\fontsize{1pt}{1pt}\selectfont"
    r"\BeginAccSupp{method=hex,ActualText=FEFFD83DDD96}V\EndAccSupp{} Live Long and Prosper}}}"
)

# Visible watermark for preview PDFs (preview.py); never in final documents.
PREVIEW_LATEX = (
    r"\AddToHook{shipout/background}{\put(0.5\paperwidth,-0.55\paperheight)"
    r"{\makebox[0pt]{\rotatebox{45}{\color{black!12}\fontsize{80pt}{80pt}\selectfont"
    r"\bfseries ENTWURF}}}}"
)

LAYOUT = "layout.yaml"
RENDERED_DRAFT = "04_entwurf_gerendert.md"
# Allowed switches (German names: the human edits layout.yaml):
# name -> (default, allowed values or (min, max)).
LAYOUT_SWITCHES = {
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
LETTER_PARSKIP = {"eng": "0.3em", "normal": "0.6em", "weit": "0.9em"}
LETTER_MARGINS = {"eng": "top=1cm,bottom=1cm,left=2cm,right=1.5cm",
                  "normal": "top=1.5cm,bottom=1.5cm,left=2.5cm,right=2cm",
                  "weit": "top=2cm,bottom=2cm,left=2.5cm,right=2.5cm"}
CV_SCALE = {"eng": "0.85", "normal": "0.8", "weit": "0.75"}
CV_ENTRY_SPACING = {"eng": "0em", "normal": ".25em", "weit": ".6em"}
CV_SECTIONS = ["Kurzprofil", "Berufserfahrung", "Ausbildung", "Kenntnisse"]

REQUIRED_HEADER = ["absender_name", "absender_kontakt", "firma_name", "firma_adresse",
                   "ort", "datum", "betreff", "anrede", "gruss"]
RE_PLACEHOLDER = re.compile(r"\[[^\]\n]{1,80}\]")
RE_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RE_PERIOD = re.compile(
    r"^(?P<period>(?:seit|ab|bis)?\s*(?:\d{1,2}[./])?\d{4}"
    r"(?:\s*[–—-]\s*(?:(?:\d{1,2}[./])?\d{4}|heute|jetzt|laufend))?)\s+(?P<rest>\S.*)$",
    re.IGNORECASE)
RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RE_WEB = re.compile(r"^(?:https?://|www\.)\S+$", re.IGNORECASE)
RE_PHONE = re.compile(r"^\+?[\d][\d\s/().-]{5,}$")

TEX_CHARS = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
             "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
             "^": r"\textasciicircum{}"}
RE_TEX_CHARS = re.compile(r"[\\&%$#_{}~^]")


class DraftError(Exception):
    pass


class LatexError(Exception):
    pass


class LayoutError(Exception):
    pass


# --------------------------------------------------------------------------- #
# Reading the draft
# --------------------------------------------------------------------------- #
def split_front_matter(md):
    m = re.match(r"\A---\n(.*?)\n---\n", md, re.DOTALL)
    if not m:
        raise DraftError("YAML-Front-Matter mit 'kopfdaten:' fehlt am Anfang von 04_entwurf.md.")
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:
        raise DraftError(f"Front-Matter ist kein gueltiges YAML: {e}") from e
    return meta, md[m.end():]


def section(md, title, level):
    m = re.search(rf"^{'#' * level}\s*{re.escape(title)}\s*$", md, re.MULTILINE | re.IGNORECASE)
    if not m:
        return None
    rest = md[m.end():]
    end = re.search(rf"^#{{1,{level}}}\s", rest, re.MULTILINE)
    return (rest[:end.start()] if end else rest).strip()


def paragraphs(text):
    """Blank lines separate paragraphs; single line breaks become spaces."""
    return [" ".join(z.strip() for z in b.splitlines() if z.strip())
            for b in re.split(r"\n\s*\n", text) if b.strip()]


def entries(text):
    """'- ' starts an entry; indented follow-up lines are appended."""
    result = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if re.match(r"^\s*[-*]\s+", line) and not line.startswith((" " * 2, "\t")):
            result.append(re.sub(r"^\s*[-*]\s+", "", line).strip())
        elif result:
            result[-1] += "\n" + line.strip().lstrip("-* ").strip()
        else:
            result.append(line.strip())
    return result


def split_entry(entry):
    """'Period Org: Title' + follow-up lines -> dict(period, org, title, bullets)."""
    head, *bullets = entry.split("\n")
    period, rest = "", head.strip()
    m = RE_PERIOD.match(rest)
    if m:
        period, rest = m.group("period").strip(), m.group("rest").strip()
    if ": " in rest:
        org, title = (t.strip() for t in rest.split(": ", 1))
    else:
        org, title = "", rest
    return {"period": period, "org": org, "title": title, "bullets": [p for p in bullets if p.strip()]}


def split_skills(text):
    """One 'Category: values' (short category) or free text per line."""
    result = []
    for line in (z.strip() for z in text.splitlines()):
        if not line:
            continue
        line = re.sub(r"^[-*]\s+", "", line)
        label, sep, value = line.partition(": ")
        if sep and 0 < len(label) <= 40:
            result.append({"label": label.strip(), "text": value.strip()})
        else:
            result.append({"label": "", "text": line})
    return result


def split_contact(contact):
    """Contact block -> address (2 parts), phone, e-mail, homepage."""
    address, phone, email, web = [], [], [], []
    for line in contact.splitlines():
        for part in (t.strip() for t in line.split(",")):
            if not part:
                continue
            if RE_EMAIL.match(part):
                email.append(part)
            elif RE_WEB.match(part):
                web.append(part)
            elif RE_PHONE.match(part):
                phone.append(part)
            else:
                address.append(part)
    pair = [address[0], ", ".join(address[1:])] if address else []
    return {"address": pair, "phone": phone, "email": email, "homepage": web}


def text_value(v):
    return str(v).strip() if v is not None else ""


def build_contexts(md, profile_dir=PROFILE):
    """Raw (unescaped) values for the letter and the CV."""
    meta, body = split_front_matter(md)
    header = meta.get("kopfdaten")
    if not isinstance(header, dict):
        raise DraftError("Front-Matter enthaelt keinen Block 'kopfdaten:'.")
    missing = [k for k in REQUIRED_HEADER if not text_value(header.get(k))]
    if missing:
        raise DraftError("Kopfdaten fehlen oder sind leer: " + ", ".join(missing))
    h = {key: text_value(header.get(key)) for key in REQUIRED_HEADER + ["ansprechpartner"]}
    attachments = header.get("anlagen") or []
    if not isinstance(attachments, list):
        raise DraftError("Kopfdaten 'anlagen' muss eine Liste sein.")

    letter = section(body, "Anschreiben", 2)
    cv = section(body, "Lebenslauf", 2) or ""
    parts = {
        "Anschreiben": letter,
        "Kurzprofil": section(cv, "Kurzprofil", 3),
        "Berufserfahrung": section(cv, "Berufserfahrung", 3),
        "Ausbildung": section(cv, "Ausbildung", 3),
        "Skills": section(cv, "Skills", 3),
    }
    empty = [n for n, v in parts.items() if not v]
    if empty:
        raise DraftError("Abschnitte fehlen oder sind leer: " + ", ".join(empty))

    recipient = [h["firma_name"]]
    if h["ansprechpartner"]:
        recipient.append(h["ansprechpartner"])
    recipient += [z.strip() for z in h["firma_adresse"].splitlines() if z.strip()]
    contact_lines = [z.strip() for z in h["absender_kontakt"].splitlines() if z.strip()]
    name_parts = h["absender_name"].split()

    ctx_letter = {
        "sender_name": h["absender_name"],
        "sender_contact": contact_lines,
        "return_line": ", ".join([h["absender_name"]] + contact_lines[:1]),
        "recipient": recipient,
        "place": h["ort"],
        "date": h["datum"],
        "subject": h["betreff"],
        "salutation": h["anrede"],
        "letter_text": paragraphs(parts["Anschreiben"]),
        "closing": h["gruss"],
        "attachments": [text_value(a) for a in attachments if text_value(a)],
    }
    ctx_cv = {
        "first_name": " ".join(name_parts[:-1]),
        "last_name": name_parts[-1],
        **split_contact(h["absender_kontakt"]),
        "summary": paragraphs(parts["Kurzprofil"]),
        "experience": [split_entry(e) for e in entries(parts["Berufserfahrung"])],
        "education": [split_entry(e) for e in entries(parts["Ausbildung"])],
        "skills": split_skills(parts["Skills"]),
    }
    check_placeholders(ctx_letter, ctx_cv)
    photo = text_value(header.get("foto"))
    if photo:
        try:
            ctx_cv["photo_path"] = photos.check_photo(photo, ROOT, profile_dir)
        except ValueError as e:
            raise DraftError(str(e)) from e
    signature = photos.signature_file(profile_dir)
    if signature:
        ctx_letter["signature_path"] = signature
    return ctx_letter, ctx_cv


def _texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _texts(v)
    elif isinstance(value, list):
        for v in value:
            yield from _texts(v)


def check_placeholders(*contexts):
    hits = []
    for ctx in contexts:
        for field, value in ctx.items():
            hits.extend(f"{field}: {m}" for t in _texts(value) for m in RE_PLACEHOLDER.findall(t))
    if hits:
        raise DraftError("Platzhalter im Entwurf gefunden (echte Werte eintragen): "
                         + "; ".join(hits))


# --------------------------------------------------------------------------- #
# Layout (layout.yaml)
# --------------------------------------------------------------------------- #
def default_layout():
    return {kind: {k: (list(v[0]) if isinstance(v[0], list) else v[0])
                   for k, v in switches.items()}
            for kind, switches in LAYOUT_SWITCHES.items()}


def load_layout(run_dir):
    """Reads <run>/layout.yaml (optional) and validates every switch.
    Returns {"anschreiben": {...}, "lebenslauf": {...}} with defaults."""
    result = default_layout()
    path = os.path.join(run_dir, LAYOUT)
    if not os.path.isfile(path):
        return result
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise LayoutError(f"{LAYOUT} ist kein gueltiges YAML: {e}") from e
    if not isinstance(data, dict):
        raise LayoutError(f"{LAYOUT}: erwartet 'anschreiben:' und/oder 'lebenslauf:'.")
    errors = []
    for kind, values in data.items():
        if kind not in LAYOUT_SWITCHES:
            errors.append(f"unbekannter Bereich '{kind}' (erlaubt: anschreiben, lebenslauf)")
            continue
        if values is None:
            continue
        if not isinstance(values, dict):
            errors.append(f"'{kind}' muss Schalter enthalten")
            continue
        for name, value in values.items():
            if name not in LAYOUT_SWITCHES[kind]:
                errors.append(f"{kind}.{name}: unbekannter Schalter (erlaubt: "
                              + ", ".join(LAYOUT_SWITCHES[kind]) + ")")
                continue
            _, allowed = LAYOUT_SWITCHES[kind][name]
            if name == "seitenumbruch_vor":
                items = [value] if isinstance(value, str) else value
                if not isinstance(items, list) or not all(isinstance(x, str) and x.strip() for x in items):
                    errors.append(f"{kind}.{name}: Liste von Abschnitts- oder Eintragsnamen erwartet")
                    continue
                value = [x.strip() for x in items]
            elif isinstance(allowed, tuple):
                if isinstance(value, bool) or not isinstance(value, (int, float)) \
                        or not allowed[0] <= value <= allowed[1]:
                    errors.append(f"{kind}.{name}: Zahl zwischen {allowed[0]} und {allowed[1]} erwartet")
                    continue
            elif value not in allowed:
                errors.append(f"{kind}.{name}: '{value}' nicht erlaubt (erlaubt: "
                              + ", ".join(str(x) for x in allowed) + ")")
                continue
            result[kind][name] = value
    if errors:
        raise LayoutError(f"{LAYOUT}: " + "; ".join(errors))
    return result


def matches_entry(query, e):
    q = query.casefold()
    return q in e["org"].casefold() or q in e["title"].casefold()


def page_breaks(ctx_cv, wishes):
    """Maps every wish to a section or an entry.
    Returns (sections, {(list, index)}); unknown -> LayoutError."""
    sections, entry_set, problems = set(), set(), []
    for w in wishes:
        hit = [s for s in CV_SECTIONS if s.casefold() == w.casefold()]
        if hit:
            sections.add(hit[0])
            continue
        found = [(lst, i) for lst in ("experience", "education")
                 for i, e in enumerate(ctx_cv[lst]) if matches_entry(w, e)]
        if len(found) == 1:
            entry_set.add(found[0])
        elif found:
            problems.append(f"'{w}' passt auf {len(found)} Eintraege, bitte genauer")
        else:
            problems.append(f"'{w}' passt auf keinen Abschnitt und keinen Eintrag")
    if problems:
        raise LayoutError(f"{LAYOUT} lebenslauf.seitenumbruch_vor: " + "; ".join(problems))
    return sections, entry_set


# --------------------------------------------------------------------------- #
# Generating and compiling LaTeX
# --------------------------------------------------------------------------- #
def tex(s):
    """Make text LaTeX-safe (escape special characters)."""
    return RE_TEX_CHARS.sub(lambda m: TEX_CHARS[m.group()], s)


def escape_deep(value):
    if isinstance(value, str):
        return tex(value)
    if isinstance(value, dict):
        return {k: escape_deep(v) for k, v in value.items()}
    if isinstance(value, list):
        return [escape_deep(v) for v in value]
    return value


def jinja_env():
    import jinja2

    return jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES),
        block_start_string="((*", block_end_string="*))",
        variable_start_string="(((", variable_end_string=")))",
        comment_start_string="((=", comment_end_string="=))",
        trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True,
        undefined=jinja2.StrictUndefined, autoescape=False)


def copy_image(source, build_dir, name):
    if not source:
        return ""
    target = name + os.path.splitext(source)[1].lower()
    shutil.copyfile(source, os.path.join(build_dir, target))
    return target


def tex_sources(ctx_letter, ctx_cv, build_dir, layout=None, preview=False):
    """Produces both LaTeX sources (images are copied to build_dir)."""
    layout = layout or default_layout()
    ll, lc = layout["anschreiben"], layout["lebenslauf"]
    break_sections, break_entries = page_breaks(ctx_cv, lc["seitenumbruch_vor"])
    env = jinja_env()
    letter = escape_deep({k: v for k, v in ctx_letter.items() if k != "signature_path"})
    letter["sender_contact"] = r"\newline ".join(letter["sender_contact"])
    letter["recipient"] = r"\newline ".join(letter["recipient"])
    letter["letter_text"] = "\n\n".join(letter["letter_text"])
    letter["signature"] = copy_image(ctx_letter.get("signature_path"), build_dir, "signature")
    letter["vulcan_salute"] = VULCAN_LATEX
    letter["preview"] = PREVIEW_LATEX if preview else ""
    letter["layout"] = {"font_size": ll["schriftgroesse"],
                        "parskip": LETTER_PARSKIP[ll["absatzabstand"]],
                        "margins": LETTER_MARGINS[ll["raender"]]}

    cv = escape_deep({k: v for k, v in ctx_cv.items() if k != "photo_path"})
    cv["extra_info"] = ""
    cv["photo"] = copy_image(ctx_cv.get("photo_path"), build_dir, "photo")
    cv["vulcan_salute"] = VULCAN_LATEX
    cv["preview"] = PREVIEW_LATEX if preview else ""
    for lst in ("experience", "education"):
        for i, e in enumerate(cv[lst]):
            e["page_break"] = (lst, i) in break_entries
    cv["layout"] = {"font_size": lc["schriftgroesse"],
                    "scale": CV_SCALE[lc["raender"]],
                    "entry_spacing": CV_ENTRY_SPACING[lc["eintragsabstand"]],
                    "photo_height": f"{lc['foto_hoehe_cm']}cm",
                    "break_before": sorted(break_sections)}
    return env.get_template(TPL_LETTER).render(**letter), env.get_template(TPL_CV).render(**cv)


def compile_tex(tex_path):
    """Runs LuaLaTeX in the directory of the .tex file; returns the PDF path."""
    if not shutil.which(LATEX):
        raise LatexError(f"{LATEX} nicht gefunden (TeX Live mit LuaLaTeX und moderncv installieren).")
    build_dir, filename = os.path.split(tex_path)
    try:
        r = subprocess.run([LATEX, "-interaction=nonstopmode", "-halt-on-error", filename],
                           cwd=build_dir, capture_output=True, text=True,
                           errors="replace", timeout=LATEX_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise LatexError(f"{filename}: {LATEX} nach {LATEX_TIMEOUT} s abgebrochen.") from e
    pdf = os.path.splitext(tex_path)[0] + ".pdf"
    if r.returncode != 0 or not os.path.isfile(pdf):
        log = os.path.splitext(tex_path)[0] + ".log"
        excerpt = ""
        if os.path.isfile(log):
            with open(log, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
            hits = [i for i, z in enumerate(lines) if z.startswith("!")]
            start = hits[0] if hits else max(0, len(lines) - 15)
            excerpt = "\n".join(lines[start:start + 12])
        raise LatexError(f"{filename}: LaTeX-Fehler (Exit {r.returncode}).\n{excerpt}")
    return pdf


def clean_up(build_dir):
    for name in os.listdir(build_dir):
        if os.path.splitext(name)[1] in (".aux", ".log", ".out", ".pdf"):
            os.remove(os.path.join(build_dir, name))


def render(ctx_letter, ctx_cv, company, out, layout=None, preview=False):
    """Final: <out>/<kind>_<company>.pdf (sources in <out>/latex/).
    Preview: <out>/<kind>.pdf with watermark (sources in <out>/latex/);
    out is the preview directory then."""
    build_dir = os.path.join(out, "latex")
    os.makedirs(build_dir, exist_ok=True)
    src_letter, src_cv = tex_sources(ctx_letter, ctx_cv, build_dir, layout, preview)
    paths = []
    for source, prefix in ((src_letter, "anschreiben"), (src_cv, "lebenslauf")):
        name = prefix if preview else f"{prefix}_{company}"
        tex_path = os.path.join(build_dir, f"{name}.tex")
        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(source)
        pdf = compile_tex(tex_path)
        target = os.path.join(out, f"{name}.pdf")
        shutil.move(pdf, target)
        paths.append(target)
    clean_up(build_dir)
    return paths


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--draft", required=True)
    p.add_argument("--company", required=True, help="slug, e.g. acme-gmbh")
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)

    if not RE_SLUG.match(args.company):
        print(f"FEHLER: --company '{args.company}' ist kein gueltiger Slug (klein, ohne "
              f"Leer-/Sonderzeichen).", file=sys.stderr)
        return 1
    run_dir = os.path.dirname(os.path.abspath(args.draft))
    if os.path.abspath(args.out) != run_dir:
        print("FEHLER: --out muss das Run-Verzeichnis des Entwurfs sein.", file=sys.stderr)
        return 1

    gate = gate_lib.check_gate(run_dir)
    if gate:
        print("QUALITY-GATE BLOCKIERT: " + " | ".join(gate), file=sys.stderr)
        return 2

    with open(args.draft, encoding="utf-8") as f:
        md = f.read()
    try:
        ctx_letter, ctx_cv = build_contexts(md)
    except DraftError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1

    try:
        layout = load_layout(run_dir)
        paths = render(ctx_letter, ctx_cv, args.company, run_dir, layout)
    except LayoutError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 4
    except LatexError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 3
    with open(os.path.join(run_dir, RENDERED_DRAFT), "w", encoding="utf-8") as f:
        f.write(md)
    print("Erstellt:\n  " + "\n  ".join(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
