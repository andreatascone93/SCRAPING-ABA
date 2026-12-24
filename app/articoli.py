"""La cartella ARTICOLI di iCloud: la libreria "da usare con gli strumenti di sempre" (Finder, File sull'iPad).

Andrea tiene i suoi PDF in una cartella di iCloud, uno per articolo, chiamati solo con il titolo
("Assessing And Treating Vocal Stereotypy In Children With Autism.pdf"). L'app:
- mette lì una copia di ogni PDF che trova o che riceve, chiamata allo stesso modo (`pubblica`);
- importa i PDF che lui trascina nella cartella e li rinomina allo stesso modo (`controlla`);
- rinomina col titolo ogni file collegato a un articolo: all'avvio, quando lui conferma un "da verificare" e quando
  cambia il titolo (`rinomina_col_titolo`, `rinomina_tutti`);
- salva lì le traduzioni con l'impaginato originale come "ITA_<stesso nome>.pdf" (`pubblica_traduzione`).

La copia di lavoro dell'app (con scheda, appunti, riassunti) resta nella libreria dell'app. Ogni articolo va in
ARTICOLI una volta sola (`articoli_file` in metadati.json): se lì un file viene cancellato o spostato, l'app non lo rimette.
I file che sono solo "in iCloud" (non scaricati sul Mac) non vengono aperti senza motivo.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import sys
import re
import shutil
import tempfile
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import impostazioni
import libreria as lib

ICLOUD = (Path.home() / "iCloudDrive" if sys.platform == "win32"            # iCloud per Windows
          else Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs")
PREDEFINITA = ICLOUD / "P.IVA" / "ABA - MATERIALI E ARTICOLI" / "ARTICOLI"
PREFISSO_ITA = "ITA_"
FONTE = "Cartella ARTICOLI"
MAX_BYTE = 200                     # macOS accetta 255 byte per nome: resto largo (iCloud aggiunge " 2" ai doppioni)
SF_DATALESS = 0x40000000           # file di iCloud non scaricato sul Mac
VISTI = lib.BASE_DIR / "dati" / "articoli_visti.json"

_blocco = threading.Lock()


class _Registro:
    """Registro in logs/articoli.log (cosa copio, importo e rinomino in ARTICOLI), aperto al primo uso."""
    _log = None

    def __getattr__(self, nome):
        if _Registro._log is None:
            import motori
            lg = logging.getLogger("aba.articoli")
            lg.setLevel(logging.INFO)
            lg.propagate = False
            try:
                motori.LOG.mkdir(parents=True, exist_ok=True)
                h = logging.handlers.RotatingFileHandler(motori.LOG / "articoli.log", maxBytes=1_000_000, backupCount=2,
                                                         encoding="utf-8")
                h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
                lg.addHandler(h)
            except OSError:
                pass
            _Registro._log = lg
        return getattr(_Registro._log, nome)


log = _Registro()


# --------------------------------------------------------------------------- #
# Nome dei file, come nella cartella ARTICOLI
# --------------------------------------------------------------------------- #

def nome_file(titolo: str, prefisso: str = "") -> str:
    """"Assessing and treating vocal stereotypy: a review" -> "Assessing And Treating Vocal Stereotypy A Review.pdf"."""
    t = unicodedata.normalize("NFC", str(titolo or ""))
    t = re.sub(r"<[^>]+>", "", t)                                    # tag HTML/JATS nei titoli di Crossref
    t = re.sub(r'[:;,()\[\]{}"“”/\\|*<>\x00-\x1f_]', " ", t)
    if sys.platform == "win32":
        t = t.replace("?", " ")                                       # vietato nei nomi di file di Windows
    t = re.sub(r"(?<=\S)[-\u2010\u2011](?=\S)", " ", t)              # "Parent-Mediated" -> "Parent Mediated" (anche ‐ di Crossref)
    t = " ".join(p[:1].upper() + p[1:] for p in t.split())          # ogni parola con la maiuscola, il resto com'è
    t = t.strip(" .") or "Senza titolo"
    while len((prefisso + t + ".pdf").encode("utf-8")) > MAX_BYTE:
        corto = t.rsplit(" ", 1)[0] if " " in t else t[:-1]
        t = corto.strip(" .") or t[:-1]
    return f"{prefisso}{t}.pdf"


def nome_traduzione(nome_originale: str) -> str:
    return PREFISSO_ITA + nome_originale


def e_traduzione(nome: str) -> bool:
    return nome.upper().startswith(PREFISSO_ITA)


# --------------------------------------------------------------------------- #
# Dov'è la cartella
# --------------------------------------------------------------------------- #

def prova_automatica() -> bool:
    """Vero durante le prove automatiche (motore simulato o libreria in una cartella temporanea): allora la vera
    cartella ARTICOLI di iCloud non si usa mai, nemmeno se c'è (il 12/12 una prova ci aveva messo dei PDF finti)."""
    if os.environ.get("ABA_MOTORE_SIMULATO") == "1":
        return True
    try:
        tmp = Path(tempfile.gettempdir()).resolve()
        lib_dir = Path(lib.LIBRERIA).resolve()
    except OSError:
        return True
    return lib_dir == tmp or tmp in lib_dir.parents or str(lib_dir).startswith(("/tmp/", "/private/tmp/", "/var/folders/",
                                                                                   "/private/var/folders/"))


