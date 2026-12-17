"""Il taccuino: note di testo scritte nello Studio accanto al PDF (con la tastiera o con la Pencil, che
sull'iPad diventa testo grazie a Scribble). A differenza del vecchio foglio a mano, Claude le può leggere.

Ci sono due tipi di taccuino, con lo stesso formato:

    <articolo>/Studio/taccuino.json      uno per articolo: ogni nota ricorda la pagina
    dati/taccuini/<slug>.json            uno per argomento («Operanti verbali», «Selezionismo»…), senza pagine

    {"v": 1, "aggiornato": "2026-12-17T09:30:00", "nome": "Operanti verbali",      # "nome" solo per gli argomenti
     "note": {"k3x9q2": {"testo": "...", "pagina": 3, "tipo": "dubbio",
                         "citazione": {"testo": "...", "versione": "or"},          # o null
                         "creata": 1765551900000, "t": 1765551900000},
              "a8d0z1": {"via": true, "t": ...}}}                                   # nota eliminata

`pagina` parte da 0 (si mostra +1). `t` è l'ora (millisecondi) dell'ultima modifica: quando l'iPad torna in
rete, per ogni nota vince la versione più recente, come per i segni di appunti.json. Una nota eliminata resta
come {"via": true}, così l'eliminazione vince anche su un dispositivo che la aveva ancora.

A quali argomenti appartiene una nota: a quelli dell'articolo (i suoi tag) più quelli scritti nel testo con
#argomento (#estinzione, #comportamento_verbale). Le note di un taccuino di argomento appartengono a quell'argomento.

Per il motore della Divulgazione: `note_articolo(uid)` e `note_argomento(nome)` danno le note già pronte.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import libreria as lib
import tag as tg

FILE = "taccuino.json"
CARTELLA = "Studio"
TIPI = {
    "idea": "Idea per un post",
    "dubbio": "Dubbio o critica",
    "pratica": "Esempio dalla pratica",
    "collegamento": "Collegamento",
    "definizione": "Definizione",
}
RE_ID = re.compile(r"^[a-z0-9]{4,20}$")
RE_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
RE_HASHTAG = re.compile(r"(?<![\w&/])#([^\W\d_][\w-]{1,48})", re.UNICODE)
MAX_TESTO = 20000
MAX_CITAZIONE = 4000
MAX_NOTE = 5000
MAX_NOME = 80

_scrittura = threading.Lock()
_cache: dict[str, tuple[float, dict]] = {}


class NoteNonValide(ValueError):
    pass


# --------------------------------------------------------------------------- #
# Dove stanno i taccuini
# --------------------------------------------------------------------------- #

def file_articolo(a: dict) -> Path:
    return lib.LIBRERIA / a["cartella"] / CARTELLA / FILE


def cartella_argomenti() -> Path:
    return lib.DB_PATH.parent / "taccuini"


def slug(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60]


def file_argomento(s: str) -> Path:
    if not RE_SLUG.match(s or ""):
        raise NoteNonValide("nome del taccuino non valido")
    return cartella_argomenti() / f"{s}.json"


# --------------------------------------------------------------------------- #
# Lettura, controllo, unione
# --------------------------------------------------------------------------- #

def vuoto() -> dict:
    return {"v": 1, "aggiornato": None, "note": {}}


def leggi_file(f: Path) -> dict:
    try:
        mt = f.stat().st_mtime
    except OSError:
        return vuoto()
    chiave = str(f)
    c = _cache.get(chiave)
    if c and c[0] == mt:
        return json.loads(json.dumps(c[1]))
    try:
        dati = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(dati, dict) or not isinstance(dati.get("note"), dict):
            raise ValueError
    except FileNotFoundError:
        return vuoto()
    except (OSError, ValueError):
        try:   # file rovinato: lo tengo da parte invece di perderlo
            f.replace(f.with_name(f"taccuino-rovinato-{int(time.time())}.json"))
        except OSError:
            pass
        return vuoto()
    base = vuoto()
    base.update(dati)
    _cache[chiave] = (mt, base)
    return json.loads(json.dumps(base))


def _ora(x) -> int:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or not (0 <= x <= 10 ** 14):
        raise NoteNonValide("ora non valida")
    return int(x)


def _testo(x, massimo: int) -> str:
    if x is None:
        return ""
    if not isinstance(x, str):
        raise NoteNonValide("testo non valido")
    x = x.replace("\r\n", "\n").replace("\x00", "")
    if len(x) > massimo:
        raise NoteNonValide("testo troppo lungo")
    return x


def controlla(corpo, con_pagine: bool = True) -> dict:
    """Controlla le note arrivate dal lettore o dalla pagina Taccuino. Tiene solo i campi conosciuti."""
    if not isinstance(corpo, dict) or not isinstance(corpo.get("note"), dict) or len(corpo["note"]) > MAX_NOTE:
        raise NoteNonValide("formato non valido")
    out = {}
    for k, n in corpo["note"].items():
        if not isinstance(k, str) or not RE_ID.match(k) or not isinstance(n, dict):
            raise NoteNonValide("nota non valida")
        if n.get("via"):
            out[k] = {"via": True, "t": _ora(n.get("t"))}
            continue
        tipo = n.get("tipo") or ""
        if tipo not in TIPI and tipo != "":
            raise NoteNonValide("tipo di nota sconosciuto")
        pagina = n.get("pagina")
        if pagina is not None:
            if not con_pagine or isinstance(pagina, bool) or not isinstance(pagina, int) or not (0 <= pagina <= 9999):
                raise NoteNonValide("pagina non valida")
        cit = n.get("citazione")
        if cit is not None:
            if not isinstance(cit, dict) or cit.get("versione", "or") not in ("or", "it"):
                raise NoteNonValide("citazione non valida")
            ct = _testo(cit.get("testo"), MAX_CITAZIONE).strip()
            cit = {"testo": ct, "versione": cit.get("versione", "or")} if ct else None
        testo = _testo(n.get("testo"), MAX_TESTO)
        t = _ora(n.get("t"))
        out[k] = {"testo": testo, "pagina": pagina, "tipo": tipo, "citazione": cit,
                  "creata": _ora(n.get("creata", t)), "t": t}
    return out


def unisci(salvate: dict, arrivate: dict) -> dict:
    note = dict(salvate)
    for k, v in arrivate.items():
        vecchia = note.get(k)
        if not vecchia or v["t"] >= vecchia.get("t", 0):
            note[k] = v
    return note


def _scrivi(f: Path, dati: dict) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".taccuino-", suffix=".json", dir=f.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as h:
            json.dump(dati, h, ensure_ascii=False, indent=1)
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    _cache.pop(str(f), None)


def _salva_in(f: Path, corpo, con_pagine: bool, nome: str | None = None) -> dict:
    arrivate = controlla(corpo, con_pagine)
    with _scrittura:
        dati = leggi_file(f)
        dati["note"] = unisci(dati.get("note") or {}, arrivate)
        dati["aggiornato"] = datetime.now().isoformat(timespec="seconds")
        if nome:
            dati["nome"] = nome
        _scrivi(f, dati)
    return dati


def leggi(a: dict) -> dict:
    return leggi_file(file_articolo(a))


def salva(a: dict, corpo) -> dict:
    return _salva_in(file_articolo(a), corpo, True)


def vive(dati: dict) -> dict:
    """Le note non eliminate."""
    return {k: n for k, n in (dati.get("note") or {}).items() if not n.get("via")}


def conta(a: dict) -> int:
    f = file_articolo(a)
    if not f.exists():
        return 0
    return len(vive(leggi_file(f)))


# --------------------------------------------------------------------------- #
# Taccuini di argomento
# --------------------------------------------------------------------------- #

def argomenti() -> list[dict]:
    """I taccuini di argomento: [{"slug", "nome", "n"}], in ordine di nome."""
    out = []
    d = cartella_argomenti()
    if not d.is_dir():
        return out
    for f in d.glob("*.json"):
        if not RE_SLUG.match(f.stem):
            continue
        dati = leggi_file(f)
        out.append({"slug": f.stem, "nome": dati.get("nome") or f.stem, "n": len(vive(dati))})
    return sorted(out, key=lambda x: tg._chiave(x["nome"]))


def crea_argomento(nome: str) -> dict:
    nome = re.sub(r"\s+", " ", (nome or "").strip().lstrip("#")).replace("_", " ")
    if not nome or len(nome) > MAX_NOME:
        raise NoteNonValide("scrivi un nome (al massimo 80 caratteri)")
    s = slug(nome)
    if not s:
        raise NoteNonValide("nome non valido")
    f = file_argomento(s)
    with _scrittura:
        if not f.exists():
            _scrivi(f, {**vuoto(), "nome": nome, "aggiornato": datetime.now().isoformat(timespec="seconds")})
    return {"slug": s, "nome": leggi_file(f).get("nome") or nome}


def leggi_argomento(s: str) -> dict | None:
    f = file_argomento(s)
    return leggi_file(f) if f.exists() else None


def salva_argomento(s: str, corpo) -> dict:
    f = file_argomento(s)
    if not f.exists():
        raise FileNotFoundError(s)
    return _salva_in(f, corpo, False)


# --------------------------------------------------------------------------- #
# Argomenti di una nota, ricerca, raccolta per il motore
# --------------------------------------------------------------------------- #

def hashtag(testo: str) -> list[str]:
    """Gli argomenti scritti nel testo: «#comportamento_verbale» -> «comportamento verbale»."""
    visti, out = set(), []
    for m in RE_HASHTAG.finditer(testo or ""):
        h = m.group(1).replace("_", " ").replace("-", " ").strip()
        k = tg._chiave(h)
        if k and k not in visti:
            visti.add(k)
            out.append(h)
    return out


