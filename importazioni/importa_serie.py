"""Mette in bozza nella Divulgazione di Postilla i caroselli di una serie preparata fuori dall'app.

Uso (dalla cartella dell'app):  uv run --quiet python <percorso>/importa_serie.py <percorso>/<file>.json [AAAA-Wnn]
(lo script può stare anche fuori dall'app: usa la cartella corrente se contiene app/divulgazione.py)

Il file contiene {"serie": {...come in Linea editoriale...}, "post": [post nel formato di dati/divulgazione]}.
Dove vanno i post nuovi: nella settimana indicata, se c'è; altrimenti nelle bozze senza data (dati/divulgazione/
bozze.json, dalla PR 42) o, nelle versioni senza bozze, nella settimana corrente come «Fuori piano». Stato bozza.

Un post già importato (stesso campo «importato») non viene duplicato, ovunque si trovi: in una settimana, nelle
bozze o nel cestino (un post cestinato da Andrea non torna). Se la linea editoriale c'è (dalla PR 40), la serie
viene creata o aggiornata e i post già importati ricevono serie ed episodio. Niente viene pubblicato.

Chiavi facoltative del file:
- "collega_a_serie": "Nome" al posto di "serie": collega i post a una serie che esiste già, senza riscriverla
  (episodi e descrizione restano come li ha lasciati Andrea).
- "correzioni": [{"importato", "campo", "da", "a"}]: cambia un campo di un post già importato solo se contiene
  ancora esattamente il testo "da" (se Andrea l'ha già modificato, non lo tocca e lo dice).
- "sostituisce": "<importato di un post esistente>" dentro un post: invece di aggiungerlo, ne mette il testo
  (gancio, slide, didascalia, fonti...) al posto di quel post, che tiene id, serie, episodio, numero e stato e da
  quel momento ha il nuovo «importato». Rilanciare il file non fa più nulla. Se il post da sostituire non c'è
  (o è nel cestino), non aggiunge niente e lo dice.
"""
import json
import sys
from pathlib import Path

_qui = Path.cwd()
RADICE = _qui if (_qui / "app" / "divulgazione.py").exists() else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "app"))

import divulgazione as dv  # noqa: E402

BOZZE, CESTINO = getattr(dv, "BOZZE", "bozze"), getattr(dv, "CESTINO", "cestino")
CI_SONO_LE_BOZZE = BOZZE in getattr(dv, "CONTENITORI", ())


