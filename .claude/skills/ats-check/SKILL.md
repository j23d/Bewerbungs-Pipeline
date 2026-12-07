---
name: ats-check
description: Stufe 7 der Bewerbungs-Pipeline (ATS-Parsing-Check). Liest die fertig gerenderten DOCX-Dateien eines Laufs zurück – wie ein Applicant Tracking System – und liefert eine ÜBERPRÜFBARE (gemessene, nicht geschätzte) Keyword-Abdeckung gegen die Must-haves sowie Parsing-Warnungen (Text in Tabellen/Kopfzeilen/Textboxen, fehlende Standard-Überschriften, Kontaktdaten nicht im Fließtext). Nutze diesen Skill nach dem DOCX-Rendering (Stufe 6).
---

# Stufe 7: ATS-Parsing-Check (Warnung-und-Freigabe)

Ziel: die maschinelle Vorauswahl überstehen. Zwei Filter existieren: **Parsing**
(Format, mechanisch) und **Ranking** (Relevanz). Die Keyword-Abdeckung des
*Inhalts* misst bereits Stufe 5 auf dem Entwurf. Diese Stufe prüft, ob nach dem
Rendern noch alles **lesbar** ankommt.

**Kontrollfluss:** **Warnung-und-Freigabe**, **kein hartes Gate**. Liegt der Score
unter der Schwelle, wird deutlich gewarnt, blockiert wird **nichts**. Der Mensch
entscheidet.

**Rote Linie:** ATS-Optimierung heißt, Wahres maschinenlesbar und relevant
darzustellen, niemals täuschen (kein versteckter/weißer Text, keine erfundenen
Keywords). Einzige gewollte Ausnahme: der Vulkanier-Gruß „🖖 Live Long and Prosper"
(siehe `CLAUDE.md`); er steht in der Fußzeile, löst
bewusst keine Kopf-/Fußzeilen-Warnung aus und ist kein Problem.

## Ausführung
```bash
uv run .claude/scripts/ats_check.py --modus docx --run "<run>" --schwelle 75
```
Liest nur `anschreiben_*.docx` und `lebenslauf_*.docx` im Run-Verzeichnis.

## Outputs (im Run-Verzeichnis)
- `07_ats.json`: gemessener Score, Must-have-/Keyword-Abdeckung mit Treffern je
  Anforderung, Parsing-Warnungen, geprüfte Dateien.
- `ats_extrakt.txt`: was ein ATS „liest" (Fließtext-Zone + Risiko-Zone).
- Exit-Code: `0` = über Schwelle, `3` = unter Schwelle (Signal, **nicht** blockierend).

## Matching (zur Einordnung des Scores)
Abgleich an Wortgrenzen mit einfacher Flexion (Projekt ↔ Projekte), Umlaute
normalisiert. „Java" trifft nicht „JavaScript". Begriffe in Klammern und Keywords
aus der Analyse zählen als explizite Suchbegriffe (ein Treffer genügt); sonst
müssen mindestens die Hälfte der aussagekräftigen Wörter vorkommen.

## Umgang mit dem Ergebnis
1. **Über Schwelle, keine Warnungen:** fertig.
2. **Parsing-Warnungen:** Format in `vorlagen/` korrigieren, Stufe 6 neu rendern
   (Entwurf unverändert → Freigabe bleibt gültig), erneut prüfen.
3. **Score deutlich niedriger als in Stufe 5:** Inhalte gehen beim Rendern verloren
   (Risiko-Zone) → wie Punkt 2.
4. **Keyword-Lücken:** nur schließen, wenn belegbar. Inhaltliche Änderung → Stufe 4,
   neue QA, neue Freigabe.
5. **Unter Schwelle:** Warnung vorlegen; der Mensch entscheidet.
