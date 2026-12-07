# -*- coding: utf-8 -*-
"""Freigabe-Hook (UserPromptSubmit; nur Standardbibliothek).

Der Mensch erteilt die Freigabe, indem er im Chat eine Nachricht tippt, die
NUR aus "Freigabe" bzw. "Freigabe <firma>" besteht (Gross-/Kleinschreibung
egal). Dieser Hook sieht die getippte Nachricht, bevor Claude sie sieht, und
schreibt freigabe.txt mit dem SHA-256 des aktuellen 04_entwurf.md.

Claude kann diesen Weg nicht fälschen: UserPromptSubmit feuert nur fuer echte
Nutzer-Eingaben, und quality_gate.py verbietet Claude jeden Zugriff auf
freigabe.txt und auf dieses Skript.

Ziel-Lauf: neuester Lauf mit bestandener QA fuer den aktuellen Entwurf und
ohne gueltige Freigabe (bei Angabe von <firma>: nur Laeufe, deren
Verzeichnisname auf -<firma> endet).

Der Hook blockiert die Nachricht nie. Seine stdout-Ausgabe erreicht Claude als
Kontext (Bestaetigung oder Grund, warum keine Freigabe geschrieben wurde).
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib  # noqa: E402

RE_BEFEHL = re.compile(r"^\s*freigabe(?:\s+([a-z0-9][a-z0-9-]*))?\s*[.!]?\s*$", re.IGNORECASE)


def schreibe_freigabe(run_dir, nachricht):
    jetzt = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    inhalt = (
        f"entwurf_sha256: {gate_lib.entwurf_hash(run_dir)}\n"
        f"zeitpunkt: {jetzt}\n"
        f"quelle: UserPromptSubmit-Hook (vom Menschen getippte Nachricht)\n"
        f"nachricht: {nachricht.strip()}\n"
    )
    with open(os.path.join(run_dir, gate_lib.FREIGABE), "w", encoding="utf-8") as f:
        f.write(inhalt)


def main(raw, runs_dir=gate_lib.RUNS):
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0
    prompt = payload.get("prompt") or ""
    m = RE_BEFEHL.match(prompt)
    if not m:
        return 0
    firma = m.group(1)
    kandidaten = gate_lib.freigabefaehige_laeufe(runs_dir, firma)
    if not kandidaten:
        zusatz = f" fuer Firma '{firma}'" if firma else ""
        print(f"[Freigabe-Hook] Freigabe-Befehl erkannt, aber kein freigabefaehiger "
              f"Lauf{zusatz} gefunden (QA fuer aktuellen Entwurf bestanden und noch "
              f"keine gueltige Freigabe). Es wurde NICHTS freigegeben. Teile das dem "
              f"Menschen mit.")
        return 0
    ziel = kandidaten[0]
    schreibe_freigabe(ziel, prompt)
    rel = os.path.relpath(ziel, os.path.dirname(runs_dir))
    print(f"[Freigabe-Hook] FREIGABE ERTEILT fuer {rel} "
          f"(04_entwurf.md sha256 {gate_lib.entwurf_hash(ziel)[:12]}...). "
          f"Stufe 6 (Rendering) darf jetzt laufen.")
    if len(kandidaten) > 1:
        andere = ", ".join(os.path.basename(k) for k in kandidaten[1:])
        print(f"[Freigabe-Hook] Hinweis: weitere freigabefaehige Laeufe offen: {andere}. "
              f"Fuer diese 'Freigabe <firma>' tippen.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin.read()))
