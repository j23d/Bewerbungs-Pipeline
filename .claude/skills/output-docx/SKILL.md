---
name: output-docx
description: Stufe 6 der Bewerbungs-Pipeline. Rendert den freigegebenen 04_entwurf.md (Kopfdaten + Inhalte) in die DOCX-Vorlagen aus ./vorlagen/ und schreibt die finalen Dateien (anschreiben_<firma>.docx, lebenslauf_<firma>.docx) ins Run-Verzeichnis. Nutze diesen Skill erst nach bestandener QA und Freigabe durch den Menschen.
---

# Stufe 6: Output DOCX

**Vorbedingung:** `05_qa.json` → `bestanden: true` für den aktuellen Entwurf **und**
gültige Freigabe des Menschen (vom Freigabe-Hook geschrieben). Doppelt erzwungen:
durch den Hook `quality_gate.py` und durch `render_docx.py` selbst (Exit 2).

Inputs:
- `04_entwurf.md` (Front-Matter `kopfdaten` + Abschnitte, siehe Skill `erstellung`)
- Vorlagen: `vorlagen/anschreiben.dotx`, `vorlagen/lebenslauf.dotx`
- optional das Foto aus `kopfdaten.foto` (nur aus `profil/Bilder/`, `.jpg`/`.jpeg`/`.png`;
  rechtsbündig oben im Lebenslauf, 3,5 cm breit)

Outputs (im Run-Verzeichnis):
- `anschreiben_<firma>.docx`
- `lebenslauf_<firma>.docx`

## Ausführung
```bash
uv run .claude/scripts/render_docx.py \
  --entwurf "<run>/04_entwurf.md" --firma "<firma>" --out "<run>"
```
Das Skript übernimmt alle Werte aus dem Entwurf. Es ändert die Vorlagen nicht und
erfindet nichts.

## Exit-Codes
- `0`: beide Dateien erstellt.
- `1`: Entwurf unvollständig (Kopfdaten/Abschnitt fehlt, Platzhalter in eckigen
  Klammern, ungültiger Slug, Foto fehlt oder liegt außerhalb von `profil/Bilder/`). **Nicht** am Entwurf vorbei reparieren: zurück zu
  Stufe 4, dann neue QA und neue Freigabe.
- `2`: Gate verweigert (QA oder Freigabe fehlt/passt nicht zum Entwurf). Zurück zur
  Freigabe bzw. QA. Freigabe niemals selbst erzeugen.

## Abschluss
Melde dem Menschen die Pfade der erzeugten Dateien mit dem Hinweis, sie in
Word/LibreOffice final zu prüfen. Danach Stufe 7 (Skill `ats-check`).

Vorlagen ATS-freundlich halten: einspaltig, Standard-Überschriften
(„Berufserfahrung", „Ausbildung", „Kenntnisse"), Kontaktdaten im Fließtext,
keine kritischen Inhalte in Tabellen/Kopfzeilen/Textboxen.
