# Bewerbungs-Pipeline

Agentische Pipeline zur Erstellung von Bewerbungsunterlagen (Anschreiben +
Lebenslauf) auf Deutsch — wahrheitstreu, ATS-orientiert, mit Human-in-the-Loop.

## Start
Im Projekt-Root aufrufen:

```
/bewerbung <Stellenanzeige>
```

`<Stellenanzeige>` ist ein Dateipfad, eine URL oder direkt eingefügter Text.
Die Pipeline legt automatisch ein Run-Verzeichnis an und führt dich durch die Stufen.

## Pipeline
0. **Setup** → Run-Verzeichnis + Profil-Snapshot (`profil_text.md`: Lebenslauf,
   Ergänzungen und Nachweise als Text; gescannte PDFs per OCR)
1. **Analyse** der Stellenanzeige → Must-haves, Nice-to-haves, Keywords, Ton
2. **Profilabgleich** → Stärken & Lücken, belegte Keywords
3. **Lücken-Dialog** (Human Input) → sokratische Fragen; jede Antwort wird dir als
   Formulierung vorgelegt und erst nach deinem OK nach `profil/ergaenzungen.md`
   geschrieben
4. **Erstellung** → Kopfdaten + Anschreiben + Lebenslauf-Inhalt + Quellenliste
5. **QA** → gemessene Keyword-Abdeckung (Skript) + Halluzination/Ton/Vollständigkeit
   (isolierter Subagent `qa-reviewer`), versioniert als `05_qa_<n>.json`
6. **Output PDF** → LaTeX-Vorlagen gefüllt und mit LuaLaTeX zu PDF kompiliert
7. **ATS-Parsing-Check** → liest die fertigen PDFs zurück, **misst** die Abdeckung
   und meldet Parsing-Probleme

- **Rücksprung 5→4** bei durchgefallener QA (max. 3 nicht bestandene Runden in Folge).
  Ein fehlendes Keyword löst ihn nur aus, wenn es belegt ist.
- **Freigabe:** Du tippst im Chat **`Freigabe`** (oder `Freigabe <firma>`). Ein Hook
  hält den Hash des freigegebenen Entwurfs fest; jede spätere Änderung macht die
  Freigabe ungültig. Claude kann die Freigabe nicht selbst erteilen.
- **Quality-Gate:** Hook und Render-Skript verweigern finalen Output ohne bestandene
  QA und Freigabe für genau diesen Entwurf.
- **ATS-Check (Stufe 7): Warnung-und-Freigabe** – kein hartes Gate; ein niedriger
  gemessener Score oder Parsing-Warnungen werden dir vorgelegt, du entscheidest.

### Warum die KI-Vorauswahl überwinden?
Viele Bewerbungen scheitern schon an der maschinellen Vorauswahl (ATS), bevor ein
Mensch sie sieht. Ursache ist meist **Format** (Parsing zerlegt zweispaltige
Layouts, Kopfzeilen, Textboxen falsch), nicht fehlende Qualifikation. Stufe 7
simuliert dieses Parsen: Sie liest die fertigen PDFs so zurück, wie ein ATS es tut,
und liefert einen **gemessenen** statt geschätzten Score plus konkrete
Format-Warnungen. `ats_extrakt.txt` zeigt, was das ATS tatsächlich „sieht".
**Grenze:** Optimiert wird nur die Darstellung wahrer Fakten – keine versteckten
Keywords, kein weißer Text (fliegt bei modernen Rankern/HR auf). Einzige, bewusste
Ausnahme: ein unsichtbarer Vulkanier-Gruß „🖖 Live Long and Prosper" am Seitenfuß jedes
Dokuments. Wer den nicht versteht, ist eh nicht der richtige Arbeitgeber.

## Nachbessern (ohne neuen Lauf)
```
/nachbessern [<lauf>] [was geändert werden soll]
```
- **Layout** (Schriftgröße, Abstände, Ränder, Fotogröße, Seitenumbruch): landet in
  `runs/<lauf>/layout.yaml` und wird direkt neu gerendert. Keine neue QA, keine neue
  Freigabe, weil sich kein Wort ändert. Beispiel:
  ```yaml
  anschreiben:
    schriftgroesse: 10        # 10 | 11 | 12
    absatzabstand: eng        # eng | normal | weit
    raender: normal           # eng | normal | weit
  lebenslauf:
    schriftgroesse: 11        # 10 | 11 | 12
    raender: normal           # eng | normal | weit
    eintragsabstand: eng      # eng | normal | weit
    foto_hoehe_cm: 3.5        # 2.5 bis 5.5
    seitenumbruch_vor:        # Abschnitt oder Teil von Firma/Titel eines Eintrags
      - Ausbildung
  ```
- **Text:** Claude ändert nur die genannte Stelle in `04_entwurf.md` und zeigt
  Vorher/Nachher. Danach laufen nur QA, Freigabe und Rendern, nicht die Stufen 1–4.
