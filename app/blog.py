"""Blog «Variabile indipendente»: gli approfondimenti dei caroselli, pubblicati come sito su Cloudflare Pages.

Come funziona
- Dalla Divulgazione, su un carosello: «Scrivi l'approfondimento per il blog». Claude rilegge le stesse fonti del
  carosello (il testo completo se l'articolo ha il PDF, altrimenti riassunto o abstract) e scrive un articolo di
  1.200-1.800 parole in Markdown, con le citazioni numerate [1] come nelle slide. La bibliografia la compone l'app
  dai metadati, così è sempre giusta.
- Andrea lo rivede e lo approva. «Pubblica il sito» costruisce il sito statico (solo gli articoli approvati) e lo
  carica su Cloudflare Pages con wrangler: indirizzo gratuito …pages.dev, niente dominio, niente cookie.
- Il sito ha la pagina «Chi sono» (titoli, Ordine, iscrizione all'Albo, partita IVA) e le note legali.

Dove sta
    dati/blog/articoli/<id>.json       un articolo
    dati/blog/sito/                    l'ultimo sito costruito (anche per l'anteprima nell'app)
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import threading
import unicodedata
import uuid
from datetime import date, datetime
from email.utils import format_datetime
from pathlib import Path

import markdown
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

import divulgazione as dv
import impostazioni
import libreria as lib
from motori import ErroreMotore

NonSiPuo = dv.NonSiPuo
STATI = {"bozza", "approvato"}
MAX_TESTO_FONTI = 60_000          # caratteri delle fonti passati a Claude
STATIC = Path(__file__).resolve().parent / "static"
NODE_LOCALE = Path.home() / ".local" / "postilla-node" / "bin"
PROGETTO_PREDEFINITO = "variabile-indipendente"
SEGNO = "---TESTO---"
_blocco = threading.Lock()

PREDEFINITE = {
    "nome": "Variabile indipendente",
    "descrizione": "Analisi del comportamento, con le fonti e uno sguardo critico. Gli approfondimenti dei caroselli "
                   "di @variabile.indipendente.",
    "autore": "",
    "ruolo": "Psicologo clinico e tecnico in formazione come analista del comportamento",
    "ordine": "",
    "piva": "",
    "email": "",
    "chi_sono": "",
    "progetto": PROGETTO_PREDEFINITO,
}


# --------------------------------------------------------------------------- #
# Impostazioni del sito
# --------------------------------------------------------------------------- #

def preferenze() -> dict:
    s = impostazioni.leggi()
    p = {k: str(s.get(f"blog_{k}") or "").strip() or v for k, v in PREDEFINITE.items()}
    p["indirizzo"] = str(s.get("blog_indirizzo") or "").strip()
    p["pubblicato_il"] = str(s.get("blog_pubblicato_il") or "")
    p["instagram"] = dv.preferenze()["profilo"]
    return p


def salva_preferenze(d: dict) -> dict:
    valori = {}
    for k, massimo in (("nome", 80), ("descrizione", 300), ("autore", 80), ("ruolo", 200), ("ordine", 200),
                       ("piva", 20), ("email", 120), ("chi_sono", 6000)):
        if k in d:
            v = str(d.get(k) or "").strip()[:massimo]
            valori[f"blog_{k}"] = v if k == "chi_sono" else re.sub(r"\s+", " ", v)
    if "piva" in d and valori["blog_piva"] and not re.fullmatch(r"(IT)?\d{11}", valori["blog_piva"].replace(" ", "")):
        raise NonSiPuo("La partita IVA ha 11 cifre.")
    if "email" in d and valori["blog_email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valori["blog_email"]):
        raise NonSiPuo("L'indirizzo email non sembra valido.")
    if "progetto" in d:
        prog = re.sub(r"[^a-z0-9-]", "", slug(str(d.get("progetto") or "")))[:58].strip("-")
        valori["blog_progetto"] = prog or PROGETTO_PREDEFINITO
    impostazioni.salva(valori)
    return preferenze()


# --------------------------------------------------------------------------- #
# Articoli
# --------------------------------------------------------------------------- #

def cartella() -> Path:
    return lib.DB_PATH.parent / "blog"


def _file(aid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{8}", aid or ""):
        raise NonSiPuo("Articolo non trovato")
    return cartella() / "articoli" / f"{aid}.json"


def leggi(aid: str) -> dict | None:
    try:
        return json.loads(_file(aid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _scrivi(a: dict) -> None:
    f = _file(a["id"])
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def elenco() -> list[dict]:
    d = cartella() / "articoli"
    out = []
    for f in d.glob("*.json") if d.exists() else []:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    out.sort(key=lambda a: a.get("data") or a.get("creato") or "", reverse=True)
    return out


def del_post(sid: str, pid: str) -> dict | None:
    return next((a for a in elenco() if a.get("post", {}).get("sid") == sid and a["post"].get("pid") == pid), None)


def per_post() -> dict[str, str]:
    """{"sid/pid": id articolo}: per mostrare il collegamento sui caroselli."""
    return {f"{a['post']['sid']}/{a['post']['pid']}": a["id"] for a in elenco() if a.get("post")}


def slug(testo: str) -> str:
    t = unicodedata.normalize("NFKD", testo).encode("ascii", "ignore").decode().lower()
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", t)).strip("-")[:70].strip("-") or "articolo"


def _slug_libero(base: str, aid: str) -> str:
    usati = {a.get("slug") for a in elenco() if a["id"] != aid}
    s, n = base, 2
    while s in usati:
        s, n = f"{base}-{n}", n + 1
    return s


def _fonti_del_post(p: dict) -> list[dict]:
    if p.get("tipo") == "gruppo":
        return [dict(a) for a in p.get("articoli") or []]
    a = p.get("articolo") or {}
    return [{k: a.get(k) for k in ("uid", "doi", "titolo", "autori", "anno", "rivista")}] if a.get("titolo") else []


def _testo_fonte(a: dict, quanto: int) -> str:
    """Il testo di una fonte per Claude: il PDF completo se c'è, altrimenti riassunto o abstract."""
    if a.get("uid"):
        x = lib.articolo(a["uid"])
        if x:
            try:
                import ia
                testo, pdf, fonte = ia._materiale(x, lib.LIBRERIA / x["cartella"], quanto)
                if not pdf and testo.strip():
                    return testo[:quanto]
            except Exception:
                pass
            a.setdefault("abstract", x.get("abstract") or "")
    breve = dv._scheda_breve(dict(a, abstract=a.get("abstract") or dv._abstract_da_report(a.get("doi"))))
    return breve if "non disponibile" not in breve else ""


