"""Gestione della libreria su disco (cartelle + metadati.json) e del catalogo SQLite.

Le cartelle sono la fonte di verità: il catalogo `dati/catalogo.db` è solo un indice
che si può sempre ricostruire con `ricostruisci_catalogo()`.

La cartella della libreria si sceglie dalle Impostazioni (`cartella_libreria` in impostazioni.json);
se non è indicata è `~/ABA Libreria/Libreria`. Il catalogo resta sempre sul Mac, in `dati/`,
così la libreria può stare anche in iCloud Drive o su un disco esterno senza rischi per il database.

Struttura:
    <cartella libreria>/<Topic>/<Anno>_<Autori>_<Titolo>_<Rivista>/
        <file>.pdf
        metadati.json
"""

from __future__ import annotations

import json
import os
import sys
import re
import shutil
import sqlite3
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

import impostazioni

BASE_DIR = Path(__file__).resolve().parent.parent
LIBRERIA_PREDEFINITA = BASE_DIR / "Libreria"
DB_PATH = BASE_DIR / "dati" / "catalogo.db"
META_FILE = "metadati.json"
MARCATORE = ".aba-libreria"          # file nascosto che riconosce una cartella come libreria
# cartelle del programma che non possono diventare la libreria
RISERVATE = ("app", "dati", "Report", "logs", ".venv", ".git", ".traduttore", "ABA Libreria.app")


def cartella_configurata() -> Path:
    p = (impostazioni.leggi().get("cartella_libreria") or "").strip()
    return Path(p).expanduser() if p else LIBRERIA_PREDEFINITA


LIBRERIA = cartella_configurata()


def disponibile() -> bool:
    """Falso se la cartella della libreria non c'è (es. disco esterno scollegato)."""
    return LIBRERIA.is_dir() or (LIBRERIA == LIBRERIA_PREDEFINITA)


class LibreriaNonTrovata(RuntimeError):
    pass


def richiedi_disponibile() -> None:
    if not disponibile():
        raise LibreriaNonTrovata(f"Non trovo la cartella della libreria ({LIBRERIA}). Se è su un disco esterno "
                                 "collegalo, oppure scegli un'altra cartella dalle Impostazioni.")

TOPIC_DEFAULT = "Da classificare"
DA_VERIFICARE = "_Da verificare"  # sottocartella di "Da classificare"

MAX_TITOLO = 80
MAX_RIVISTA = 50


# --------------------------------------------------------------------------- #
# Nomi di file e cartelle
# --------------------------------------------------------------------------- #

def pulisci_nome(testo: str, max_len: int | None = None) -> str:
    """Rende una stringa sicura come nome di file/cartella su macOS."""
    testo = unicodedata.normalize("NFC", str(testo or ""))
    testo = re.sub(r"<[^>]+>", "", testo)            # eventuali tag HTML/JATS
    testo = re.sub(r'[/\\:*?"<>|\x00-\x1f]', " ", testo)
    testo = testo.replace("_", " ")                   # "_" è il nostro separatore
    testo = re.sub(r"\s+", " ", testo).strip(" .")
    if max_len and len(testo) > max_len:
        testo = testo[:max_len].rsplit(" ", 1)[0].strip(" .,;-") or testo[:max_len]
    return testo


def cognome(autore: str | dict) -> str:
    if isinstance(autore, dict):
        return autore.get("family") or autore.get("name") or ""
    autore = str(autore).strip()
    if "," in autore:                     # "Rossi, Mario"
        return autore.split(",")[0].strip()
    return autore.split()[-1] if autore.split() else ""


def etichetta_autori(autori: list) -> str:
    cognomi = [pulisci_nome(cognome(a)) for a in autori or []]
    cognomi = [c for c in cognomi if c]
    if not cognomi:
        return "Autore sconosciuto"
    if len(cognomi) == 1:
        return cognomi[0]
    if len(cognomi) == 2:
        return f"{cognomi[0]}_{cognomi[1]}"
    return f"{cognomi[0]} et al"