def _norm(s: str) -> str:
    return tg._chiave((s or "").replace("_", " ").replace("-", " "))


def _arricchisci(k: str, n: dict, fonte: dict, tag_fonte: list[str]) -> dict:
    hs = hashtag(n.get("testo", ""))
    gia = {_norm(t) for t in tag_fonte}
    return {"id": k, **n, **fonte, "tipo_nome": TIPI.get(n.get("tipo") or "", ""),
            "hashtag": hs, "argomenti": list(tag_fonte) + [h for h in hs if _norm(h) not in gia]}


def tutte() -> list[dict]:
    """Tutte le note (articoli e argomenti), con da dove vengono. Dalla più recente."""
    out = []
    for a in lib.cerca_articoli():
        f = file_articolo(a)
        if not f.exists():
            continue
        fonte = {"fonte": "articolo", "uid": a["uid"], "titolo": a.get("title") or "Senza titolo", "anno": a.get("year"),
                 "autori": a.get("authors") or []}
        tags = tg.ordina(a.get("tags") or [])
        for k, n in vive(leggi_file(f)).items():
            out.append(_arricchisci(k, n, fonte, tags))
    for x in argomenti():
        dati = leggi_argomento(x["slug"]) or vuoto()
        fonte = {"fonte": "argomento", "slug": x["slug"], "titolo": x["nome"]}
        for k, n in vive(dati).items():
            out.append(_arricchisci(k, n, fonte, [x["nome"]]))
    out.sort(key=lambda n: n.get("t", 0), reverse=True)
    return out


