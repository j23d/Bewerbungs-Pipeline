# Bewerbungsfoto

Lege hier dein Bewerbungsfoto ab (`.jpg`, `.jpeg`, `.png`).

- Es erscheint rechts oben im Lebenslauf (Höhe ca. 4 cm).
- Bei mehreren Fotos wird das neueste verwendet (Änderungsdatum der Datei), außer
  du wünschst im Lauf ein anderes. Welches Foto genommen wird, steht im Entwurf
  (`foto:` in den Kopfdaten) und wird mit freigegeben.
- Kein Foto vorhanden → Lebenslauf ohne Foto.
- **Unterschrift:** Eine Datei `Unterschrift.png` (oder `.jpg`) gilt nicht als
  Foto; sie wird unter den Gruß des Anschreibens gesetzt.
- Der Ordnername `Bilder` passt zu LaTeX-Lebensläufen mit
  `\photo{../Bilder/...}` in `profil/lebenslauf/`.

Fotos bleiben lokal; `.gitignore` und der pre-commit-Hook verhindern, dass sie ins
Repository gelangen.