def _carosello_come_testo(p: dict) -> str:
    righe = [f"Copertina: {p.get('gancio', '')}", f"Sottotitolo: {p.get('sottotitolo', '')}"]
    righe += [f"- {s.get('titolo', '')}: {s.get('testo', '')}" for s in p.get("slide") or []]
    righe.append(f"{dv.titolo_chiusura(p)}: {p.get('in_pratica', '')}")
    return "\n".join(righe)


def _dividi(risposta: str) -> tuple[dict, str]:
    testa, _, corpo = (risposta or "").partition(SEGNO)
    dati = dv._json(testa)
    return dati, corpo.strip()


def _pulisci_testo(testo: str, n_fonti: int) -> str:
    testo = re.sub(r"^\s*#\s+[^\n]*\n", "", testo.strip())          # niente titolo H1: lo mette la pagina
    testo = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", testo).strip()

    def cita(m):
        nn = sorted({int(x) for x in re.findall(r"\d+", m.group(1)) if 1 <= int(x) <= n_fonti})
        return f" [{', '.join(map(str, nn))}]" if nn else ""
    return re.sub(r"\s?\[(\d+(?:\s*[,;]\s*\d+)*)\](?!\()", cita, testo)


def scrivi_da_post(sid: str, pid: str, avanzamento=None) -> dict:
    """Claude scrive (o riscrive) l'approfondimento di un carosello. Ritorna {"articolo": id}."""
    s = dv.leggi(sid) if dv._valido(sid) else None
    if not s:
        raise NonSiPuo("Settimana non trovata")
    p = dv._trova(s, pid)
    if p.get("stato") == "da_scegliere":
        raise NonSiPuo("Prima scegli gli articoli di questo post.")
    fonti = _fonti_del_post(p)
    if avanzamento:
        avanzamento(0.1, "Rileggo le fonti del carosello…")
    quanto = MAX_TESTO_FONTI // max(1, len(fonti))
    voci = []
    for i, a in enumerate(fonti, 1):
        t = _testo_fonte(a, quanto)
        voci.append(f"N: {i}\nTitolo: {a.get('titolo')}\nAutori: {', '.join((a.get('autori') or [])[:6]) or 'n.d.'}\n"
                    f"Rivista: {a.get('rivista') or 'n.d.'} ({a.get('anno') or 's.d.'})\n{t or 'Testo non disponibile.'}")
    rub = dv.rubrica_di(p)
    nome_rub = dv.RUBRICHE[rub]["nome"]
    pref = dv.preferenze()
    citazioni = ("Quando una frase si basa su una fonte, cita il suo numero N tra parentesi quadre, per esempio [1] o "
                 "[1, 3]: usa solo i numeri dell'elenco e non scrivere la bibliografia, la aggiunge l'app. "
                 if fonti else
                 "Non hai fonti dalla libreria: non citare articoli, resta su conoscenze consolidate dell'analisi del "
                 "comportamento e dichiaralo con prudenza. ")
    prompt = (
        ("<documento>\n" + "\n\n".join(voci) + "\n</documento>\n\n" if voci else "")
        + "<carosello>\n" + _carosello_come_testo(p) + "\n</carosello>\n\n"
        "FORMATO_JSON_BLOG_ARTICOLO. Il carosello qui sopra è stato pubblicato su Instagram nella rubrica "
        f"«{nome_rub}». Scrivi in italiano l'articolo di approfondimento per il blog «Variabile indipendente» di "
        f"Andrea, psicologo clinico e tecnico in formazione come analista del comportamento. Pubblico: {pref['pubblico']}. "
        "L'articolo riprende il tema del carosello e lo approfondisce: contesto teorico, cosa dicono le fonti (metodo, "
        "risultati, limiti), implicazioni per la pratica clinica, questioni etiche quando pertinenti. Lunghezza: tra "
        "1.200 e 1.800 parole. Struttura in Markdown: un paragrafo d'apertura senza titolo, poi 4-6 sezioni con titoli "
        "«## …» brevi; elenchi solo quando servono davvero. Una sezione «## Un esempio dalla pratica» con un caso "
        "composto, dichiarato come illustrativo e non riconducibile a persone reali, senza nomi né età precise o luoghi. "
        "Chiudi con una domanda aperta e impersonale che inviti studenti e professionisti al confronto. "
        + dv.regole() + citazioni
        + "Rispondi così: prima un oggetto JSON valido con \"titolo\" (al massimo 12 parole, diverso dalla copertina "
        "del carosello), \"sottotitolo\" (al massimo 30 parole), \"descrizione\" (al massimo 155 caratteri, per i motori "
        "di ricerca), \"parole_chiave\" (da 3 a 6); poi una riga che contiene solo " + SEGNO + " e sotto l'articolo in "
        "Markdown, senza titolo principale."
    )
    from divulgazione import _motore
    motore = _motore()
    if avanzamento:
        avanzamento(0.3, "Claude scrive l'approfondimento (qualche minuto)…")
    dati, corpo = _dividi(motore.chiedi(prompt, timeout=1200, etichetta=f"blog · {nome_rub} · {p.get('gancio', '')[:50]}"))
    if not dati.get("titolo") or len(corpo.split()) < 150:
        raise ErroreMotore("altro", "Claude non ha scritto l'articolo nel formato atteso: riprova.",
                           (json.dumps(dati, ensure_ascii=False) + "\n" + corpo)[:600])
    with _blocco:
        vecchio = del_post(sid, pid)
        aid = vecchio["id"] if vecchio else uuid.uuid4().hex[:8]
        titolo = dv._pulisci(dati["titolo"], 140)
        a = {
            "id": aid,
            "slug": vecchio["slug"] if vecchio and vecchio.get("pubblicato") else _slug_libero(slug(titolo), aid),
            "titolo": titolo,
            "sottotitolo": dv._pulisci(dati.get("sottotitolo"), 260),
            "descrizione": dv._pulisci(dati.get("descrizione"), 170),
            "parole_chiave": [dv._pulisci(x, 40) for x in (dati.get("parole_chiave") or []) if str(x).strip()][:6],
            "testo": _pulisci_testo(corpo, len(fonti)),
            "fonti": fonti,
            "post": {"sid": sid, "pid": pid, "rubrica": rub, "rubrica_nome": nome_rub, "numero": p.get("numero"),
                     "gancio": p.get("gancio", ""), "colore": p.get("colore") or ""},
            "stato": "bozza",
            "creato": (vecchio or {}).get("creato") or dv._ora(),
            "aggiornato": dv._ora(),
            "pubblicato": (vecchio or {}).get("pubblicato") or "",
            "data": (vecchio or {}).get("data") or "",
            "motore": motore.nome,
        }
        _scrivi(a)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"articolo": aid}


