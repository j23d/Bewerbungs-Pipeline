# Projektkonstitution — Bewerbungs-Pipeline

Dieses Projekt ist eine agentische Pipeline zur Erstellung von Bewerbungsunterlagen
(Anschreiben + Lebenslauf). Diese Datei ist verbindlich für **alle** Läufe.

## Sprache
Alle Ausgaben, Zwischenstände, Fragen und finalen Dokumente sind auf **Deutsch**.

**Ausnahme Git:** Commit-Messages, Branch-Namen (z. B. `feature/pipeline-hardening`),
Tag-Namen sowie PR-Titel und -Beschreibungen sind immer auf **Englisch**.

**Ausnahme Code:** Im Code ist alles **Englisch**: Datei- und Modulnamen von
Skripten, Hooks und Tests, Funktionen, Klassen, Variablen, Konstanten,
CLI-Optionen, Jinja-Platzhalter in den Vorlagen, Code-Kommentare und Docstrings.
Deutsch bleiben nur, was der Mensch sieht oder bearbeitet: Meldungen und
Ausgaben der Skripte, die Datenordner und Laufdateien (`profil/`, `runs/`,
`vorlagen/`, `04_entwurf.md`, `freigabe.txt`, `layout.yaml` samt Schaltern,
YAML-Kopfdaten und JSON-Felder der Laufdateien) sowie die Skills/Befehle
(`/bewerbung`, `/nachbessern`). Im Code stehen diese deutschen Namen nur als
String-Konstanten.

## Wahrheitstreue-Regel (HART, nicht verhandelbar)
Es werden **NIEMALS** Qualifikationen, Erfahrungen, Zahlen, Titel, Zeiträume oder
Kompetenzen erfunden, geschätzt oder „plausibel ergänzt".

Jede einzelne Aussage im Anschreiben oder Lebenslauf **muss** ihre Quelle haben in:
1. dem Masterprofil (Lebenslauf-Versionen in `profil/lebenslauf/`) und den Ergänzungen
   (`profil/ergaenzungen.md`), oder
2. den Nachweisen (`profil/nachweise/*.pdf`), oder
3. einer Antwort, die der Mensch im sokratischen Lücken-Dialog (Stufe 3)
   ausdrücklich gegeben hat.

Im Zweifel gilt: **nachfragen statt ausschmücken.** Lieber eine Lücke offen
benennen als eine unbelegte Behauptung aufstellen. Diese Regel steht über allen
anderen Zielen (auch über ATS-Score oder Vollständigkeit).

## Datenquellen (lokal, kein MCP)
- **Masterprofil:** `./profil/lebenslauf/` — eine oder mehrere Lebenslauf-Versionen
  (`.docx`, `.odt`, `.pages`, `.pdf`, `.txt`, `.md`, `.tex`; bei LaTeX werden
  Kommentare ignoriert); der alte Ablageort
  `./profil/lebenslauf.docx` wird weiter gelesen. Keine Version hat automatisch
  Vorrang: **Widersprüche zwischen Versionen** (Zeiträume, Titel, Kontaktdaten …)
  sind Lücken und werden im Lücken-Dialog geklärt; die bestätigte Fassung in
  `ergaenzungen.md` ist danach maßgeblich. Kontaktdaten ohne Widerspruch stammen
  aus der neuesten Version.
- **Ergänzungen:** `./profil/ergaenzungen.md` — fortgeschriebene, vom Menschen
  bestätigte Antworten aus früheren Lücken-Dialogen.
- **Nachweise:** `./profil/nachweise/*.pdf` — Zeugnisse, Zertifikate. Gescannte PDFs
  werden per OCR gelesen; solche Belege sind mit „(OCR)" markiert, weil OCR Zahlen
  und Daten falsch lesen kann.
- **Profil-Snapshot:** `runs/<lauf>/profil_text.md` — Textfassung aller drei Quellen,
  erzeugt von `profile_snapshot.py` bei Laufstart und erneut nach Stufe 3. Stufen 2,
  4 und 5 lesen **nur** den Snapshot.
- **Bewerbungsfoto:** `./profil/Bilder/` (`.jpg`, `.jpeg`, `.png`). Der Snapshot listet
  die Fotos; der Entwurf nennt das gewählte in `kopfdaten.foto` (Standard: neuestes).
  Ein Foto ist kein Beleg für irgendeine Aussage.
- **LaTeX-Vorlagen:** `./vorlagen/anschreiben.tex.j2`, `./vorlagen/lebenslauf.tex.j2`
  (Jinja2 mit LaTeX-Begrenzern; Lebenslauf mit moderncv) — nur Layout/Struktur,
  werden erst beim Rendern (Stufe 6) gebraucht; kompiliert wird mit LuaLaTeX.
- **Unterschrift (optional):** `./profil/Bilder/Unterschrift.(png|jpg)` — wird unter
  den Gruß des Anschreibens gesetzt; kein Bewerbungsfoto, kein Beleg.
- **Stellenanzeige:** Trigger pro Lauf, als Argument übergeben
  (Dateipfad, URL oder direkt eingefügter Text).

## Output-Konvention
- Arbeitsverzeichnis pro Lauf: `./runs/<YYYY-MM-DD-HHMM>-<firma>/`
- Finale Dateien: `anschreiben_<firma>.pdf` und `lebenslauf_<firma>.pdf`
  (erzeugte LaTeX-Quellen in `latex/` im Run-Verzeichnis)
- Optional `layout.yaml` im Lauf: Layout-Schalter (Schriftgröße, Abstände, Ränder,
  Fotohöhe, Seitenumbrüche); enthält keinen gedruckten Text, braucht daher weder
  QA noch Freigabe.
