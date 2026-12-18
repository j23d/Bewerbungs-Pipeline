---
name: nachbessern
description: Nachträgliche Änderungen an einem fertigen Lauf der Bewerbungs-Pipeline, ohne die Stufen 1–4 neu zu durchlaufen. Layout-Wünsche (Schriftgröße, Abstände, Ränder, Foto, Seitenumbruch) über layout.yaml ohne neue Freigabe; Text-Änderungen gezielt in 04_entwurf.md, danach nur QA, Freigabe und neues Rendern. Nutze diesen Skill bei /nachbessern oder wenn der Mensch an fertigen Bewerbungsunterlagen etwas ändern will.
---

# Nachbessern (Kurzweg nach Stufe 6/7)

Einstieg: `/nachbessern [<lauf>] [Änderungswunsch]`. Ohne Lauf: der neueste Lauf in
`runs/` mit `04_entwurf.md`; bei mehreren infrage kommenden kurz nachfragen.

Die **Wahrheitstreue-Regel** aus `CLAUDE.md` gilt unverändert. Sprache: Deutsch.

## 1. Änderung einordnen
Jeder Wunsch ist entweder **Layout** oder **Inhalt**. Gemischte Wünsche aufteilen.

| Layout (keine QA, Freigabe bleibt) | Inhalt (QA + neue Freigabe) |
|---|---|
| Schrift größer/kleiner, enger/weiter, Ränder | jedes Wort, das im PDF steht |
| Foto größer/kleiner | Absätze umstellen, kürzen, streichen |
| Seitenumbruch vor Abschnitt/Eintrag | Datum, Betreff, Anrede, Anlagen, Foto-Auswahl |
| „Passt nicht auf eine Seite" | Kopfdaten (YAML-Front-Matter) |

„Passt nicht auf eine Seite" zuerst per Layout lösen; nur wenn das nicht reicht,
dem Menschen Kürzungen vorschlagen (= Inhalt).

## 2a. Layout: `runs/<lauf>/layout.yaml`
Datei anlegen oder ändern (nur diese Schalter; Unbekanntes bricht mit Exit 4 ab):
```yaml
anschreiben:
  schriftgroesse: 11          # 10 | 11 | 12
  absatzabstand: normal       # eng | normal | weit
  raender: normal             # eng | normal | weit
lebenslauf:
  schriftgroesse: 11          # 10 | 11 | 12
  raender: normal             # eng | normal | weit
  eintragsabstand: normal     # eng | normal | weit
  foto_hoehe_cm: 4.2          # 2.5 bis 5.5
  seitenumbruch_vor:          # Abschnitt (Berufserfahrung, Ausbildung, Kenntnisse)
    - Ausbildung              # oder Teil von Firma/Titel eines Eintrags
```
Nur geänderte Schalter eintragen; der Rest bleibt Standard. Dann direkt Schritt 5
(Rendern). QA und Freigabe gelten weiter, weil der Entwurf unverändert ist.

## 2b. Inhalt: `04_entwurf.md` gezielt ändern
1. **Vergleichsbasis:** `04_entwurf_gerendert.md` (schreibt `render_pdf.py` bei jedem
   erfolgreichen Rendern). Hat der Mensch den Entwurf schon selbst bearbeitet, zeige
   die Unterschiede: `diff -u runs/<lauf>/04_entwurf_gerendert.md runs/<lauf>/04_entwurf.md`.
   Fehlt die Datei (ältere Läufe), ohne Vergleich weiter.
2. **Nur die gewünschte Stelle ändern**, Rest unangetastet lassen. Regeln aus dem
   Skill `erstellung` (Format, Überschriften, Keyword-Schreibweise) gelten.
3. **Neue Aussage?** Jede neue Tatsache braucht einen Beleg in `profil_text.md`.
   Fehlt er: nachfragen, Formulierung bestätigen lassen, mit
   `append_ergaenzung.py` zurückschreiben, Snapshot neu erzeugen (wie in Skill
   `luecken-dialog`), Quelle unter `## Quellen` eintragen. Nichts erfinden.
4. Am Ende des Entwurfs den Abschnitt `## Nachbesserungen` führen (wird nicht
   gerendert): `- <Datum>: <was> (Wunsch des Menschen)`.
5. Zeige dem Menschen die Änderung als Vorher/Nachher (`diff -u` gegen die
   Vergleichsbasis).

## 3. QA (nur bei Inhalt)
Wie Stufe 5, vollständig (der isolierte Prüfer sieht nur die drei Dateien):
1. `uv run .claude/scripts/ats_check.py --modus entwurf --run runs/<lauf>`
2. Subagent `qa-reviewer` mit den Pfaden zu `01_analyse.md`, `04_entwurf.md`,
   `profil_text.md`; Antwort nach `runs/<lauf>/qa_antwort.tmp`.
3. `uv run .claude/scripts/qa_speichern.py --run runs/<lauf> --qa-json runs/<lauf>/qa_antwort.tmp`

Exit 4 → Findings beheben, QA wiederholen. Gezählt wird seit der letzten
bestandenen Runde (max. 3), Exit 5 → Stop mit Bericht.

## 4. Freigabe (nur bei Inhalt)
Änderung (Vorher/Nachher) und QA-Ergebnis kurz vorlegen, dann: „Zum Freigeben tippe
**Freigabe**." Warten. Die Freigabe schreibt nur der Hook; nie selbst.

## 5. Rendern und prüfen
```bash
uv run .claude/scripts/render_pdf.py \
  --entwurf runs/<lauf>/04_entwurf.md --firma <firma> --out runs/<lauf>
uv run .claude/scripts/ats_check.py --modus pdf --run runs/<lauf> --schwelle 75
```
Pfade ausgeschrieben (der Gate-Hook liest sie). Exit 4 von `render_pdf.py` =
`layout.yaml` fehlerhaft: Meldung lesen, Datei korrigieren, erneut rendern.
Danach PDF-Pfade und ATS-Score melden; den Score mit dem vorherigen vergleichen.

## Vorschau für den Menschen
Wer selbst im Editor nachbessern will (Markdown, kein LaTeX nötig), startet im
Terminal:
```bash
uv run .claude/scripts/vorschau.py --run runs/<lauf> --beobachten --oeffnen
```
Bei jedem Speichern von `04_entwurf.md` oder `layout.yaml` entstehen neue
`runs/<lauf>/vorschau/anschreiben.pdf` und `lebenslauf.pdf` mit Wasserzeichen
„ENTWURF" (nicht versandfähig, darum ohne Freigabe). Danach `/nachbessern`
aufrufen: Claude prüft die Änderungen, und es geht weiter mit Schritt 3.