def nome_cartella(meta: dict) -> str:
    anno = str(meta.get("year") or "s.d.")
    parti = [
        anno,
        etichetta_autori(meta.get("authors") or []),
        pulisci_nome(meta.get("title") or "Senza titolo", MAX_TITOLO),
    ]
    rivista = pulisci_nome(meta.get("journal") or "", MAX_RIVISTA)
    if rivista:
        parti.append(rivista)
    return "_".join(parti)


def percorso_libero(cartella: Path) -> Path:
    """Se la cartella esiste già, aggiunge " (2)", " (3)", ..."""
    if not cartella.exists():
        return cartella
    n = 2
    while (cartella.parent / f"{cartella.name} ({n})").exists():
        n += 1
    return cartella.parent / f"{cartella.name} ({n})"


# --------------------------------------------------------------------------- #
# Metadati su disco
# --------------------------------------------------------------------------- #

def leggi_meta(cartella: Path) -> dict:
    with open(cartella / META_FILE, encoding="utf-8") as f:
        return json.load(f)


def scrivi_meta(cartella: Path, meta: dict) -> None:
    tmp = cartella / (META_FILE + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    tmp.replace(cartella / META_FILE)


def cartella_topic(topic: str) -> Path:
    return LIBRERIA / pulisci_nome(topic or TOPIC_DEFAULT)


def elenco_topic() -> list[str]:
    if not disponibile():
        return []
    LIBRERIA.mkdir(parents=True, exist_ok=True)
    (LIBRERIA / TOPIC_DEFAULT).mkdir(exist_ok=True)
    return sorted(
        (p.name for p in LIBRERIA.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))),
        key=lambda s: (s != TOPIC_DEFAULT, s.lower()),
    )


def crea_topic(nome: str) -> str:
    nome = pulisci_nome(nome)
    if nome:
        cartella_topic(nome).mkdir(parents=True, exist_ok=True)
    return nome


def trova_pdf(cartella: Path) -> Path | None:
    pdf = sorted(cartella.glob("*.pdf")) + sorted(cartella.glob("*.PDF"))
    return pdf[0] if pdf else None


# --------------------------------------------------------------------------- #
# Catalogo SQLite
# --------------------------------------------------------------------------- #

SCHEMA = """
CREATE TABLE IF NOT EXISTS articoli (
    id           INTEGER PRIMARY KEY,
    uid          TEXT,                   -- id stabile (in metadati.json), non cambia se la cartella si sposta
    cartella     TEXT UNIQUE NOT NULL,   -- percorso relativo a Libreria/
    doi          TEXT,
    title        TEXT,
    authors      TEXT,                   -- JSON: lista di nomi
    year         INTEGER,
    journal      TEXT,
    abstract     TEXT,
    topic        TEXT,
    source       TEXT,
    imported_at  TEXT,
    pdf_file     TEXT,
    file_hash    TEXT,
    da_verificare INTEGER DEFAULT 0,
    da_procurare INTEGER DEFAULT 0,       -- 1 = manca il PDF
    ha_riassunto INTEGER DEFAULT 0,
    ha_traduzione INTEGER DEFAULT 0,
    elaborato_il TEXT,                    -- data dell'ultimo lavoro dell'agente (riassunto, traduzione PDF, procedura)
    da_studiare  TEXT,                    -- quando l'ho messo nella lista «Da studiare» (vuoto = non c'è)
    ha_scheda    INTEGER DEFAULT 0        -- 1 = c'è almeno una scheda procedura (behavioral-records)
);
CREATE TABLE IF NOT EXISTS tag (
    id   INTEGER PRIMARY KEY,
    nome TEXT UNIQUE NOT NULL COLLATE NOCASE
);
CREATE TABLE IF NOT EXISTS articoli_tag (
    articolo_id INTEGER REFERENCES articoli(id) ON DELETE CASCADE,
    tag_id      INTEGER REFERENCES tag(id) ON DELETE CASCADE,
    PRIMARY KEY (articolo_id, tag_id)
);
CREATE INDEX IF NOT EXISTS idx_doi  ON articoli(doi);
CREATE INDEX IF NOT EXISTS idx_hash ON articoli(file_hash);
"""


