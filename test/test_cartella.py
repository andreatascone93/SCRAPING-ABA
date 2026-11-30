"""Test della cartella della libreria, delle pagine e della cartella Download (rete finta). Uso: uv run --with httpx python test/test_cartella.py"""
import json, sys, tempfile, shutil, time, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).parent))
from aiuti import fai_pdf, Risposta

TMP = Path(tempfile.mkdtemp(prefix="abacart_"))
os.environ["HOME"] = str(TMP / "casa")   # per raccoglitore (Downloads) e percorsi leggibili
(TMP / "casa" / "Downloads").mkdir(parents=True)
import impostazioni
impostazioni.FILE = TMP / "impostazioni.json"
impostazioni.salva({"cartella_libreria": str(TMP / "Vecchia"), "report_attivo": False})
import libreria as lib
lib.DB_PATH = TMP / "dati" / "catalogo.db"
import scaricatore as sc
sc.S.get = lambda url, params=None, **kw: Risposta(404, b"", url)
import ricerca
ricerca.S.get = sc.S.get
import raccoglitore
raccoglitore.DOWNLOAD = TMP / "casa" / "Downloads"
raccoglitore.GIRO = 0.3

FALLITI = 0
def ok(c, m):
    global FALLITI
    print(("OK   " if c else "FAIL ") + m); FALLITI += 0 if c else 1

TIT = "Teaching mands by manipulating conditioned establishing operations"
pdf = TMP / "a.pdf"; pdf.write_bytes(fai_pdf(["The Analysis of Verbal Behavior", TIT.upper(), "Hall and Sundberg"] + ["testo " * 30] * 8))
(TMP / "Vecchia").mkdir()
lib.allinea_catalogo()
d1 = lib.aggiungi_articolo(pdf, {"title": TIT, "year": 1987, "authors": ["Genae Hall", "Mark Sundberg"], "journal": "The Analysis of Verbal Behavior", "topic": "Mand"})
(d1 / "riassunto.md").write_text("# Riassunto")
d2 = lib.aggiungi_articolo(None, {"title": "Functional analysis of problem behavior a review", "year": 2003, "authors": ["G Hanley"], "journal": "JABA", "topic": "Da classificare", "pmcid": "PMC1284429"})
uid2 = lib.leggi_meta(d2)["id"]
(lib.LIBRERIA / "Da classificare" / "_Da verificare").mkdir(parents=True)
shutil.copy(pdf, lib.LIBRERIA / "Da classificare" / "_Da verificare" / "strano.pdf")
lib.aggiungi_articolo(lib.LIBRERIA / "Da classificare" / "_Da verificare" / "strano.pdf", {"title": "strano"}, da_verificare=True)
(lib.LIBRERIA / "Da classificare" / "_Da verificare" / "strano.pdf").unlink()
ok(lib.valori_filtri()["totale"] == 3, "3 articoli nella vecchia libreria")
ok(lib.catalogo_allineato(), "catalogo allineato alla cartella")
(lib.LIBRERIA / "catalogo.db").write_bytes(b"vecchio")
lib.allinea_catalogo()
ok(not (lib.LIBRERIA / "catalogo.db").exists(), "vecchio catalogo dentro la libreria tolto")

# valuta_cartella
vuota = TMP / "casa" / "Nuova"; vuota.mkdir()
ok(lib.valuta_cartella(str(vuota))["tipo"] == "vuota", "cartella vuota")
ok(lib.valuta_cartella(str(lib.LIBRERIA))["tipo"] == "attuale", "cartella attuale")
ok(lib.valuta_cartella(str(lib.LIBRERIA / "Mand"))["tipo"] == "errore", "sottocartella della libreria: errore")
ok(lib.valuta_cartella(str(lib.BASE_DIR))["tipo"] == "errore", "cartella del programma: errore")
ok(lib.valuta_cartella(str(lib.BASE_DIR / "app"))["tipo"] == "errore", "cartella app/: errore")
docs = TMP / "casa" / "Documenti"; docs.mkdir(); (docs / "fattura.pdf").write_text("x")
v = lib.valuta_cartella(str(docs))
ok(v["tipo"] == "altro" and v["sottocartella"].endswith("ABA Libreria - articoli"), "cartella con altri file: propongo sottocartella")
ok(lib.percorso_leggibile(docs) == ["Inizio", "Documenti"], f"percorso leggibile {lib.percorso_leggibile(docs)}")
ic = TMP / "casa" / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "P.IVA" / "Articoli"
ok(lib.percorso_leggibile(ic) == ["iCloud Drive", "P.IVA", "Articoli"], "percorso iCloud leggibile")

# server
import server, pianifica, motori
pianifica.caricato = lambda: True
motori.stati = lambda: {"claude": {"nome": "Claude", "collegato": True, "installato": True, "dettaglio": "Collegato", "disponibile": True}}
from fastapi.testclient import TestClient
c = TestClient(server.app)
for url in ["/", "/libreria", "/libreria?stato=procurare", f"/articolo/{uid2}", "/impostazioni", "/cerca", "/report", "/elaborazioni", "/importa"]:
    r = c.get(url); ok(r.status_code == 200, f"GET {url} -> {r.status_code}")
html = c.get("/impostazioni").text
ok("Dove salvo gli articoli" in html and "Vecchia" in html, "Impostazioni mostra la cartella attuale")
html = c.get(f"/articolo/{uid2}").text
ok("Apri la copia gratuita" in html and "Si legge gratis su PubMed Central" in html, "scheda: copia gratuita PMC proposta")
html = c.get("/libreria?stato=procurare").text
ok("Cerca i PDF" in html and "PDF non ancora cercato" in html, "pagina Da procurare con pulsante e stato")

