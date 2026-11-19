"""Riviste seguite per il report giornaliero (salvate in dati/riviste.json)."""

from __future__ import annotations

import json
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DATI = BASE_DIR / "dati"
FILE = DATI / "riviste.json"
UA = {"User-Agent": "ABA-Libreria/1.0"}

# ISSN verificati su Crossref e OpenAlex (novembre 2026)
PREDEFINITE = [
    {"nome": "Journal of Applied Behavior Analysis", "issn": ["0021-8855", "1938-3703"]},
    {"nome": "Journal of the Experimental Analysis of Behavior", "issn": ["0022-5002", "1938-3711"]},
    {"nome": "Behavior Analysis in Practice", "issn": ["1998-1929", "2196-8934"]},
    {"nome": "The Analysis of Verbal Behavior", "issn": ["0889-9401", "2196-8926"]},
    {"nome": "Behavioral Interventions", "issn": ["1072-0847", "1099-078X"]},
    {"nome": "Perspectives on Behavior Science", "issn": ["2520-8969", "2520-8977"]},
    {"nome": "Behavior Modification", "issn": ["0145-4455", "1552-4167"]},
    {"nome": "Education and Treatment of Children", "issn": ["0748-8491", "1934-8924"]},
]


def elenco() -> list[dict]:
    if not FILE.exists():
        salva([{**r, "attiva": True} for r in PREDEFINITE])
    return json.loads(FILE.read_text(encoding="utf-8"))


def salva(riviste: list[dict]) -> None:
    DATI.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(riviste, ensure_ascii=False, indent=2), encoding="utf-8")


def attiva(issn: str, valore: bool) -> None:
    riviste = elenco()
    for r in riviste:
        if issn in r["issn"]:
            r["attiva"] = valore
    salva(riviste)


def rimuovi(issn: str) -> None:
    salva([r for r in elenco() if issn not in r["issn"]])


def aggiungi(nome: str, issn: list[str]) -> None:
    riviste = elenco()
    if any(set(issn) & set(r["issn"]) for r in riviste):
        return
    riviste.append({"nome": nome, "issn": issn, "attiva": True})
    salva(riviste)


def cerca_rivista(testo: str) -> list[dict]:
    """Cerca una rivista per nome su Crossref (gratuito, senza chiave)."""
    r = requests.get("https://api.crossref.org/journals", params={"query": testo, "rows": 10},
                     headers=UA, timeout=20)
    r.raise_for_status()
    out = []
    for j in r.json()["message"].get("items", []):
        if j.get("ISSN"):
            out.append({"nome": j.get("title", ""), "issn": j["ISSN"], "editore": j.get("publisher", ""),
                        "articoli": (j.get("counts") or {}).get("total-dois", 0)})
    return sorted(out, key=lambda x: -x["articoli"])