def cartella() -> Path | None:
    """La cartella ARTICOLI, se è attiva e c'è. Impostazione `cartella_articoli`: assente = quella di iCloud
    se esiste (mai durante le prove automatiche), vuota = spenta."""
    valore = impostazioni.leggi().get("cartella_articoli")
    if valore is None:
        p = None if prova_automatica() else PREDEFINITA
    else:
        p = Path(valore).expanduser() if str(valore).strip() else None
        if p and prova_automatica() and not _temporanea(p):
            p = None      # il 21/12 una prova (test_scheda) aveva scritto un PDF finto nella vera cartella impostata
    return p if p and p.is_dir() else None


def _temporanea(p: Path) -> bool:
    try:
        tmp, p = Path(tempfile.gettempdir()).resolve(), Path(p).resolve()
    except OSError:
        return False
    return tmp in p.parents or str(p).startswith(("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/"))


def stato() -> dict:
    valore = impostazioni.leggi().get("cartella_articoli")
    p = cartella()
    return {"attiva": p is not None, "percorso": str(p) if p else "",
            "leggibile": lib.percorso_leggibile(p) if p else [],
            "spenta": valore is not None and not str(valore).strip(),
            "predefinita": str(PREDEFINITA)}


def non_scaricato(f: Path) -> bool:
    try:
        return bool(getattr(f.stat(), "st_flags", 0) & SF_DATALESS)
    except OSError:
        return False


def _libero(dest: Path) -> Path:
    """"Titolo.pdf" occupato: "Titolo (2).pdf", "Titolo (3).pdf", ..."""
    if not dest.exists():
        return dest
    n = 2
    while (dest.with_name(f"{dest.stem} ({n}){dest.suffix}")).exists():
        n += 1
    return dest.with_name(f"{dest.stem} ({n}){dest.suffix}")


def _copia(sorgente: Path, dest: Path) -> None:
    """Copia scrivendo prima un file nascosto: iCloud e il Finder non vedono mai un PDF a metà."""
    tmp = dest.with_name("." + dest.name + ".tmp")
    shutil.copyfile(sorgente, tmp)
    os.replace(tmp, dest)


# --------------------------------------------------------------------------- #
# Dall'app verso ARTICOLI
# --------------------------------------------------------------------------- #

def pubblica(cartella_art: Path) -> str | None:
    """Mette in ARTICOLI il PDF di un articolo della libreria, una volta sola. Ritorna il nome usato in ARTICOLI."""
    return _pubblica(cartella_art)[0]


