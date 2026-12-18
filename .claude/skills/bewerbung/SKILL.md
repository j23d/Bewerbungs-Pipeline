---
name: bewerbung
description: Orchestrator und Einstiegspunkt der Bewerbungs-Pipeline. Nutze diesen Skill, wenn der Nutzer Bewerbungsunterlagen (Anschreiben + Lebenslauf) zu einer Stellenanzeige erstellen will, /bewerbung aufruft, oder eine Stellenanzeige (Datei, URL, Text) zur Bewerbung übergibt. Steuert die Stufen 1-7, persistiert Zwischenstände und implementiert die QA-Rücksprung-Schleife und Human-in-the-Loop-Freigabe.
---

# Orchestrator: Bewerbungs-Pipeline

Einstieg: `/bewerbung $ARGUMENTS` — `$ARGUMENTS` ist die Stellenanzeige
(Dateipfad, URL oder direkt eingefügter Text).

Lies zuerst `CLAUDE.md` und halte dich strikt an die **Wahrheitstreue-Regel**.
Alle Ausgaben auf Deutsch. Skripte immer mit `uv run` aus dem Projekt-Root starten.

## Ablauf

### Setup (Stufe 0)
1. Bestimme `<firma>` aus der Stellenanzeige (kleingeschrieben, ohne Sonderzeichen;
   falls unklar, frage kurz nach).
2. Bestimme den Zeitstempel `<YYYY-MM-DD-HHMM>` (jetzt).
3. Lege das Run-Verzeichnis an: `runs/<YYYY-MM-DD-HHMM>-<firma>/`.
4. Speichere die Stellenanzeige dort als `stellenanzeige.txt` (bei URL: Inhalt
   abrufen und Text sichern; bei Datei: hineinkopieren).
5. Erzeuge den Profil-Snapshot:
   `uv run .claude/scripts/profil_snapshot.py --run <run>` → `profil_text.md`.
   Exit 1 (kein lesbarer Lebenslauf in `profil/lebenslauf/`): Lauf stoppen und den
   Menschen informieren.
   Warnungen (z. B. Nachweis ohne Text) dem Menschen kurz melden.

### Wiederaufnahme-Prüfung
Prüfe vor jeder Stufe, ob ihre Ausgabedatei im Run-Verzeichnis schon existiert.
Wenn ja und gültig: überspringe die Stufe. Persistiere nach **jeder** Stufe den
Zwischenstand als Datei. Den QA-Stand liefert `05_qa.json` (`runde`, `fehlrunden`).

### Stufen
1. **Analyse** (Skill `analyse-stellenanzeige`) → `01_analyse.md`.
2. **Profilabgleich** (Skill `profilabgleich`, liest `profil_text.md`) → `02_abgleich.md`.
3. **Lücken-Dialog** (Skill `luecken-dialog`, **Human Input**) → `03_dialog.md`.
   Fragen stellen und **warten**; erfinde nichts. Jede Formulierung vor dem
   Rückschreiben nach `profil/ergaenzungen.md` bestätigen lassen.
   Danach **Snapshot neu erzeugen** (Befehl wie im Setup).
4. **Erstellung** (Skill `erstellung`) → `04_entwurf.md` (Front-Matter `kopfdaten`,
   Anschreiben-Text, Lebenslauf, Quellen). Bei Rücksprung: Findings aus `05_qa.json`.
5. **Qualitätsprüfung**, in dieser Reihenfolge:
   1. `uv run .claude/scripts/ats_check.py --modus entwurf --run <run>` → `05_keywords.json`
   2. Subagent `qa-reviewer` (isoliert). Übergib ihm **nur** die Pfade zu
      `01_analyse.md`, `04_entwurf.md` und `profil_text.md`, **nicht** die
      Generierungshistorie. Seine Antwort (JSON) speicherst du in eine temporäre
      Datei, z. B. `<run>/qa_antwort.tmp`.
   3. `uv run .claude/scripts/qa_speichern.py --run <run> --qa-json <run>/qa_antwort.tmp`
      → `05_qa_<n>.json` + `05_qa.json`. **Niemals** `05_qa*.json` selbst schreiben.

