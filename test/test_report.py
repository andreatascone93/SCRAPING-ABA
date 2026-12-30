"""Test del report delle riviste seguite (rete finta, nessuna richiesta vera).

Uso: uv run python test/test_report.py

Controlla: nuovi tentativi con Crossref (429, lentezza, rete assente), email di contatto, un report alla volta,
e che una rivista saltata venga ricontrollata dal giorno giusto senza perdere articoli.
"""
import sys, tempfile
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).parent))
from aiuti import Risposta

TMP = Path(tempfile.mkdtemp(prefix="abatest_report_"))
import impostazioni
impostazioni.FILE = TMP / "impostazioni.json"
impostazioni.salva({"cartella_libreria": str(TMP / "Lib"), "report_attivo": False, "riprova_pdf": False,
                    "email_crossref": "prova@esempio.it"})
import libreria as lib
lib.DB_PATH = TMP / "dati" / "catalogo.db"
import requests
import riviste
riviste.DATI = TMP / "dati"
riviste.FILE = riviste.DATI / "riviste.json"
import report
report.STATO_DB = riviste.DATI / "report.db"
report.LUCCHETTO = riviste.DATI / "report.in-corso"
report.REPORT_DIR = TMP / "Report"
ASPETTA_RETE = riviste.aspetta_rete
report.riviste.aspetta_rete = lambda *a, **k: True
report.time.sleep = lambda s: None
report.riassunto_ia = lambda arts: None
import temi
temi.aggiorna_tutti = lambda nuovi, log=None: {}
import divulgazione
divulgazione.prepara_se_serve = lambda log=None: None
report.notifica = lambda t, x: NOTIFICHE.append(x)
NOTIFICHE = []

ok = 0
def verifica(cond, msg):
    global ok
    assert cond, msg
    ok += 1
    print("  ✓", msg)


# ---------------------------------------------------------------- nuovi tentativi
print("Crossref: nuovi tentativi")
attese, chiamate = [], []
def sequenza(*risposte):
    it = iter(risposte)
    def get(url, params=None, headers=None, timeout=None):
        chiamate.append((url, params, headers))
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return r
    return get

dati = riviste.chiedi_crossref("journals/1/works", {"rows": 1}, dormi=attese.append,
                               get=sequenza(Risposta(429, b"slow", ctype="text/plain"),
                                            requests.ReadTimeout("lento"),
                                            Risposta(200, {"message": {"items": []}}, ctype="application/json")))
verifica(dati == {"message": {"items": []}}, "dopo un 429 e una risposta lenta, al terzo tentativo va")
verifica(attese == [5, 20], "aspetta 5 s e poi 20 s tra i tentativi")
verifica(chiamate[0][1]["mailto"] == "prova@esempio.it", "l'email di contatto va nelle richieste (mailto)")
verifica("mailto:prova@esempio.it" in chiamate[0][2]["User-Agent"], "e anche nell'intestazione User-Agent")

attese.clear()
try:
    riviste.chiedi_crossref("x", dormi=attese.append, get=sequenza(*[Risposta(429, b"", ctype="text/plain")] * 4))
    verifica(False, "doveva arrendersi")
except riviste.CrossrefNonRisponde as e:
    verifica(e.motivo == "Crossref chiedeva di rallentare", "dopo 4 tentativi si arrende con un motivo in italiano")
verifica(attese == [5, 20, 60], "in tutto 4 tentativi, con attese crescenti")

r429 = Risposta(429, b"", ctype="text/plain"); r429.headers["Retry-After"] = "90"
attese.clear()
riviste.chiedi_crossref("x", dormi=attese.append, get=sequenza(r429, Risposta(200, {"message": {}}, ctype="application/json")))
verifica(attese == [90], "se Crossref dice quanto aspettare (Retry-After), aspetto quello")

try:
    riviste.chiedi_crossref("x", dormi=attese.append, get=sequenza(Risposta(404, b"", ctype="text/plain")))
    verifica(False, "un 404 non va riprovato")
except requests.HTTPError:
    verifica(True, "un errore 404 non viene riprovato inutilmente")

# rete che arriva dopo il risveglio
stati = iter([False, False, True])
riviste_rete = riviste.rete_pronta
riviste.rete_pronta = lambda host=riviste.CROSSREF_HOST: next(stati)
dormite = []
verifica(ASPETTA_RETE(massimo_s=300, ogni_s=15, dormi=dormite.append) and dormite == [15, 15],
         "dopo il risveglio aspetta che torni internet prima di cominciare")
riviste.rete_pronta = lambda host=riviste.CROSSREF_HOST: False
verifica(not ASPETTA_RETE(massimo_s=30, ogni_s=15, dormi=lambda s: None), "ma non aspetta all'infinito")
riviste.rete_pronta = riviste_rete


