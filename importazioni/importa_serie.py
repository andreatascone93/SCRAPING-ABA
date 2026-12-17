"""Mette in bozza nella Divulgazione di Postilla i caroselli di una serie preparata fuori dall'app.

Uso (dalla cartella dell'app):  uv run --quiet python <percorso>/importa_serie.py <percorso>/<file>.json [AAAA-Wnn]
(lo script può stare anche fuori dall'app: usa la cartella corrente se contiene app/divulgazione.py)

Il file contiene {"serie": {...come in Linea editoriale...}, "post": [post nel formato di dati/divulgazione]}.
I post vanno nella settimana indicata (predefinita: quella corrente) come «Fuori piano», stato bozza.
Un post già importato (stesso campo «importato») non viene duplicato. Niente viene pubblicato.
"""
import json
import sys
from pathlib import Path

_qui = Path.cwd()
RADICE = _qui if (_qui / "app" / "divulgazione.py").exists() else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "app"))

import divulgazione as dv  # noqa: E402


def gia_importati() -> set[str]:
    out = set()
    for f in dv.cartella().glob("*-W*.json"):
        for p in (dv.leggi(f.stem) or {}).get("post") or []:
            if p.get("importato"):
                out.add(p["importato"])
    return out


def main() -> None:
    dati = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    sid = sys.argv[2] if len(sys.argv) > 2 else dv.settimana_di()
    serie_id = None
    se = dati.get("serie")
    if se and hasattr(dv, "salva_serie"):          # la linea editoriale c'è solo dalla PR 40
        esistente = next((x for x in dv.serie_tutte() if x["nome"].strip().lower() == se["nome"].strip().lower()), None)
        if esistente:
            se = {**se, "id": esistente["id"]}
        serie_id = dv.salva_serie(se)["id"]
        print(f"Serie «{se['nome']}» salvata (id {serie_id}, {len(se['episodi'])} episodi)")
    fatti = gia_importati()
    nuovi = 0
    for p in dati["post"]:
        if p["importato"] in fatti:
            print(f"già presente: {p['importato']}")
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
    print(f"Fatto: {nuovi} post nuovi nella settimana {sid} ({dv.etichetta_settimana(sid)}), fuori piano, in bozza.")


if __name__ == "__main__":
    main()
