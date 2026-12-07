---
name: profilabgleich
description: Stufe 2 der Bewerbungs-Pipeline. Gleicht das Masterprofil (Lebenslauf + Ergänzungen + Nachweise, als Profil-Snapshot) gegen die Stellenanzeigen-Analyse ab und benennt Stärken (belegte Treffer) und Lücken (unbelegte oder fehlende Anforderungen) explizit. Nutze diesen Skill nach der Stellenanzeigen-Analyse.
---

# Stufe 2: Profilabgleich

Inputs:
- `01_analyse.md` (Must-haves, Nice-to-haves, Keywords)
- `profil_text.md` (Profil-Snapshot mit Masterprofil, Ergänzungen und Nachweisen
  als Text). **Nur** diese Datei als Faktenquelle lesen, keine DOCX/PDF direkt.

Output: `02_abgleich.md` im Run-Verzeichnis. Sprache: Deutsch.

## Vorgehen
Gehe jede Anforderung aus Stufe 1 durch und ordne sie einer Kategorie zu:

- **Stärke (belegt):** Anforderung ist durch eine konkrete Stelle im Snapshot
  gedeckt. Notiere die Belegquelle (Abschnitt „Quelle: …"). Stammt der Beleg aus
  einem OCR-Abschnitt, hänge **„(OCR)"** an.
- **Teilweise gedeckt:** verwandte Erfahrung vorhanden, aber nicht exakt — notiere,
  was fehlt.
- **Lücke:** keine Deckung. Diese Punkte gehen in Stufe 3 (Lücken-Dialog).

Abschnitte mit „(KEIN TEXT - gilt nicht als Beleg)" belegen nichts.

## Mehrere Lebenslauf-Versionen
Enthält der Snapshot mehrere Lebenslauf-Versionen, vergleiche sie gezielt auf
**Widersprüche**: abweichende Zeiträume, Jobtitel, Arbeitgeber, Abschlüsse, Noten,
Kontaktdaten. Für jeden Widerspruch gilt:
- Ist er in `ergaenzungen.docx` bereits geklärt, gilt diese Fassung, kein Eintrag.
- Sonst: unter **„Widersprüche (für Stufe 3)"** aufführen, mit beiden Fassungen und
  ihren Quellen. Ein betroffener Punkt zählt **nicht** als belegte Stärke, bis er
  geklärt ist.
- Keine Version eigenmächtig bevorzugen, auch nicht die neueste. Ausnahme:
  Ergänzungen, die nur in einer Version vorkommen (z. B. neuer Job), sind kein
  Widerspruch.

**Wahrheitstreue-Regel:** Ein Punkt gilt nur als „belegt", wenn es tatsächlich eine
Quelle gibt. Nichts wohlwollend als vorhanden markieren.

## Ausgabeformat (`02_abgleich.md`)
```markdown
# Profilabgleich

## Stärken (belegt)
- [Anforderung] — Beleg: [Quelle im Snapshot] [(OCR)]

## Teilweise gedeckt
- [Anforderung] — vorhanden: [...] / fehlt: [...]

## Lücken (für Stufe 3)
- [Anforderung] — keine Deckung gefunden

## Widersprüche (für Stufe 3)
- [Thema] — „Fassung A" (lebenslauf/cv_2023.odt) vs. „Fassung B" (lebenslauf/cv_2026.docx)

## Keyword-Abdeckung
- Abgedeckte Keywords: Keyword1, Keyword2, ...
- Fehlende Keywords: Keyword3, ...
```
Die Zeile **„Abgedeckte Keywords:"** wird maschinell gelesen (`ats_check.py`):
eine Zeile, kommagetrennt, Schreibweise exakt wie in `01_analyse.md`, nur Keywords
mit echtem Beleg.
