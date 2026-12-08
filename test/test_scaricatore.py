"""Test del download dei PDF (rete finta, nessuna richiesta vera). Uso: uv run python test/test_scaricatore.py"""
import json, sys, tempfile, shutil, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).parent))
from aiuti import fai_pdf, Risposta

TMP = Path(tempfile.mkdtemp(prefix="abatest_"))
import impostazioni
impostazioni.FILE = TMP / "impostazioni.json"
impostazioni.salva({"cartella_libreria": str(TMP / "Lib"), "report_attivo": False, "email_unpaywall": "x@y.it"})
import libreria as lib
lib.DB_PATH = TMP / "dati" / "catalogo.db"
assert lib.LIBRERIA == TMP / "Lib", lib.LIBRERIA
import scaricatore as sc

TITOLO = "Assessing and treating vocal stereotypy in children with autism"
PDF_OK = fai_pdf(["Journal of Applied Behavior Analysis", "ASSESSING AND TREATING VOCAL STEREOTYPY IN CHILDREN WITH AUTISM",
                  "William H. Ahearn and colleagues", "Abstract: we evaluated response interruption and redirection " * 3] + ["testo dell'articolo lungo " * 8] * 6)
PDF_ALTRO = fai_pdf(["Supplementary materials", "Table S1 data for participants", "Figure S2 extra graphs"] + ["dati supplementari tabella figura " * 8] * 6)
HTML = b"<!DOCTYPE html><html><body>Preparing to download... verifying you are human</body></html>" + b" " * 3000

chiamate = []
ROUTE = {}
def finto_get(url, params=None, **kw):
    chiamate.append((url, params))
    for pat, f in ROUTE.items():
        if re.search(pat, url):
            return f(url, params)
    return Risposta(404, b"not found", url)
sc.S.get = finto_get