def modifica(aid: str, d: dict) -> dict:
    with _blocco:
        a = leggi(aid)
        if not a:
            raise NonSiPuo("Articolo non trovato")
        for k, massimo in (("titolo", 140), ("sottotitolo", 260), ("descrizione", 170)):
            if k in d:
                a[k] = dv._pulisci(d[k], massimo)
        if "testo" in d:
            a["testo"] = str(d["testo"] or "").strip()[:60_000]
        if "slug" in d and not a.get("pubblicato"):
            a["slug"] = _slug_libero(slug(str(d["slug"] or a["titolo"])), aid)
        if "stato" in d:
            if d["stato"] not in STATI:
                raise NonSiPuo("Stato non valido")
            if d["stato"] == "approvato" and (not a["titolo"] or len(a["testo"].split()) < 100):
                raise NonSiPuo("Mancano il titolo o il testo.")
            a["stato"] = d["stato"]
            if d["stato"] == "approvato" and not a.get("data"):
                a["data"] = date.today().isoformat()
        if not a["titolo"]:
            raise NonSiPuo("Il titolo non può essere vuoto.")
        a["aggiornato"] = dv._ora()
        _scrivi(a)
        return a


def togli(aid: str) -> None:
    with _blocco:
        f = _file(aid)
        if not f.exists():
            raise NonSiPuo("Articolo non trovato")
        f.unlink()


# --------------------------------------------------------------------------- #
# Il sito statico
# --------------------------------------------------------------------------- #

def parole(testo: str) -> int:
    return len(re.findall(r"\w+", testo or ""))


def minuti(testo: str) -> int:
    return max(1, round(parole(testo) / 220))


def _lettura(testo: str) -> str:
    n = minuti(testo)
    return "1 minuto di lettura" if n == 1 else f"{n} minuti di lettura"


MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def data_estesa(iso: str) -> str:
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return ""
    return f"{d.day} {MESI[d.month - 1]} {d.year}"


def corpo_html(testo: str, radice_fonti: str = "#fonte-") -> str:
    """Markdown → HTML, senza HTML grezzo; [1, 2] diventano richiami alle fonti."""
    sicuro = testo.replace("&", "&amp;").replace("<", "&lt;")
    h = markdown.markdown(sicuro, extensions=["sane_lists"], output_format="html")

    def richiamo(m):
        nn = re.findall(r"\d+", m.group(1))
        return "<sup class=\"rimando\">" + ", ".join(f"<a href=\"{radice_fonti}{n}\">{n}</a>" for n in nn) + "</sup>"
    h = re.sub(r"\s?\[(\d+(?:\s*,\s*\d+)*)\]", richiamo, h)
    # «Un esempio dalla pratica»: la sezione va su un post-it a matita, come sui caroselli
    parti = re.split(r"(?=<h2>)", h)
    for i, parte in enumerate(parti):
        if re.match(r"<h2>[^<]*esempio dalla pratica", parte, re.IGNORECASE):
            parti[i] = f'<section class="esempio">{_carta("limone")}{parte}</section>\n'
    return "".join(parti)


def citazione_html(a: dict) -> str:
    c = html.escape(dv.citazione(a))
    if a.get("doi"):
        doi = html.escape(a["doi"])
        c += f' <a href="https://doi.org/{doi}">doi.org/{doi}</a>'
    return c


def _e(x) -> str:
    return html.escape(str(x or ""), quote=True)


# I pastelli dei caroselli: (fondo tenue, tratteggio)
PASTELLI = {"lilla": ("#f6f1ff", "#b9a6f5"), "pesca": ("#fff4ec", "#ffb98c"), "cielo": ("#eef6ff", "#8fc3fb"),
            "rosa": ("#fff0f4", "#f5a3bd"), "menta": ("#ecfaf3", "#85d6ad"), "limone": ("#fffbe3", "#ffd84d")}
ORDINE_PASTELLI = ["lilla", "pesca", "cielo", "rosa", "menta", "limone"]
INK = "#17151c"


def colore_di(a: dict, i: int = 0) -> str:
    c = (a.get("post") or {}).get("colore")
    return c if c in PASTELLI else ORDINE_PASTELLI[i % len(ORDINE_PASTELLI)]