def aspetta(jid):
    for _ in range(200):
        s = c.get(f"/api/lavori/{jid}").json()
        if s["stato"] != "in corso":
            return s
        time.sleep(0.05)
    return s

# cerca i PDF di tutti (nessuna rete: niente trovato ma tutto registrato)
s = aspetta(c.post("/api/pdf/cerca", json={}).json()["lavoro"])
ok(s["stato"] == "fatto" and len(s["risultato"]) == 1, f"ricerca PDF mancanti: {s['stato']} {s.get('risultato')}")
ok(s["risultato"][0]["stato"] == "gratis da scaricare a mano", "con PMCID e senza download: gratis a mano")

# raccoglitore: apro la copia gratuita e "scarico" il PDF nella cartella Download
import subprocess
aperti = []
server.subprocess.run = lambda args, **kw: aperti.append(args)
r = c.post(f"/api/articolo/{uid2}/apri-copia").json()
ok(r["stato"] == "in attesa" and aperti and aperti[-1][1].startswith("https://pmc.ncbi.nlm.nih.gov/articles/PMC1284429"), f"apre il browser su PMC e aspetta ({aperti[-1]})")
time.sleep(0.5)
(raccoglitore.DOWNLOAD / "altro documento.pdf").write_bytes(fai_pdf(["Fattura numero 12", "Totale euro"] + ["voce di fattura " * 20] * 8))
(raccoglitore.DOWNLOAD / "jaba-36-04-147.pdf").write_bytes(fai_pdf(["JOURNAL OF APPLIED BEHAVIOR ANALYSIS", "FUNCTIONAL ANALYSIS OF PROBLEM BEHAVIOR: A REVIEW", "Gregory Hanley"] + ["testo " * 30] * 8))
for _ in range(40):
    st = c.get(f"/api/articolo/{uid2}/attesa").json()
    if st["stato"] != "in attesa":
        break
    time.sleep(0.25)
ok(st["stato"] == "allegato" and st.get("file") == "jaba-36-04-147.pdf", f"PDF preso dalla cartella Download: {st}")
a2 = lib.articolo(uid2)
ok(not a2["da_procurare"], "articolo non più da procurare")
ok((raccoglitore.DOWNLOAD / "jaba-36-04-147.pdf").exists(), "il file in Download resta dov'è")

# cambio cartella: sposta
v = c.post("/api/libreria/cambia", json={"percorso": str(docs / "ABA Libreria - articoli"), "modo": "sposta"}).json()
s = aspetta(v["lavoro"])
ok(s["stato"] == "fatto" and s["risultato"]["articoli"] == 3, f"spostati 3 articoli: {s}")
nuova = docs / "ABA Libreria - articoli"
ok(lib.LIBRERIA == nuova and impostazioni.leggi()["cartella_libreria"] == str(nuova), "nuova cartella in uso e salvata")
ok((nuova / "Mand").is_dir() and any((nuova / "Mand").iterdir()), "raccolta Mand spostata")
ok(list(nuova.glob("Mand/*/riassunto.md")), "riassunto spostato con l'articolo")
ok(list((nuova / "Da classificare" / "_Da verificare").iterdir()), "_Da verificare spostata")
ok(not (TMP / "Vecchia" / "Mand").exists(), "vecchia raccolta vuota tolta")
ok((nuova / ".aba-libreria").exists(), "marcatore scritto")
ok(c.get(f"/articolo/{uid2}").status_code == 200 and lib.trova_pdf(nuova / lib.articolo(uid2)["cartella"]), "scheda e PDF funzionano dopo lo spostamento")
ok(lib.valuta_cartella(str(TMP / "Vecchia"))["tipo"] in ("libreria", "vuota"), "vecchia cartella valutabile")

# cambio cartella: usa una nuova vuota
v = c.post("/api/libreria/cambia", json={"percorso": str(vuota), "modo": "usa"}).json()
s = aspetta(v["lavoro"]); ok(s["stato"] == "fatto" and lib.valori_filtri()["totale"] == 0, "libreria nuova vuota")
# e torno alla precedente (riconosciuta come libreria)
ok(lib.valuta_cartella(str(nuova))["tipo"] == "libreria" and lib.valuta_cartella(str(nuova))["n_articoli"] == 3, "la precedente è riconosciuta come libreria con 3 articoli")
s = aspetta(c.post("/api/libreria/cambia", json={"percorso": str(nuova), "modo": "usa"}).json()["lavoro"])
ok(lib.valori_filtri()["totale"] == 3, "tornato alla libreria con 3 articoli")
# errori
r = c.post("/api/libreria/cambia", json={"percorso": str(lib.BASE_DIR / "app"), "modo": "usa"})
ok(r.status_code == 400, "rifiuta la cartella del programma")

# libreria non raggiungibile (disco scollegato)
impostazioni.salva({"cartella_libreria": str(TMP / "Volumes" / "Disco" / "Lib")})
lib.LIBRERIA = lib.cartella_configurata()
ok(not lib.disponibile(), "libreria non disponibile")
r = c.get("/"); ok(r.status_code == 200 and "Non trovo la cartella della libreria" in r.text, "avviso se la cartella non c'è")
r = c.get("/impostazioni"); ok(r.status_code == 200, "impostazioni aperte anche senza libreria")
ok(not (TMP / "Volumes" / "Disco").exists(), "non crea cartelle sul disco mancante")
r = c.post("/api/pdf/cerca", json={}); ok(r.status_code == 409, f"azioni bloccate con messaggio chiaro ({r.status_code})")

print("\nFALLITI:", FALLITI)
shutil.rmtree(TMP)
sys.exit(1 if FALLITI else 0)