- **Selbst bearbeiten, ohne LaTeX:** `04_entwurf.md` (Markdown) im Editor öffnen und
  die Vorschau starten:
  ```
  uv run .claude/scripts/vorschau.py --run runs/<lauf> --beobachten --oeffnen
  ```
  Bei jedem Speichern entstehen neue `runs/<lauf>/vorschau/*.pdf` mit Wasserzeichen
  „ENTWURF". Fertig? `/nachbessern` aufrufen; Claude prüft die Änderungen, dann QA
  und Freigabe.

## Struktur
```
CLAUDE.md                     Projektkonstitution (Wahrheitstreue-Regel, Pfade, Ablauf)
profil/
  lebenslauf/                 Masterprofil: 1..n Lebenslauf-Versionen ← ablegen
                              (.docx .odt .pages .pdf .txt .md .tex)
  Bilder/                     Bewerbungsfoto (.jpg .png), neuestes wird genutzt ← ablegen
                              optional Unterschrift.png (unter dem Gruß)
  ergaenzungen.md             automatisch fortgeschriebene Dialog-Antworten
  nachweise/*.pdf             Zeugnisse, Zertifikate                 ← ablegen
vorlagen/
  anschreiben.tex.j2          Brief-Vorlage (LaTeX + Jinja2, Begrenzer im Dateikopf)
  lebenslauf.tex.j2           Lebenslauf-Vorlage (moderncv classic/blue)
runs/<datum>-<firma>/         Arbeitsverzeichnis pro Lauf (Zwischenstände + finale PDFs,
                              erzeugte .tex in latex/)
.claude/
  skills/                     je Pipeline-Stufe ein Skill (+ Orchestrator 'bewerbung')
  agents/qa-reviewer.md       QA-Subagent (Stufe 5)
  hooks/quality_gate.py       Quality-Gate (PreToolUse: Write/Edit/Bash)
  hooks/freigabe_prompt.py    Freigabe per getipptem "Freigabe" (UserPromptSubmit)
  hooks/gate_lib.py           gemeinsame Gate-Logik (nur Standardbibliothek)
  scripts/                    Snapshot, Rückschreiben, QA speichern, Rendering, Vorschau, ATS-Check
  settings.json               Hook-Konfiguration
tests/                        pytest (fiktive Daten, PDFs entstehen zur Laufzeit)
pyproject.toml, uv.lock       Python-Abhängigkeiten (uv)
```

## Datenschutz (PII bleibt lokal)
Personenbezogene Daten dürfen **nicht** ins Repository gelangen. Dafür gibt es drei
Verteidigungslinien:
1. **`.gitignore`** (restriktive Whitelist): `profil/**` und `runs/**` werden pauschal
   ignoriert; nur Struktur-/Hinweisdateien und die leeren `vorlagen/*.tex.j2` sind
   freigegeben. Dokument-/Bildformate (`*.docx`, `*.pdf`, `*.jpg`, `*.csv`, …) sind
   baumweit gesperrt. Zusätzlich lokale `.gitignore` in `profil/` und `runs/`.
2. **`.githooks/pre-commit`** (aktiver Wächter): blockiert jeden Commit, der
   PII-verdächtige Dateien enthält — **auch** bei `git add -f`. Aktiv über
   `git config core.hooksPath .githooks` (bei frischem Clone einmalig setzen).
3. **`.gitattributes`**: behandelt Office-Dateien als Binär (kein versehentliches
   Diffen von Inhalten).

**Nach einem frischen `git clone` einmalig ausführen:**
```
git config core.hooksPath .githooks
```
Notfall-Umgehung des Hooks nur bewusst mit `git commit --no-verify`.

## Voraussetzungen
Einmalig einrichten:

```
uv sync                                  # .venv mit allen Abhängigkeiten
sudo apt install tesseract-ocr-deu      # deutsches OCR-Sprachpaket (tesseract selbst ist Voraussetzung)
git config core.hooksPath .githooks      # PII-Wächter aktivieren
```

- System: `python3` (für die Hooks, nur Standardbibliothek), `uv`, `tesseract`,
  TeX Live mit LuaLaTeX und `moderncv` (z. B. `texlive-luatex`, `texlive-latex-extra`,
  `texlive-fonts-extra`), LibreOffice (für `.pages`), `pdftotext` (poppler-utils;
  ATS-Check und Snapshot, sonst pypdf).
- Vor dem ersten Lauf Lebenslauf(e) in `profil/lebenslauf/` ablegen
  (`.docx`, `.odt`, `.pages`, `.pdf`, `.txt`, `.md`, `.tex`; mehrere Versionen erlaubt),
  Nachweise in `profil/nachweise/` und optional ein Foto in `profil/Bilder/`. Widersprüche zwischen Versionen fragt die
  Pipeline einmal ab und merkt sich die Antwort.
- `.pages` wird über LibreOffice gelesen (`soffice`, Import über libetonyek); klappt
  das nicht, nur das eingebettete Vorschau-PDF (Warnung, evtl. unvollständig).
- `.tex` wird als Quelltext gelesen, Kommentare (`%`) werden ignoriert. Was gelten
  soll, muss unkommentiert im Dokument stehen.
- Tests: `uv run pytest`
