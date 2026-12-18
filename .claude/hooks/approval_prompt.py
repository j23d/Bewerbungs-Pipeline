# -*- coding: utf-8 -*-
"""Approval hook (UserPromptSubmit; standard library only).

The human approves by typing a chat message that consists ONLY of
"Freigabe" or "Freigabe <firma>" (case-insensitive). This hook sees the typed
message before Claude does and writes freigabe.txt with the SHA-256 of the
current 04_entwurf.md.

Claude cannot forge this path: UserPromptSubmit fires only for real user
input, and quality_gate.py denies Claude any access to freigabe.txt and to
this script.

Target run: newest run with passed QA for the current draft and without a
valid approval (with <firma>: only runs whose directory name ends in
-<firma>).

The hook never blocks the message. Its stdout reaches Claude as context
(confirmation, or the reason why no approval was written).
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib  # noqa: E402

RE_COMMAND = re.compile(r"^\s*freigabe(?:\s+([a-z0-9][a-z0-9-]*))?\s*[.!]?\s*$", re.IGNORECASE)


def write_approval(run_dir, message):
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    content = (
        f"entwurf_sha256: {gate_lib.draft_hash(run_dir)}\n"
        f"zeitpunkt: {now}\n"
        f"quelle: UserPromptSubmit-Hook (vom Menschen getippte Nachricht)\n"
        f"nachricht: {message.strip()}\n"
    )
    with open(os.path.join(run_dir, gate_lib.APPROVAL), "w", encoding="utf-8") as f:
        f.write(content)


def main(raw, runs_dir=gate_lib.RUNS):
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0
    prompt = payload.get("prompt") or ""
    m = RE_COMMAND.match(prompt)
    if not m:
        return 0
    company = m.group(1)
    candidates = gate_lib.approvable_runs(runs_dir, company)
    if not candidates:
        suffix = f" fuer Firma '{company}'" if company else ""
        print(f"[Freigabe-Hook] Freigabe-Befehl erkannt, aber kein freigabefaehiger "
              f"Lauf{suffix} gefunden (QA fuer aktuellen Entwurf bestanden und noch "
              f"keine gueltige Freigabe). Es wurde NICHTS freigegeben. Teile das dem "
              f"Menschen mit.")
        return 0
    target = candidates[0]
    write_approval(target, prompt)
    rel = os.path.relpath(target, os.path.dirname(runs_dir))
    print(f"[Freigabe-Hook] FREIGABE ERTEILT fuer {rel} "
          f"(04_entwurf.md sha256 {gate_lib.draft_hash(target)[:12]}...). "
          f"Stufe 6 (Rendering) darf jetzt laufen.")
    if len(candidates) > 1:
        others = ", ".join(os.path.basename(k) for k in candidates[1:])
        print(f"[Freigabe-Hook] Hinweis: weitere freigabefaehige Laeufe offen: {others}. "
              f"Fuer diese 'Freigabe <firma>' tippen.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin.read()))
