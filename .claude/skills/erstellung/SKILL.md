---
name: erstellung
description: Stufe 4 der Bewerbungs-Pipeline. Erstellt die Inhalte für Anschreiben und Lebenslauf, integriert die Keywords aus der Stellenanzeigen-Analyse und hält sich strikt an die Wahrheitstreue-Regel (nur belegte Aussagen). Verarbeitet auch QA-Findings bei Rücksprung aus Stufe 5. Nutze diesen Skill, wenn die Bewerbungsinhalte verfasst oder überarbeitet werden sollen.
---

# Stufe 4: Erstellung der Inhalte

Inputs:
- `01_analyse.md` (Keywords, Ton, Must-haves, Eckdaten inkl. Ansprechpartner)
- `02_abgleich.md` (Stärken, belegte Keywords)
- `03_dialog.md` (geklärte und offene Lücken)
- `profil_text.md` (Profil-Snapshot: **einzige** Faktenquelle; enthält die
  bestätigten Ergänzungen aus Stufe 3)
- `stellenanzeige.txt` (Firmenname, Adresse, Ansprechpartner)
- **Bei Rücksprung:** `05_qa.json` (Findings, die behoben werden müssen)

Output: `04_entwurf.md` im Run-Verzeichnis. Sprache: Deutsch.

## Wahrheitstreue-Regel (hart)
Jeder Satz muss aus dem Snapshot (Masterprofil, Ergänzungen, Nachweise) oder dem
Dialog stammen. **Nichts erfinden.** Offene Lücken werden nicht als Kompetenz
behauptet. Im Zweifel: weglassen oder ehrlich als Entwicklungsfeld formulieren.

## Vorgehen
0. **Mehrere Lebenslauf-Versionen:** Bei Widersprüchen gilt die bestätigte Fassung
   aus `ergaenzungen.md`. Ungeklärte Widersprüche nicht auflösen: Punkt weglassen
   oder zurück zu Stufe 3.
1. **Kopfdaten** (Front-Matter): Absender und Kontakt aus dem Snapshot (neueste
   Lebenslauf-Version, sofern nicht in den Ergänzungen anders geklärt); Firmenname
   und Adresse aus der Stellenanzeige (echter Name, nicht der Slug). Ansprechpartner
   **nur**, wenn in der Anzeige genannt; dann persönliche Anrede, sonst „Sehr geehrte
   Damen und Herren," (bzw. Du-Form, wenn die Anzeige duzt). Datum = heute,
   ausgeschrieben. **Keine Platzhalter in eckigen Klammern**: Fehlt ein Wert
   (z. B. Firmenadresse nicht in der Anzeige), frage den Menschen.
   **Foto:** Listet der Snapshot unter „Bewerbungsfotos" ein Bild, setze
   `foto:` auf dessen Pfad (Standard: das neueste, außer der Mensch wünscht ein
   anderes). Ohne Foto die Zeile weglassen.
2. **Anschreiben:** nur der Brieftext, **ohne** Betreff, Anrede und Grußformel (die
   setzt die Vorlage aus den Kopfdaten). Struktur: Aufhänger → Passung (belegte
   Stärken zu Must-haves) → Motivation/Kulturfit → Abschluss. Absätze durch
   Leerzeile trennen. Keywords natürlich einbauen, nicht stapeln.
3. **Lebenslauf-Inhalt:** relevante Erfahrungen zuerst; Formulierungen auf
   Must-haves und Keywords ausrichten, aber faktentreu.
4. **Keyword-Abdeckung:** Verwende die in `02_abgleich.md` als belegt genannten
   Keywords **in der Schreibweise der Anzeige**. Unbelegte Keywords nie einbauen.
5. **Quellen:** Liste im Abschnitt `## Quellen` jede konkrete Aussage mit ihrer
   Quelle im Snapshot. Belege aus OCR-Abschnitten mit **„(OCR)"** markieren. Dieser
   Abschnitt wird nicht gerendert.
6. **Bei Rücksprung (5→4):** arbeite jedes Finding aus `05_qa.json` gezielt ab
   (Halluzinationen entfernen, belegte Keywords aufnehmen, Ton anpassen). Notiere
   unter `## Behobene QA-Findings`, welche Findings wie behoben wurden.

## Ausgabeformat (`04_entwurf.md`)
```markdown
---
kopfdaten:
  absender_name: Vorname Nachname
  absender_kontakt: |
    Straße Nr., PLZ Ort
    Telefon, E-Mail
  firma_name: Echter Firmenname GmbH
  firma_adresse: |
    Straße Nr.
    PLZ Ort
  ansprechpartner: Frau Dr. X          # Zeile weglassen, wenn nicht bekannt
  ort: Wohnort
  datum: 4. Dezember 2026
  betreff: Bewerbung als <Rolle>
  anrede: Sehr geehrte Frau Dr. X,
  gruss: Mit freundlichen Grüßen
  foto: profil/Bilder/foto.jpg         # Zeile weglassen, wenn kein Foto im Snapshot
  anlagen:                             # optional; nur echte Anlagen nennen
    - Lebenslauf
---
# Entwurf

## Anschreiben
Erster Absatz …

Zweiter Absatz …

## Lebenslauf
### Kurzprofil
…
### Berufserfahrung
- Zeitraum Firma: Rolle
  eingerückte Folgezeile gehört zum Eintrag
### Ausbildung
- Zeitraum Einrichtung: Abschluss
### Skills
Kategorie: Wert, Wert

## Quellen
- „Aussage" → profil_text.md, Quelle: lebenslauf/cv_2026.docx
- „Aussage" → nachweise/zeugnis.pdf (OCR)

## Behobene QA-Findings (nur bei Rücksprung)
- Finding → Maßnahme
```
Die Überschriften `## Anschreiben`, `## Lebenslauf`, `### Kurzprofil`,
`### Berufserfahrung`, `### Ausbildung`, `### Skills` genau so verwenden; das
Rendering und die Keyword-Messung lesen sie.

Das PDF-Rendering (LaTeX) zerlegt Einträge so: führender Zeitraum (`2020-2026`,
`06/2013 – 05/2022`, `seit 06/2026`, `2015`) → linke Spalte; Text bis zum ersten
„: " → Firma/Einrichtung; danach → Rolle/Abschluss (fett); eingerückte
Folgezeilen → Stichpunkte. Skills: je Zeile „Kategorie: Werte" (Kategorie links)
oder Freitext. Kein Markdown-Fettdruck o. Ä. im Text; LaTeX-Sonderzeichen
(`& % $ # _ { } ~ ^ \`) werden automatisch escaped.