def connetti() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    colonne = {r[1] for r in con.execute("PRAGMA table_info(articoli)")}
    if "da_procurare" not in colonne:   # catalogo creato da una versione precedente
        con.execute("ALTER TABLE articoli ADD COLUMN da_procurare INTEGER DEFAULT 0")
    if "uid" not in colonne:
        con.execute("ALTER TABLE articoli ADD COLUMN uid TEXT")
    for col, tipo in (("ha_riassunto", "INTEGER DEFAULT 0"), ("ha_traduzione", "INTEGER DEFAULT 0"), ("elaborato_il", "TEXT"),
                      ("da_studiare", "TEXT"), ("ha_scheda", "INTEGER DEFAULT 0")):
        if col not in colonne:
            con.execute(f"ALTER TABLE articoli ADD COLUMN {col} {tipo}")
    con.execute("CREATE INDEX IF NOT EXISTS idx_uid ON articoli(uid)")
    con.execute("CREATE TABLE IF NOT EXISTS info (chiave TEXT PRIMARY KEY, valore TEXT)")
    return con


# Sale quando cambia il significato di una colonna: il catalogo si ricostruisce da solo all'avvio.
# 2 = «ha_traduzione» è la traduzione PDF con l'impaginato (la vecchia traduzione in testo non c'è più) + «ha_scheda».
VERSIONE_CATALOGO = "2"


def catalogo_allineato() -> bool:
    """Vero se il catalogo esiste, è stato costruito per la cartella della libreria attuale e con questa versione."""
    if not DB_PATH.exists():
        return False
    with connetti() as con:
        info = dict(con.execute("SELECT chiave, valore FROM info").fetchall())
    return info.get("libreria") == str(LIBRERIA) and info.get("versione") == VERSIONE_CATALOGO


def allinea_catalogo() -> None:
    """Ricostruisce il catalogo se manca o se è di un'altra cartella (es. cambiata a mano)."""
    if disponibile() and not catalogo_allineato():
        ricostruisci_catalogo()
    # il catalogo delle versioni precedenti stava dentro la libreria: ora è in dati/, il vecchio non serve più
    vecchio = LIBRERIA / "catalogo.db"
    if vecchio != DB_PATH and vecchio.is_file() and catalogo_allineato():
        vecchio.unlink(missing_ok=True)


def nomi_autori(autori: list) -> list[str]:
    out = []
    for a in autori or []:
        if isinstance(a, dict):
            nome = " ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", "")
        else:
            nome = str(a)
        if nome:
            out.append(nome)
    return out


