# -*- coding: utf-8 -*-
"""Application photos: shared logic for the snapshot (listing) and rendering.

Location: profil/Bilder/ (case-insensitive, so LaTeX CVs using
\\photo{../Bilder/...} compile directly from profil/lebenslauf/).
Formats: .jpg .jpeg .png (what LaTeX/graphicx embeds reliably).

Special case signature: files whose name starts with "Unterschrift"
(e.g. Unterschrift.png) are not application photos. They are not listed as
photos; render_pdf.py places the newest one below the closing of the letter.
"""
import os

PHOTO_FORMATS = (".jpg", ".jpeg", ".png")
FOLDER_NAME = "bilder"  # compared case-insensitively
SIGNATURE_PREFIX = "unterschrift"  # compared case-insensitively


def photo_folder(profile_dir):
    """Path of the picture folder inside profil/ or None."""
    if not os.path.isdir(profile_dir):
        return None
    for name in sorted(os.listdir(profile_dir)):
        path = os.path.join(profile_dir, name)
        if name.lower() == FOLDER_NAME and os.path.isdir(path):
            return path
    return None


def photo_files(profile_dir):
    """(photos newest first, skipped file names)."""
    folder = photo_folder(profile_dir)
    if not folder:
        return [], []
    photos, skipped = [], []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if name.startswith(".") or name in ("HINWEIS.md", "README.md") or not os.path.isfile(path):
            continue
        if name.lower().startswith(SIGNATURE_PREFIX):
            continue
        if os.path.splitext(name)[1].lower() in PHOTO_FORMATS:
            photos.append(path)
        else:
            skipped.append(name)
    return sorted(photos, key=os.path.getmtime, reverse=True), skipped


def signature_file(profile_dir):
    """Newest signature file (Unterschrift*.jpg/.jpeg/.png) or None."""
    folder = photo_folder(profile_dir)
    if not folder:
        return None
    hits = [os.path.join(folder, n) for n in os.listdir(folder)
            if n.lower().startswith(SIGNATURE_PREFIX)
            and os.path.splitext(n)[1].lower() in PHOTO_FORMATS
            and os.path.isfile(os.path.join(folder, n))]
    return max(hits, key=os.path.getmtime) if hits else None


def check_photo(path, root, profile_dir):
    """Absolute path of an allowed photo; ValueError with the reason otherwise.

    `path` is relative to the project root (as in the draft) or absolute.
    Only files directly inside the picture folder of profil/ are allowed.
    """
    folder = photo_folder(profile_dir)
    if not folder:
        raise ValueError(f"Kein Bilder-Ordner in {profile_dir} gefunden.")
    full = os.path.realpath(path if os.path.isabs(path) else os.path.join(root, path))
    if os.path.dirname(full) != os.path.realpath(folder):
        raise ValueError(f"Foto '{path}' liegt nicht direkt in {os.path.relpath(folder, root)}/.")
    if os.path.splitext(full)[1].lower() not in PHOTO_FORMATS:
        raise ValueError(f"Foto '{path}': Format nicht unterstuetzt ({', '.join(PHOTO_FORMATS)}).")
    if not os.path.isfile(full):
        raise ValueError(f"Foto '{path}' existiert nicht.")
    return full
