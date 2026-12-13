"""Bibliografia come lista di controllo nello Studio (rete finta: niente Crossref vero).

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_bibliografia
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import accesso  # noqa: E402
import attivita  # noqa: E402
import bibliografia as bib  # noqa: E402
import importa  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import motori  # noqa: E402
import scaricatore  # noqa: E402
import studio  # noqa: E402
import testo as tx  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover
    TestClient = None

# Come esce da pypdf la fine di un articolo di JABA: righe spezzate, intestazioni di pagina in mezzo
BIBLIO_PDF = """Discussion
The results replicate previous findings on response interruption and redirection.
References
Ahearn, W. H., Clark, K. M., MacDonald, R. P. F., & Chung, B. I. (2007).
Assessing and treating vocal stereotypy in children with autism. Journal of
Applied Behavior Analysis, 40(2), 263-275. https://doi.org/10.1901/jaba.
2007.30-06
American Psychiatric Association. (2013). Diagnostic and statistical manual
of mental disorders (5th ed.).
Cassella, M. D., Sidener, T. M., Sidener, D. W., & Progar, P. R. (2011).
Response interruption and redirection for vocal stereotypy in children
with autism: A systematic replication. Journal of Applied Behavior
Analysis, 44(1), 169-173.
412 JOURNAL OF APPLIED BEHAVIOR ANALYSIS
Rapp, J. T., & Vollmer, T. R. (2005). Stereotypy I: A review of behavioral
assessment and treatment. Research in Developmental Disabilities,
26(6), 527-547.
Received March 3, 2020
Final acceptance June 1, 2020
"""

RIFERIMENTI_CROSSREF = [
    {"key": "e_1_2_1_2_1", "DOI": "10.1901/jaba.2007.30-06", "doi-asserted-by": "publisher"},
    {"key": "e_1_2_1_3_1", "unstructured": "American Psychiatric Association. (2013). Diagnostic and statistical manual of mental disorders (5th ed.)."},
    {"key": "e_1_2_1_4_1", "author": "Cassella M. D.", "year": "2011", "article-title": "Response interruption and redirection for vocal stereotypy in children with autism: A systematic replication",
     "journal-title": "Journal of Applied Behavior Analysis"},
    {"key": "e_1_2_1_5_1", "DOI": "10.1016/j.ridd.2004.11.005", "unstructured": "Rapp, J. T., & Vollmer, T. R. (2005). Stereotypy I..."},
]

CROSSREF_ITEMS = {
    "10.1901/jaba.2007.30-06": {"DOI": "10.1901/jaba.2007.30-06", "title": ["Assessing and treating vocal stereotypy in children with autism"],
                                "author": [{"given": "William H.", "family": "Ahearn"}, {"given": "Kathy M.", "family": "Clark"}],
                                "issued": {"date-parts": [[2007]]}, "container-title": ["Journal of Applied Behavior Analysis"], "type": "journal-article"},
    "10.1016/j.ridd.2004.11.005": {"DOI": "10.1016/j.ridd.2004.11.005", "title": ["Stereotypy I: A review of behavioral assessment and treatment"],
                                   "author": [{"given": "John T.", "family": "Rapp"}, {"given": "Timothy R.", "family": "Vollmer"}],
                                   "issued": {"date-parts": [[2005]]}, "container-title": ["Research in Developmental Disabilities"], "type": "journal-article"},
    "10.1002/jaba.ca": {"DOI": "10.1002/jaba.ca", "title": ["Response interruption and redirection for vocal stereotypy in children with autism: A systematic replication"],
                        "author": [{"given": "Michael D.", "family": "Cassella"}], "issued": {"date-parts": [[2011]]},
                        "container-title": ["Journal of Applied Behavior Analysis"], "type": "journal-article"},
    "10.1176/appi.books": {"DOI": "10.1176/appi.books.9780890425596", "title": ["Diagnostic and Statistical Manual of Mental Disorders"],
                           "issued": {"date-parts": [[2013]]}, "type": "book"},
}


def finto_get(url, **params):
    """importa._get finto: ricerca di più DOI con filter=doi:…"""
    dois = [x.removeprefix("doi:") for x in params.get("filter", "").split(",") if x]
    return {"items": [CROSSREF_ITEMS[d] for d in dois if d in CROSSREF_ITEMS]}


def finto_titolo(testo):
    t = testo.lower()
    if "response interruption" in t:
        return [CROSSREF_ITEMS["10.1002/jaba.ca"]]
    if "diagnostic and statistical" in t:
        return [CROSSREF_ITEMS["10.1176/appi.books"]]
    if "assessing and treating" in t:
        return [CROSSREF_ITEMS["10.1901/jaba.2007.30-06"]]
    return [CROSSREF_ITEMS["10.1016/j.ridd.2004.11.005"]]     # risposta sbagliata: va scartata se non c'entra


class Regole(unittest.TestCase):

    def test_divide_le_voci_apa_del_pdf(self):
        testo = bib.testo_bibliografia([{"n": 1, "testo": "Introduzione " * 300}, {"n": 2, "testo": BIBLIO_PDF}])
        voci = bib.dividi_voci(testo)
        self.assertEqual(len(voci), 4, voci)
        self.assertTrue(voci[0].startswith("Ahearn, W. H.") and "Journal of Applied" in voci[0])
        self.assertNotIn("JOURNAL OF APPLIED BEHAVIOR ANALYSIS", " ".join(voci))   # intestazione di pagina saltata
        self.assertNotIn("Received", voci[-1])
        self.assertEqual(bib._doi_nel_testo(voci[0]), "10.1901/jaba.2007.30-06")   # DOI a capo: riunito
        self.assertEqual(bib.titolo_apa(voci[2]), "Response interruption and redirection for vocal stereotypy in "
                                                  "children with autism: A systematic replication")
        self.assertEqual(bib._anno_nel_testo(voci[1]), 2013)

    def test_voci_numerate(self):
        testo = "\n".join(f"{i}. Autore{i} A. Titolo dell'articolo numero {i} che è lungo. Rivista, 2010;{i}:1-2." for i in range(1, 7))
        voci = bib.dividi_voci(testo)
        self.assertEqual(len(voci), 6)
        self.assertTrue(voci[0].startswith("Autore1 A."))

    def test_autori_a_capo_non_spezzano_la_voce(self):
        testo = ("Smith, J., Jones, K., &\nBrown, L. (2010). A long enough title about reinforcement. Journal, 1, 1-2.\n"
                 "Zeta, A. (2011). Another long enough title about extinction. Journal, 2, 3-4.")
        self.assertEqual(len(bib.dividi_voci(testo)), 2)

    def test_crossref_scarta_risultati_che_non_c_entrano(self):
        v = bib._voce(testo="Pinco, P. (2019). Un titolo che non esiste da nessuna parte. Rivista.", anno=2019,
                      titolo="Un titolo che non esiste da nessuna parte")
        with mock.patch.object(importa, "crossref_titolo", finto_titolo):
            self.assertFalse(bib._cerca_voce(v)["riconosciuta"])


@unittest.skipIf(TestClient is None, "serve httpx")
class Pagina(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        (self.radice / "Libreria").mkdir()
        self.patch = [
            mock.patch.object(impostazioni, "FILE", self.radice / "impostazioni.json"),
            mock.patch.object(motori, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "FILE", self.radice / "logs" / "attivita_ia.jsonl"),
            mock.patch.object(lib, "LIBRERIA", self.radice / "Libreria"),
            mock.patch.object(lib, "DB_PATH", self.radice / "dati" / "catalogo.db"),
            mock.patch.object(accesso, "trova_tailscale", lambda: None),
            mock.patch.object(studio.shutil, "which", lambda nome: None),
            mock.patch.object(importa, "_get", finto_get),
            mock.patch.object(importa, "crossref_titolo", finto_titolo),
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False, "cartella_articoli": ""})
        lib.allinea_catalogo()
        self.pdf = self.radice / "a.pdf"
        self.pdf.write_bytes(fai_pdf(["Articolo"] + ["testo " * 30] * 3))
        c = lib.aggiungi_articolo(self.pdf, {"title": "Effects of RIRD on vocal stereotypy", "year": 2020,
                                             "doi": "10.1002/jaba.999", "topic": "Stereotipie",
                                             "authors": [{"given": "Anna", "family": "Rossi"}, {"given": "Bea", "family": "Bianchi"}]})
        self.uid = lib.leggi_meta(c)["id"]
        # già in libreria (per DOI) e letto
        c = lib.aggiungi_articolo(self.pdf, {"title": "Assessing and treating vocal stereotypy in children with autism",
                                             "year": 2007, "doi": "10.1901/jaba.2007.30-06", "topic": "Stereotipie"})
        self.uid_ahearn = lib.leggi_meta(c)["id"]
        # già in libreria (per titolo) ma senza PDF
        lib.aggiungi_articolo(None, {"title": "Stereotypy I: A review of behavioral assessment and treatment", "year": 2005,
                                     "topic": "Stereotipie"})
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def aspetta(self, jid):
        for _ in range(200):
            s = self.c.get(f"/api/lavori/{jid}").json()
            if s["stato"] != "in corso":
                return s
            time.sleep(0.05)
        self.fail("lavoro non finito")

    def leggi_ahearn(self):
        ora = int((datetime.now() - timedelta(hours=1)).timestamp() * 1000)
        s = {"id": f"l-{ora}-a1", "uid": self.uid_ahearn, "versione": "or", "t": ora + 1200000, "inizio": ora,
             "fine": ora + 1200000, "stato": "finita", "pause": [], "pagina_inizio": 0, "pagina_max": 3, "npag": 4,
             "finito": True, "parole": 4000, "parole_doc": 4000}
        self.assertEqual(self.c.put("/api/lettura", json=s).status_code, 200)

    def test_tasto_nel_lettore(self):
        h = self.c.get(f"/studio/{self.uid}").text
        self.assertIn(f'href="/studio/{self.uid}/bibliografia"', h)
        h = self.c.get(f"/studio/{self.uid}/bibliografia").text
        self.assertIn("bibliografia.js", h)
        self.assertIn('id="b-leggi"', h)            # non parte da sola: c'è il tasto
        self.assertIn("Effects of RIRD", h)

    def test_da_crossref_con_stato_e_aggiunta(self):
        self.leggi_ahearn()
        self.assertFalse(self.c.get(f"/api/bibliografia/{self.uid}").json()["pronta"])
        with mock.patch.object(importa, "crossref_doi", lambda doi: {"reference": RIFERIMENTI_CROSSREF}):
            jid = self.c.post(f"/api/bibliografia/{self.uid}/prepara").json()["lavoro"]
            self.assertEqual(self.aspetta(jid)["stato"], "fatto")
        d = self.c.get(f"/api/bibliografia/{self.uid}").json()
        self.assertTrue(d["pronta"])
        self.assertEqual(d["fonte"], "crossref")
        # come le altre operazioni dell'agente: nel riquadro delle attività, con il collegamento alla pagina
        v0 = next(x for x in attivita.elenco(n=5) if x["tipo"] == "bibliografia")
        self.assertEqual((v0["stato"], v0["messaggio"], v0["link"]),
                         ("fatto", "Bibliografia pronta: 4 articoli citati", f"/studio/{self.uid}/bibliografia"))
        def v(inizio):
            return next(x for x in d["voci"] if x["titolo"].startswith(inizio))
        ahearn, dsm, cassella, rapp = v("Assessing"), v("Diagnostic"), v("Response"), v("Stereotypy")
        self.assertEqual((ahearn["uid"], ahearn["letto"], ahearn["ha_pdf"]), (self.uid_ahearn, True, True))
        self.assertTrue(rapp["uid"] and not rapp["ha_pdf"] and not rapp["letto"])
        self.assertIsNone(cassella["uid"])
        self.assertTrue(cassella["si_puo_aggiungere"])
        self.assertEqual(cassella["doi"], "10.1002/jaba.ca")
        self.assertEqual(dsm["tipo"], "libro")
        self.assertEqual(d["conta"], {"tutte": 4, "mancano": 2, "in_libreria": 2, "letti": 1, "senza_pdf": 1, "aggiungibili": 2})

        # aggiungo Cassella: il PDF non si trova -> resta in libreria senza PDF, nella stessa raccolta
        visti = []

        def finto_scarica(info, tmp, messaggio=None):
            visti.append(info["doi"])
            return scaricatore.Esito()
        with mock.patch.object(scaricatore, "trova_e_scarica", finto_scarica):
            i = d["voci"].index(cassella)
            jid = self.c.post(f"/api/bibliografia/{self.uid}/aggiungi", json={"indici": [i]}).json()["lavoro"]
            s = self.aspetta(jid)
        self.assertEqual(s["stato"], "fatto", s)
        self.assertEqual(s["risultato"]["senza_pdf"], 1)
        self.assertEqual(visti, ["10.1002/jaba.ca"])
        d = self.c.get(f"/api/bibliografia/{self.uid}").json()
        nuova = d["voci"][i]
        self.assertTrue(nuova["uid"] and not nuova["ha_pdf"])
        a = lib.articolo(nuova["uid"])
        self.assertEqual(a["topic"], "Stereotipie")
        self.assertTrue(a["da_procurare"])
        self.assertEqual(d["conta"]["mancano"], 1)
        v1 = next(x for x in attivita.elenco(n=5) if x["tipo"] == "bibliografia_aggiungi")
        self.assertEqual(v1["messaggio"], "In libreria: 1 senza PDF")

    def test_dal_pdf_quando_crossref_non_ha_niente(self):
        pagine = [{"n": 1, "testo": "Introduzione " * 300}, {"n": 2, "testo": BIBLIO_PDF}]
        with mock.patch.object(importa, "crossref_doi", lambda doi: {}), \
             mock.patch.object(tx, "estrai", lambda cartella, forza=False: {"pagine": pagine}):
            r = bib.prepara(self.uid)
        self.assertEqual(r, {"n": 4, "fonte": "pdf"})
        voci = bib.con_stato(bib.leggi(lib.articolo(self.uid))["voci"], self.uid)
        self.assertEqual([v["riconosciuta"] for v in voci], [True, True, True, True])
        self.assertEqual(voci[0]["uid"], self.uid_ahearn)       # DOI spezzato nel PDF: trovato per testo
        self.assertEqual(voci[3]["titolo"], "Stereotypy I: A review of behavioral assessment and treatment")
        self.assertTrue(voci[3]["uid"])

    def test_senza_bibliografia(self):
        with mock.patch.object(importa, "crossref_doi", lambda doi: None), \
             mock.patch.object(tx, "estrai", lambda cartella, forza=False: {"pagine": [{"n": 1, "testo": "niente"}]}):
            self.assertEqual(bib.prepara(self.uid), {"n": 0, "fonte": ""})
        d = self.c.get(f"/api/bibliografia/{self.uid}").json()
        self.assertTrue(d["pronta"])
        self.assertEqual(d["voci"], [])
        self.assertEqual(self.c.post(f"/api/bibliografia/{self.uid}/aggiungi", json={"indici": []}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
