---
name: output-pdf
description: Stufe 6 der Bewerbungs-Pipeline. Rendert den freigegebenen 04_entwurf.md (Kopfdaten + Inhalte) über die LaTeX-Vorlagen aus ./vorlagen/ in PDF und schreibt die finalen Dateien (anschreiben_<firma>.pdf, lebenslauf_<firma>.pdf) ins Run-Verzeichnis. Nutze diesen Skill erst nach bestandener QA und Freigabe durch den Menschen.
---

# Stufe 6: Output PDF (LaTeX)

**Vorbedingung:** `05_qa.json` → `bestanden: true` für den aktuellen Entwurf **und**
gültige Freigabe des Menschen (vom Freigabe-Hook geschrieben). Doppelt erzwungen:
durch den Hook `quality_gate.py` und durch `render_pdf.py` selbst (Exit 2).

Inputs:
- `04_entwurf.md` (Front-Matter `kopfdaten` + Abschnitte, siehe Skill `erstellung`)
- Vorlagen: `vorlagen/anschreiben.tex.j2` (Brief), `vorlagen/lebenslauf.tex.j2`
  (moderncv classic/blue); Jinja2 mit LaTeX-Begrenzern, Erklärung im Dateikopf
- optional das Foto aus `kopfdaten.foto` (nur aus `profil/Bilder/`, `.jpg`/`.jpeg`/`.png`;
  rechts oben im Lebenslauf)
- optional eine Unterschrift `profil/Bilder/Unterschrift.(png|jpg)` (unter dem Gruß)
- optional `layout.yaml` im Lauf (Layout-Schalter, siehe Skill `nachbessern`)

Outputs (im Run-Verzeichnis):
- `anschreiben_<firma>.pdf`
- `lebenslauf_<firma>.pdf`
- `latex/anschreiben_<firma>.tex`, `latex/lebenslauf_<firma>.tex` (erzeugte Quellen)
- `04_entwurf_gerendert.md` (Kopie des gerenderten Entwurfs, Vergleichsbasis)

## Ausführung
Pfade **ausgeschrieben** übergeben (keine Shell-Variablen): Der Gate-Hook liest
`--entwurf`/`--out` aus dem Befehl.
```bash
uv run .claude/scripts/render_pdf.py \
  --entwurf runs/<lauf>/04_entwurf.md --firma <firma> --out runs/<lauf>
```
Das Skript übernimmt alle Werte aus dem Entwurf, escaped sie für LaTeX und
kompiliert mit LuaLaTeX. Es ändert die Vorlagen nicht und erfindet nichts.

## Exit-Codes
- `0`: beide PDFs erstellt.
- `1`: Entwurf unvollständig (Kopfdaten/Abschnitt fehlt, Platzhalter in eckigen
  Klammern, ungültiger Slug, Foto fehlt oder liegt außerhalb von `profil/Bilder/`).
  **Nicht** am Entwurf vorbei reparieren: zurück zu Stufe 4, dann neue QA und neue
  Freigabe.
- `2`: Gate verweigert (QA oder Freigabe fehlt/passt nicht zum Entwurf). Zurück zur
  Freigabe bzw. QA. Freigabe niemals selbst erzeugen.
- `3`: LaTeX-Fehler (Log-Auszug auf stderr). Meist Vorlage oder Installation
  (`lualatex`, `moderncv`): Vorlage korrigieren und neu rendern; der Entwurf bleibt
  unverändert, die Freigabe gilt weiter.
- `4`: `layout.yaml` fehlerhaft (unbekannter Schalter, Wert außerhalb des Bereichs,
  Seitenumbruch passt auf keinen oder mehrere Einträge). Datei korrigieren, neu
  rendern; die Freigabe gilt weiter.

## Abschluss
Melde dem Menschen die Pfade der erzeugten PDFs mit dem Hinweis, sie final zu
prüfen. Danach Stufe 7 (Skill `ats-check`).

Vorlagen ATS-freundlich halten: Standard-Überschriften („Kurzprofil",
„Berufserfahrung", „Ausbildung", „Kenntnisse"), Kontaktdaten als Text (keine
Icon-Glyphen), echte Textschriften (kein Text als Bild).