def _defs() -> str:
    """Tratteggi a matita e contorno mosso, come sui caroselli (una volta per pagina)."""
    pat = "".join(
        f'<pattern id="m-{n}" width="18" height="18" patternUnits="userSpaceOnUse" patternTransform="rotate(-35)">'
        f'<rect width="18" height="18" fill="{f}"/><line x1="0" y1="4" x2="18" y2="4" stroke="{t}" stroke-width="6" '
        f'stroke-linecap="round"/></pattern>'
 f'<pattern id="c-{n}" width="16" height="16" patternUnits="userSpaceOnUse" patternTransform="rotate(-35)">'
        f'<rect width="16" height="16" fill="{f}"/><line x1="0" y1="4" x2="16" y2="4" stroke="{t}" stroke-width="4" '
        f'stroke-linecap="round" stroke-opacity=".55"/></pattern>'
        f'<pattern id="s-{n}" width="13" height="13" patternUnits="userSpaceOnUse" patternTransform="rotate(-35)">'
        f'<rect width="13" height="13" fill="{f}"/><line x1="0" y1="3" x2="13" y2="3" stroke="{t}" stroke-width="3.5" '
        f'stroke-linecap="round"/></pattern>'
        for n, (f, t) in PASTELLI.items())
    return ('<svg class="defs" width="0" height="0" aria-hidden="true" focusable="false"><defs>'
            '<filter id="mosso" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" '
            'baseFrequency="0.03" numOctaves="2" seed="4"/><feDisplacementMap in="SourceGraphic" scale="6"/></filter>'
            '<filter id="mosso-poco" x="-5%" y="-20%" width="110%" height="140%"><feTurbulence type="fractalNoise" '
            'baseFrequency="0.04" numOctaves="2" seed="7"/><feDisplacementMap in="SourceGraphic" scale="3"/></filter>'
            + pat + '</defs></svg>')


def _carta(colore: str, fine: bool = False) -> str:
    """Il fondo a matita di un riquadro: tratteggio pastello e bordo d'inchiostro mosso."""
    return (f'<svg class="carta" aria-hidden="true" focusable="false"><rect width="100%" height="100%" rx="14" '
            f'fill="url(#c-{colore})" stroke="{INK}" stroke-width="{4 if fine else 5}" '
            f'filter="url(#mosso)"/></svg>')


def _grafico(colore: str = "pesca", classe: str = "logo") -> str:
    """Il grafico a fasi della foto profilo: linea di base, cambio di fase tratteggiato, intervento."""
    a, b = [(16, 60), (30, 66), (44, 58)], [(70, 46), (84, 32), (98, 24)]
    linea = lambda pts: f'<polyline points="{" ".join(f"{x},{y}" for x, y in pts)}" fill="none" stroke="{INK}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>'
    punti = lambda pts, c: "".join(f'<circle cx="{x}" cy="{y}" r="7" fill="{PASTELLI[c][1]}" stroke="{INK}" stroke-width="3.5"/>' for x, y in pts)
    return (f'<svg class="{classe}" viewBox="0 0 112 92" aria-hidden="true" focusable="false"><g filter="url(#mosso-poco)">'
            f'<path d="M6 8 C5 40 7 62 6 84 C40 83 80 85 108 84" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
            f'<path d="M57 10 V80" stroke="{INK}" stroke-width="3" stroke-dasharray="7 6" stroke-linecap="round"/>'
            f'{linea(a)}{linea(b)}{punti(a, "lilla")}{punti(b, colore)}</g></svg>')


def _sottolineo(colore: str) -> str:
    return (f'<svg class="sottolineo" viewBox="0 0 600 22" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
            f'<path d="M4 14 C120 8 260 17 380 11 S540 9 596 12" fill="none" stroke="{INK}" stroke-width="4" '
            f'stroke-linecap="round" filter="url(#mosso-poco)"/></svg>')


def _titolo_matita(nome: str) -> str:
    """Il nome del sito a lettere grandi riempite a matita, come «ABA» sulla copertina del N°0."""
    parole = nome.split()
    righe = [parole[0], " ".join(parole[1:])] if len(parole) > 1 else [nome]
    colori = ["lilla", "pesca"]
    testo = ""
    for i, r in enumerate(righe):
        y = 150 + i * 165
        lung = min(960, int(len(r) * 82))
        attr = f'x="20" y="{y}" textLength="{lung}" lengthAdjust="spacingAndGlyphs"'
        testo += (f'<text {attr} fill="{INK}" stroke="{INK}" stroke-width="14" stroke-linejoin="round">{_e(r)}</text>'
                  f'<text {attr} fill="url(#m-{colori[i % 2]})">{_e(r)}</text>')
    alto = 150 + (len(righe) - 1) * 165 + 50
    return (f'<h1 class="titolo-matita"><span class="solo-lettori">{_e(nome)}</span>'
            f'<svg viewBox="0 0 1000 {alto}" aria-hidden="true" focusable="false"><g filter="url(#mosso)" '
            f'font-family="Bricolage, sans-serif" font-weight="800" font-size="168">{testo}</g></svg></h1>')


FAVICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" '
           'fill="#fffdf8"/><path d="M10 50V12M10 50h44" stroke="#17151c" stroke-width="5" stroke-linecap="round"/>'
           '<path d="M33 14v34" stroke="#17151c" stroke-width="3" stroke-dasharray="4 4"/><path d="M15 34l5 3 5-4" '
           'fill="none" stroke="#17151c" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
           '<circle cx="15" cy="34" r="4" fill="#cdbcff" stroke="#17151c" stroke-width="2.5"/>'
           '<circle cx="25" cy="33" r="4" fill="#cdbcff" stroke="#17151c" stroke-width="2.5"/>'
           '<path d="M38 30l6-8 6-4" fill="none" stroke="#17151c" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
           '<circle cx="44" cy="22" r="4" fill="#ffc9a6" stroke="#17151c" stroke-width="2.5"/>'
           '<circle cx="51" cy="18" r="4" fill="#ffc9a6" stroke="#17151c" stroke-width="2.5"/></svg>')


