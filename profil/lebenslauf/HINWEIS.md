# Lebenslauf (Masterprofil)

Lege hier deinen Lebenslauf ab, gern auch mehrere Versionen, die du früher schon
erarbeitet hast.

Formate: `.docx`, `.odt`, `.pages`, `.pdf`, `.txt`, `.md`, `.tex`

- Jede Datei ist eine eigene Quelle; keine hat automatisch Vorrang.
- Widersprechen sich Versionen (Zeiträume, Titel, Kontaktdaten …), fragt die
  Pipeline im Lücken-Dialog einmal nach und speichert die bestätigte Fassung in
  `profil/ergaenzungen.docx`. Die gilt dann für alle künftigen Bewerbungen.
- Kontaktdaten ohne Widerspruch werden aus der neuesten Datei übernommen
  (Änderungsdatum der Datei).
- Gescannte PDFs werden per OCR gelesen und als „(OCR)" markiert.

Diese Dateien bleiben lokal; `.gitignore` und der pre-commit-Hook verhindern,
dass sie ins Repository gelangen.

LaTeX (`.tex`) wird als Quelltext gelesen; Kommentare (`%`) werden dabei entfernt,
weil dort oft alte oder verworfene Angaben stehen. Was gilt, muss also unkommentiert
im Dokument stehen.
