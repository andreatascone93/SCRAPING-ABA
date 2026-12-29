"""Impostazioni dell'app, salvate in `impostazioni.json` (fuori dalla libreria e da git)."""

import json
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "impostazioni.json"
PREDEFINITE = {"email_unpaywall": "", "email_crossref": "", "openalex_api_key": "", "report_attivo": True, "report_ora": "20:00", "motore_ia": "claude",
               "cartella_libreria": "",      # vuota = ~/ABA Libreria/Libreria
               "riprova_pdf": True,          # ogni giorno, col report, riprovo i PDF degli articoli da procurare
               "claude_modo": "veloce",      # veloce | accurato | claude_code (vedi motori.MODI_CLAUDE)
               "consumi_auto": True}         # la barra dei consumi del piano si aggiorna da sola (vedi consumi.py)


def leggi() -> dict:
    try:
        return {**PREDEFINITE, **json.loads(FILE.read_text(encoding="utf-8"))}
    except (OSError, json.JSONDecodeError):
        return dict(PREDEFINITE)


def salva(valori: dict) -> None:
    FILE.write_text(json.dumps({**leggi(), **valori}, ensure_ascii=False, indent=2), encoding="utf-8")