def _pagina(pref: dict, radice: str, titolo: str, contenuto: str, descrizione: str = "", canonico: str = "",
            tipo: str = "website") -> str:
    nome = pref["nome"]
    pieno = titolo if titolo == nome else f"{titolo} · {nome}"
    desc = descrizione or pref["descrizione"]
    meta = ""
    if canonico:
        meta += f'<link rel="canonical" href="{_e(canonico)}">\n<meta property="og:url" content="{_e(canonico)}">\n'
    ig = pref.get("instagram")
    piede_ig = (f'<a href="https://www.instagram.com/{_e(ig)}/">@{_e(ig)}</a>' if ig else "")
    piva = f" · P.IVA {_e(pref['piva'])}" if pref.get("piva") else ""
    autore = _e(pref.get("autore") or nome)
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(pieno)}</title>
<meta name="description" content="{_e(desc)}">
<meta property="og:title" content="{_e(titolo)}">
<meta property="og:description" content="{_e(desc)}">
<meta property="og:type" content="{tipo}">
<meta property="og:site_name" content="{_e(nome)}">
<meta property="og:locale" content="it_IT">
{meta}<link rel="icon" href="{radice}favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{_e(nome)}" href="{radice}feed.xml">
<link rel="preload" href="{radice}font/bricolage-800.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{radice}stile.css">
</head>
<body>
{_defs()}
<header class="testata"><div class="largo">
  <a class="marchio" href="{radice}">{_grafico()}<span class="evidenzia">{_e(nome)}</span></a>
  <nav><a href="{radice}">Articoli</a><a href="{radice}chi-sono/">Chi sono</a></nav>
</div></header>
<main class="largo">
{contenuto}
</main>
<footer class="piede"><div class="largo">
  {_sottolineo("lilla")}
  <div class="piede-righe">
    <p class="piede-link">{piede_ig}<a href="{radice}feed.xml">Feed RSS</a><a href="{radice}note/">Note legali e privacy</a></p>
    <p class="muto">© {date.today().year} {autore}{piva}. Contenuti divulgativi: non sostituiscono una valutazione o una consulenza professionale.</p>
  </div>
</div></footer>
</body>
</html>
"""


def _pillola(a: dict) -> str:
    p = a.get("post") or {}
    nome = p.get("rubrica_nome") or ""
    if not nome:
        return ""
    return f'<span class="pillola">{_e(nome)}{" · N°" + _e(p["numero"]) if p.get("numero") else ""}</span>'


def _scheda(a: dict, radice: str, i: int) -> str:
    c = colore_di(a, i)
    return (f'<article class="scheda giro-{i % 4}">{_carta(c)}<a href="{radice}articoli/{_e(a["slug"])}/">'
            f'<div class="sopra">{_pillola(a)}<time datetime="{_e(a["data"])}">{data_estesa(a["data"])}</time></div>'
            f'<h2>{_e(a["titolo"])}</h2><p>{_e(a.get("sottotitolo"))}</p>'
            f'<span class="leggi">{_lettura(a["testo"])} <span aria-hidden="true">→</span></span></a></article>')


def _pagina_articolo(a: dict, pref: dict, radice: str, url: str) -> str:
    c = colore_di(a)
    fonti = a.get("fonti") or []
    bib = ""
    if fonti:
        voci = "".join(f'<li id="fonte-{i}">{citazione_html(f)}</li>' for i, f in enumerate(fonti, 1))
        bib = f'<section class="fonti">{_carta("cielo", fine=True)}<h2>Fonti</h2><ol>{voci}</ol></section>'
    ig = pref.get("instagram")
    carosello = (f'<p class="nota">Questo articolo approfondisce il carosello «{_e(a["post"].get("gancio"))}» '
                 f'pubblicato su Instagram, <a href="https://www.instagram.com/{_e(ig)}/">@{_e(ig)}</a>.</p>'
                 if ig and a.get("post", {}).get("gancio") else "")
    aggiornato = ""
    if a.get("pubblicato") and a.get("aggiornato", "")[:10] > a.get("pubblicato", "")[:10]:
        aggiornato = f' · aggiornato il {data_estesa(a["aggiornato"])}'
    firma = _e(pref.get("autore") or pref["nome"])
    contenuto = f"""<article class="articolo colore-{c}">
<header class="testa-articolo">
  <div class="copertina">{_carta(c)}
    <div class="sopra">{_pillola(a)}{_grafico(c, "grafico-piccolo")}</div>
    <h1>{_e(a["titolo"])}</h1>
    {f'<p class="sottotitolo">{_e(a["sottotitolo"])}</p>' if a.get("sottotitolo") else ''}
  </div>
  <p class="firma">{firma} · <time datetime="{_e(a["data"])}">{data_estesa(a["data"])}</time>{aggiornato} · {_lettura(a["testo"])}</p>
</header>
<div class="testo">
{corpo_html(a["testo"])}
</div>
{bib}
<p class="nota">Gli esempi clinici sono casi composti a scopo illustrativo e non si riferiscono a persone reali. I contenuti sono divulgativi e non sostituiscono una valutazione o una consulenza professionale.</p>
{carosello}
<p class="torna"><a href="{radice}">← Tutti gli articoli</a></p>
</article>"""
    return _pagina(pref, radice, a["titolo"], contenuto, a.get("descrizione") or a.get("sottotitolo"), url, "article")


def _pagina_indice(arts: list[dict], pref: dict, radice: str, url: str) -> str:
    if arts:
        lista = "\n".join(_scheda(a, radice, i) for i, a in enumerate(arts))
    else:
        lista = '<p class="vuoto">I primi articoli arrivano a breve.</p>'
    contenuto = f"""<section class="apertura">
  {_titolo_matita(pref["nome"])}
  {_sottolineo("lilla")}
  <p class="descrizione">{_e(pref["descrizione"])}</p>