def _pubblica(cartella_art: Path) -> tuple[str | None, bool]:
    a_dir = cartella()
    if a_dir is None:
        return None, False
    meta = lib.leggi_meta(cartella_art)
    if meta.get("articoli_file"):
        return meta["articoli_file"], False
    pdf = lib.trova_pdf(cartella_art)
    if pdf is None:
        return None, False
    if gia := gia_presente(a_dir, pdf, meta):            # importato da lì, o già messo da Andrea
        _segna(cartella_art, meta, gia)
        log.info("ARTICOLI: collegato %s", gia)
        return rinomina_col_titolo(cartella_art) or gia, False      # e prende subito il nome col titolo
    dest = _libero(a_dir / nome_file(meta.get("title") or pdf.stem))
    _copia(pdf, dest)
    _segna(cartella_art, meta, dest.name)
    log.info("ARTICOLI: copiato %s", dest.name)
    return dest.name, True


def gia_presente(a_dir: Path, pdf: Path, meta: dict) -> str | None:
    """Il nome del file di ARTICOLI che è lo stesso PDF, se c'è. Prima il nome originale, poi la dimensione esatta
    (i file solo in iCloud non vengono aperti: per loro basta la dimensione, per gli altri si confronta l'impronta)."""
    import importa
    try:
        dim = pdf.stat().st_size
    except OSError:
        return None
    impronta = meta.get("file_hash")
    candidati = []
    orig = meta.get("original_filename")
    if orig and not e_traduzione(orig):
        candidati.append(a_dir / orig)
    try:
        candidati += sorted(f for f in a_dir.iterdir() if f.suffix.lower() == ".pdf" and not f.name.startswith(".")
                            and not e_traduzione(f.name))
    except OSError:
        return None
    for f in candidati:
        try:
            if not f.is_file() or f.stat().st_size != dim:
                continue
            if non_scaricato(f) or not impronta or importa.hash_file(f) == impronta:
                return f.name
        except OSError:
            continue
    return None


def _segna(cartella_art: Path, meta: dict, nome: str) -> None:
    meta["articoli_file"] = nome
    meta["articoli_il"] = datetime.now().isoformat(timespec="seconds")
    lib.scrivi_meta(cartella_art, meta)


def pubblica_traduzione(cartella_art: Path, pdf_it: Path) -> str | None:
    """Salva in ARTICOLI la traduzione come "ITA_<nome dell'originale in ARTICOLI>.pdf" (sovrascrive la vecchia)."""
    a_dir = cartella()
    if a_dir is None:
        return None
    meta = lib.leggi_meta(cartella_art)
    base = meta.get("articoli_file") or pubblica(cartella_art) or nome_file(meta.get("title") or "Senza titolo")
    nome = nome_traduzione(base)
    _copia(pdf_it, a_dir / nome)
    log.info("ARTICOLI: traduzione %s", nome)
    return nome


def rinomina_col_titolo(cartella_art: Path) -> str | None:
    """Il file di questo articolo in ARTICOLI prende il nome col titolo (e la traduzione ITA_ lo segue).
    Regola di Andrea (24/12): ogni PDF di ARTICOLI collegato a un articolo ha il nome col titolo, anche i suoi
    file di prima. Gli articoli ancora "da verificare" aspettano la conferma (il titolo non è sicuro). Se il file in
    ARTICOLI non c'era ancora, lo mette. Non rimette un file cancellato e non sovrascrive mai un altro file."""
    a_dir = cartella()
    if a_dir is None:
        return None
    meta = lib.leggi_meta(cartella_art)
    if meta.get("da_verificare"):
        return meta.get("articoli_file")
    vecchio = meta.get("articoli_file")
    if not vecchio:
        return pubblica(cartella_art)
    if not meta.get("title"):
        return vecchio
    nuovo = _sigle_dal_vecchio(nome_file(meta["title"]), vecchio)
    if nuovo == vecchio:
        return vecchio
    src, dest = a_dir / vecchio, a_dir / nuovo
    if not src.exists():                               # cancellato o spostato da Andrea: non lo rimetto
        return vecchio
    stesso = False
    if dest.exists():
        try:
            stesso = os.path.samefile(src, dest)       # cambia solo una maiuscola (il Mac non distingue)
        except OSError:
            stesso = False
        if not stesso:                                 # c'è già un altro file con quel nome: non lo tocco
            log.info("ARTICOLI: non rinomino %s, %s esiste già", vecchio, nuovo)
            return vecchio
    src.rename(dest)
    ita_v, ita_n = a_dir / nome_traduzione(vecchio), a_dir / nome_traduzione(nuovo)
    if ita_v.exists() and (not ita_n.exists() or stesso):
        ita_v.rename(ita_n)
    _segna(cartella_art, meta, nuovo)
    log.info("ARTICOLI: rinominato %s -> %s", vecchio, nuovo)
    return nuovo


