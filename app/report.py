"""Report giornaliero delle novità dalle riviste seguite.

Funziona anche ad app chiusa (lanciato alle 20:00 da launchd, vedi pianifica.py):
    uv run python app/report.py

- Per ogni rivista attiva chiede a Crossref gli articoli registrati dopo l'ultima
  esecuzione riuscita (include online-first / early view). Primo giro: 30 giorni.
- Un DOI già segnalato non viene mai ripetuto (tabella in dati/report.db).
- Scrive Report/AAAA-MM-GG.md (leggibile) e Report/AAAA-MM-GG.json (per l'app).
- Riprova a scaricare i PDF degli articoli "da procurare" (al massimo 25 al giorno, ognuno
  non più di una volta a settimana): con il tempo molte copie diventano gratuite.
- Notifica macOS a fine lavoro. Errori in logs/report.log.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import libreria as lib  # noqa: E402
import riviste  # noqa: E402
from importa import meta_da_crossref, normalizza  # noqa: E402
import ricerca  # noqa: E402
import tag as tg  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
REPORT_DIR = BASE_DIR / "Report"
LOG_DIR = BASE_DIR / "logs"
STATO_DB = riviste.DATI / "report.db"
GIORNI_PRIMO_GIRO = 30

log = logging.getLogger("report")


def _db() -> sqlite3.Connection:
    riviste.DATI.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(STATO_DB)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS segnalati (doi TEXT PRIMARY KEY, rivista TEXT, data_report TEXT, titolo TEXT);
        CREATE TABLE IF NOT EXISTS esecuzioni (inizio TEXT, fine TEXT, esito TEXT, nuovi INTEGER, dettaglio TEXT);
    """)
    return con


def ultima_riuscita() -> datetime | None:
    with _db() as con:
        r = con.execute("SELECT MAX(inizio) FROM esecuzioni WHERE esito = 'ok'").fetchone()
    return datetime.fromisoformat(r[0]) if r and r[0] else None


def serve_recupero(ore: int = 24) -> bool:
    """Vero se l'ultimo report riuscito è più vecchio di `ore` (es. Mac spento alle 20:00)."""
    u = ultima_riuscita()
    return u is None or datetime.now() - u > timedelta(hours=ore)


# --------------------------------------------------------------------------- #
# Raccolta
# --------------------------------------------------------------------------- #

def novita_rivista(issn: str, dal: date) -> list[dict]:
    items, cursore = [], "*"
    for _ in range(10):  # al massimo 1000 articoli per rivista
        r = requests.get(
            f"https://api.crossref.org/journals/{issn}/works",
            params={"filter": f"from-created-date:{dal.isoformat()}", "rows": 100, "cursor": cursore,
                    "select": "DOI,title,author,issued,published,container-title,abstract,type,created"},
            headers={"User-Agent": ricerca.UA}, timeout=30,
        )
        r.raise_for_status()
        msg = r.json()["message"]
        items += msg.get("items", [])
        cursore = msg.get("next-cursor")
        if not cursore or len(msg.get("items", [])) < 100:
            break
        time.sleep(0.3)
    return items


def parole_chiave_topic() -> dict[str, list[str]]:
    """Per ogni topic: nome, tag e ricerche fatte per quel topic (per riconoscere articoli affini)."""
    chiavi: dict[str, set[str]] = {}
    for meta_path in lib.LIBRERIA.rglob(lib.META_FILE):
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        t = m.get("topic") or ""
        if not t or t == lib.TOPIC_DEFAULT:
            continue
        s = chiavi.setdefault(t, {t})
        s.update(x for x in m.get("tags") or [] if x)
        if m.get("search_query"):
            s.add(m["search_query"])
    for t in lib.elenco_topic():
        if t != lib.TOPIC_DEFAULT:
            chiavi.setdefault(t, {t})
    return {t: sorted(v) for t, v in chiavi.items()}


def affinita(testo: str, chiavi: dict[str, list[str]]) -> list[str]:
    testo = " " + normalizza(testo) + " "
    trovati = []
    for topic, parole in chiavi.items():
        for p in parole:
            n = normalizza(p)
            if len(n) >= 4 and re.search(rf"\b{re.escape(n)}", testo):
                trovati.append(topic)
                break
    return trovati


def riassunto_ia(articoli: list[dict]) -> str | None:
    """Sintesi in italiano ("Cosa è uscito") + una riga per articolo, se un motore IA è collegato.

    Aggiunge a ogni articolo il campo "sintesi_it". Senza motore collegato il report resta com'è.
    """
    import ia
    return ia.digest_report(articoli)


# --------------------------------------------------------------------------- #
# Scrittura del report
# --------------------------------------------------------------------------- #

