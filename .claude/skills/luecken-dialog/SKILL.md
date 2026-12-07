---
name: luecken-dialog
description: Stufe 3 der Bewerbungs-Pipeline (Human Input). Führt einen sokratischen Dialog mit dem Menschen zu jeder im Profilabgleich gefundenen Lücke, wartet auf die Antworten und erfindet nichts. Schreibt jede Antwort erst nach ausdrücklicher Bestätigung der Formulierung nach profil/ergaenzungen.docx zurück, damit dieselbe Lücke bei der nächsten Bewerbung nicht erneut abgefragt wird. Nutze diesen Skill nach dem Profilabgleich, wenn Lücken zu klären sind.
---

# Stufe 3: Lücken-Dialog (Human-in-the-Loop)

Inputs: `02_abgleich.md` (Abschnitte „Teilweise gedeckt", „Lücken" und
„Widersprüche").
Outputs: `03_dialog.md` (Frage-Antwort-Protokoll), Fortschreibung von
`profil/ergaenzungen.docx` und ein neu erzeugter `profil_text.md`. Sprache: Deutsch.

## Vorgehen (sokratisch, ehrlich)
1. Formuliere zu **jeder** Lücke gezielte, offene Fragen, die dem Menschen helfen,
   vorhandene, aber im Profil fehlende Erfahrung zu erinnern und zu präzisieren.
   Beispiel: „Hast du X schon einmal in einem Projekt eingesetzt? Wenn ja: wo,
   wie lange, mit welchem Ergebnis?"
2. **Stelle die Fragen und warte** auf die Antworten. Fahre nicht selbstständig
   fort und fülle keine Antworten aus.
3. **Erfinde nichts.** Kann der Mensch eine Lücke nicht schließen, wird sie als
   „offen" markiert und im Anschreiben/Lebenslauf **nicht** behauptet.
4. Frage bei vagen Antworten nach, bis die Aussage konkret und belegbar ist
   (Zahlen, Zeiträume, Kontext).
5. **Widersprüche zwischen Lebenslauf-Versionen:** Nenne beide Fassungen mit Quelle
   und frage, welche stimmt (oder ob beide falsch sind). Beispiel: „In cv_2023.odt
   steht ‚Muster AG 2019–2022', in cv_2026.docx ‚2019–2023'. Was ist richtig?"
   Die bestätigte Fassung wird wie jede Antwort zurückgeschrieben und gilt künftig
   als maßgeblich.

## Bestätigen, dann rückschreiben (Pflicht)
`ergaenzungen.docx` ist dauerhafte Faktenquelle für **alle** künftigen Läufe. Eine
falsch formulierte Ergänzung wirkt überall weiter. Deshalb pro geschlossener Lücke:

1. Formuliere die Antwort als knappe, sachliche Aussage, z. B.
   „Docker seit 2021 im Projekt Y produktiv eingesetzt (Build- und Deploy-Pipelines)."
2. Lege sie vor: **„So übernehme ich das in deine Ergänzungen: … – passt das?"**
   Mehrere Formulierungen dürfen gesammelt in einer Nachricht vorgelegt werden.
3. **Warte** auf Bestätigung oder Korrektur. Erst nach ausdrücklichem „ja"
   (bzw. nach Übernahme der Korrektur) schreiben:

```bash
uv run .claude/scripts/append_ergaenzung.py \
  --datum "<YYYY-MM-DD>" --lauf "<run-verzeichnis>" \
  --frage "<Frage>" --antwort "<bestätigte Formulierung>" --bestaetigt
```

4. Nach allen Rückschreibungen den Snapshot neu erzeugen:
   `uv run .claude/scripts/profil_snapshot.py --run <run>`

## Ausgabeformat (`03_dialog.md`)
```markdown
# Lücken-Dialog

## [Lücke 1]
**Frage:** ...
**Antwort (Mensch):** ...
**Bestätigte Formulierung:** ...
**Status:** geschlossen / offen
**In ergaenzungen.docx geschrieben:** ja/nein

## [Lücke 2]
...
```