def _sigle_dal_vecchio(nuovo: str, vecchio: str) -> str:
    """Se cambiano solo le maiuscole, le sigle del nome vecchio restano ("Expanding ABA ..." non diventa "Aba")."""
    if nuovo.lower() != vecchio.lower() or len(nuovo.split()) != len(vecchio.split()):
        return nuovo
    return " ".join(v if len(v) > 1 and v.isupper() else n for n, v in zip(nuovo.split(" "), vecchio.split(" ")))


# Nome vecchio, usato da libreria.py prima del 24/12.
rinomina_dopo_verifica = rinomina_col_titolo


def rinomina_tutti() -> int:
    """All'avvio: ogni file di ARTICOLI collegato a un articolo (non più da verificare) prende il nome col titolo,
    se non ce l'ha già. Ritorna quanti ne ha rinominati."""
    if cartella() is None or not lib.disponibile():
        return 0
    n = 0
    for m in sorted(lib.LIBRERIA.rglob(lib.META_FILE)):
        try:
            meta = lib.leggi_meta(m.parent)
            if meta.get("da_verificare") or not meta.get("articoli_file") or not meta.get("title"):
                continue
            if _sigle_dal_vecchio(nome_file(meta["title"]), meta["articoli_file"]) != meta["articoli_file"]:
                n += rinomina_col_titolo(m.parent) != meta["articoli_file"]
        except Exception:
            log.exception("ARTICOLI: non riesco a rinominare %s", m.parent)
    return n


def allinea(avanzamento=None) -> dict:
    """Mette in ARTICOLI tutti gli articoli della libreria che hanno il PDF e non ci sono mai stati."""
    if cartella() is None or not lib.disponibile():
        return {"copiati": 0, "gia": 0}
    copiati = gia = 0
    cartelle = sorted({m.parent for m in lib.LIBRERIA.rglob(lib.META_FILE)})
    for i, c in enumerate(cartelle, 1):
        if avanzamento:
            avanzamento(i / max(1, len(cartelle)), f"Controllo {i} di {len(cartelle)}")
        try:
            meta = lib.leggi_meta(c)
            if meta.get("articoli_file") or lib.trova_pdf(c) is None:
                gia += bool(meta.get("articoli_file"))
                continue
            nome, copiato = _pubblica(c)
            copiati += copiato
            gia += bool(nome) and not copiato
        except Exception:
            log.exception("ARTICOLI: non riesco a sistemare %s", c)
    return {"copiati": copiati, "gia": gia}


# --------------------------------------------------------------------------- #
# Da ARTICOLI verso l'app: i PDF trascinati nella cartella
# --------------------------------------------------------------------------- #