def _md(report: dict) -> str:
    giorno = date.fromisoformat(report["data"])
    righe = [f"# Novità dalle riviste — {giorno.strftime('%d/%m/%Y')}", ""]
    if report.get("sintesi"):
        righe += ["## Cosa è uscito", "", report["sintesi"], ""]
    n = len(report["articoli"])
    if not n:
        righe.append(f"Nessun articolo nuovo nelle {report['riviste_controllate']} riviste seguite.")
    else:
        righe.append(f"{n} articoli nuovi da {report['riviste_controllate']} riviste controllate.")
    for err in report.get("errori", []):
        righe.append(f"\n> ⚠️ {err}")
    if report.get("pdf_trovati"):
        righe += ["", "## PDF trovati per gli articoli da procurare", ""]
        righe += [f"- {x['titolo']}" + (f" (da {x['fonte']})" if x.get("fonte") else "") for x in report["pdf_trovati"]]
    per_rivista: dict[str, list[dict]] = {}
    for a in report["articoli"]:
        per_rivista.setdefault(a["rivista"], []).append(a)
    for rivista, arts in per_rivista.items():
        righe += ["", f"## {rivista}", ""]
        for a in arts:
            righe.append(f"### {a['title']}")
            info = [", ".join(lib.nomi_autori(a["authors"])[:6]) or "Autori non indicati"]
            if a.get("year"):
                info.append(str(a["year"]))
            righe.append(" · ".join(info))
            if a.get("sintesi_it"):
                righe.append(f"*In breve:* {a['sintesi_it']}")
            badge = ["🟢 PDF libero" if a.get("pdf_libero") else "🔒 PDF non libero"]
            if a.get("topic_affini"):
                badge.append("⭐ Affine a: " + ", ".join(a["topic_affini"]))
            righe.append(" · ".join(badge) + f" · [DOI](https://doi.org/{a['doi']})")
            if a.get("abstract"):
                righe += ["", a["abstract"]]
            righe.append("")
    return "\n".join(righe).rstrip() + "\n"


def salva_report(report: dict) -> Path:
    REPORT_DIR.mkdir(exist_ok=True)
    giorno = report["data"]
    jpath = REPORT_DIR / f"{giorno}.json"
    if jpath.exists():  # più esecuzioni nello stesso giorno: unisce
        prec = json.loads(jpath.read_text(encoding="utf-8"))
        visti = {a["doi"] for a in prec["articoli"]}
        prec["articoli"] += [a for a in report["articoli"] if a["doi"] not in visti]
        prec["errori"] = report["errori"]
        prec["riviste_controllate"] = report["riviste_controllate"]
        prec["generato"] = report["generato"]
        prec["sintesi"] = report.get("sintesi") or prec.get("sintesi")
        prec["pdf_trovati"] = (prec.get("pdf_trovati") or []) + (report.get("pdf_trovati") or [])
        report = prec
    jpath.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = REPORT_DIR / f"{giorno}.md"
    md.write_text(_md(report), encoding="utf-8")
    return md


def notifica(titolo: str, testo: str) -> None:
    script = f'display notification {json.dumps(testo)} with title {json.dumps(titolo)} sound name "Glass"'
    subprocess.run(["osascript", "-e", script], check=False, capture_output=True)


def riprova_pdf_mancanti() -> list[dict]:
    """PDF trovati oggi per articoli che erano "da procurare"."""
    import impostazioni
    import scaricatore
    if not impostazioni.leggi().get("riprova_pdf", True) or not lib.disponibile():
        return []
    esiti = scaricatore.cerca_mancanti(giorni=7, limite=25)
    trovati = [{"uid": e["uid"], "titolo": e["titolo"], "fonte": e.get("fonte")} for e in esiti if e["stato"] == "scaricato"]
    log.info("PDF mancanti: %d controllati, %d trovati", len(esiti), len(trovati))
    return trovati


