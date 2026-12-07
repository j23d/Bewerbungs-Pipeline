---
description: Startet die Bewerbungs-Pipeline für eine Stellenanzeige (Dateipfad, URL oder Text) und führt die Stufen 0–7 aus.
argument-hint: <Stellenanzeige = Dateipfad | URL | Text>
---

Aktiviere den Skill `bewerbung` (Orchestrator der Bewerbungs-Pipeline) und führe
ihn mit folgender Stellenanzeige aus:

$ARGUMENTS

Halte dich an `CLAUDE.md` (Wahrheitstreue-Regel, Deutsch). Lege das Run-Verzeichnis
an, erzeuge den Profil-Snapshot, arbeite die Stufen der Reihe nach ab, persistiere
nach jeder Stufe den Zwischenstand, respektiere die QA-Rücksprung-Schleife (5→4,
max. 3 nicht bestandene Runden) und halte für den Lücken-Dialog (Stufe 3) und die
Freigabe (vor Stufe 6) an. Die Freigabe erteilt der Mensch nur durch Tippen von
`Freigabe` im Chat.
