# -*- coding: utf-8 -*-
"""Stufe 5: Speichert das QA-Ergebnis versioniert und erzwingt die Regeln.

Nimmt das JSON des Subagenten qa-reviewer entgegen, fuehrt es mit der
Keyword-Messung (05_keywords.json aus ats_check.py --modus entwurf) zusammen,
berechnet "bestanden" regelbasiert neu und schreibt:

  <run>/05_qa_<n>.json   (Runde n, unveraenderlich)
  <run>/05_qa.json       (Kopie der letzten Runde; liest das Quality-Gate)

Regeln:
  * bestanden = false bei Finding der Schwere "hoch", jeder Halluzination
    oder einem Keyword, das laut 02_abgleich.md belegt ist, im Entwurf aber fehlt.
  * Beide Eingaben muessen zum AKTUELLEN 04_entwurf.md gehoeren (Hash).
  * Max. 3 nicht bestandene Runden; danach Exit 5 = Stop, Bericht an Menschen.
    Gezaehlt wird seit der letzten bestandenen Runde: Eine spaetere
    Nachbesserung (Skill 'nachbessern') beginnt mit neuem Kontingent.

Aufruf:
  uv run .claude/scripts/qa_speichern.py --run runs/<lauf> --qa-json <datei|->

Exit: 0 = bestanden, 4 = nicht bestanden (zurueck zu Stufe 4),
      5 = nicht bestanden und Limit erreicht (Stop), 1 = Eingabefehler.
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
import gate_lib  # noqa: E402

MAX_FEHLRUNDEN = 3
KATEGORIEN = {"stil", "vollstaendigkeit", "halluzination"}
SCHWEREN = {"hoch", "mittel", "niedrig"}


class Eingabefehler(Exception):
    pass


def lade_qa(quelle):
    text = sys.stdin.read() if quelle == "-" else open(quelle, encoding="utf-8").read()
    # Subagent gibt evtl. einen ```json-Block zurueck -> herausloesen.
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise Eingabefehler("Kein JSON-Objekt im QA-Ergebnis gefunden.")
    try:
        qa = json.loads(m.group(0))
    except ValueError as e:
        raise Eingabefehler(f"QA-JSON ungueltig: {e}") from e
    if not isinstance(qa.get("bestanden"), bool):
        raise Eingabefehler("Feld 'bestanden' fehlt oder ist kein Boolean.")
    findings = qa.get("findings", [])
    if not isinstance(findings, list):
        raise Eingabefehler("Feld 'findings' ist keine Liste.")
    for i, f in enumerate(findings):
        if f.get("kategorie") not in KATEGORIEN:
            raise Eingabefehler(f"Finding {i}: kategorie muss eine von {sorted(KATEGORIEN)} sein.")
        if f.get("schwere") not in SCHWEREN:
            raise Eingabefehler(f"Finding {i}: schwere muss eine von {sorted(SCHWEREN)} sein.")
    return qa


def lade_keywords(run_dir, entwurf_sha):
    pfad = os.path.join(run_dir, "05_keywords.json")
    if not os.path.isfile(pfad):
        raise Eingabefehler("05_keywords.json fehlt. Zuerst "
                            "'uv run .claude/scripts/ats_check.py --modus entwurf ...' ausfuehren.")
    with open(pfad, encoding="utf-8") as f:
        kw = json.load(f)
    if kw.get("entwurf_sha256") != entwurf_sha:
        raise Eingabefehler("05_keywords.json gehoert nicht zum aktuellen 04_entwurf.md. "
                            "ats_check.py --modus entwurf erneut ausfuehren.")
    return kw


def bisherige_runden(run_dir):
    runden = []
    for pfad in glob.glob(os.path.join(run_dir, "05_qa_*.json")):
        m = re.search(r"05_qa_(\d+)\.json$", pfad)
        if m:
            with open(pfad, encoding="utf-8") as f:
                runden.append((int(m.group(1)), json.load(f)))
    return sorted(runden, key=lambda r: r[0])


def seit_letzter_bestandener(runden):
    """Anzahl nicht bestandener Runden nach der letzten bestandenen."""
    n = 0
    for _, r in reversed(runden):
        if r.get("bestanden"):
            break
        n += 1
    return n


def speichere(run_dir, qa, kw):
    entwurf_sha = gate_lib.entwurf_hash(run_dir)
    findings = list(qa.get("findings", []))
    for wort in kw.get("belegt_fehlend", []):
        findings.append({
            "kategorie": "ats",
            "schwere": "hoch",
            "beschreibung": f"Keyword '{wort}' ist laut 02_abgleich.md belegt, fehlt aber im Entwurf.",
            "fix-vorschlag": "Belegtes Keyword in passender, wahrer Formulierung aufnehmen.",
        })
    bestanden = (
        qa["bestanden"] is True
        and not any(f["schwere"] == "hoch" for f in findings)
        and not any(f["kategorie"] == "halluzination" for f in findings)
    )
    runden = bisherige_runden(run_dir)
    n = (runden[-1][0] + 1) if runden else 1
    fehlrunden = 0 if bestanden else 1 + seit_letzter_bestandener(runden)

    ergebnis = {
        "bestanden": bestanden,
        "runde": n,
        "fehlrunden": fehlrunden,
        "entwurf_sha256": entwurf_sha,
        "findings": findings,
        "keywords": {
            "score_gemessen": kw.get("ats_score_gemessen"),
            "belegt_fehlend": kw.get("belegt_fehlend", []),
            "unbelegt_fehlend": kw.get("unbelegt_fehlend", []),
        },
    }
    text = json.dumps(ergebnis, ensure_ascii=False, indent=2)
    for name in (f"05_qa_{n}.json", gate_lib.QA):
        with open(os.path.join(run_dir, name), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    return ergebnis


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--qa-json", required=True, help="Datei mit QA-JSON oder '-' fuer stdin")
    args = ap.parse_args(argv)

    try:
        entwurf_sha = gate_lib.entwurf_hash(args.run)
        if entwurf_sha is None:
            raise Eingabefehler(f"04_entwurf.md fehlt in {args.run}.")
        qa = lade_qa(args.qa_json)
        kw = lade_keywords(args.run, entwurf_sha)
    except (Eingabefehler, OSError) as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1

    erg = speichere(args.run, qa, kw)
    print(f"QA-Runde {erg['runde']}: {'BESTANDEN' if erg['bestanden'] else 'NICHT bestanden'} "
          f"({len(erg['findings'])} Findings, Fehlrunden {erg['fehlrunden']}/{MAX_FEHLRUNDEN})")
    if erg["bestanden"]:
        return 0
    if erg["fehlrunden"] >= MAX_FEHLRUNDEN:
        print("STOP: Limit nicht bestandener QA-Runden erreicht. Bericht an den Menschen.")
        return 5
    print("Zurueck zu Stufe 4 mit den Findings aus 05_qa.json.")
    return 4


if __name__ == "__main__":
    sys.exit(main())