def _salva_in_catalogo(con: sqlite3.Connection, cartella: Path, meta: dict) -> None:
    rel = cartella.relative_to(LIBRERIA).as_posix()
    pdf = trova_pdf(cartella)
    con.execute("DELETE FROM articoli WHERE cartella = ?", (rel,))
    cur = con.execute(
        """INSERT INTO articoli (uid, cartella, doi, title, authors, year, journal, abstract, topic,
                                 source, imported_at, pdf_file, file_hash, da_verificare, da_procurare,
                                 ha_riassunto, ha_traduzione, elaborato_il, da_studiare, ha_scheda)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            meta.get("id"),
            rel,
            (meta.get("doi") or "").lower() or None,
            meta.get("title"),
            json.dumps(nomi_autori(meta.get("authors")), ensure_ascii=False),
            meta.get("year"),
            meta.get("journal"),
            meta.get("abstract"),
            meta.get("topic") or TOPIC_DEFAULT,
            meta.get("source"),
            meta.get("imported_at"),
            pdf.name if pdf else None,
            meta.get("file_hash"),
            1 if meta.get("da_verificare") else 0,
            0 if pdf else 1,
            1 if (cartella / "riassunto.md").exists() else 0,
            1 if (meta.get("traduzione_pdf") and (cartella / "Studio" / "italiano.pdf").exists()) else 0,
            max((x.get("creato", "") for x in (meta.get("riassunto"), meta.get("traduzione_pdf"), meta.get("scheda_procedura"))
                 if isinstance(x, dict) and x.get("creato")), default=None),
            meta.get("da_studiare") or None,
            1 if any(cartella.glob("scheda-procedura*.md")) else 0,
        ),
    )
    art_id = cur.lastrowid
    for t in meta.get("tags") or []:
        t = str(t).strip()
        if not t:
            continue
        con.execute("INSERT OR IGNORE INTO tag (nome) VALUES (?)", (t,))
        tag_id = con.execute("SELECT id FROM tag WHERE nome = ?", (t,)).fetchone()[0]
        con.execute("INSERT OR IGNORE INTO articoli_tag VALUES (?, ?)", (art_id, tag_id))


def registra(cartella: Path, meta: dict) -> None:
    """Aggiorna nel catalogo un singolo articolo."""
    with connetti() as con:
        _salva_in_catalogo(con, cartella, meta)
        con.execute("DELETE FROM tag WHERE id NOT IN (SELECT tag_id FROM articoli_tag)")


def ricostruisci_catalogo() -> int:
    """Rilegge tutte le cartelle e ricrea il catalogo da zero. Ritorna il n. di articoli."""
    with connetti() as con:
        con.execute("DELETE FROM articoli_tag")
        con.execute("DELETE FROM articoli")
        con.execute("DELETE FROM tag")
        n = 0
        for meta_path in sorted(LIBRERIA.rglob(META_FILE)) if LIBRERIA.is_dir() else []:
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not meta.get("id"):          # articoli importati prima dell'id stabile
                meta["id"] = uuid.uuid4().hex[:12]
                scrivi_meta(meta_path.parent, meta)
            _salva_in_catalogo(con, meta_path.parent, meta)
            n += 1
        con.execute("INSERT OR REPLACE INTO info VALUES ('libreria', ?)", (str(LIBRERIA),))
        con.execute("INSERT OR REPLACE INTO info VALUES ('versione', ?)", (VERSIONE_CATALOGO,))
    return n


def cerca_articoli(
    topic: str | None = None,
    tags: list[str] | None = None,
    anni: tuple[int, int] | None = None,
    riviste: list[str] | None = None,
    testo: str = "",
    solo_da_verificare: bool = False,
    solo_da_procurare: bool = False,
    solo_elaborati: bool = False,
    con_riassunto: bool = False,
    con_traduzione: bool = False,
    con_scheda: bool = False,
) -> list[dict]:
    sql = "SELECT a.*, (SELECT group_concat(t.nome, '|') FROM articoli_tag at JOIN tag t ON t.id = at.tag_id WHERE at.articolo_id = a.id) AS tags FROM articoli a WHERE 1=1"
    par: list = []
    if solo_da_verificare:
        sql += " AND a.da_verificare = 1"
    elif solo_da_procurare:
        sql += " AND a.da_procurare = 1"
    if solo_elaborati:
        sql += " AND (a.ha_riassunto = 1 OR a.ha_traduzione = 1 OR a.ha_scheda = 1)"
    if con_riassunto:
        sql += " AND a.ha_riassunto = 1"
    if con_traduzione:
        sql += " AND a.ha_traduzione = 1"
    if con_scheda:
        sql += " AND a.ha_scheda = 1"
    if topic:
        sql += " AND a.topic = ?"
        par.append(topic)
    for t in tags or []:  # l'articolo deve avere TUTTI i tag scelti
        sql += " AND EXISTS (SELECT 1 FROM articoli_tag at JOIN tag t ON t.id = at.tag_id WHERE at.articolo_id = a.id AND t.nome = ?)"
        par.append(t)
    if anni:
        sql += " AND (a.year BETWEEN ? AND ? OR a.year IS NULL)"
        par += list(anni)
    if riviste:
        sql += f" AND a.journal IN ({','.join('?' * len(riviste))})"
        par += riviste
    if testo.strip():
        q = f"%{testo.strip()}%"
        sql += " AND (a.title LIKE ? OR a.authors LIKE ? OR a.abstract LIKE ? OR a.doi LIKE ? OR a.journal LIKE ?)"
        par += [q] * 5
    sql += " ORDER BY a.elaborato_il DESC, a.title" if solo_elaborati else " ORDER BY a.year DESC, a.title"
    with connetti() as con:
        righe = [dict(r) for r in con.execute(sql, par)]
    for r in righe:
        r["authors"] = json.loads(r["authors"] or "[]")
        r["tags"] = sorted((r["tags"] or "").split("|")) if r["tags"] else []
    return righe


def articolo(uid: str) -> dict | None:
    """Un articolo del catalogo (con tag) a partire dal suo id stabile."""
    with connetti() as con:
        r = con.execute("SELECT * FROM articoli WHERE uid = ?", (uid,)).fetchone()
        if not r:
            return None
        a = dict(r)
        a["tags"] = [x[0] for x in con.execute(
            "SELECT t.nome FROM articoli_tag at JOIN tag t ON t.id = at.tag_id WHERE at.articolo_id = ? ORDER BY t.nome COLLATE NOCASE",
            (a["id"],))]
    a["authors"] = json.loads(a["authors"] or "[]")
    return a


def uid_da_cartella(cartella_rel: str) -> str | None:
    with connetti() as con:
        r = con.execute("SELECT uid FROM articoli WHERE cartella = ?", (cartella_rel,)).fetchone()
    return r[0] if r else None


def recenti(n: int = 6) -> list[dict]:
    with connetti() as con:
        uids = [r[0] for r in con.execute("SELECT uid FROM articoli ORDER BY imported_at DESC LIMIT ?", (n,))]
    return [a for u in uids if (a := articolo(u))]


def valori_filtri() -> dict:
    with connetti() as con:
        tags = [r[0] for r in con.execute("SELECT nome FROM tag ORDER BY nome COLLATE NOCASE")]
        riviste = [r[0] for r in con.execute("SELECT DISTINCT journal FROM articoli WHERE journal IS NOT NULL AND journal != '' ORDER BY journal")]
        anni = con.execute("SELECT MIN(year), MAX(year) FROM articoli").fetchone()
        conteggi = dict(con.execute("SELECT topic, COUNT(*) FROM articoli GROUP BY topic").fetchall())
        n_verifica = con.execute("SELECT COUNT(*) FROM articoli WHERE da_verificare = 1").fetchone()[0]
        n_procurare = con.execute("SELECT COUNT(*) FROM articoli WHERE da_procurare = 1").fetchone()[0]
        n_elaborati = con.execute("SELECT COUNT(*) FROM articoli WHERE ha_riassunto = 1 OR ha_traduzione = 1 OR ha_scheda = 1").fetchone()[0]
        n_da_studiare = con.execute("SELECT COUNT(*) FROM articoli WHERE da_studiare IS NOT NULL").fetchone()[0]
        totale = con.execute("SELECT COUNT(*) FROM articoli").fetchone()[0]
    return {"tags": tags, "riviste": riviste, "anni": tuple(anni), "conteggi": conteggi,
            "n_verifica": n_verifica, "n_procurare": n_procurare, "n_elaborati": n_elaborati, "n_da_studiare": n_da_studiare, "totale": totale}


def titoli_in_libreria() -> dict[str, str]:
    """Titolo -> cartella di tutti gli articoli in catalogo."""
    with connetti() as con:
        return {r[0]: r[1] for r in con.execute("SELECT title, cartella FROM articoli WHERE title IS NOT NULL")}


def esiste_duplicato(doi: str | None, file_hash: str | None) -> str | None:
    """Ritorna la cartella dell'articolo già presente con stesso DOI o stesso file."""
    with connetti() as con:
        if doi:
            r = con.execute("SELECT cartella FROM articoli WHERE doi = ?", (doi.lower(),)).fetchone()
            if r:
                return r[0]
        if file_hash:
            r = con.execute("SELECT cartella FROM articoli WHERE file_hash = ?", (file_hash,)).fetchone()
            if r:
                return r[0]
    return None


# --------------------------------------------------------------------------- #
# Aggiunta / modifica articoli
# --------------------------------------------------------------------------- #

def aggiungi_articolo(pdf_sorgente: Path | None, meta: dict, da_verificare: bool = False) -> Path:
    """Copia il PDF nella libreria (non tocca mai l'originale) e scrive metadati.json.

    Con `pdf_sorgente=None` crea solo la scheda: l'articolo risulta "da procurare".
    """
    richiedi_disponibile()
    meta = dict(meta)
    meta.setdefault("id", uuid.uuid4().hex[:12])
    meta.setdefault("topic", TOPIC_DEFAULT)
    meta.setdefault("tags", [])
    meta.setdefault("imported_at", datetime.now().isoformat(timespec="seconds"))
    meta["da_verificare"] = da_verificare

    if da_verificare:
        base = LIBRERIA / TOPIC_DEFAULT / DA_VERIFICARE
        nome = pulisci_nome(pdf_sorgente.stem, 120) or "Senza nome"
        nome_pdf = pdf_sorgente.name                    # nome del file conservato
    else:
        base = cartella_topic(meta["topic"])
        nome = nome_cartella(meta)
        nome_pdf = nome[:120].rstrip(" .") + ".pdf"

    meta["da_procurare"] = pdf_sorgente is None
    dest = percorso_libero(base / nome)
    dest.mkdir(parents=True)
    if pdf_sorgente is not None:
        shutil.copy2(pdf_sorgente, dest / nome_pdf)
    scrivi_meta(dest, meta)
    registra(dest, meta)
    if pdf_sorgente is not None:
        dopo_pdf(dest)
    return dest


def aggiorna_articolo(cartella_rel: str, modifiche: dict) -> Path:
    """Applica modifiche ai metadati; se cambiano topic o dati del nome, sposta/rinomina la cartella."""
    cartella = LIBRERIA / cartella_rel
    meta = leggi_meta(cartella)
    # Un articolo "da verificare" esce dalla quarantena quando l'utente lo conferma.
    verificato = bool(meta.get("da_verificare")) and modifiche.get("da_verificare") is False
    titolo_cambiato = "title" in modifiche and modifiche["title"] != meta.get("title")
    meta.update(modifiche)
    meta["topic"] = pulisci_nome(meta.get("topic") or TOPIC_DEFAULT)

    if meta.get("da_verificare"):
        nuova = cartella  # resta in _Da verificare finché non viene confermato
    else:
        nuova = cartella_topic(meta["topic"]) / nome_cartella(meta)
        # già "Nome (2)" nella stessa cartella: non c'è niente da rinominare
        if nuova.parent == cartella.parent and re.fullmatch(re.escape(nuova.name) + r" \(\d+\)", cartella.name):
            nuova = cartella

    with connetti() as con:
        con.execute("DELETE FROM articoli WHERE cartella = ?", (cartella_rel,))

    if nuova != cartella:
        nuova.parent.mkdir(parents=True, exist_ok=True)
        nuova = percorso_libero(nuova)
        shutil.move(str(cartella), str(nuova))
        # rinomina il PDF in modo coerente con la cartella
        pdf = trova_pdf(nuova)
        if pdf:
            nome_pdf = nuova.name[:120].rstrip(" .") + ".pdf"
            if pdf.name != nome_pdf:
                pdf.rename(nuova / nome_pdf)

    scrivi_meta(nuova, meta)
    registra(nuova, meta)
    if verificato or (titolo_cambiato and not meta.get("da_verificare")):
        dopo_verifica(nuova)
    return nuova


def allega_pdf(cartella_rel: str, pdf_sorgente: Path, file_hash: str | None = None) -> Path:
    """Aggiunge il PDF a un articolo "da procurare" (copia, non sposta l'originale)."""
    cartella = LIBRERIA / cartella_rel
    meta = leggi_meta(cartella)
    nome_pdf = cartella.name[:120].rstrip(" .") + ".pdf"
    shutil.copy2(pdf_sorgente, cartella / nome_pdf)
    meta["da_procurare"] = False
    meta["pdf_added_at"] = datetime.now().isoformat(timespec="seconds")
    if file_hash:
        meta["file_hash"] = file_hash
    scrivi_meta(cartella, meta)
    registra(cartella, meta)
    dopo_pdf(cartella)
    return cartella


def dopo_pdf(cartella: Path) -> None:
    """Un articolo ha appena ricevuto il suo PDF: una copia va anche nella cartella ARTICOLI di iCloud.
    Non deve mai far fallire il download o l'importazione."""
    try:
        import articoli
        articoli.pubblica(cartella)
    except Exception:
        import logging
        logging.getLogger("articoli").exception("Copia in ARTICOLI non riuscita per %s", cartella)


def dopo_verifica(cartella: Path) -> None:
    """Un articolo è stato confermato a mano o ha cambiato titolo: in ARTICOLI prende il nome col titolo.
    Non deve mai far fallire la modifica."""
    try:
        import articoli
        articoli.rinomina_col_titolo(cartella)
    except Exception:
        import logging
        logging.getLogger("articoli").exception("Rinomina in ARTICOLI non riuscita per %s", cartella)


# --------------------------------------------------------------------------- #
# Cartella della libreria (scelta dalle Impostazioni)
# --------------------------------------------------------------------------- #

NOME_SOTTOCARTELLA = "ABA Libreria - articoli"


def percorso_leggibile(p: Path) -> list[str]:
    """Il percorso come lo vede Andrea nel Finder: ["iCloud Drive", "P.IVA", "Articoli"]."""
    p = Path(p).expanduser()
    casa = Path.home()
    nuvole = [(casa / "Library" / "Mobile Documents" / "com~apple~CloudDocs", "iCloud Drive"),
              (casa / "iCloudDrive", "iCloud Drive"),          # iCloud per Windows
              (casa / "OneDrive", "OneDrive")]
    for cartella, nome in nuvole:
        if p == cartella or cartella in p.parents:
            return [nome, *p.relative_to(cartella).parts]
    if p.parts[:2] == ("/", "Volumes") and len(p.parts) > 2:
        return [f"Disco «{p.parts[2]}»", *p.parts[3:]]
    if p == casa or casa in p.parents:
        return ["Cartella personale" if sys.platform == "win32" else "Inizio", *p.relative_to(casa).parts]
    if p.drive:                                                # Windows: C:\..., D:\...
        return [f"Disco {p.drive}", *p.parts[1:]]
    return list(p.parts[1:]) or ["/"]


def conta_articoli(cartella: Path, massimo: int = 100000) -> int:
    n = 0
    for _ in cartella.glob(f"*/*/{META_FILE}"):
        n += 1
        if n >= massimo:
            break
    for _ in cartella.glob(f"*/*/*/{META_FILE}"):   # "Da classificare/_Da verificare/..."
        n += 1
        if n >= massimo:
            break
    return n


def e_libreria(cartella: Path) -> bool:
    return (cartella / MARCATORE).exists() or conta_articoli(cartella, 1) > 0


def valuta_cartella(percorso: str) -> dict:
    """Controlla una cartella scelta come nuova libreria e dice cosa succederebbe.

    tipo: "attuale" | "vuota" | "libreria" (contiene già articoli) | "altro" (contiene altri file:
    propongo una sottocartella) | "errore" (non utilizzabile, con il motivo).
    """
    p = Path(percorso).expanduser()
    out = {"percorso": str(p), "leggibile": percorso_leggibile(p), "nome": p.name}
    try:
        p = p.resolve()
    except OSError:
        pass
    attuale = LIBRERIA.resolve() if LIBRERIA.exists() else LIBRERIA
    if not p.is_dir():
        return {**out, "tipo": "errore", "motivo": "Questa cartella non esiste più."}
    if p == attuale:
        return {**out, "tipo": "attuale"}
    base = BASE_DIR.resolve()
    if p == base or any(p == base / r or (base / r) in p.parents for r in RISERVATE):
        return {**out, "tipo": "errore",
                "motivo": "È la cartella del programma ABA Libreria: scegline un'altra, oppure creane una nuova qui dentro."}
    if attuale in p.parents:
        return {**out, "tipo": "errore", "motivo": "È una cartella che sta già dentro la libreria attuale."}
    di_sistema = ("/System", "/Library", "/Applications", "/usr", "/bin", "/sbin")
    if sys.platform == "win32":
        di_sistema = tuple(os.environ.get(v, "") for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)",
                                                           "ProgramData") if os.environ.get(v))
    if p == Path.home().resolve() or p.parent == Path(p.anchor) or str(p).startswith(di_sistema):
        return {**out, "tipo": "altro", "sottocartella": str(p / NOME_SOTTOCARTELLA),
                "leggibile_sottocartella": percorso_leggibile(p / NOME_SOTTOCARTELLA)}
    if not os.access(p, os.W_OK):
        return {**out, "tipo": "errore", "motivo": "Non ho il permesso di scrivere in questa cartella."}
    if e_libreria(p):
        return {**out, "tipo": "libreria", "n_articoli": conta_articoli(p)}
    visibili = [x for x in p.iterdir() if not x.name.startswith(".")]
    if not visibili:
        return {**out, "tipo": "vuota"}
    return {**out, "tipo": "altro", "sottocartella": str(p / NOME_SOTTOCARTELLA),
            "leggibile_sottocartella": percorso_leggibile(p / NOME_SOTTOCARTELLA)}


