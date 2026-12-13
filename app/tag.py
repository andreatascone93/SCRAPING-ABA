"""Tag a famiglie, messi da Claude, e «I miei interessi».

I tag di un articolo restano in `metadati.json` → "tags" (una lista di nomi), come prima.
Cosa è nuovo:

    dati/tag.json        l'elenco dei tag diviso in famiglie (Tipo di studio, Area, Argomento, Popolazione).
                         Ogni Argomento sta sotto un'Area. Ogni tag ha delle "parole" (soprattutto in inglese)
                         che servono a riconoscere gli articoli trovati in rete e quelli del report.
                         "proposti": argomenti nuovi suggeriti da Claude, che Andrea accetta o scarta.
    dati/interessi.json  i tag scelti come «I miei interessi» (+ la frase scritta a parole, se c'è).
    metadati.json        "tag_ia": quando Claude ha messo i tag e quali. Un articolo con "tag_ia" non viene
                         ritoccato da solo: se Andrea toglie un tag a mano, non torna.

Le raccolte della barra a sinistra sono i tag stessi: un articolo può stare in più raccolte.
Le cartelle sul disco non cambiano.
"""

from __future__ import annotations

import copy
import json
import logging
import re
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import impostazioni
import libreria as lib

log = logging.getLogger("aba.tag")

ORDINE = ["tipo", "area", "argomento", "popolazione"]
TINTE = {"tipo": 280, "area": 155, "argomento": 215, "popolazione": 32}

PREDEFINITI = {
    "famiglie": [
        {"id": "tipo", "nome": "Tipo di studio", "tag": [
            {"nome": "Review", "parole": ["review", "meta-analysis", "meta analysis", "scoping", "synthesis"]},
            {"nome": "Sperimentale", "parole": ["single-case", "single case", "multiple baseline", "reversal design",
                                                "alternating treatment", "multielement"]},
            {"nome": "Studio di gruppo", "parole": ["randomized", "randomised", "controlled trial", "rct",
                                                    "cohort", "group design"]},
            {"nome": "Concettuale", "parole": ["conceptual", "theoretical", "conceptual analysis"]},
            {"nome": "Commento", "parole": ["commentary", "comment on", "reply to", "rejoinder"]},
            {"nome": "Survey", "parole": ["survey", "questionnaire"]},
            {"nome": "Protocollo", "parole": ["study protocol"]},
        ]},
        {"id": "area", "nome": "Area", "tag": [
            {"nome": "Riduzione", "parole": ["problem behavior", "problem behaviour", "challenging behavior",
                                             "stereotypy", "aggression", "self-injur", "pica", "reduce", "reduction",
                                             "decrease"]},
            {"nome": "Apprendimento", "parole": ["acquisition", "teaching", "skill", "learning", "verbal behavior",
                                                 "instruction"]},
            {"nome": "Valutazione", "parole": ["assessment", "functional analysis", "measurement", "evaluation of"]},
            {"nome": "Formazione e supervisione", "parole": ["staff training", "supervision", "parent training",
                                                             "caregiver training", "behavioral skills training"]},
            {"nome": "Etica e professione", "parole": ["ethic", "compassion", "professional", "practitioner"]},
            {"nome": "Ricerca di base", "parole": ["basic research", "nonhuman", "pigeon", "rats", "operant chamber"]},
        ]},
        {"id": "argomento", "nome": "Argomento", "tag": [
            {"nome": "Stereotipia vocale", "area": "Riduzione", "parole": ["vocal stereotypy"]},
            {"nome": "Comportamenti problema", "area": "Riduzione",
             "parole": ["problem behavior", "problem behaviour", "challenging behavior", "aggression", "self-injur"]},
            {"nome": "Alimentazione", "area": "Riduzione", "parole": ["feeding", "food selectivity", "packing", "pica"]},
            {"nome": "Mand", "area": "Apprendimento", "parole": ["mand"]},
            {"nome": "Tact", "area": "Apprendimento", "parole": ["tact"]},
            {"nome": "Intraverbali", "area": "Apprendimento", "parole": ["intraverbal"]},
            {"nome": "Ecoico", "area": "Apprendimento", "parole": ["echoic", "echolalia"]},
            {"nome": "Fluency e precision teaching", "area": "Apprendimento",
             "parole": ["fluency", "precision teaching"]},
            {"nome": "Abilità sociali", "area": "Apprendimento",
             "parole": ["social skill", "joint attention", "sharing", "helping", "play"]},
            {"nome": "Lettura e scrittura", "area": "Apprendimento", "parole": ["reading", "spelling", "literacy"]},
            {"nome": "Analisi funzionale", "area": "Valutazione",
             "parole": ["functional analysis", "functional assessment", "iisca", "practical functional assessment"]},
            {"nome": "Preferenze e rinforzatori", "area": "Valutazione",
             "parole": ["preference assessment", "conditioned reinforcer", "reinforcer assessment"]},
            {"nome": "Parent training", "area": "Formazione e supervisione",
             "parole": ["parent-mediated", "parent training", "caregiver"]},
        ]},
        {"id": "popolazione", "nome": "Popolazione", "tag": [
            {"nome": "Autismo", "parole": ["autism", "autistic", "asd"]},
            {"nome": "Disabilità intellettiva", "parole": ["intellectual disabilit", "developmental disabilit"]},
            {"nome": "Sviluppo tipico", "parole": ["typically developing", "typical development"]},
            {"nome": "Prima infanzia", "parole": ["infant", "toddler", "preterm", "nicu", "early intervention"]},
            {"nome": "Adulti", "parole": ["adults", "adult "]},
            {"nome": "Animali", "parole": ["nonhuman", "pigeon", "rats", "mice", "budgerigar"]},
        ]},
    ],
    "proposti": [],
    "scartati": [],
}