def _leggi_visti() -> dict:
    try:
        return json.loads(VISTI.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _salva_visti(visti: dict) -> None:
    VISTI.parent.mkdir(parents=True, exist_ok=True)
    tmp = VISTI.with_suffix(".tmp")
    tmp.write_text(json.dumps(visti, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(VISTI)


def _nomi_conosciuti() -> set[str]:
    nomi = set()
    if not lib.disponibile() or not lib.LIBRERIA.is_dir():
        return nomi
    for m in lib.LIBRERIA.rglob(lib.META_FILE):
        try:
            meta = json.loads(m.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if meta.get("articoli_file"):
            nomi.add(meta["articoli_file"])
    return nomi


def controlla(attesa: float = 10.0) -> list[dict]:
    """Importa i PDF nuovi trovati in ARTICOLI e li rinomina col titolo. Ritorna cosa ha fatto."""
    a_dir = cartella()
    if a_dir is None or not lib.disponibile():
        return []
    if not _blocco.acquire(blocking=False):
        return []
    try:
        import importa
        fatti = []
        visti = _leggi_visti()
        conosciuti = _nomi_conosciuti()
        ora = time.time()
        for p in sorted(a_dir.iterdir()):
            nome = p.name
            if p.suffix.lower() != ".pdf" or nome.startswith(".") or e_traduzione(nome) or not p.is_file():
                continue
            if nome in conosciuti:
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            firma = f"{st.st_size}:{int(st.st_mtime)}"
            if visti.get(nome) == firma:
                continue
            if ora - st.st_mtime < attesa:            # lo stanno ancora copiando: al prossimo giro
                continue
            e = importa.importa_pdf(p, fonte=FONTE)
            voce = {"file": nome, "stato": e.stato, "dettaglio": e.dettaglio}
            if e.stato in ("importato", "da verificare", "duplicato") and e.cartella:
                c = lib.LIBRERIA / e.cartella
                meta = lib.leggi_meta(c)
                gia = meta.get("articoli_file")
                if e.stato == "importato" and gia and gia != nome and not p.exists() and (a_dir / gia).exists():
                    voce["rinominato"] = nome = gia        # già collegato e rinominato durante l'importazione
                    st = (a_dir / gia).stat()
                    firma = f"{st.st_size}:{int(st.st_mtime)}"
                elif e.stato == "importato":
                    nuovo = nome_file(meta.get("title") or p.stem)
                    if nuovo != nome and not (a_dir / nuovo).exists():
                        p.rename(a_dir / nuovo)
                        voce["rinominato"] = nuovo
                        nome = nuovo
                        st = (a_dir / nuovo).stat()
                        firma = f"{st.st_size}:{int(st.st_mtime)}"
                    _segna(c, meta, nome)
                elif not meta.get("articoli_file"):
                    _segna(c, meta, nome)
                    if e.stato == "duplicato" and (r := rinomina_col_titolo(c)) and r != nome:
                        voce["rinominato"] = r       # l'articolo non aveva ancora un file qui: prende il titolo
                        nome = r
                        st = (a_dir / r).stat()
                        firma = f"{st.st_size}:{int(st.st_mtime)}"
            visti[nome] = firma
            fatti.append(voce)
            log.info("ARTICOLI: %s -> %s %s", voce["file"], e.stato, voce.get("rinominato", ""))
        if fatti:
            _salva_visti(visti)
        return fatti
    finally:
        _blocco.release()


def sorveglia(ogni: float = 120.0, primo: float = 20.0) -> threading.Thread:
    """Nel server: all'avvio mette in ARTICOLI quello che manca, poi ogni due minuti guarda se ci sono PDF nuovi."""
    def giro():
        time.sleep(primo)
        try:
            if cartella() is not None:
                r = allinea()
                if r["copiati"]:
                    log.info("ARTICOLI: copiati %d articoli che mancavano", r["copiati"])
        except Exception:
            log.exception("ARTICOLI: allineamento non riuscito")
        try:
            if cartella() is not None and (n := rinomina_tutti()):
                log.info("ARTICOLI: rinominati %d file col titolo", n)
        except Exception:
            log.exception("ARTICOLI: rinomina col titolo non riuscita")
        while True:
            try:
                controlla()
            except Exception:
                log.exception("ARTICOLI: controllo della cartella non riuscito")
            time.sleep(ogni)
    t = threading.Thread(target=giro, name="articoli", daemon=True)
    t.start()
    return t