def imposta_cartella(nuova: Path) -> int:
    """Usa `nuova` come libreria (senza spostare niente) e ricostruisce il catalogo. Ritorna il n. di articoli."""
    global LIBRERIA
    nuova = Path(nuova).expanduser()
    nuova.mkdir(parents=True, exist_ok=True)
    marcatore = nuova / MARCATORE
    if not marcatore.exists():
        marcatore.write_text(json.dumps({"app": "ABA Libreria", "creata": datetime.now().isoformat(timespec="seconds")}),
                             encoding="utf-8")
    impostazioni.salva({"cartella_libreria": "" if nuova == LIBRERIA_PREDEFINITA else str(nuova)})
    LIBRERIA = nuova
    (LIBRERIA / TOPIC_DEFAULT).mkdir(exist_ok=True)
    return ricostruisci_catalogo()


def sposta_libreria(nuova: Path, avanzamento=None) -> dict:
    """Sposta tutte le raccolte della libreria attuale dentro `nuova`, poi la usa come libreria.

    Non cancella niente: se nella nuova cartella esiste già una raccolta con lo stesso nome, gli articoli
    vengono aggiunti a quella (con " (2)" se c'è già una cartella uguale). Alla fine nella vecchia cartella
    restano solo le raccolte vuote, che tolgo.
    """
    vecchia = LIBRERIA
    nuova = Path(nuova).expanduser()
    nuova.mkdir(parents=True, exist_ok=True)
    raccolte = [x for x in vecchia.iterdir() if x.is_dir() and not x.name.startswith(".")] if vecchia.is_dir() else []
    articoli = [(r, a) for r in raccolte for a in r.iterdir() if not a.name.startswith(".")]
    try:
        _sposta(articoli, nuova, avanzamento)
    except Exception as e:
        ricostruisci_catalogo()   # la libreria resta quella vecchia, con gli articoli rimasti
        raise RuntimeError(f"Mi sono fermato durante lo spostamento ({type(e).__name__}: {e}). La libreria resta "
                           f"in {vecchia}; gli articoli già spostati sono in {nuova}. Riprova: sposto i rimanenti.") from e
    _togli_raccolte_vuote(raccolte)
    if avanzamento:
        avanzamento(0.98, "Aggiorno il catalogo…")
    n = imposta_cartella(nuova)
    return {"spostati": len(articoli), "articoli": n, "vecchia": str(vecchia), "nuova": str(nuova)}