def _leggi(nome: str) -> dict | None:
    try:
        return json.loads((dv.cartella() / f"{nome}.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _contenitori() -> list[str]:
    """Dove possono stare i post: le settimane e, se esistono, bozze e cestino."""
    c = dv.cartella()
    nomi = sorted(f.stem for f in c.glob("*-W*.json"))
    return nomi + [n for n in (BOZZE, CESTINO) if (c / f"{n}.json").exists()]


def gia_importati() -> dict[str, str]:
    """Campo «importato» -> dove sta il post (settimana, bozze o cestino)."""
    out = {}
    for nome in _contenitori():
        for p in (_leggi(nome) or {}).get("post") or []:
            if p.get("importato"):
                out[p["importato"]] = nome
    return out


def _dai_la_serie(serie_id: str, episodi: dict[str, int]) -> int:
    """Aggiunge serie ed episodio ai post già importati (non a quelli nel cestino). Restituisce quanti."""
    n = 0
    with dv._blocco:
        for nome in _contenitori():
            if nome == CESTINO:
                continue
            s = _leggi(nome)
            cambiati = 0
            for p in (s or {}).get("post") or []:
                ep = episodi.get(p.get("importato"))
                if ep is not None and (p.get("serie") != serie_id or p.get("episodio") != ep):
                    p["serie"], p["episodio"] = serie_id, ep
                    cambiati += 1
            if cambiati:
                dv._scrivi(s)
                n += cambiati
    return n


def _correggi(c: dict) -> str:
    """Cambia un campo di un post importato solo se ha ancora il testo di partenza."""
    with dv._blocco:
        for nome in _contenitori():
            if nome == CESTINO:
                continue
            s = _leggi(nome)
            for p in (s or {}).get("post") or []:
                if p.get("importato") != c["importato"]:
                    continue
                if p.get(c["campo"]) == c["a"]:
                    return f"correzione già fatta: {c['importato']} ({c['campo']})"
                if p.get(c["campo"]) != c["da"]:
                    return f"NON corretto, è stato modificato a mano: {c['importato']} ({c['campo']})"
                p[c["campo"]] = c["a"]
                dv._scrivi(s)
                return f"corretto: {c['importato']} ({c['campo']}, {nome})"
    return f"non trovato (o nel cestino): {c['importato']}"


TIENI = {"id", "creato", "serie", "episodio", "numero", "stato"}


def _sostituisci(vecchio: str, nuovo: dict) -> str:
    """Mette il testo di «nuovo» nel post importato come «vecchio», tenendo il suo posto nella serie."""
    with dv._blocco:
        for nome in _contenitori():
            if nome == CESTINO:
                continue
            s = _leggi(nome)
            for p in (s or {}).get("post") or []:
                if p.get("importato") != vecchio:
                    continue
                for k, v in nuovo.items():
                    if k not in TIENI and k != "sostituisce":
                        p[k] = v
                p["modificato"] = dv._ora()
                dv._scrivi(s)
                return f"sostituito: N°{p.get('numero')} {p['gancio']} (id {p.get('id')}, {nome}; prima era {vecchio})"
    return f"da sostituire non trovato (o nel cestino): {vecchio}. Non aggiungo nulla"


def _dove(sid: str) -> str:
    if sid == BOZZE:
        return "nelle bozze, senza data"
    return f"nella settimana {sid} ({dv.etichetta_settimana(sid)}), fuori piano"


def main() -> None:
    dati = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if len(sys.argv) > 2:
        sid = sys.argv[2]
    else:
        sid = BOZZE if CI_SONO_LE_BOZZE else dv.settimana_di()
    serie_id = None
    se = dati.get("serie")
    if se and hasattr(dv, "salva_serie"):          # la linea editoriale c'è solo dalla PR 40
        esistente = next((x for x in dv.serie_tutte() if x["nome"].strip().lower() == se["nome"].strip().lower()), None)
        if esistente:
            se = {**se, "id": esistente["id"]}
        serie_id = dv.salva_serie(se)["id"]
        print(f"Serie «{se['nome']}» salvata (id {serie_id}, {len(se['episodi'])} episodi)")
    elif dati.get("collega_a_serie") and hasattr(dv, "serie_tutte"):
        nome = dati["collega_a_serie"].strip().lower()
        esistente = next((x for x in dv.serie_tutte() if x["nome"].strip().lower() == nome), None)
        if esistente:
            serie_id = esistente["id"]
            print(f"Collego alla serie «{esistente['nome']}» (id {serie_id}), senza modificarla")
        else:
            print(f"La serie «{dati['collega_a_serie']}» non c'è: i post restano senza serie")
    fatti = gia_importati()
    if serie_id:
        episodi = {p["importato"]: p["episodio"] for p in dati["post"]
                   if p["importato"] in fatti and fatti[p["importato"]] != CESTINO and isinstance(p.get("episodio"), int)}
        if episodi:
            print(f"Serie ed episodio aggiunti a {_dai_la_serie(serie_id, episodi)} post già importati")
    nuovi = 0
    for p in dati["post"]:
        if p.get("sostituisce") and p["importato"] not in fatti:
            print(_sostituisci(p["sostituisce"], p))
            continue
        if p["importato"] in fatti:
            dove = fatti[p["importato"]]
            print(f"già presente: {p['importato']} ({'nel cestino: resta lì' if dove == CESTINO else dove})")
            continue
        p = dict(p, id=dv.uuid.uuid4().hex[:8], creato=dv._ora())
        if serie_id:
            p["serie"] = serie_id
        else:
            p.pop("serie", None)
            p.pop("episodio", None)
        dv._metti(sid, p, None)
        nuovi += 1
        print(f"in bozza: N°{p.get('numero')} {p['gancio']}")
    print(f"Fatto: {nuovi} post nuovi {_dove(sid)}, in bozza.")
    for c in dati.get("correzioni") or []:
        print(_correggi(c))


if __name__ == "__main__":
    main()