- `04_entwurf_gerendert.md`: Kopie des zuletzt gerenderten Entwurfs
  (Vergleichsbasis für Nachbesserungen).
- `vorschau/`: Vorschau-PDFs mit Wasserzeichen „ENTWURF" (`preview.py`), nicht
  versandfähig, ohne Gate.
- `<firma>` wird kleingeschrieben, ohne Leer-/Sonderzeichen (z. B. `acme-gmbh`).
- Hilfsskripte laufen mit `uv run .claude/scripts/<skript>.py` (Abhängigkeiten in
  `pyproject.toml`).

## Pipeline-Reihenfolge
0. **Setup** → Run-Verzeichnis, `stellenanzeige.txt`, `profil_text.md`
1. **Analyse der Stellenanzeige** → `01_analyse.md`
   (Must-haves, Nice-to-haves, Keywords, Ton)
2. **Profilabgleich** → `02_abgleich.md`
   (Stärken & Lücken explizit, belegte Keywords)
3. **Lücken-Dialog (Human Input)** → `03_dialog.md`
   (sokratische Fragen; jede Formulierung wird vor dem Rückschreiben nach
   `profil/ergaenzungen.md` vom Menschen bestätigt; danach Snapshot neu erzeugen)
4. **Erstellung** → `04_entwurf.md`
   (YAML-Kopfdaten + Anschreiben-Text + Lebenslauf-Inhalt + Quellen;
   keyword-orientiert, wahrheitstreu)
5. **Qualitätsprüfung** → `05_keywords.json`, `05_qa_<n>.json`, `05_qa.json`
   (gemessene Keyword-Abdeckung per `ats_check.py --mode draft`; inhaltliche
   Prüfung durch isolierten Subagenten `qa-reviewer`; gespeichert über
   `save_qa.py`, das die Regeln durchsetzt)
6. **Output PDF** → LaTeX-Vorlagen füllen, mit LuaLaTeX zu PDF kompilieren
7. **ATS-Parsing-Check** → `07_ats.json` + `ats_extrakt.txt`
   (liest die fertigen PDFs per Text-Extraktion zurück, misst Abdeckung, meldet
   Parsing-Probleme)

## Kontrollfluss
- **Rücksprung-Schleife 5→4:** Fällt die QA durch (`bestanden: false`), geht es
  mit den Findings aus `05_qa.json` zurück zu Stufe 4. Maximal **3** nicht
  bestandene Runden seit der letzten bestandenen (`save_qa.py` zählt anhand
  von `05_qa_<n>.json`), danach Stop mit Bericht an den Menschen.
- **Nachbessern (Skill `nachbessern`, `/nachbessern`):** Änderungen an einem fertigen
  Lauf ohne die Stufen 1–4. Layout → `layout.yaml`, neu rendern (Freigabe bleibt).
  Inhalt → gezielte Änderung in `04_entwurf.md`, dann Stufe 5, Freigabe, Stufe 6
  und 7. Neue Aussagen brauchen wie immer einen Beleg.
- **Keyword-Findings:** Nur ein Keyword, das laut `02_abgleich.md` belegt ist und im
  Entwurf fehlt, löst die Schleife aus. Unbelegte fehlende Keywords sind reine Info
  für den Menschen und werden **nie** ergänzt.
- **Wiederaufnahme:** Nach jeder Stufe wird der Zwischenstand als Datei im
  Run-Verzeichnis persistiert. Ein unterbrochener Lauf wird anhand der vorhandenen
  Dateien fortgesetzt.
- **Human-in-the-Loop / Freigabe:** Nach bestandener QA hält der Orchestrator an und
  legt Entwurf, QA-Bericht, fehlende Keywords und alle nur per OCR belegten
  Aussagen vor. Der Mensch gibt frei, indem er im Chat **`Freigabe`** (oder
  `Freigabe <firma>`) tippt. Ein `UserPromptSubmit`-Hook schreibt daraufhin
  `freigabe.txt` mit dem SHA-256 von `04_entwurf.md`. **Claude schreibt diese Datei
  nie selbst** und fasst sie nicht per Bash an. Jede spätere Änderung am Entwurf
  macht QA und Freigabe ungültig.
- **Quality-Gate:** Stufe 6 läuft nur, wenn QA und Freigabe zum aktuellen Entwurf
  passen. Erzwungen durch den Hook `quality_gate.py` (Write/Edit/Bash) **und**
  zusätzlich durch `render_pdf.py` selbst. `05_qa*.json` entsteht nur über
  `save_qa.py`.
- **ATS-Parsing-Check (Stufe 7, Warnung-und-Freigabe):** kein hartes Gate. Ein
  Score unter Schwelle oder Parsing-Warnungen führen zu einer deutlichen Warnung,
  die der Mensch bewusst übersteuern kann. ATS-Optimierung bedeutet ausschließlich,
  Wahres maschinenlesbar/relevant darzustellen, niemals Täuschung (kein versteckter
  Text, keine erfundenen Keywords).
- **Einzige Ausnahme – Vulkanier-Gruß:** `render_pdf.py` setzt an den Seitenfuß jedes
  finalen Dokuments unsichtbar (weiß, 1 pt) den Text „🖖 Live Long and Prosper". Das ist vom
  Menschen ausdrücklich gewollt: ein Gruß unter ITlern, kein Keyword, keine
  Tatsachenbehauptung, keine Manipulation. Nicht entfernen, nicht als Finding
  melden, nicht als Vorlage für weiteren versteckten Text verwenden.