</section>
<h2 class="titoletto"><span class="evidenzia">Gli articoli</span></h2>
<section class="elenco">
{lista}
</section>"""
    return _pagina(pref, radice, pref["nome"], contenuto, canonico=url)


def testo_chi_sono(pref: dict) -> str:
    return pref.get("chi_sono") or (
        "In questo blog la variabile indipendente è lo studio: cosa dice la letteratura dell'analisi del comportamento "
        "e come incide sulla pratica clinica. Ogni articolo approfondisce un carosello pubblicato su Instagram, con le "
        "fonti citate, esempi dalla pratica e uno sguardo etico e critico sulle procedure.")


def _pagina_chi_sono(pref: dict, radice: str, url: str) -> str:
    dati = []
    if pref.get("autore"):
        dati.append(f"<dt>Autore</dt><dd>{_e(pref['autore'])}</dd>")
    if pref.get("ruolo"):
        dati.append(f"<dt>Ruolo</dt><dd>{_e(pref['ruolo'])}</dd>")
    if pref.get("ordine"):
        dati.append(f"<dt>Iscrizione all'Albo</dt><dd>{_e(pref['ordine'])}</dd>")
    if pref.get("piva"):
        dati.append(f"<dt>Partita IVA</dt><dd>{_e(pref['piva'])}</dd>")
    if pref.get("email"):
        dati.append(f'<dt>Contatti</dt><dd><a href="mailto:{_e(pref["email"])}">{_e(pref["email"])}</a></dd>')
    contenuto = (f'<article class="articolo"><header class="testa-articolo"><h1><span class="evidenzia">Chi sono</span></h1></header>'
                 f'<div class="testo">{corpo_html(testo_chi_sono(pref))}</div>'
                 + (f'<dl class="dati">{"".join(dati)}</dl>' if dati else "") + "</article>")
    return _pagina(pref, radice, "Chi sono", contenuto, canonico=url)


def _pagina_note(pref: dict, radice: str, url: str) -> str:
    titolare = _e(pref.get("autore") or pref["nome"])
    contatto = (f' Per qualsiasi richiesta: <a href="mailto:{_e(pref["email"])}">{_e(pref["email"])}</a>.'
                if pref.get("email") else "")
    contenuto = f"""<article class="articolo"><header class="testa-articolo"><h1><span class="evidenzia">Note legali e privacy</span></h1></header><div class="testo">
<h2>Contenuti</h2>
<p>Gli articoli hanno scopo divulgativo e formativo e non sostituiscono una valutazione, una diagnosi o una consulenza professionale. Le fonti sono citate in fondo a ogni articolo. Gli esempi clinici sono casi composti a scopo illustrativo e non si riferiscono a persone reali.</p>
<h2>Privacy e cookie</h2>
<p>Questo sito non usa cookie, non raccoglie dati personali tramite moduli e non usa strumenti di profilazione o di tracciamento. Il sito è ospitato su Cloudflare Pages: per consegnare le pagine e proteggerle da abusi, Cloudflare tratta dati tecnici come l'indirizzo IP, secondo la propria <a href="https://www.cloudflare.com/privacypolicy/">informativa</a>.</p>
<p>Titolare del sito: {titolare}{f" (P.IVA {_e(pref['piva'])})" if pref.get('piva') else ""}.{contatto}</p>
</div></article>"""
    return _pagina(pref, radice, "Note legali e privacy", contenuto, canonico=url)


def _feed(arts: list[dict], pref: dict, base: str) -> str:
    voci = []
    for a in arts[:30]:
        link = f"{base}/articoli/{a['slug']}/"
        quando = datetime.fromisoformat(a["data"][:10]).replace(hour=8).astimezone()
        voci.append(f"<item><title>{_e(a['titolo'])}</title><link>{_e(link)}</link><guid>{_e(link)}</guid>"
                    f"<pubDate>{format_datetime(quando)}</pubDate><description>{_e(a.get('sottotitolo'))}</description></item>")
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel><title>{_e(pref["nome"])}</title>'
            f'<link>{_e(base)}/</link><description>{_e(pref["descrizione"])}</description><language>it</language>'
            + "".join(voci) + "</channel></rss>\n")


def _sitemap(arts: list[dict], base: str) -> str:
    urls = [f"{base}/", f"{base}/chi-sono/", f"{base}/note/"] + [f"{base}/articoli/{a['slug']}/" for a in arts]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<url><loc>{_e(u)}</loc></url>" for u in urls) + "</urlset>\n")


HEADERS = """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  X-Frame-Options: DENY
  Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self'; font-src 'self'; script-src 'none'; base-uri 'self'; form-action 'none'