_lock = threading.RLock()


# --------------------------------------------------------------------------- #
# File
# --------------------------------------------------------------------------- #

def file_tag() -> Path:
    return lib.DB_PATH.parent / "tag.json"


def file_interessi() -> Path:
    return lib.DB_PATH.parent / "interessi.json"


def _leggi_json(f: Path, predefinito):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(predefinito)


def _scrivi_json(f: Path, dati) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(f)


_cache: dict = {}


def elenco() -> dict:
    f = file_tag()
    try:
        firma = (str(f), f.stat().st_mtime_ns)
    except OSError:
        firma = (str(f), 0)
    if _cache.get("firma") == firma:
        return copy.deepcopy(_cache["dati"])
    with _lock:
        d = _leggi_json(f, PREDEFINITI)
    d.setdefault("proposti", [])
    d.setdefault("scartati", [])
    presenti = {f["id"] for f in d.get("famiglie", [])}
    for f in PREDEFINITI["famiglie"]:       # una famiglia sparita (file rovinato): la rimetto vuota
        if f["id"] not in presenti:
            d.setdefault("famiglie", []).append({"id": f["id"], "nome": f["nome"], "tag": []})
    d["famiglie"].sort(key=lambda f: ORDINE.index(f["id"]) if f["id"] in ORDINE else 99)
    _cache.update(firma=firma, dati=copy.deepcopy(d))
    return d


def salva_elenco(d: dict) -> None:
    with _lock:
        _scrivi_json(file_tag(), d)
        _cache.clear()