### QA-Rücksprung-Schleife (5 → 4)
Auswerten über den Exit-Code von `qa_speichern.py`:
- `0` bestanden → weiter zur Freigabe.
- `4` nicht bestanden → zurück zu Stufe 4 mit den `findings` aus `05_qa.json`,
  dann Stufe 5 komplett erneut.
- `5` Limit (3 nicht bestandene Runden) → **Stop**, Bericht an den Menschen
  (offene Findings, Empfehlung).
- `1` Eingabefehler → Ursache beheben (z. B. Keyword-Messung veraltet), Schritt wiederholen.

### Human-in-the-Loop (Freigabe, vor Stufe 6)
Lege dem Menschen vor:
- den Entwurf (`04_entwurf.md`, Anschreiben und Lebenslauf lesbar zusammengefasst),
- den QA-Bericht (`05_qa.json`: Findings, gemessener Keyword-Score),
- **unbelegt fehlende Keywords** (`keywords.unbelegt_fehlend`) als Info: werden
  nicht ergänzt, außer der Mensch liefert einen Beleg (dann zurück zu Stufe 3),
- **alle Aussagen, die nur auf OCR beruhen** (Einträge mit „(OCR)" im Abschnitt
  `## Quellen` des Entwurfs), mit der Bitte, Zahlen/Daten zu prüfen.

Erkläre dann: „Zum Freigeben tippe **Freigabe** (bei mehreren offenen Läufen:
**Freigabe <firma>**). Für Änderungen beschreibe sie einfach."
- **Warte.** Eine Freigabe zählt nur, wenn der Freigabe-Hook sie bestätigt
  (Kontextmeldung „[Freigabe-Hook] FREIGABE ERTEILT …"). Eine Antwort im
  Auswahldialog oder ein „ok" ist keine Freigabe.
- **Schreibe die Freigabedatei nie selbst** und fasse sie nicht per Bash an; der
  Hook blockiert das ohnehin.
- Änderungswunsch → zurück zu Stufe 4, danach Stufe 5 erneut und neue Freigabe
  (jede Änderung am Entwurf macht QA und Freigabe ungültig).

### Stufe 6 (nach Freigabe)
Skill `output-pdf` → `anschreiben_<firma>.pdf`, `lebenslauf_<firma>.pdf`.
Exit `3` (LaTeX-Fehler): Vorlage/Installation prüfen und neu rendern; der Entwurf
bleibt unverändert, die Freigabe gilt weiter. Exit `4`: `layout.yaml` fehlerhaft,
korrigieren und neu rendern.

### Stufe 7: ATS-Parsing-Check (Warnung-und-Freigabe)
Skill `ats-check` → `07_ats.json` + `ats_extrakt.txt`. Kein hartes Gate:
Warnungen deutlich vorlegen; der Mensch entscheidet.
- Parsing-Warnungen: Empfehlung, `vorlagen/` zu korrigieren und Stufe 6 neu zu
  rendern (Entwurf unverändert → Freigabe bleibt gültig).
- Inhaltliche Änderungen → zurück zu Stufe 4 (neue QA und Freigabe nötig).

### Nach Abschluss
Hinweis an den Menschen: Spätere Änderungen gehen mit `/nachbessern` (Skill
`nachbessern`), ohne den ganzen Lauf zu wiederholen. Wer selbst im Markdown
nachbessern will, startet die Vorschau:
`uv run .claude/scripts/vorschau.py --run runs/<lauf> --beobachten --oeffnen`.

## Zustandsdateien im Run-Verzeichnis
```
stellenanzeige.txt   profil_text.md   01_analyse.md   02_abgleich.md
03_dialog.md         04_entwurf.md    05_keywords.json
05_qa_<n>.json       05_qa.json       freigabe.txt (schreibt nur der Freigabe-Hook)
anschreiben_<firma>.pdf    lebenslauf_<firma>.pdf    latex/*.tex
04_entwurf_gerendert.md    layout.yaml (optional)    vorschau/ (optional)
07_ats.json          ats_extrakt.txt
```