def esegui(notifiche: bool = True) -> dict:
    inizio = datetime.now()
    lib.allinea_catalogo()
    ultima = ultima_riuscita()
    dal = (ultima.date() - timedelta(days=1)) if ultima else (inizio.date() - timedelta(days=GIORNI_PRIMO_GIRO))
    log.info("Report: cerco novità dal %s", dal)

    elenco = [r for r in riviste.elenco() if r.get("attiva")]
    conta_tag = tg.conteggi()
    scelti = tg.interessi()["tag"]
    nuovi: list[dict] = []
    errori: list[str] = []
    with _db() as con:
        gia = {r[0] for r in con.execute("SELECT doi FROM segnalati")}
    for riv in elenco:
        try:
            visti_qui = set()
            for issn in riv["issn"]:            # stessa rivista, ISSN cartaceo ed elettronico
                for item in novita_rivista(issn, dal):
                    m = meta_da_crossref(item)
                    if not m["doi"] or m["doi"] in gia or m["doi"] in visti_qui or not m["title"]:
                        continue
                    if item.get("type") not in (None, "journal-article"):
                        continue
                    visti_qui.add(m["doi"])
                    m["rivista"] = riv["nome"]
                    # «Affine a»: gli argomenti delle tue raccolte; ★ se rientra nei tuoi interessi
                    m["topic_affini"] = tg.argomenti_affini(f"{m['title']} {m['abstract']}", conta_tag)
                    m["interessi"] = tg.corrisponde_testo(f"{m['title']} {m['abstract']}", scelti)
                    m["in_libreria"] = lib.esiste_duplicato(m["doi"], None) or ""
                    nuovi.append(m)
                time.sleep(0.3)
            log.info("%s: %d nuovi", riv["nome"], len(visti_qui))
        except Exception as e:  # una rivista che non risponde non blocca le altre
            log.exception("Errore con %s", riv["nome"])
            errori.append(f"{riv['nome']}: non sono riuscito a controllarla ({type(e).__name__})")

    # PDF libero? (Europe PMC + OpenAlex per DOI, senza chiave)
    if nuovi:
        try:
            ris = [ricerca.Risultato(title=a["title"], doi=a["doi"]) for a in nuovi]
            ricerca.arricchisci_europepmc(ris)
            liberi = ricerca.oa_per_doi([a["doi"] for a in nuovi])
            for a, r in zip(nuovi, ris):
                a["pdf_libero"] = r.is_oa or a["doi"] in liberi
                a["pmcid"] = r.pmcid or None
        except Exception:
            log.exception("Controllo open access non riuscito")

    # pannelli tematici: le uscite di oggi delle riviste seguite + una ricerca in tutta la letteratura
    try:
        import temi
        report_temi = temi.aggiorna_tutti(nuovi, log=log)
    except Exception:
        log.exception("Temi monitorati non aggiornati")
        report_temi = {}

    report = {
        "data": inizio.date().isoformat(),
        "generato": datetime.now().isoformat(timespec="seconds"),
        "dal": dal.isoformat(),
        "riviste_controllate": len(elenco),
        "articoli": sorted(nuovi, key=lambda a: (a["rivista"], not a["interessi"], -(len(a["topic_affini"])), a["title"])),
        "errori": errori,
        "temi": report_temi,
    }
    try:
        report["sintesi"] = riassunto_ia(nuovi)
    except Exception:
        log.exception("Sintesi IA non riuscita")
    try:
        report["pdf_trovati"] = riprova_pdf_mancanti()
    except Exception:
        log.exception("Nuovo tentativo sui PDF mancanti non riuscito")
        report["pdf_trovati"] = []
    percorso = salva_report(report)
    # Divulgazione: il primo report della settimana prepara i tre post per Instagram
    divulga = None
    try:
        import divulgazione
        divulga = divulgazione.prepara_se_serve(log=log)
    except Exception:
        log.exception("Post per Instagram non preparati")

    tutto_ko = elenco and len(errori) == len(elenco)
    with _db() as con:
        con.executemany("INSERT OR IGNORE INTO segnalati VALUES (?,?,?,?)",
                        [(a["doi"], a["rivista"], report["data"], a["title"]) for a in nuovi])
        con.execute("INSERT INTO esecuzioni VALUES (?,?,?,?,?)",
                    (inizio.isoformat(timespec="seconds"), datetime.now().isoformat(timespec="seconds"),
                     "errore" if tutto_ko else "ok", len(nuovi), "; ".join(errori)))
    if notifiche:
        affini = sum(bool(a["topic_affini"]) for a in nuovi)
        n_int = sum(bool(a["interessi"]) for a in nuovi)
        testo = (f"{len(nuovi)} articoli nuovi" + (f", ★ {n_int} nei tuoi interessi" if n_int else "")
                 + (f", {affini} affini alle tue raccolte" if affini else "")
                 if nuovi else "Nessun articolo nuovo oggi")
        if n_temi := sum(report_temi.values()):
            testo += f" · {n_temi} nei temi che segui"
        if n_pdf := len(report["pdf_trovati"]):
            testo += f" · {n_pdf} PDF trovati per articoli da procurare"
        if divulga and divulga.get("post"):
            testo += " · post per Instagram della settimana pronti"
        notifica("Postilla – Report del giorno", testo)
    log.info("Report scritto in %s (%d nuovi, %d errori)", percorso, len(nuovi), len(errori))
    return {"percorso": str(percorso), "nuovi": len(nuovi), "errori": errori, "riviste": len(elenco)}


def elenco_report() -> list[dict]:
    out = []
    for p in sorted(REPORT_DIR.glob("*.json"), reverse=True):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
            out.append({"data": r["data"], "n": len(r["articoli"]),
                        "affini": sum(bool(a.get("topic_affini")) for a in r["articoli"])})
        except (OSError, json.JSONDecodeError, KeyError):
            continue
    return out


def leggi_report(giorno: str) -> dict | None:
    p = REPORT_DIR / f"{giorno}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def configura_log() -> None:
    LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_DIR / "report.log", encoding="utf-8"), logging.StreamHandler()],
    )


if __name__ == "__main__":
    configura_log()
    if "--se-mancante" in sys.argv:   # avvio al login: solo se il report programmato è stato saltato
        import pianifica
        u = ultima_riuscita()
        if u and u >= pianifica.ultima_scadenza():
            log.info("Report già fatto dopo l'ultima scadenza: niente da recuperare")
            sys.exit(0)
    esito = esegui(notifiche="--senza-notifica" not in sys.argv)
    print(json.dumps(esito, ensure_ascii=False))
