"""Riassunti, traduzioni e domande sui singoli articoli, più la coda per riassumere una raccolta intera.

I risultati restano nella cartella dell'articolo:
    riassunto.md      riassunto strutturato in italiano
    traduzione.md     traduzione (abstract o articolo completo)
    traduzione_parziale.json   avanzamento di una traduzione completa interrotta (per riprenderla)
    metadati.json     → "riassunto", "traduzione", "tag_proposti", "note"
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import attivita
import libreria as lib
import motori
import testo as tx
from motori import ErroreMotore

MAX_TESTO = 90_000          # caratteri di articolo passati per riassunti e domande
SEZIONI = ["Obiettivo e domanda di ricerca", "Partecipanti e setting", "Disegno sperimentale",
           "Variabili e procedura", "Risultati", "Limiti", "Implicazioni per la pratica"]

PRESET = {
    "semplice": "Spiegami questo articolo in parole semplici, come lo racconteresti a un collega appena arrivato: "
                "di cosa parla, cosa hanno fatto, cosa hanno trovato e perché è importante.",
    "procedura": "Estrai la procedura dell'intervento passo per passo, in un elenco numerato che un terapista "
                 "possa seguire: materiali, istruzioni, prompt e fading, rinforzo, criteri di padronanza, "
                 "raccolta dati. Indica le pagine quando puoi.",
    "genitori": "Elenca i punti utili per genitori e insegnanti: cosa possono fare in pratica a casa o a scuola "
                "sulla base di questo articolo, con un linguaggio semplice e senza gergo tecnico.",
}
PRESET_NOMI = {"semplice": "Spiegamelo in parole semplici", "procedura": "Procedura passo passo (testo)",
               "genitori": "Punti utili per genitori e insegnanti"}


def _ora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _contesto(a: dict) -> str:
    autori = ", ".join(a["authors"][:8]) or "non indicati"
    return (f"Titolo: {a['title']}\nAutori: {autori}\nAnno: {a.get('year') or 'non indicato'}\n"
            f"Rivista: {a.get('journal') or 'non indicata'}")


def _materiale(a: dict, cartella: Path, max_car: int = MAX_TESTO) -> tuple[str, Path | None, str]:
    """Ritorna (testo da mettere nel prompt, eventuale PDF da far leggere al motore, nota sulla fonte)."""
    d = tx.estrai(cartella)
    if d.get("pagine") and not d.get("scansionato"):
        return tx.con_pagine(tx.senza_bibliografia(d["pagine"]), max_car), None, "testo completo"
    pdf = lib.trova_pdf(cartella)
    if pdf and d.get("scansionato") and isinstance(motori.attivo(), motori.Gemini):
        return "(Il documento è il file PDF allegato: leggilo direttamente.)", pdf, "PDF letto da Gemini"
    if a.get("abstract"):
        return f"ABSTRACT:\n{a['abstract']}", None, "solo abstract"
    if d.get("scansionato"):
        raise ErroreMotore("altro", "Questo PDF è una scansione senza testo e non ho un abstract: "
                                    "per leggerlo serve Gemini collegato.")
    raise ErroreMotore("altro", "Non ho né il PDF né l'abstract di questo articolo.")


def _intestazione(a: dict, titolo: str, motore: str, extra: str = "") -> str:
    autori = ", ".join(a["authors"][:6]) + (" et al." if len(a["authors"]) > 6 else "")
    riga = " · ".join(x for x in (autori, str(a.get("year") or ""), a.get("journal") or "") if x)
    return f"# {titolo}\n\n**{a['title']}**  \n*{riga}*\n\n> Generato da {motore} il {datetime.now():%d/%m/%Y}{extra}\n\n"


# --------------------------------------------------------------------------- #
# Riassunto
# --------------------------------------------------------------------------- #

def riassumi(uid: str, lunghezza: str = "dettagliato", avanzamento=None) -> dict:
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    if avanzamento:
        avanzamento(0.1, "Leggo l'articolo…")
    materiale, pdf, fonte = _materiale(a, cartella)
    motore = motori.attivo()
    misura = ("breve: per ogni sezione 1-3 frasi" if lunghezza == "breve"
              else "dettagliato: per ogni sezione un paragrafo completo, con i dati numerici principali")
    prompt = (
        f"{_contesto(a)}\n\n<documento>\n{materiale}\n</documento>\n\n"
        "COMPITO: scrivi in italiano un riassunto dell'articolo per un analista del comportamento, "
        f"nella versione {misura}. Usa esattamente queste sezioni come titoli Markdown di secondo livello (##): "
        + "; ".join(SEZIONI) + ". "
        "Se l'articolo non è uno studio sperimentale (per esempio una rassegna o un articolo teorico), adatta le "
        "sezioni e scrivi 'Non applicabile' dove serve. Mantieni i termini tecnici ABA (per esempio RIRD, "
        "mand, tact, intraverbale) e alla prima occorrenza aggiungi l'originale inglese tra parentesi se lo traduci. "
        "Non aggiungere introduzioni o conclusioni fuori dalle sezioni. "
        "Nell'ultima riga scrivi 'TAG:' seguito da 3-6 parole chiave brevi in italiano, separate da virgole, "
        "utili per classificare l'articolo."
    )
    if avanzamento:
        avanzamento(0.3, f"{motore.nome} sta scrivendo il riassunto…")
    risposta = motore.chiedi(prompt, timeout=900, pdf=pdf, etichetta=f"riassunto {lunghezza} · {a['title'][:70]}")
    tags = []
    m = re.search(r"^\s*\**TAG\**\s*:\s*(.+)$", risposta, re.IGNORECASE | re.MULTILINE)
    if m:
        tags = [t.strip(" .*#") for t in m.group(1).split(",") if t.strip(" .*#")][:6]
        risposta = (risposta[:m.start()] + risposta[m.end():]).strip()
    nota_fonte = "" if fonte == "testo completo" else f" · basato su: {fonte}"
    (cartella / "riassunto.md").write_text(
        _intestazione(a, f"Riassunto {lunghezza}", motore.nome, nota_fonte) + risposta.strip() + "\n", encoding="utf-8")
    meta = lib.leggi_meta(cartella)
    meta["riassunto"] = {"creato": _ora(), "motore": motore.nome, "lunghezza": lunghezza, "fonte": fonte}
    gia = {t.lower() for t in meta.get("tags") or []}
    meta["tag_proposti"] = [t for t in tags if t.lower() not in gia]
    lib.scrivi_meta(cartella, meta)
    lib.registra(cartella, meta)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"ok": True, "tag_proposti": meta["tag_proposti"]}


# --------------------------------------------------------------------------- #
# Traduzione
# --------------------------------------------------------------------------- #

def _regole_traduzione(lingua: str) -> str:
    return (f"Traduci in {lingua} il testo tra <documento> e </documento>. Restituisci SOLO la traduzione, senza "
            "commenti. Mantieni la struttura: i titoli di sezione diventano titoli Markdown (##), gli elenchi "
            "restano elenchi. Mantieni i termini tecnici dell'analisi del comportamento: alla prima occorrenza "
            "scrivi il termine tradotto seguito dall'originale inglese tra parentesi, per esempio "
            "'interruzione e reindirizzamento della risposta (response interruption and redirection, RIRD)'; "
            "sigle, nomi di test e strumenti restano in originale. Non tradurre i riferimenti bibliografici "
            "tra parentesi (Autore, anno). Ignora numeri di pagina, intestazioni e piè di pagina ripetuti della rivista.")


def traduci(uid: str, cosa: str = "abstract", lingua: str = "italiano", avanzamento=None) -> dict:
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    motore = motori.attivo()
    avanza = avanzamento or (lambda f, m: None)

    if cosa == "abstract":
        sorgente = a.get("abstract")
        if not sorgente:
            d = tx.estrai(cartella)
            if d.get("pagine") and not d.get("scansionato"):
                sorgente = d["pagine"][0]["testo"][:3500]
        if not sorgente:
            raise ErroreMotore("altro", "Questo articolo non ha un abstract da tradurre.")
        avanza(0.3, f"{motore.nome} sta traducendo l'abstract…")
        corpo = motore.chiedi(f"<documento>\n{sorgente}\n</documento>\n\n{_regole_traduzione(lingua)}", timeout=420,
                              etichetta=f"traduzione abstract · {a['title'][:70]}")
        testo_md = _intestazione(a, f"Traduzione dell'abstract ({lingua})", motore.nome) + "## Abstract\n\n" + corpo.strip() + "\n"
        parziale = None
    else:
        d = tx.estrai(cartella)
        if not d.get("pagine") or d.get("scansionato"):
            raise ErroreMotore("altro", "Per tradurre l'articolo completo serve un PDF con testo "
                                        "(questo è una scansione o manca il PDF).")
        pezzi = tx.blocchi(tx.senza_bibliografia(d["pagine"]))
        parziale = cartella / "traduzione_parziale.json"
        stato = {"lingua": lingua, "firma": d["firma"], "fatti": [None] * len(pezzi)}
        if parziale.exists():  # ripresa di una traduzione interrotta
            prec = json.loads(parziale.read_text(encoding="utf-8"))
            if prec.get("firma") == d["firma"] and prec.get("lingua") == lingua and len(prec["fatti"]) == len(pezzi):
                stato = prec
        for i, p in enumerate(pezzi):
            if stato["fatti"][i]:
                continue
            avanza(i / len(pezzi), f"Traduco la parte {i + 1} di {len(pezzi)} (pagine {p['pagine'][0]}–{p['pagine'][-1]})…")
            contesto = (f"Questa è la parte {i + 1} di {len(pezzi)} dell'articolo “{a['title']}”. "
                        + ("Nelle parti precedenti i termini tecnici principali sono già stati presentati con l'originale "
                           "inglese: ripetilo solo per termini nuovi. " if i else ""))
            stato["fatti"][i] = motore.chiedi(f"<documento>\n{p['testo']}\n</documento>\n\n{contesto}{_regole_traduzione(lingua)}",
                                              timeout=600,
                                              etichetta=f"traduzione parte {i + 1}/{len(pezzi)} · {a['title'][:60]}").strip()
            parziale.write_text(json.dumps(stato, ensure_ascii=False), encoding="utf-8")
        testo_md = (_intestazione(a, f"Traduzione completa ({lingua})", motore.nome, " · bibliografia esclusa")
                    + "\n\n".join(stato["fatti"]) + "\n")
    (cartella / "traduzione.md").write_text(testo_md, encoding="utf-8")
    if parziale and parziale.exists():
        parziale.unlink()  # file di lavoro creato da noi: la traduzione ora è completa
    meta = lib.leggi_meta(cartella)
    meta["traduzione"] = {"creato": _ora(), "motore": motore.nome, "tipo": cosa, "lingua": lingua}
    lib.scrivi_meta(cartella, meta)
    lib.registra(cartella, meta)
    avanza(1, "Fatto")
    return {"ok": True}


def traduzione_in_sospeso(cartella: Path) -> dict | None:
    p = cartella / "traduzione_parziale.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    return {"fatti": sum(1 for x in d["fatti"] if x), "totale": len(d["fatti"]), "lingua": d["lingua"]}


# --------------------------------------------------------------------------- #
# Domande libere su un articolo
# --------------------------------------------------------------------------- #

def chiedi(uid: str, domanda: str, avanzamento=None) -> dict:
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    materiale, pdf, fonte = _materiale(a, cartella)
    motore = motori.attivo()
    if avanzamento:
        avanzamento(0.3, f"{motore.nome} sta leggendo l'articolo…")
    prompt = (f"{_contesto(a)}\n\n<documento>\n{materiale}\n</documento>\n\n"
              "Rispondi in italiano alla domanda dell'utente usando solo il contenuto dell'articolo. "
              "Quando puoi, indica la pagina tra parentesi, per esempio (p. 4), usando i segnaposto [p. N] del testo. "
              f"Se la risposta non è nell'articolo, dillo chiaramente.\n\nDOMANDA DELL'UTENTE: {domanda.strip()}")
    risposta = motore.chiedi(prompt, timeout=600, pdf=pdf, etichetta=f"domanda · {a['title'][:70]}")
    return {"domanda": domanda.strip(), "risposta": risposta, "motore": motore.nome, "fonte": fonte}


def salva_nota(uid: str, domanda: str, risposta: str, motore: str) -> dict:
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    meta = lib.leggi_meta(cartella)
    nota = {"id": uuid.uuid4().hex[:8], "data": _ora(), "domanda": domanda, "risposta": risposta, "motore": motore}
    meta.setdefault("note", []).append(nota)
    lib.scrivi_meta(cartella, meta)
    return nota


def togli_nota(uid: str, nota_id: str) -> None:
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    meta = lib.leggi_meta(cartella)
    meta["note"] = [n for n in meta.get("note") or [] if n["id"] != nota_id]
    lib.scrivi_meta(cartella, meta)


def accetta_tag(uid: str, tag: str) -> None:
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    meta = lib.leggi_meta(cartella)
    meta["tag_proposti"] = [t for t in meta.get("tag_proposti") or [] if t.lower() != tag.lower()]
    lib.scrivi_meta(cartella, meta)
    if tag.lower() not in {t.lower() for t in a["tags"]}:
        lib.aggiorna_articolo(a["cartella"], {"tags": a["tags"] + [tag]})
    else:
        lib.registra(cartella, meta)


# --------------------------------------------------------------------------- #
# Coda: riassumere una raccolta intera, uno alla volta
# --------------------------------------------------------------------------- #

class Coda:
    ATTESE = [60, 180, 600]   # secondi di attesa quando il motore segnala un limite

    def __init__(self):
        self.lock = threading.Lock()
        self.voci: list[dict] = []
        self.stato = "ferma"          # ferma | in corso | in pausa | attesa
        self.messaggio = ""
        self._pausa = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def aggiungi(self, uids: list[str], lunghezza: str) -> int:
        with self.lock:
            presenti = {v["uid"] for v in self.voci if v["stato"] in ("in attesa", "in corso")}
            nuove = 0
            for u in uids:
                a = lib.articolo(u)
                if a and u not in presenti:
                    self.voci.append({"uid": u, "titolo": a["title"], "lunghezza": lunghezza,
                                      "stato": "in attesa", "errore": ""})
                    nuove += 1
        self.avvia()
        return nuove

    def avvia(self):
        self._pausa.clear()
        self._stop.clear()
        if not self._thread or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._lavora, daemon=True)
            self._thread.start()

    def pausa(self):
        self._pausa.set()
        self.stato, self.messaggio = "in pausa", "In pausa: l'articolo in corso viene completato, poi mi fermo."

    def ferma(self):
        self._stop.set()
        with self.lock:
            for v in self.voci:
                if v["stato"] == "in attesa":
                    v["stato"] = "annullato"
        self.messaggio = "Coda fermata."

    def svuota_finiti(self):
        with self.lock:
            self.voci = [v for v in self.voci if v["stato"] in ("in attesa", "in corso")]

    def _attendi(self, secondi: int) -> bool:
        for _ in range(secondi):
            if self._stop.is_set():
                return False
            time.sleep(1)
        return True

    def _lavora(self):
        while not self._stop.is_set():
            if self._pausa.is_set():
                self.stato = "in pausa"
                time.sleep(1)
                continue
            with self.lock:
                voce = next((v for v in self.voci if v["stato"] == "in attesa"), None)
            if not voce:
                break
            voce["stato"], self.stato = "in corso", "in corso"
            self.messaggio = f"Riassumo: {voce['titolo'][:80]}"
            tentativi = 0
            traccia = attivita.inizia("coda", f"Riassunto {voce['lunghezza']} (raccolta)", voce["uid"], voce["titolo"],
                                      motori.attivo().nome)
            while True:
                try:
                    riassumi(voce["uid"], voce["lunghezza"], avanzamento=lambda f, m: attivita.progresso(traccia, m))
                    voce["stato"] = "fatto"
                    attivita.concludi(traccia, "fatto", "Riassunto pronto", link=f"/lettura/{voce['uid']}/riassunto")
                    break
                except ErroreMotore as e:
                    if e.tipo == "limite" and tentativi < len(self.ATTESE):
                        attesa = self.ATTESE[tentativi]
                        tentativi += 1
                        self.stato = "attesa"
                        self.messaggio = f"Il motore ha raggiunto un limite: riprovo tra {attesa // 60} minuti."
                        attivita.progresso(traccia, self.messaggio)
                        if not self._attendi(attesa):
                            voce["stato"] = "annullato"
                            attivita.concludi(traccia, "annullato", "Coda fermata")
                            break
                        self.stato = "in corso"
                        continue
                    voce["stato"], voce["errore"] = "errore", e.messaggio
                    attivita.concludi(traccia, "errore", e.messaggio, e.dettaglio)
                    if e.tipo in ("non_collegato", "limite"):
                        self.pausa()
                        self.messaggio = e.messaggio + " La coda è in pausa."
                    break
                except Exception as e:
                    voce["stato"], voce["errore"] = "errore", str(e)[:200]
                    motori.registro().exception("Coda: riassunto non riuscito (%s)", voce["titolo"][:80])
                    attivita.concludi(traccia, "errore", f"Qualcosa non ha funzionato: {e}"[:300], repr(e))
                    break
            time.sleep(2)  # un piccolo respiro tra un articolo e l'altro
        if self.stato not in ("in pausa",):
            self.stato = "ferma"
            fatti = sum(v["stato"] == "fatto" for v in self.voci)
            self.messaggio = f"Coda completata: {fatti} riassunti pronti." if fatti else self.messaggio

    def istantanea(self) -> dict:
        with self.lock:
            voci = [dict(v) for v in self.voci]
        fatti = sum(v["stato"] == "fatto" for v in voci)
        totale = sum(v["stato"] != "annullato" for v in voci)
        return {"stato": self.stato, "messaggio": self.messaggio, "voci": voci, "fatti": fatti, "totale": totale}


CODA = Coda()


# --------------------------------------------------------------------------- #
# Report giornaliero: digest in italiano
# --------------------------------------------------------------------------- #

def digest_report(articoli: list[dict]) -> str | None:
    motore = motori.qualcuno_collegato()
    if not motore or not articoli:
        return None
    voci = []
    for a in articoli[:60]:
        voci.append(f"DOI: {a['doi']}\nRivista: {a['rivista']}\nTitolo: {a['title']}\n"
                    f"Abstract: {(a.get('abstract') or 'non disponibile')[:1200]}")
    prompt = ("<documento>\n" + "\n\n".join(voci) + "\n</documento>\n\n"
              "FORMATO_JSON_REPORT. Sono gli articoli appena usciti nelle riviste di analisi del comportamento seguite "
              "da un analista ABA italiano. Rispondi SOLO con un oggetto JSON valido, senza testo prima o dopo, con: "
              "\"digest\": un testo in italiano di 4-8 frasi intitolabile 'Cosa è uscito', che raggruppa le novità per "
              "temi e segnala le più utili per la pratica clinica; \"righe\": un oggetto che a ogni DOI associa una sola "
              "frase in italiano (massimo 30 parole) che dice di cosa parla l'articolo. Basati solo su titoli e abstract.")
    voce = attivita.inizia("report", f"Sintesi del report ({len(articoli)} articoli)", motore=motore.nome)
    try:
        risposta = motore.chiedi(prompt, timeout=600, etichetta=f"sintesi del report ({len(articoli)} articoli)")
    except ErroreMotore as e:
        attivita.concludi(voce, "errore", e.messaggio, e.dettaglio)
        raise
    attivita.concludi(voce, "fatto", "Sintesi scritta", link="/report")
    m = re.search(r"\{.*\}", risposta, re.DOTALL)
    dati = json.loads(m.group(0)) if m else {}
    righe = {k.lower(): v for k, v in (dati.get("righe") or {}).items()}
    for a in articoli:
        if righe.get(a["doi"].lower()):
            a["sintesi_it"] = righe[a["doi"].lower()]
    if dati.get("digest"):
        return f"{dati['digest'].strip()}\n\n*Sintesi scritta da {motore.nome}.*"
    return None