def _chiave(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().lower()


def indice() -> dict[str, dict]:
    """nome in minuscolo → {"nome", "famiglia", "area", "parole"} per ogni tag dell'elenco."""
    out = {}
    for f in elenco()["famiglie"]:
        for t in f["tag"]:
            out[_chiave(t["nome"])] = {"nome": t["nome"], "famiglia": f["id"], "area": t.get("area"),
                                       "parole": t.get("parole") or []}
    return out


def famiglia_di(nome: str) -> str | None:
    t = indice().get(_chiave(nome))
    return t["famiglia"] if t else None


def tinta_tag(nome: str, idx: dict | None = None) -> int | None:
    t = (idx or indice()).get(_chiave(nome))
    return TINTE.get(t["famiglia"]) if t else None


def normalizza(tags: list[str], idx: dict | None = None) -> list[str]:
    """Nomi scritti come nell'elenco; un tag libero uguale a una «parola» di un tag diventa quel tag
    (es. "vocal stereotypy" → "Stereotipia vocale"); ogni Argomento si porta dietro la sua Area."""
    idx = idx or indice()
    per_parola = {}
    for t in idx.values():
        for p in t["parole"]:
            per_parola.setdefault(_chiave(p), t["nome"])
    out: list[str] = []
    for x in tags or []:
        x = str(x).strip()
        if not x:
            continue
        t = idx.get(_chiave(x))
        nome = t["nome"] if t else per_parola.get(_chiave(x), x)
        if _chiave(nome) not in {_chiave(y) for y in out}:
            out.append(nome)
        t = idx.get(_chiave(nome))
        if t and t.get("area") and _chiave(t["area"]) not in {_chiave(y) for y in out}:
            out.append(t["area"])
    return ordina(out, idx)


def ordina(tags: list[str], idx: dict | None = None) -> list[str]:
    """Prima Tipo di studio, poi Area, Argomento, Popolazione, nell'ordine dell'elenco; poi gli altri."""
    idx = idx or indice()
    posizione = {k: i for i, k in enumerate(idx)}

    def chiave(t):
        k = _chiave(t)
        if k in idx:
            return (0, ORDINE.index(idx[k]["famiglia"]), posizione[k], "")
        return (1, 0, 0, k)
    return sorted(tags, key=chiave)


def albero(conteggi: dict[str, int] | None = None) -> list[dict]:
    """Le famiglie con i loro tag e quanti articoli hanno ciascuno; gli Argomenti anche sotto la loro Area."""
    d = elenco()
    conteggi = {_chiave(k): v for k, v in (conteggi or {}).items()}
    fam = []
    argomenti = next((f["tag"] for f in d["famiglie"] if f["id"] == "argomento"), [])
    for f in d["famiglie"]:
        voci = []
        for t in f["tag"]:
            v = {"nome": t["nome"], "n": conteggi.get(_chiave(t["nome"]), 0), "area": t.get("area"),
                 "parole": t.get("parole") or []}
            if f["id"] == "area":
                v["sotto"] = [{"nome": a["nome"], "n": conteggi.get(_chiave(a["nome"]), 0), "area": a.get("area"),
                               "parole": a.get("parole") or []}
                              for a in argomenti if _chiave(a.get("area") or "") == _chiave(t["nome"])]
            voci.append(v)
        fam.append({"id": f["id"], "nome": f["nome"], "tinta": TINTE.get(f["id"], 0), "tag": voci})
    return fam


def conteggi() -> dict[str, int]:
    with lib.connetti() as con:
        return dict(con.execute(
            "SELECT t.nome, COUNT(*) FROM articoli_tag at JOIN tag t ON t.id = at.tag_id GROUP BY t.nome").fetchall())


def altri_tag(conteggi_: dict[str, int] | None = None) -> list[tuple[str, int]]:
    """I tag degli articoli che non sono nell'elenco (vecchi tag liberi)."""
    idx = indice()
    c = conteggi() if conteggi_ is None else conteggi_
    return sorted(((k, v) for k, v in c.items() if _chiave(k) not in idx), key=lambda x: x[0].lower())


# --------------------------------------------------------------------------- #
# Modifiche all'elenco
# --------------------------------------------------------------------------- #

class NonSiPuo(Exception):
    pass


def _pulisci_nome(nome: str) -> str:
    nome = re.sub(r"\s+", " ", str(nome or "")).strip(" .,;")
    if not nome:
        raise NonSiPuo("Scrivi un nome.")
    if len(nome) > 60:
        raise NonSiPuo("Il nome è troppo lungo.")
    return nome[0].upper() + nome[1:]


def _parole(parole) -> list[str]:
    if isinstance(parole, str):
        parole = parole.split(",")
    return [p.strip().lower() for p in parole or [] if p and p.strip()][:12]


def aggiungi(famiglia: str, nome: str, area: str | None = None, parole=None) -> str:
    with _lock:
        d = elenco()
        nome = _pulisci_nome(nome)
        if _chiave(nome) in indice():
            raise NonSiPuo(f"«{nome}» c'è già.")
        f = next((f for f in d["famiglie"] if f["id"] == famiglia), None)
        if not f:
            raise NonSiPuo("Famiglia sconosciuta.")
        voce = {"nome": nome, "parole": _parole(parole)}
        if famiglia == "argomento":
            aree = {_chiave(t["nome"]): t["nome"] for t in next(x for x in d["famiglie"] if x["id"] == "area")["tag"]}
            if _chiave(area or "") not in aree:
                raise NonSiPuo("Scegli l'area dell'argomento.")
            voce["area"] = aree[_chiave(area)]
        f["tag"].append(voce)
        d["proposti"] = [p for p in d["proposti"] if _chiave(p["nome"]) != _chiave(nome)]
        salva_elenco(d)
    return nome


def modifica(nome: str, nuovo_nome: str | None = None, parole=None, area: str | None = None) -> str:
    """Rinomina un tag (anche sugli articoli che ce l'hanno) o ne cambia le parole o l'area."""
    with _lock:
        d = elenco()
        voce = fam = None
        for f in d["famiglie"]:
            for t in f["tag"]:
                if _chiave(t["nome"]) == _chiave(nome):
                    voce, fam = t, f
        if not voce:
            raise NonSiPuo("Tag non trovato.")
        vecchio = voce["nome"]
        if nuovo_nome is not None:
            nuovo = _pulisci_nome(nuovo_nome)
            if _chiave(nuovo) != _chiave(vecchio) and _chiave(nuovo) in indice():
                raise NonSiPuo(f"«{nuovo}» c'è già.")
            voce["nome"] = nuovo
            if fam["id"] == "area":   # gli argomenti di quest'area la seguono
                for t in next(x for x in d["famiglie"] if x["id"] == "argomento")["tag"]:
                    if _chiave(t.get("area") or "") == _chiave(vecchio):
                        t["area"] = nuovo
        if parole is not None:
            voce["parole"] = _parole(parole)
        if area is not None and fam["id"] == "argomento":
            voce["area"] = area
        salva_elenco(d)
        if voce["nome"] != vecchio:
            _sostituisci_negli_articoli(vecchio, voce["nome"])
            i = _leggi_json(file_interessi(), {"tag": [], "testo": ""})
            if any(_chiave(x) == _chiave(vecchio) for x in i.get("tag") or []):
                salva_interessi([voce["nome"] if _chiave(x) == _chiave(vecchio) else x for x in i["tag"]],
                                i.get("testo") or "")
    return voce["nome"]


def togli(nome: str) -> None:
    """Toglie un tag dall'elenco e dagli articoli (gli articoli restano)."""
    with _lock:
        d = elenco()
        prima = sum(len(f["tag"]) for f in d["famiglie"])
        for f in d["famiglie"]:
            f["tag"] = [t for t in f["tag"] if _chiave(t["nome"]) != _chiave(nome)]
        if sum(len(f["tag"]) for f in d["famiglie"]) == prima and not any(
                _chiave(k) == _chiave(nome) for k in conteggi()):
            raise NonSiPuo("Tag non trovato.")
        for t in next(x for x in d["famiglie"] if x["id"] == "argomento")["tag"]:
            if _chiave(t.get("area") or "") == _chiave(nome):
                t.pop("area", None)
        d["scartati"] = sorted({*d["scartati"], nome}, key=str.lower)
        salva_elenco(d)
    _sostituisci_negli_articoli(nome, None)
    i = interessi()
    salva_interessi([x for x in i["tag"] if _chiave(x) != _chiave(nome)], i["testo"])


def _sostituisci_negli_articoli(vecchio: str, nuovo: str | None) -> int:
    n = 0
    for a in lib.cerca_articoli(tags=[vecchio]):
        tags = [t for t in a["tags"] if _chiave(t) != _chiave(vecchio)] + ([nuovo] if nuovo else [])
        _salva_tag_articolo(a, tags)
        n += 1
    return n


def _salva_tag_articolo(a: dict, tags: list[str], extra: dict | None = None) -> None:
    cartella = lib.LIBRERIA / a["cartella"]
    meta = lib.leggi_meta(cartella)
    meta["tags"] = tags
    meta.update(extra or {})
    lib.scrivi_meta(cartella, meta)
    lib.registra(cartella, meta)


def accetta_proposto(nome: str, area: str | None = None) -> str:
    d = elenco()
    p = next((p for p in d["proposti"] if _chiave(p["nome"]) == _chiave(nome)), None)
    if not p:
        raise NonSiPuo("Proposta non trovata.")
    nome = aggiungi("argomento", p["nome"], area or p.get("area"), p.get("parole"))
    for uid in p.get("uids") or []:
        a = lib.articolo(uid)
        if a:
            _salva_tag_articolo(a, normalizza(a["tags"] + [nome]))
    return nome


def scarta_proposto(nome: str) -> None:
    with _lock:
        d = elenco()
        d["proposti"] = [p for p in d["proposti"] if _chiave(p["nome"]) != _chiave(nome)]
        d["scartati"] = sorted({*d["scartati"], nome}, key=str.lower)
        salva_elenco(d)


def _proponi(nome: str, area: str, parole, uid: str) -> None:
    with _lock:
        d = elenco()
        if not nome or _chiave(nome) in indice() or _chiave(nome) in {_chiave(x) for x in d["scartati"]}:
            return
        p = next((p for p in d["proposti"] if _chiave(p["nome"]) == _chiave(nome)), None)
        if not p:
            p = {"nome": nome[:60], "area": area, "parole": _parole(parole), "uids": []}
            d["proposti"].append(p)
        if uid not in p["uids"]:
            p["uids"].append(uid)
        salva_elenco(d)


# --------------------------------------------------------------------------- #
# I miei interessi
# --------------------------------------------------------------------------- #

def interessi() -> dict:
    d = _leggi_json(file_interessi(), {"tag": [], "testo": ""})
    idx = indice()
    return {"tag": [idx[_chiave(t)]["nome"] for t in d.get("tag") or [] if _chiave(t) in idx],
            "testo": d.get("testo") or ""}


def salva_interessi(tags: list[str], testo: str = "") -> dict:
    idx = indice()
    scelti = []
    for t in tags or []:
        if _chiave(t) in idx and idx[_chiave(t)]["nome"] not in scelti:
            scelti.append(idx[_chiave(t)]["nome"])
    _scrivi_json(file_interessi(), {"tag": ordina(scelti, idx), "testo": (testo or "").strip()[:500],
                                    "aggiornato": datetime.now().isoformat(timespec="seconds")})
    return interessi()


def _gruppi(scelti: list[str], idx: dict) -> dict[str, list[dict]]:
    """Gli interessi divisi in gruppi: Area e Argomento insieme («di cosa parla»), Tipo, Popolazione."""
    g: dict[str, list[dict]] = {}
    for t in scelti:
        v = idx.get(_chiave(t))
        if v:
            g.setdefault("tema" if v["famiglia"] in ("area", "argomento") else v["famiglia"], []).append(v)
    return g


def corrisponde(tags_articolo: list[str], scelti: list[str] | None = None) -> bool:
    """Vero se l'articolo rientra negli interessi: dentro lo stesso gruppo basta un tag,
    tra gruppi diversi servono tutti (es. «Riduzione o Intraverbali» e anche «Review»)."""
    idx = indice()
    scelti = interessi()["tag"] if scelti is None else scelti
    gruppi = _gruppi(scelti, idx)
    if not gruppi:
        return False
    suoi = {_chiave(t) for t in tags_articolo or []}
    return all(any(_chiave(v["nome"]) in suoi for v in voci) for voci in gruppi.values())


def _contiene(testo: str, parola: str) -> bool:
    p = _chiave(parola)
    return len(p) >= 3 and re.search(rf"(?<![a-z]){re.escape(p)}", testo) is not None


def corrisponde_testo(testo: str, scelti: list[str] | None = None) -> bool:
    """Per gli articoli che non sono in libreria (ricerca, report): guardo titolo e abstract.
    Un gruppo senza nessuna parola utile (es. «Sperimentale» non si riconosce dal testo) non conta."""
    idx = indice()
    scelti = interessi()["tag"] if scelti is None else scelti
    gruppi = _gruppi(scelti, idx)
    if not gruppi:
        return False
    t = " " + _chiave(testo) + " "
    controllati = 0
    for voci in gruppi.values():
        parole = [p for v in voci for p in (v["parole"] or [])]
        if not parole:
            continue
        controllati += 1
        if not any(_contiene(t, p) for p in parole):
            return False
    return controllati > 0


def argomenti_affini(testo: str, conteggi_: dict[str, int] | None = None) -> list[str]:
    """Gli Argomenti (con almeno un articolo in libreria) di cui parla un testo: per il report delle riviste."""
    c = {_chiave(k): v for k, v in (conteggi() if conteggi_ is None else conteggi_).items()}
    t = " " + _chiave(testo) + " "
    out = []
    for v in indice().values():
        if v["famiglia"] == "argomento" and c.get(_chiave(v["nome"])) and any(_contiene(t, p) for p in v["parole"]):
            out.append(v["nome"])
    return out


def descrizione(scelti: list[str] | None = None) -> str:
    """Una frase che spiega il filtro, es. «Riduzione o Intraverbali · solo Review»."""
    idx = indice()
    scelti = interessi()["tag"] if scelti is None else scelti
    g = _gruppi(scelti, idx)
    parti = []
    if g.get("tema"):
        parti.append(" o ".join(v["nome"] for v in g["tema"]))
    for k in ("tipo", "popolazione"):
        if g.get(k):
            parti.append("solo " + " o ".join(v["nome"] for v in g[k]))
    return " · ".join(parti)


# --------------------------------------------------------------------------- #
# Claude
# --------------------------------------------------------------------------- #

def _elenco_per_prompt() -> str:
    righe = []
    for f in elenco()["famiglie"]:
        if f["id"] == "argomento":
            voci = [f"{t['nome']} (area: {t.get('area') or '-'})" for t in f["tag"]]
        else:
            voci = [t["nome"] for t in f["tag"]]
        righe.append(f"- {f['nome']}: " + "; ".join(voci))
    return "\n".join(righe)


def _materiale(a: dict) -> str:
    if a.get("abstract"):
        return a["abstract"][:1800]
    try:
        import testo as tx
        d = tx.estrai(lib.LIBRERIA / a["cartella"])
        return " ".join(p["testo"] for p in (d.get("pagine") or [])[:2])[:1800] or "(non disponibile)"
    except Exception:
        return "(non disponibile)"


def _json(risposta: str) -> dict:
    m = re.search(r"\{.*\}", risposta or "", re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except ValueError:
        return {}


def chiedi_tag(articoli: list[dict]) -> dict[str, dict]:
    """Chiede a Claude i tag per un gruppo di articoli (titolo + abstract). Ritorna uid → risposta."""
    import motori
    voci = []
    for a in articoli:
        voci.append(f"ID: {a['uid']}\nTitolo: {a.get('title') or ''}\nRivista: {a.get('journal') or ''}\n"
                    f"Anno: {a.get('year') or ''}\nAbstract: {_materiale(a)}")
    prompt = ("<documento>\n" + "\n\n".join(voci) + "\n</documento>\n\n"
              "FORMATO_JSON_TAG. Sei un analista del comportamento (BCBA). Classifica ogni articolo qui sopra "
              "usando SOLO questi tag, divisi per famiglia:\n" + _elenco_per_prompt() + "\n\n"
              "Regole: per ogni articolo scegli 1 «Tipo di studio» (Sperimentale = disegni a caso singolo; "
              "Review = rassegne, scoping, meta-analisi), 1-2 «Area», gli «Argomento» pertinenti (anche nessuno) "
              "e le «Popolazione» indicate. Usa i nomi esattamente come scritti. Se un argomento importante "
              "non c'è nell'elenco, proponilo in \"nuovo_argomento\" con un nome breve in italiano, l'area tra "
              "quelle esistenti e 2-4 parole chiave in inglese; altrimenti metti null. "
              "Rispondi SOLO con un oggetto JSON valido, senza testo prima o dopo, nella forma "
              "{\"articoli\": {\"<ID>\": {\"tag\": [\"...\"], \"nuovo_argomento\": null}}}.")
    motore = motori.qualcuno_collegato()
    if not motore:
        raise motori.ErroreMotore("non_collegato", "Claude non è collegato: collegalo dalle Impostazioni.")
    risposta = motore.chiedi(prompt, timeout=300, etichetta=f"tag di {len(articoli)} articoli")
    return (_json(risposta).get("articoli") or {})


def applica(a: dict, risposta: dict) -> list[str]:
    """Mette sull'articolo i tag scelti da Claude (solo quelli dell'elenco) e tiene i tag liberi che aveva."""
    idx = indice()
    scelti = [t for t in (risposta.get("tag") or []) if isinstance(t, str) and _chiave(t) in idx]
    tags = normalizza([*a.get("tags", []), *scelti], idx)
    nuovo = risposta.get("nuovo_argomento")
    if isinstance(nuovo, dict) and nuovo.get("nome"):
        _proponi(str(nuovo["nome"]).strip(), str(nuovo.get("area") or ""), nuovo.get("parole") or [], a["uid"])
    _salva_tag_articolo(a, tags, {"tag_ia": {"quando": datetime.now().isoformat(timespec="seconds"),
                                              "tag": normalizza(scelti, idx)}})
    return tags


def interessi_da_testo(testo: str) -> list[str]:
    """«Sto lavorando su stereotipie vocali e intraverbali» → tag dell'elenco, scelti da Claude."""
    import motori
    testo = (testo or "").strip()
    if not testo:
        return []
    motore = motori.qualcuno_collegato()
    if not motore:
        raise motori.ErroreMotore("non_collegato", "Claude non è collegato: collegalo dalle Impostazioni.")
    prompt = ("<documento>\n" + testo[:800] + "\n</documento>\n\n"
              "FORMATO_JSON_INTERESSI. Un analista del comportamento descrive qui sopra i suoi interessi di studio "
              "di questo periodo. Traducili nei tag di questo elenco (usa i nomi esattamente come scritti, scegli "
              "solo quelli davvero indicati, di solito 1-5):\n" + _elenco_per_prompt() + "\n\n"
              "Rispondi SOLO con un oggetto JSON valido, senza testo prima o dopo: {\"tag\": [\"...\"]}.")
    risposta = motore.chiedi(prompt, timeout=180, etichetta="interessi a parole")
    idx = indice()
    return ordina(list(dict.fromkeys(idx[_chiave(t)]["nome"] for t in _json(risposta).get("tag") or []
                                     if isinstance(t, str) and _chiave(t) in idx)), idx)


class Etichettatore:
    """Mette i tag, a gruppi di 8, agli articoli che non li hanno ancora avuti da Claude. Uno alla volta."""
    GRUPPO = 8
    PAUSA_LIMITE = 15 * 60

    def __init__(self):
        self.lock = threading.Lock()
        self.stato = "fermo"       # fermo | in corso | in pausa
        self.messaggio = ""
        self.fatti = 0
        self.totale = 0
        self.riprendi_dopo = 0.0
        self._thread: threading.Thread | None = None

    def da_fare(self) -> list[dict]:
        out = []
        for a in lib.cerca_articoli():
            try:
                meta = lib.leggi_meta(lib.LIBRERIA / a["cartella"])
            except (OSError, ValueError):
                continue
            if not meta.get("tag_ia") and not meta.get("da_verificare"):
                out.append(a)
        return out

    def avvia(self, tutti_di_nuovo: bool = False) -> int:
        with self.lock:
            if self._thread and self._thread.is_alive():
                return self.totale - self.fatti
            if tutti_di_nuovo:
                for a in lib.cerca_articoli():
                    cartella = lib.LIBRERIA / a["cartella"]
                    meta = lib.leggi_meta(cartella)
                    if meta.pop("tag_ia", None) is not None:
                        lib.scrivi_meta(cartella, meta)
            elenco_ = self.da_fare()
            if not elenco_:
                self.stato, self.messaggio = "fermo", "Tutti gli articoli hanno i loro tag."
                return 0
            self.fatti, self.totale, self.stato = 0, len(elenco_), "in corso"
            self.messaggio = f"Metto i tag a {len(elenco_)} articoli…"
            self._thread = threading.Thread(target=self._lavora, args=(elenco_,), daemon=True)
            self._thread.start()
            return len(elenco_)

    def _lavora(self, articoli: list[dict]):
        import attivita
        import motori
        voce = attivita.inizia("tag", f"Tag con l'IA ({len(articoli)} articoli)",
                               motore=getattr(motori.qualcuno_collegato(), "nome", "Claude"))
        try:
            for i in range(0, len(articoli), self.GRUPPO):
                gruppo = articoli[i:i + self.GRUPPO]
                risposte = chiedi_tag(gruppo)
                for a in gruppo:
                    r = risposte.get(a["uid"])
                    if isinstance(r, dict):
                        try:
                            applica(lib.articolo(a["uid"]) or a, r)
                        except Exception:
                            log.exception("Tag: non riesco a salvare %s", a["uid"])
                    self.fatti += 1
                self.messaggio = f"Tag messi a {self.fatti} articoli su {self.totale}…"
                attivita.progresso(voce, self.messaggio)
            self.stato, self.messaggio = "fermo", f"Fatto: tag messi a {self.fatti} articoli."
            attivita.concludi(voce, "fatto", self.messaggio, link="/tag")
        except motori.ErroreMotore as e:
            self.stato = "in pausa"
            self.messaggio = e.messaggio + " Riprovo più tardi da solo."
            self.riprendi_dopo = time.time() + self.PAUSA_LIMITE
            attivita.concludi(voce, "errore", e.messaggio, e.dettaglio)
        except Exception as e:  # pragma: no cover
            log.exception("Tag: errore")
            self.stato, self.messaggio = "fermo", f"Qualcosa non ha funzionato: {e}"[:300]
            attivita.concludi(voce, "errore", self.messaggio, repr(e))

    def istantanea(self) -> dict:
        return {"stato": self.stato, "messaggio": self.messaggio, "fatti": self.fatti, "totale": self.totale,
                "in_corso": bool(self._thread and self._thread.is_alive())}


ETICHETTATORE = Etichettatore()


def dopo_aggiunta() -> None:
    """Articoli appena aggiunti (ricerca, report): faccio mettere subito i tag, senza aspettare il giro."""
    import os
    if automatico() and os.environ.get("ABA_MOTORE_SIMULATO") != "1":
        ETICHETTATORE.avvia()


def automatico() -> bool:
    return bool(impostazioni.leggi().get("tag_automatici", True))


def sorveglia(ogni: int = 300) -> None:
    """Ogni 5 minuti: se ci sono articoli nuovi senza tag e Claude è collegato, glieli faccio mettere."""
    import os

    def giro():
        time.sleep(30)
        while True:
            try:
                e = ETICHETTATORE
                if automatico() and lib.disponibile() and time.time() >= e.riprendi_dopo:
                    import motori
                    if motori.qualcuno_collegato() and e.da_fare():
                        e.avvia()
            except Exception:
                log.exception("Tag automatici: giro non riuscito")
            time.sleep(ogni)

    if os.environ.get("ABA_MOTORE_SIMULATO") == "1":
        return
    threading.Thread(target=giro, daemon=True).start()
