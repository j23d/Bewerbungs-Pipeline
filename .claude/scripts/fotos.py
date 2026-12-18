# -*- coding: utf-8 -*-
"""Bewerbungsfotos: gemeinsame Logik fuer Snapshot (Auflisten) und Rendering.

Ablage: profil/Bilder/ (Gross-/Kleinschreibung egal, damit auch LaTeX-Lebenslaeufe
mit \\photo{../Bilder/...} direkt aus profil/lebenslauf/ heraus kompilieren).
Formate: .jpg .jpeg .png (was LaTeX/graphicx sicher einbettet).

Sonderfall Unterschrift: Dateien, deren Name mit "Unterschrift" beginnt
(z. B. Unterschrift.png), sind kein Bewerbungsfoto. Sie werden nicht als Foto
gelistet; render_pdf.py setzt die neueste unter den Gruss des Anschreibens.
"""
import os

FOTO_FORMATE = (".jpg", ".jpeg", ".png")
ORDNERNAME = "bilder"  # Vergleich ohne Gross-/Kleinschreibung
UNTERSCHRIFT_PRAEFIX = "unterschrift"  # Vergleich ohne Gross-/Kleinschreibung


def foto_ordner(profil_dir):
    """Pfad des Bilder-Ordners in profil/ oder None."""
    if not os.path.isdir(profil_dir):
        return None
    for name in sorted(os.listdir(profil_dir)):
        pfad = os.path.join(profil_dir, name)
        if name.lower() == ORDNERNAME and os.path.isdir(pfad):
            return pfad
    return None


def foto_dateien(profil_dir):
    """(fotos neueste zuerst, uebersprungene Dateinamen)."""
    ordner = foto_ordner(profil_dir)
    if not ordner:
        return [], []
    fotos, uebersprungen = [], []
    for name in sorted(os.listdir(ordner)):
        pfad = os.path.join(ordner, name)
        if name.startswith(".") or name in ("HINWEIS.md", "README.md") or not os.path.isfile(pfad):
            continue
        if name.lower().startswith(UNTERSCHRIFT_PRAEFIX):
            continue
        if os.path.splitext(name)[1].lower() in FOTO_FORMATE:
            fotos.append(pfad)
        else:
            uebersprungen.append(name)
    return sorted(fotos, key=os.path.getmtime, reverse=True), uebersprungen


def unterschrift_datei(profil_dir):
    """Neueste Unterschrift-Datei (Unterschrift*.jpg/.jpeg/.png) oder None."""
    ordner = foto_ordner(profil_dir)
    if not ordner:
        return None
    treffer = [os.path.join(ordner, n) for n in os.listdir(ordner)
               if n.lower().startswith(UNTERSCHRIFT_PRAEFIX)
               and os.path.splitext(n)[1].lower() in FOTO_FORMATE
               and os.path.isfile(os.path.join(ordner, n))]
    return max(treffer, key=os.path.getmtime) if treffer else None


def pruefe_foto(pfad, root, profil_dir):
    """Absoluter Pfad eines erlaubten Fotos; ValueError mit Grund sonst.

    `pfad` ist relativ zum Projekt-Root (wie im Entwurf) oder absolut.
    Erlaubt sind nur Dateien direkt im Bilder-Ordner von profil/.
    """
    ordner = foto_ordner(profil_dir)
    if not ordner:
        raise ValueError(f"Kein Bilder-Ordner in {profil_dir} gefunden.")
    voll = os.path.realpath(pfad if os.path.isabs(pfad) else os.path.join(root, pfad))
    if os.path.dirname(voll) != os.path.realpath(ordner):
        raise ValueError(f"Foto '{pfad}' liegt nicht direkt in {os.path.relpath(ordner, root)}/.")
    if os.path.splitext(voll)[1].lower() not in FOTO_FORMATE:
        raise ValueError(f"Foto '{pfad}': Format nicht unterstuetzt ({', '.join(FOTO_FORMATE)}).")
    if not os.path.isfile(voll):
        raise ValueError(f"Foto '{pfad}' existiert nicht.")
    return voll