def ok(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        global FALLITI; FALLITI += 1
FALLITI = 0

# --- controllo del titolo
ok(sc.corrisponde_al_titolo(PDF_OK, TITOLO)[0], "PDF giusto riconosciuto")
ok(not sc.corrisponde_al_titolo(PDF_ALTRO, TITOLO)[0], "supplemento scartato dal controllo titolo")

strano = b"%PDF-1.7\n" + b"\x00\xff" * 9000 + b"\n%%EOF\n"
ok(sc.corrisponde_al_titolo(strano, TITOLO)[0], "PDF completo ma illeggibile dal controllo: accettato")
ok(not sc.corrisponde_al_titolo(strano[:-8], TITOLO)[0], "PDF troncato: scartato")

# --- 1. PMC Open Access: sceglie il PDF principale, non i supplementi
s3 = """<ListBucketResult><Contents><Key>PMC111.1/mmc1.pdf</Key></Contents><Contents><Key>PMC111.1/PMC111.1.pdf</Key></Contents>
<Contents><Key>PMC111.2/PMC111.2.pdf</Key></Contents><Contents><Key>PMC111.2/sj-pdf-3-bmo.pdf</Key></Contents><Contents><Key>PMC111.2/PMC111.2.xml</Key></Contents></ListBucketResult>"""
ROUTE.clear()
ROUTE[r"europepmc/webservices/rest/search"] = lambda u, p: Risposta(200, {"resultList": {"result": [{"doi": "10.1901/jaba.2007.11-05", "pmcid": "PMC111", "isOpenAccess": "Y"}]}}, u)
ROUTE[r"pmc-oa-opendata.s3.amazonaws.com/$"] = lambda u, p: Risposta(200, s3, u, "application/xml")
ROUTE[r"PMC111\.2/PMC111\.2\.pdf$"] = lambda u, p: Risposta(200, PDF_OK, u)
ok(sc.pdf_pmc_open_access("PMC111").endswith("PMC111.2/PMC111.2.pdf"), "S3: versione più recente del PDF principale")
with tempfile.TemporaryDirectory() as t:
    e = sc.trova_e_scarica({"doi": "10.1901/jaba.2007.11-05", "title": TITOLO}, Path(t))
    ok(e.trovato and e.fonte == "PubMed Central Open Access", f"scarica da PMC OA ({e.fonte})")
    ok(e.pmcid == "PMC111", "PMCID ricavato da Europe PMC")

# --- 2. PMC non OA: Europe PMC/PMC mostrano una pagina HTML -> link gratuito per il browser
ROUTE.clear()
ROUTE[r"europepmc/webservices/rest/search"] = lambda u, p: Risposta(200, {"resultList": {"result": [{"doi": "10.1901/jaba.2003.36-21", "pmcid": "PMC222", "isOpenAccess": "N"}]}}, u)
ROUTE[r"pmc-oa-opendata.s3.amazonaws.com/$"] = lambda u, p: Risposta(200, "<ListBucketResult></ListBucketResult>", u)
ROUTE[r"api.openalex.org/works/doi:"] = lambda u, p: Risposta(200, {"best_oa_location": {"is_oa": True, "pdf_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC222/pdf/x.pdf", "landing_page_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC222/", "source": {"display_name": "PubMed Central"}}, "locations": []}, u)
ROUTE[r"pmc.ncbi.nlm.nih.gov|europepmc.org/articles"] = lambda u, p: Risposta(200, HTML, u, "text/html")
ROUTE[r"api.unpaywall.org"] = lambda u, p: Risposta(200, {"best_oa_location": {"url_for_pdf": None, "url_for_landing_page": "https://pmc.ncbi.nlm.nih.gov/articles/PMC222/"}, "oa_locations": []}, u)
ROUTE[r"semanticscholar"] = lambda u, p: Risposta(200, {"openAccessPdf": {"url": "", "status": "CLOSED"}}, u)
ROUTE[r"api.ies.ed.gov/eric"] = lambda u, p: Risposta(200, {"response": {"docs": []}}, u)
with tempfile.TemporaryDirectory() as t:
    e = sc.trova_e_scarica({"doi": "10.1901/jaba.2003.36-21", "title": TITOLO}, Path(t))
    ok(not e.trovato, "nessun download se il sito mostra una pagina di verifica")
    ok(e.link_gratuito == "https://pmc.ncbi.nlm.nih.gov/articles/PMC222/", f"link gratuito per il browser: {e.link_gratuito}")
    ok(any("pagina web" in t.esito for t in e.tentativi), "esito leggibile: pagina web invece del PDF")
    ok(e.riepilogo()["stato"] == "gratis da scaricare a mano", "stato: gratis da scaricare a mano")

# --- 3. OpenAlex con un supplemento e poi il PDF giusto da un archivio
ROUTE.clear()
ROUTE[r"europepmc/webservices/rest/search"] = lambda u, p: Risposta(200, {"resultList": {"result": []}}, u)
ROUTE[r"api.openalex.org/works/doi:"] = lambda u, p: Risposta(200, {"best_oa_location": {"is_oa": True, "pdf_url": "https://repo.example.org/supp/MOESM1_ESM.pdf"}, "locations": [
    {"is_oa": True, "pdf_url": "https://repo.example.org/altro.pdf", "source": {"display_name": "Archivio X"}},
    {"is_oa": True, "pdf_url": "https://repo.example.org/giusto.pdf", "source": {"display_name": "Archivio Y"}}]}, u)
ROUTE[r"repo.example.org/altro.pdf"] = lambda u, p: Risposta(200, PDF_ALTRO, u)
ROUTE[r"repo.example.org/giusto.pdf"] = lambda u, p: Risposta(200, PDF_OK, u)
with tempfile.TemporaryDirectory() as t:
    e = sc.trova_e_scarica({"doi": "10.1007/s40617-025-01056-x", "title": TITOLO}, Path(t))
    ok(e.trovato and e.url.endswith("giusto.pdf"), f"salta supplemento e PDF sbagliato, prende quello giusto ({e.url})")
    scaricati = [t for t in e.tentativi if t.url]
    ok(scaricati[0].esito.startswith("è un materiale supplementare"), "supplemento riconosciuto dal nome")
    ok("non sembra l'articolo" in scaricati[1].esito, "PDF di un altro articolo scartato")
    ok(e.tentativi[0].fonte == "PubMed Central" and not e.tentativi[0].url, "annotato: non è su PubMed Central")

# --- 4. Springer diretto quando niente altro funziona
ROUTE.clear()
ROUTE[r"link.springer.com/content/pdf/10.1007/s40617"] = lambda u, p: Risposta(200, PDF_OK, u)
with tempfile.TemporaryDirectory() as t:
    e = sc.trova_e_scarica({"doi": "10.1007/s40617-024-01002-3", "title": TITOLO}, Path(t))
    ok(e.trovato and "Springer" in e.fonte, f"Springer diretto ({e.fonte})")

# --- 5. ERIC per titolo
ROUTE.clear()
ROUTE[r"api.ies.ed.gov/eric"] = lambda u, p: Risposta(200, {"response": {"docs": [{"id": "EJ123", "title": TITOLO, "e_fulltextauth": 1}]}}, u)
ROUTE[r"files.eric.ed.gov/fulltext/EJ123.pdf"] = lambda u, p: Risposta(200, PDF_OK, u)
with tempfile.TemporaryDirectory() as t:
    e = sc.trova_e_scarica({"doi": "", "title": TITOLO}, Path(t))
    ok(e.trovato and e.fonte == "ERIC", "ERIC per titolo")

# --- 6. Articolo in libreria da procurare + supplemento scaricato per sbaglio
lib.imposta_cartella(lib.LIBRERIA)
u1 = lib.leggi_meta(lib.aggiungi_articolo(None, {"title": TITOLO, "doi": "10.1901/jaba.2007.11-05", "year": 2007, "authors": ["William Ahearn"], "journal": "Journal of Applied Behavior Analysis", "topic": "Stereotipia vocale"}))["id"]
tmpf = TMP / "supp.pdf"; tmpf.write_bytes(PDF_ALTRO)
d2 = lib.aggiungi_articolo(tmpf, {"title": TITOLO + " again", "doi": "10.1177/0145445526", "year": 2026, "authors": ["A B"], "journal": "Behavior Modification", "topic": "Stereotipia vocale", "oa_url": "https://pmc-oa-opendata.s3.amazonaws.com/PMC999.1/sj-pdf-3-bmo-10.1177_01454455261434871.pdf", "pmcid": "PMC999"})
u2 = lib.leggi_meta(d2)["id"]
ok(len(sc.da_cercare()) == 2, f"da cercare: 1 da procurare + 1 supplemento ({len(sc.da_cercare())})")

ROUTE.clear()
s3b = "<ListBucketResult><Contents><Key>PMC999.1/PMC999.1.pdf</Key></Contents><Contents><Key>PMC999.1/sj-pdf-3-bmo-10.1177_01454455261434871.pdf</Key></Contents></ListBucketResult>"
ROUTE[r"europepmc/webservices/rest/search"] = lambda u, p: Risposta(200, {"resultList": {"result": [{"doi": "10.1901/jaba.2007.11-05", "pmcid": "PMC111"}]}}, u) if "jaba" in p["query"] else Risposta(200, {"resultList": {"result": []}}, u)
ROUTE[r"pmc-oa-opendata.s3.amazonaws.com/$"] = lambda u, p: Risposta(200, s3 if "PMC111" in p["prefix"] else s3b, u)
ROUTE[r"PMC111\.2/PMC111\.2\.pdf$"] = lambda u, p: Risposta(200, PDF_OK, u)
PDF_OK2 = fai_pdf(["Behavior Modification", TITOLO.upper() + " AGAIN", "Authors"] + ["testo dell'articolo lungo " * 8] * 6)
ROUTE[r"PMC999\.1/PMC999\.1\.pdf$"] = lambda u, p: Risposta(200, PDF_OK2, u)
avanz = []
esiti = sc.cerca_mancanti(avanzamento=lambda f, m: avanz.append((f, m)))
ok([e["stato"] for e in esiti] == ["scaricato", "scaricato"], f"entrambi scaricati: {[e['stato'] for e in esiti]}")
ok(any("provo" in m for f, m in avanz), "messaggi di avanzamento con la fonte provata")
a1 = lib.articolo(u1); a2 = lib.articolo(u2)
ok(not a1["da_procurare"] and a1["pdf_file"], "articolo 1 ora ha il PDF")
c2 = lib.LIBRERIA / a2["cartella"]
ok((c2 / "Materiale supplementare").is_dir() and list((c2 / "Materiale supplementare").glob("*.pdf")), "supplemento spostato in 'Materiale supplementare'")
m2 = lib.leggi_meta(c2)
ok(m2["oa_url"].endswith("PMC999.1.pdf") and m2["supplemento_url"].endswith("sj-pdf-3-bmo-10.1177_01454455261434871.pdf"), "metadati aggiornati (oa_url + supplemento_url)")
ok(sc.corrisponde_al_titolo(lib.trova_pdf(c2), a2["title"])[0], "il PDF ora è l'articolo giusto")
ok(m2["ricerca_pdf"]["stato"] == "scaricato" and m2["pdf_fonte"] == "PubMed Central Open Access", "ricerca_pdf salvata")
ok(sc.da_cercare() == [], "niente più da cercare")

# --- 7. limite settimanale
u3 = lib.leggi_meta(lib.aggiungi_articolo(None, {"title": "Un articolo chiuso qualsiasi sulla token economy", "doi": "10.1002/bin.1882", "year": 2022, "authors": ["X Y"], "journal": "Behavioral Interventions", "topic": "Da classificare"}))["id"]
ROUTE.clear()
sc.cerca_mancanti()
ok(lib.leggi_meta(lib.LIBRERIA / lib.articolo(u3)["cartella"])["ricerca_pdf"]["stato"] == "nessuna copia gratuita", "nessuna copia gratuita registrata")
ok(len(sc.da_cercare(giorni=7)) == 0 and len(sc.da_cercare()) == 1, "con giorni=7 non riprova quello appena cercato")

print("\nFALLITI:", FALLITI)
shutil.rmtree(TMP)
sys.exit(1 if FALLITI else 0)