def _sposta(articoli: list[tuple[Path, Path]], nuova: Path, avanzamento=None) -> None:
    for i, (raccolta, art) in enumerate(articoli):
        if avanzamento:
            avanzamento(i / max(len(articoli), 1), f"Sposto {i + 1} di {len(articoli)} · {art.name[:60]}")
        dest_raccolta = nuova / raccolta.name
        dest_raccolta.mkdir(parents=True, exist_ok=True)
        if art.is_dir() and art.name == DA_VERIFICARE:     # sottocartella "_Da verificare": sposto il contenuto
            (dest_raccolta / DA_VERIFICARE).mkdir(exist_ok=True)
            for x in art.iterdir():
                if not x.name.startswith("."):
                    shutil.move(str(x), str(percorso_libero(dest_raccolta / DA_VERIFICARE / x.name)))
            continue
        shutil.move(str(art), str(percorso_libero(dest_raccolta / art.name)))


def _togli_raccolte_vuote(raccolte: list[Path]) -> None:
    """Toglie dalla vecchia cartella solo le raccolte rimaste vuote (o con il solo .DS_Store del Finder)."""
    for raccolta in raccolte:
        for sotto in sorted(raccolta.rglob("*"), key=lambda x: -len(x.parts)):
            if sotto.name == ".DS_Store":
                sotto.unlink(missing_ok=True)
            elif sotto.is_dir():
                try:
                    sotto.rmdir()
                except OSError:
                    pass
        try:
            raccolta.rmdir()
        except OSError:
            pass
