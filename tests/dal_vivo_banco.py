"""Prova dal vivo del banco del post: Claude vero, su una COPIA delle bozze (i post veri non vengono toccati).

    uv run python tests/dal_vivo_banco.py [id del post] [--bozze /percorso/di/un/bozze.json]

Fa quattro richieste come le farebbe Andrea dal banco e per ognuna scrive quanti secondi passano prima che
arrivi il testo e prima della fine, cosa ha risposto Claude e se le proposte, una volta accettate, hanno fatto
quello che era stato chiesto:

1. una scheda sola da rendere più chiara (passo rapido): deve cambiare solo quella;
2. una scheda nuova con un esempio subito dopo una scheda indicata col suo titolo: deve finire lì, non in fondo;
3. una scheda da dividere in due: una scheda in più, al posto giusto;
4. un parere sull'ordine, senza modifiche: nessuna proposta.

Non è una prova automatica (il nome non comincia per `test`): costa quattro richieste del piano Claude.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import schede  # noqa: E402

SID = "bozze"


def post(pid: str) -> dict:
    return dv._trova(bozze.bozze(), pid)


def chiedi(pid: str, richiesta: str, ambito: str = "", passo: str = "") -> dict:
    """Una richiesta a Claude, con i tempi. Le proposte restano in attesa sul post (della copia)."""
    inizio = time.monotonic()
    primo: list[float] = []

    def avanzamento(_frazione, messaggio=""):
        if not primo and messaggio and not messaggio.startswith(("Claude legge", "Claude sta ragionando", "Fatto")):
            primo.append(time.monotonic() - inizio)

    try:
        schede.chiedi(SID, pid, richiesta, ambito, passo, avanzamento)
    except Exception as e:  # noqa: BLE001  (qui interessa qualunque errore, con il suo dettaglio)
        return {"errore": f"{type(e).__name__}: {e}", "dettaglio": str(getattr(e, "dettaglio", ""))[:800],
                "secondi": round(time.monotonic() - inizio, 1)}
    p = post(pid)
    ops = (p.get("proposta") or {}).get("operazioni") or []
    return {"secondi": round(time.monotonic() - inizio, 1), "primo_testo_dopo": round(primo[0], 1) if primo else None,
            "risposta": p["conversazione"][-1]["testo"],
            "proposte": [{"tipo": o["tipo"], **{k: o[k] for k in ("scheda", "dopo", "schede") if k in o},
                          **({"titolo": o["titolo"]} if o.get("titolo") else {}),
                          **({"parole": len(str(o["testo"]).split())} if o.get("testo") else {}),
                          **({"parti": [x.get("titolo", "") for x in o["parti"]]} if o.get("parti") else {})} for o in ops]}


def accetta(pid: str) -> list[str]:
    try:
        return schede.decidi(SID, pid, "tutte", True).get("saltate") or []
    except dv.NonSiPuo as e:
        return [str(e)]


def stato(pid: str) -> list[tuple[str, str, str]]:
    return [(x["id"], x.get("titolo") or "", x.get("testo") or "") for x in post(pid)["slide"]]


def prove(pid: str) -> list[dict]:
    esiti = []

    def chiudi(nome: str, r: dict, note: list[str]) -> None:
        r.update({"prova": nome, "esito": "errore" if r.get("errore") else "da guardare" if note else "ok", "note": note})
        esiti.append(r)
        print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)

    # 1. una scheda sola, passo rapido
    prima = stato(pid)
    bersaglio = prima[1][0]
    r = chiedi(pid, "Rendila più chiara e scorrevole, senza cambiarne il contenuto.", ambito=bersaglio)
    note = []
    if not r.get("errore"):
        if not r["proposte"]:
            note.append("nessuna proposta")
        note += [f"non applicata: {x}" for x in accetta(pid)] if r["proposte"] else []
        dopo = stato(pid)
        if [x[0] for x in dopo] != [x[0] for x in prima]:
            note.append("è cambiato il numero o l'ordine delle schede")
        altre = [a[0] for a, b in zip(prima, dopo) if a != b and a[0] != bersaglio]
        if altre:
            note.append(f"sono cambiate anche altre schede: {altre}")
        if dict((x[0], x[2]) for x in dopo).get(bersaglio) == prima[1][2] and r["proposte"]:
            note.append("il testo della scheda non è cambiato")
    chiudi("una scheda più chiara (rapido)", r, note)

    # 2. una scheda nuova in un punto preciso, indicato col titolo
    prima = stato(pid)
    k = min(2, len(prima) - 2)
    r = chiedi(pid, f"Aggiungi una scheda con un esempio concreto subito dopo quella intitolata «{prima[k][1]}».")
    note = []
    if not r.get("errore"):
        if not any(o["tipo"] == "aggiungi" for o in r["proposte"]):
            note.append("nessuna proposta di aggiunta")
        note += [f"non applicata: {x}" for x in accetta(pid)] if r["proposte"] else []
        dopo = stato(pid)
        nuove = [i for i, x in enumerate(dopo) if x[0] not in {y[0] for y in prima}]
        if len(dopo) != len(prima) + 1:
            note.append(f"le schede sono passate da {len(prima)} a {len(dopo)}")
        elif nuove != [k + 1]:
            note.append(f"la scheda nuova è al posto {nuove[0] + 1 if nuove else '?'}, doveva essere al {k + 2}")
    chiudi("una scheda nuova dopo una scheda precisa", r, note)

    # 3. dividere la scheda più lunga
    prima = stato(pid)
    lunga = max(prima, key=lambda x: len(x[2]))[0]
    r = chiedi(pid, "Questa scheda dice troppe cose: dividila in due.", ambito=lunga)
    note = []
    if not r.get("errore"):
        if not any(o["tipo"] == "dividi" for o in r["proposte"]):
            note.append("nessuna proposta di divisione")
        note += [f"non applicata: {x}" for x in accetta(pid)] if r["proposte"] else []
        dopo = stato(pid)
        if len(dopo) != len(prima) + 1:
            note.append(f"le schede sono passate da {len(prima)} a {len(dopo)}")
        elif [x[0] for x in dopo].index(lunga) != [x[0] for x in prima].index(lunga):
            note.append("la scheda divisa ha cambiato posto")
    chiudi("una scheda divisa in due", r, note)

    # 4. un parere, senza modifiche
    r = chiedi(pid, "L'ordine delle schede regge? Rispondi in due righe, senza proporre modifiche.", passo="rapido")
    chiudi("un parere senza modifiche", r, ["ha proposto modifiche anche se non richieste"] if r.get("proposte") else [])
    return esiti


def main() -> int:
    argomenti = [a for a in sys.argv[1:] if not a.startswith("--")]
    sorgente = Path(sys.argv[sys.argv.index("--bozze") + 1]) if "--bozze" in sys.argv else dv.cartella() / "bozze.json"
    if "--bozze" in sys.argv:
        argomenti = [a for a in argomenti if a != str(sorgente)]
    if not sorgente.exists():
        print(f"Non trovo {sorgente}")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "divulgazione"
        copia.mkdir()
        shutil.copy(sorgente, copia / "bozze.json")
        with mock.patch.object(dv, "cartella", lambda: copia):
            adatti = [p for p in bozze.bozze()["post"] if p.get("stato") != "idea" and len(p.get("slide") or []) >= 4]
            if not adatti:
                print("Nessun post con almeno quattro schede su cui provare.")
                return 2
            pid = argomenti[0] if argomenti and any(p["id"] == argomenti[0] for p in adatti) else adatti[0]["id"]
            with dv._blocco:                       # le schede prendono il loro id, come quando si apre il banco
                tutte = bozze.bozze()
                if schede.assicura_id(dv._trova(tutte, pid)["slide"]):
                    dv._scrivi(tutte)
            p = post(pid)
            claude = shutil.which("claude")
            versione = subprocess.run([claude, "--version"], capture_output=True, text=True, timeout=30).stdout.strip() if claude else "?"
            print(json.dumps({"post": pid, "titolo": p.get("gancio"), "schede": len(p["slide"]), "modello": dv.modello_scrittura(),
                              "claude_code": versione, "lavoro_su": str(copia)}, ensure_ascii=False), flush=True)
            esiti = prove(pid)
    buone = sum(e["esito"] == "ok" for e in esiti)
    print(f"\nRIASSUNTO: {buone} prove su {len(esiti)} a posto. Tempi: "
          + ", ".join(f"{e['prova']}: {e['secondi']} s" + (f" (primo testo dopo {e['primo_testo_dopo']} s)" if e.get("primo_testo_dopo") else "")
                      for e in esiti))
    return 0 if buone == len(esiti) else 1


if __name__ == "__main__":
    sys.exit(main())