/font/*
  Cache-Control: public, max-age=31536000, immutable
"""


def online(arts: list[dict] | None = None) -> list[dict]:
    """Gli articoli che vanno sul sito: quelli approvati, dal più recente."""
    arts = elenco() if arts is None else arts
    return sorted((a for a in arts if a.get("stato") == "approvato"), key=lambda a: a.get("data") or "", reverse=True)


def costruisci(dest: Path, radice: str = "/", base: str = "", includi_bozze: bool = False) -> dict:
    """Scrive il sito in `dest` (la svuota). `radice` = prefisso dei link interni; `base` = indirizzo pubblico."""
    pref = preferenze()
    base = (base or pref["indirizzo"] or f"https://{pref['progetto']}.pages.dev").rstrip("/")
    tutti = elenco()
    arts = online(tutti)
    if includi_bozze:
        for a in tutti:
            if a.get("stato") != "approvato":
                arts.append({**a, "data": a.get("data") or date.today().isoformat()})
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "font").mkdir(parents=True)
    shutil.copy(STATIC / "font" / "bricolage-grotesque-latin-800-normal.woff2", dest / "font" / "bricolage-800.woff2")
    shutil.copy(STATIC / "font" / "bricolage-grotesque-latin-600-normal.woff2", dest / "font" / "bricolage-600.woff2")
    shutil.copy(STATIC / "blog-sito.css", dest / "stile.css")
    (dest / "favicon.svg").write_text(FAVICON, encoding="utf-8")

    def scrivi(rel: str, testo: str):
        f = dest / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(testo, encoding="utf-8")

    scrivi("index.html", _pagina_indice(arts, pref, radice, f"{base}/"))
    for a in arts:
        scrivi(f"articoli/{a['slug']}/index.html", _pagina_articolo(a, pref, radice, f"{base}/articoli/{a['slug']}/"))
    scrivi("chi-sono/index.html", _pagina_chi_sono(pref, radice, f"{base}/chi-sono/"))
    scrivi("note/index.html", _pagina_note(pref, radice, f"{base}/note/"))
    scrivi("404.html", _pagina(pref, radice, "Pagina non trovata",
                               f'<section class="apertura"><h1 class="titoletto"><span class="evidenzia">Pagina non trovata</span></h1><p><a href="{radice}">Tutti gli articoli</a></p></section>'))
    scrivi("feed.xml", _feed(arts, pref, base))
    scrivi("sitemap.xml", _sitemap(arts, base))
    scrivi("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")
    scrivi("_headers", HEADERS)
    return {"articoli": len(arts), "cartella": str(dest)}


def cartella_sito() -> Path:
    return cartella() / "sito"


def cartella_anteprima() -> Path:
    return cartella() / "anteprima"


# --------------------------------------------------------------------------- #
# Pubblicazione su Cloudflare Pages (wrangler)
# --------------------------------------------------------------------------- #

def _ambiente() -> dict:
    percorsi = [str(NODE_LOCALE), "/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local" / "bin")]
    env = dict(os.environ)
    env["PATH"] = ":".join(percorsi + [env.get("PATH", "/usr/bin:/bin")])
    env["WRANGLER_SEND_METRICS"] = "false"
    env["CI"] = "1"                         # niente domande interattive
    return env


def npx() -> str | None:
    for d in _ambiente()["PATH"].split(":"):
        f = Path(d) / "npx"
        if d and f.is_file() and os.access(f, os.X_OK):
            return str(f)
    return None


def _wrangler(*args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    exe = npx()
    if not exe:
        raise NonSiPuo("Per pubblicare serve Node.js: premi «Collega Cloudflare», lo installo io.")
    return subprocess.run([exe, "--yes", "wrangler@4", *args], capture_output=True, text=True, timeout=timeout,
                          env=_ambiente(), cwd=str(cartella()))


def stato_cloudflare() -> dict:
    if not npx():
        return {"node": False, "collegato": False, "account": ""}
    try:
        r = _wrangler("whoami", timeout=120)
    except (subprocess.TimeoutExpired, OSError):
        return {"node": True, "collegato": False, "account": ""}
    uscita = r.stdout + r.stderr
    if r.returncode != 0 or "not authenticated" in uscita.lower():
        return {"node": True, "collegato": False, "account": ""}
    m = re.search(r"associated with the email (\S+?)\.?\s", uscita)
    return {"node": True, "collegato": True, "account": m.group(1) if m else ""}


SCRIPT_COLLEGA = r"""
if ! command -v npx >/dev/null 2>&1; then
  echo "Installo Node.js (serve per pubblicare il sito), senza password, in ~/.local/postilla-node…"
  ARCH=$(uname -m); [ "$ARCH" = "x86_64" ] && ARCH=x64
  FILE=$(curl -fsSL https://nodejs.org/dist/latest-v22.x/SHASUMS256.txt | grep -o "node-v[0-9.]*-darwin-$ARCH.tar.gz" | head -1)
  [ -n "$FILE" ] || { echo "Non riesco a trovare Node.js per questo Mac."; exit 1; }
  mkdir -p "$HOME/.local/postilla-node"
  curl -fsSL "https://nodejs.org/dist/latest-v22.x/$FILE" | tar -xz -C "$HOME/.local/postilla-node" --strip-components 1
  export PATH="$HOME/.local/postilla-node/bin:$PATH"
fi
echo "Ora si apre il browser: entra in Cloudflare (o crea un account gratuito) e premi Allow."
npx --yes wrangler@4 login
"""


def apri_collegamento() -> None:
    import motori
    comando = f'export PATH="{NODE_LOCALE}:/opt/homebrew/bin:/usr/local/bin:$PATH"\n' + SCRIPT_COLLEGA.strip()
    motori._finestra_login("Collega Cloudflare", "Serve una volta sola, per pubblicare il blog su Cloudflare Pages.",
                           comando)


def _indirizzo_da(testo: str) -> str:
    """https://abc123.nome.pages.dev (la singola versione) → https://nome.pages.dev (il sito)."""
    m = re.findall(r"https://([a-z0-9-]+(?:\.[a-z0-9-]+)*)\.pages\.dev", testo or "")
    for host in m:
        parti = host.split(".")
        return f"https://{parti[-1]}.pages.dev"
    return ""


def pubblica(avanzamento=None) -> dict:
    """Costruisce il sito e lo carica su Cloudflare Pages. Ritorna {"indirizzo", "articoli"}."""
    pref = preferenze()
    arts = online()
    if not arts:
        raise NonSiPuo("Non c'è ancora nessun articolo approvato da pubblicare.")
    if avanzamento:
        avanzamento(0.1, "Controllo il collegamento con Cloudflare…")
    st = stato_cloudflare()
    if not st["node"]:
        raise NonSiPuo("Per pubblicare serve Node.js: premi «Collega Cloudflare», lo installo io.")
    if not st["collegato"]:
        raise NonSiPuo("Postilla non è ancora collegata a Cloudflare: premi «Collega Cloudflare».")
    prog = pref["progetto"]
    indirizzo = pref["indirizzo"]
    if not indirizzo:
        if avanzamento:
            avanzamento(0.25, "Creo il sito su Cloudflare (solo la prima volta)…")
        r = _wrangler("pages", "project", "create", prog, "--production-branch", "main")
        uscita = r.stdout + r.stderr
        if r.returncode != 0 and "already exists" not in uscita.lower() and "8000002" not in uscita:
            raise NonSiPuo("Cloudflare non ha creato il sito: " + _ultima_riga(uscita))
        indirizzo = _indirizzo_da(uscita) or f"https://{prog}.pages.dev"
    if avanzamento:
        avanzamento(0.4, "Preparo le pagine…")
    dest = cartella_sito()
    costruisci(dest, "/", indirizzo)
    if avanzamento:
        avanzamento(0.6, "Carico il sito su Cloudflare…")
    r = _wrangler("pages", "deploy", str(dest), "--project-name", prog, "--branch", "main", "--commit-dirty=true")
    uscita = r.stdout + r.stderr
    if r.returncode != 0:
        raise NonSiPuo("Cloudflare non ha accettato il sito: " + _ultima_riga(uscita))
    indirizzo = indirizzo or _indirizzo_da(uscita)
    oggi = dv._ora()
    with _blocco:
        for a in arts:
            x = leggi(a["id"])
            if x and not x.get("pubblicato"):
                x["pubblicato"] = oggi
                _scrivi(x)
    impostazioni.salva({"blog_indirizzo": indirizzo, "blog_pubblicato_il": oggi})
    if avanzamento:
        avanzamento(1, "Pubblicato")
    return {"indirizzo": indirizzo, "articoli": len(arts)}


def _ultima_riga(testo: str) -> str:
    righe = [r.strip() for r in re.sub(r"\x1b\[[0-9;]*m", "", testo or "").splitlines() if r.strip()]
    errori = [r for r in righe if "error" in r.lower() or "✘" in r]
    return ((errori or righe or ["nessuna risposta"])[-1])[:300]


# --------------------------------------------------------------------------- #
# Pagine e API
# --------------------------------------------------------------------------- #

def info_attivita(etichetta: str) -> dict:
    return {"tipo": "blog", "etichetta": etichetta, "uid": None, "titolo": "", "motore": "Postilla"}


def esito_attivita(risultato) -> dict:
    aid = (risultato or {}).get("articolo")
    return {"messaggio": "Approfondimento per il blog pronto da rivedere", "link": f"/blog/{aid}" if aid else "/blog"}


def _per_pagina(a: dict) -> dict:
    return {**a, "parole": parole(a.get("testo", "")), "minuti": minuti(a.get("testo", "")),
            "quando": data_estesa(a.get("data") or a.get("creato") or ""),
            "fonti_html": [citazione_html(f) for f in a.get("fonti") or []]}


def crea_router(pagina, lavoro, solo_mac):
    r = APIRouter()

    def errore(e: Exception):
        return JSONResponse({"errore": str(e)}, status_code=400)

    @r.get("/blog", response_class=HTMLResponse)
    def pagina_blog(request: Request):
        arts = [_per_pagina(a) for a in elenco()]
        return pagina(request, "blog.html", attivo="blog", articoli=arts, pref=preferenze(),
                      n_online=len(online()), chi_sono_predefinito=testo_chi_sono({}))

    @r.get("/blog/anteprima/{resto:path}")
    def anteprima(resto: str = ""):
        dest = cartella_anteprima()
        if not resto or resto.endswith("/") or resto.endswith(".html") or not dest.exists():
            costruisci(dest, "/blog/anteprima/", includi_bozze=True)
        f = (dest / resto).resolve()
        if dest.resolve() not in f.parents and f != dest.resolve():
            raise HTTPException(404)
        if f.is_dir():
            f = f / "index.html"
        if not f.is_file():
            raise HTTPException(404, "Pagina non trovata")
        return FileResponse(f, headers={"Cache-Control": "no-store"})

    @r.get("/blog/{aid}", response_class=HTMLResponse)
    def pagina_articolo(request: Request, aid: str):
        a = leggi(aid) if re.fullmatch(r"[0-9a-f]{8}", aid) else None
        if not a:
            raise HTTPException(404, "Articolo non trovato")
        return pagina(request, "blog_articolo.html", attivo="blog", a=_per_pagina(a), pref=preferenze())

    @r.post("/api/blog/da-post")
    async def da_post(request: Request):
        d = await request.json()
        sid, pid = str(d.get("settimana") or ""), str(d.get("post") or "")
        if not dv._valido(sid) or not pid:
            return errore(NonSiPuo("Post non trovato"))
        return {"lavoro": lavoro(scrivi_da_post, sid, pid, ia_info=info_attivita("Approfondimento per il blog"))}

    @r.post("/api/blog/preferenze")
    async def preferenze_salva(request: Request):
        try:
            return salva_preferenze(await request.json())
        except NonSiPuo as e:
            return errore(e)

    @r.get("/api/blog/cloudflare")
    def cloudflare():
        return {**stato_cloudflare(), "indirizzo": preferenze()["indirizzo"]}

    @r.post("/api/blog/collega", dependencies=[Depends(solo_mac)])
    def collega():
        apri_collegamento()
        return {"ok": True}

    @r.post("/api/blog/pubblica", dependencies=[Depends(solo_mac)])
    def pubblica_sito():
        return {"lavoro": lavoro(pubblica)}

    @r.post("/api/blog/{aid}")
    async def salva(aid: str, request: Request):
        try:
            a = modifica(aid, await request.json())
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True, "stato": a["stato"], "slug": a["slug"], "parole": parole(a["testo"])}

    @r.post("/api/blog/{aid}/rifai")
    def rifai(aid: str):
        a = leggi(aid) if re.fullmatch(r"[0-9a-f]{8}", aid) else None
        if not a or not a.get("post"):
            return errore(NonSiPuo("Articolo non trovato"))
        return {"lavoro": lavoro(scrivi_da_post, a["post"]["sid"], a["post"]["pid"],
                                 ia_info=info_attivita("Approfondimento per il blog"))}

    @r.post("/api/blog/{aid}/togli")
    def togli_articolo(aid: str):
        try:
            togli(aid)
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    return r