def appartiene(n: dict, argomento: str) -> bool:
    k = _norm(argomento)
    return any(_norm(t) == k for t in n.get("argomenti") or [])


def cerca(q: str = "", argomento: str = "", tipo: str = "", uid: str = "", note: list[dict] | None = None) -> list[dict]:
    """Ricerca per parole (tutte, senza badare ad accenti e maiuscole) nel testo, nella citazione e nel titolo."""
    note = tutte() if note is None else note
    parole = _norm(q).split()
    out = []
    for n in note:
        if argomento and not appartiene(n, argomento):
            continue
        if tipo and (n.get("tipo") or "") != tipo:
            continue
        if uid and n.get("uid") != uid:
            continue
        if parole:
            dove = _norm(" ".join([n.get("testo") or "", (n.get("citazione") or {}).get("testo") or "", n.get("titolo") or "",
                                    " ".join(n.get("argomenti") or [])]))
            if not all(p in dove for p in parole):
                continue
        out.append(n)
    return out


def note_articolo(uid: str) -> list[dict]:
    """Le note di un articolo, in ordine di pagina (per il dossier del motore)."""
    out = cerca(uid=uid)
    out.sort(key=lambda n: (n.get("pagina") if n.get("pagina") is not None else 99999, n.get("creata", 0)))
    return out


def note_argomento(nome: str) -> list[dict]:
    """Le note su un argomento: degli articoli con quel tag, con #argomento e del taccuino di quell'argomento."""
    return cerca(argomento=nome)


def elenco_argomenti(note: list[dict]) -> list[tuple[str, int]]:
    """Gli argomenti presenti nelle note, con quante note ne parlano (per i filtri della pagina)."""
    conta_: dict[str, list] = {}
    for n in note:
        for t in n.get("argomenti") or []:
            k = _norm(t)
            if k not in conta_:
                conta_[k] = [t, 0]
            conta_[k][1] += 1
    return sorted(((v[0], v[1]) for v in conta_.values()), key=lambda x: (-x[1], _norm(x[0])))
