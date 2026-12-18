# -*- coding: utf-8 -*-
"""Stage 5: Stores the QA result versioned and enforces the rules.

Takes the JSON of the qa-reviewer subagent, merges it with the keyword
measurement (05_keywords.json from ats_check.py --mode draft), recomputes
"bestanden" by rule and writes:

  <run>/05_qa_<n>.json   (round n, immutable)
  <run>/05_qa.json       (copy of the latest round; read by the quality gate)

Rules:
  * bestanden = false on a finding of severity "hoch", on any hallucination,
    or on a keyword that 02_abgleich.md backs but the draft lacks.
  * Both inputs must belong to the CURRENT 04_entwurf.md (hash).
  * At most 3 failed rounds; then exit 5 = stop, report to the human.
    Counted since the last passed round: a later touch-up (skill
    'nachbessern') starts with a fresh allowance.

The JSON keys stay German (user-facing run data, also used by qa-reviewer).

Usage:
  uv run .claude/scripts/save_qa.py --run runs/<run> --qa-json <file|->

Exit: 0 = passed, 4 = failed (back to stage 4),
      5 = failed and limit reached (stop), 1 = input error.
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
import gate_lib  # noqa: E402

MAX_FAILED_ROUNDS = 3
CATEGORIES = {"stil", "vollstaendigkeit", "halluzination"}
SEVERITIES = {"hoch", "mittel", "niedrig"}


class InputError(Exception):
    pass


def load_qa(source):
    text = sys.stdin.read() if source == "-" else open(source, encoding="utf-8").read()
    # The subagent may return a ```json block -> extract it.
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise InputError("Kein JSON-Objekt im QA-Ergebnis gefunden.")
    try:
        qa = json.loads(m.group(0))
    except ValueError as e:
        raise InputError(f"QA-JSON ungueltig: {e}") from e
    if not isinstance(qa.get("bestanden"), bool):
        raise InputError("Feld 'bestanden' fehlt oder ist kein Boolean.")
    findings = qa.get("findings", [])
    if not isinstance(findings, list):
        raise InputError("Feld 'findings' ist keine Liste.")
    for i, f in enumerate(findings):
        if f.get("kategorie") not in CATEGORIES:
            raise InputError(f"Finding {i}: kategorie muss eine von {sorted(CATEGORIES)} sein.")
        if f.get("schwere") not in SEVERITIES:
            raise InputError(f"Finding {i}: schwere muss eine von {sorted(SEVERITIES)} sein.")
    return qa


def load_keywords(run_dir, draft_sha):
    path = os.path.join(run_dir, "05_keywords.json")
    if not os.path.isfile(path):
        raise InputError("05_keywords.json fehlt. Zuerst "
                         "'uv run .claude/scripts/ats_check.py --mode draft ...' ausfuehren.")
    with open(path, encoding="utf-8") as f:
        kw = json.load(f)
    if kw.get("entwurf_sha256") != draft_sha:
        raise InputError("05_keywords.json gehoert nicht zum aktuellen 04_entwurf.md. "
                         "ats_check.py --mode draft erneut ausfuehren.")
    return kw


def previous_rounds(run_dir):
    rounds = []
    for path in glob.glob(os.path.join(run_dir, "05_qa_*.json")):
        m = re.search(r"05_qa_(\d+)\.json$", path)
        if m:
            with open(path, encoding="utf-8") as f:
                rounds.append((int(m.group(1)), json.load(f)))
    return sorted(rounds, key=lambda r: r[0])


def failed_since_last_pass(rounds):
    """Number of failed rounds after the last passed one."""
    n = 0
    for _, r in reversed(rounds):
        if r.get("bestanden"):
            break
        n += 1
    return n


def save(run_dir, qa, kw):
    draft_sha = gate_lib.draft_hash(run_dir)
    findings = list(qa.get("findings", []))
    for word in kw.get("belegt_fehlend", []):
        findings.append({
            "kategorie": "ats",
            "schwere": "hoch",
            "beschreibung": f"Keyword '{word}' ist laut 02_abgleich.md belegt, fehlt aber im Entwurf.",
            "fix-vorschlag": "Belegtes Keyword in passender, wahrer Formulierung aufnehmen.",
        })
    passed = (
        qa["bestanden"] is True
        and not any(f["schwere"] == "hoch" for f in findings)
        and not any(f["kategorie"] == "halluzination" for f in findings)
    )
    rounds = previous_rounds(run_dir)
    n = (rounds[-1][0] + 1) if rounds else 1
    failed = 0 if passed else 1 + failed_since_last_pass(rounds)

    result = {
        "bestanden": passed,
        "runde": n,
        "fehlrunden": failed,
        "entwurf_sha256": draft_sha,
        "findings": findings,
        "keywords": {
            "score_gemessen": kw.get("ats_score_gemessen"),
            "belegt_fehlend": kw.get("belegt_fehlend", []),
            "unbelegt_fehlend": kw.get("unbelegt_fehlend", []),
        },
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    for name in (f"05_qa_{n}.json", gate_lib.QA):
        with open(os.path.join(run_dir, name), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--qa-json", required=True, help="file with the QA JSON or '-' for stdin")
    args = ap.parse_args(argv)

    try:
        draft_sha = gate_lib.draft_hash(args.run)
        if draft_sha is None:
            raise InputError(f"04_entwurf.md fehlt in {args.run}.")
        qa = load_qa(args.qa_json)
        kw = load_keywords(args.run, draft_sha)
    except (InputError, OSError) as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1

    res = save(args.run, qa, kw)
    print(f"QA-Runde {res['runde']}: {'BESTANDEN' if res['bestanden'] else 'NICHT bestanden'} "
          f"({len(res['findings'])} Findings, Fehlrunden {res['fehlrunden']}/{MAX_FAILED_ROUNDS})")
    if res["bestanden"]:
        return 0
    if res["fehlrunden"] >= MAX_FAILED_ROUNDS:
        print("STOP: Limit nicht bestandener QA-Runden erreicht. Bericht an den Menschen.")
        return 5
    print("Zurueck zu Stufe 4 mit den Findings aus 05_qa.json.")
    return 4


if __name__ == "__main__":
    sys.exit(main())