# ---------------------------------------------------------------- un report alla volta
print("Un report alla volta")
verifica(report.prendi_lucchetto(), "il primo report parte")
esito = report.esegui(notifiche=False)
verifica(esito.get("gia_in_corso"), "un secondo report nello stesso momento non parte")
report.lascia_lucchetto()
import os, time as _t
report.prendi_lucchetto()
vecchio = _t.time() - 3 * 3600
os.utime(report.LUCCHETTO, (vecchio, vecchio))
verifica(report.prendi_lucchetto(), "un lucchetto rimasto da un report interrotto (più di 2 ore) viene tolto")
report.lascia_lucchetto()


# ---------------------------------------------------------------- giorni persi
print("Rivista saltata: si ricontrolla dal giorno giusto")
riviste.salva([{"nome": "Rivista A", "issn": ["1111-1111"], "attiva": True},
               {"nome": "Rivista B", "issn": ["2222-2222"], "attiva": True}])
richieste = []
GIU = set()
def finto_novita(issn, dal):
    richieste.append((issn, dal))
    if issn in GIU:
        raise riviste.CrossrefNonRisponde("Crossref rispondeva troppo lentamente")
    return [{"DOI": f"10.1/{issn}-{dal.isoformat()}", "title": [f"Articolo {issn} {dal}"], "type": "journal-article",
             "author": [], "issued": {"date-parts": [[2026, 12]]}}]
report.novita_rivista = finto_novita

# giro 1: tutto ok (primo giro: 30 giorni)
e1 = report.esegui(notifiche=False)
oggi = datetime.now().date()
verifica(e1["nuovi"] == 2 and not e1["errori"], "primo giro: entrambe controllate")
verifica(all(d == oggi - timedelta(days=30) for _, d in richieste), "primo giro: ultimi 30 giorni")

# fingo che il giro 1 sia di 5 giorni fa
with report._db() as con:
    cinque = (datetime.now() - timedelta(days=5)).isoformat(timespec="seconds")
    con.execute("UPDATE riviste_ok SET ultima = ?", (cinque,))
    con.execute("UPDATE esecuzioni SET inizio = ?", (cinque,))

# giro 2: A non risponde, B sì
GIU.add("1111-1111"); richieste.clear()
e2 = report.esegui(notifiche=False)
verifica(any("Rivista A" in x and "troppo lentamente" in x for x in e2["errori"]), "l'errore dice il motivo in parole semplici")
verifica(any("Riprova ora" in x for x in e2["errori"]), "e suggerisce «Riprova ora»")
with report._db() as con:
    ultime = dict(con.execute("SELECT chiave, ultima FROM riviste_ok"))
verifica(ultime["1111-1111"] == cinque and ultime["2222-2222"] > cinque, "solo la rivista controllata davvero avanza")

# giro 3: torna tutto ok. A deve ripartire da 6 giorni fa, B da ieri
GIU.clear(); richieste.clear()
report.esegui(notifiche=False)
da = dict(richieste)
verifica(da["1111-1111"] == oggi - timedelta(days=6), "la rivista saltata riparte da dove si era fermata (nessun giorno perso)")
verifica(da["2222-2222"] == oggi - timedelta(days=1), "l'altra riparte da ieri, come prima")

# tutte giù: un solo messaggio, giro segnato come non riuscito
GIU.update({"1111-1111", "2222-2222"})
e4 = report.esegui(notifiche=True)
verifica(e4["errori"][0].startswith("Non sono riuscito a controllare nessuna rivista"), "se cadono tutte, un solo avviso")
verifica(NOTIFICHE and "non controllate" in NOTIFICHE[-1], "e la notifica lo dice invece di «nessun articolo nuovo»")
with report._db() as con:
    verifica(con.execute("SELECT esito FROM esecuzioni ORDER BY rowid DESC LIMIT 1").fetchone()[0] == "errore",
             "il giro senza nessuna rivista controllata non conta come riuscito")

# riviste registrate prima di questo aggiornamento: uso l'ultimo giro in cui non erano tra gli errori
with report._db() as con:
    con.execute("DELETE FROM riviste_ok")
    con.execute("DELETE FROM esecuzioni")
    con.execute("INSERT INTO esecuzioni VALUES ('2026-12-26T21:31:23','x','ok',1,'')")
    con.execute("INSERT INTO esecuzioni VALUES ('2026-12-29T09:06:00','x','ok',0,'Rivista A: non sono riuscito a controllarla (ReadTimeout)')")
from datetime import date
verifica(report.data_partenza({"nome": "Rivista A", "issn": ["1111-1111"]}, date(2026, 12, 29)) == date(2026, 12, 25),
         "dopo l'aggiornamento, una rivista saltata stamattina ricontrolla anche i giorni persi")
verifica(report.data_partenza({"nome": "Rivista B", "issn": ["2222-2222"]}, date(2026, 12, 29)) == date(2026, 12, 28),
         "le altre ripartono come sempre")

print(f"\nTutto ok: {ok} controlli")
