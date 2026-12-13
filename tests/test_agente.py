"""Nuova ricerca con l'agente (liste, panoramica) e temi monitorati in «Novità dalle riviste».

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_agente
Le fonti (PubMed, OpenAlex…) sono finte: nessuna chiamata in rete.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import accesso  # noqa: E402
import agente  # noqa: E402
import attivita  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import motori  # noqa: E402
import report  # noqa: E402
import ricerca  # noqa: E402
import studio  # noqa: E402
import tag as tg  # noqa: E402
import temi  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover
    TestClient = None

ANNO = date.today().year


def finti(q, anni, n, fonti, solo_aba=False, avanzamento=None, filtro_pertinenza=True, copie_pmc=True):
    base = {
        "vocal stereotypy": [
            ricerca.Risultato(title="Vocal stereotypy treatment with RIRD", year=2012, doi="10.1/a",
                              abstract="Treatment of vocal stereotypy.", citazioni=120, fonti=["OpenAlex"]),
            ricerca.Risultato(title="Cooking with children", year=2020, doi="10.1/z", abstract="cooking", fonti=["Crossref"]),
            ricerca.Risultato(title="A new look at vocal stereotypy", year=ANNO, doi="10.1/n",
                              abstract="New vocal stereotypy study", fonti=["PubMed"]),
        ],
        "vocal stereotypy review": [
            ricerca.Risultato(title="Vocal stereotypy: a review", year=2019, doi="10.1/r", tipi=["Review"],
                              abstract="A review.", fonti=["PubMed"]),
            # stesso articolo trovato da un'altra ricerca: va unito
            ricerca.Risultato(title="Vocal stereotypy treatment with RIRD", year=2012, doi="10.1/A",
                              abstract="Treatment of vocal stereotypy, longer abstract.", fonti=["PubMed"]),
        ],
    }
    return [ricerca.Risultato(**r.__dict__) for r in base.get(q, [])], {}


@unittest.skipIf(TestClient is None, "serve httpx")
class Agente(unittest.TestCase):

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
            mock.patch.object(report, "REPORT_DIR", self.radice / "Report"),
            mock.patch.object(accesso, "trova_tailscale", lambda: None),
            mock.patch.object(studio.shutil, "which", lambda nome: None),
            mock.patch.object(tg, "ETICHETTATORE", tg.Etichettatore()),
            mock.patch.object(ricerca, "cerca", finti),
            mock.patch.object(ricerca, "citazioni_per_doi", lambda dois: {"10.1/r": 40}),
            mock.patch.object(ricerca, "arricchisci_europepmc", lambda ris: None),
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False})
        lib.allinea_catalogo()
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in reversed(self.patch):
            p.stop()
        self.tmp.cleanup()

    def aspetta(self, jid):
        for _ in range(200):
            s = self.c.get(f"/api/lavori/{jid}").json()
            if s["stato"] != "in corso":
                self.assertEqual(s["stato"], "fatto", s)
                return s["risultato"]
            time.sleep(0.05)
        self.fail("lavoro non finito")

    def test_analisi_pulisce_le_ricerche(self):
        a = agente.analizza("stereotipie vocali")
        self.assertEqual(a["tema"], "Stereotipia vocale")
        self.assertIn("response interruption redirection", [r["q"] for r in a["ricerche"]])  # niente AND né virgolette
        self.assertEqual(a["ricerche"][1]["scopo"], "clinica")

    def test_ricerca_completa_liste_e_panoramica(self):
        jid = self.c.post("/api/agente/cerca", json={"testo": "stereotipie vocali"}).json()["lavoro"]
        r = self.aspetta(jid)
        titoli = [x["title"] for x in r["risultati"]]
        self.assertEqual(titoli.count("Vocal stereotypy treatment with RIRD"), 1)        # doppione unito
        per_titolo = {x["title"]: x for x in r["risultati"]}
        self.assertEqual(per_titolo["Cooking with children"]["p"], 0)                    # fuori tema
        self.assertEqual(r["risultati"][-1]["title"], "Cooking with children")            # in fondo
        self.assertEqual(per_titolo["Vocal stereotypy: a review"]["citazioni"], 40)       # citazioni aggiunte
        n = {x["title"]: x["n"] for x in r["risultati"]}
        self.assertIn(n["Vocal stereotypy: a review"], r["liste"]["review"])
        self.assertIn(n["Vocal stereotypy treatment with RIRD"], r["liste"]["clinica"])
        self.assertEqual(r["liste"]["citati"][0], n["Vocal stereotypy treatment with RIRD"])
        self.assertEqual(r["liste"]["nuovi"], [n["A new look at vocal stereotypy"]])
        self.assertNotIn(n["Cooking with children"], sum(r["liste"].values(), []))
        self.assertIn("## Fondamenti teorici", r["panoramica"])
        # riaprirla dopo, e aggiungere alla libreria dai risultati riaperti
        server.RICERCHE.clear()
        r2 = self.c.get(f"/api/agente/ricerca/{r['id']}").json()
        self.assertEqual(len(r2["risultati"]), len(r["risultati"]))
        self.assertEqual(agente.recenti()[0]["id"], r["id"])
        with mock.patch("scaricatore.trova_e_scarica") as scarica:
            scarica.return_value = mock.Mock(pdf=None, pmcid=None, url=None, fonte=None, link_gratuito=None,
                                             riepilogo=lambda: {})
            jid = self.c.post("/api/aggiungi", json={"ricerca": r["id"], "indici": [0], "topic": "", "tags": [],
                                                     "q": "x"}).json()["lavoro"]
            esiti = self.aspetta(jid)
        self.assertEqual(esiti[0]["stato"], "da procurare")
        self.assertEqual(esiti[0]["titolo"], r["risultati"][0]["title"])
        pagina = self.c.get(f"/cerca?r={r['id']}")
        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Nuova ricerca", pagina.text)

    def test_ricerca_con_parole_modificate_salta_analisi(self):
        jid = self.c.post("/api/agente/cerca", json={"analisi": {"tema": "Mio tema", "ricerche": [{"q": "vocal stereotypy review"}]}}).json()["lavoro"]
        r = self.aspetta(jid)
        self.assertEqual(r["analisi"]["tema"], "Mio tema")
        self.assertEqual(len(r["risultati"]), 2)

    def test_tema_monitorato(self):
        risposta = self.c.post("/api/temi", json={"nome": "Stereotipia vocale", "parole": ["vocal stereotypy"],
                                                  "ricerche": ["vocal stereotypy"]}).json()
        tid = risposta["tema"]["id"]
        self.assertEqual(self.aspetta(risposta["lavoro"]), 2)   # primo giro: le uscite recenti, senza il fuori tema
        self.assertNotIn("Cooking with children", [a["title"] for a in temi.leggi(tid)["articoli"]])
        self.assertIn("10.1/z", temi.leggi(tid)["visti"])        # scartato una volta, non lo rileggo
        self.assertEqual(temi.elenco()[0]["nuovi"], 0)           # quelle del primo giro non sono «nuove»
        self.assertEqual(self.c.post("/api/temi", json={"nome": "stereotipia vocale", "parole": ["x"]}).status_code, 400)
        # il report della sera: un articolo delle riviste seguite che parla del tema, uno no
        time.sleep(1.1)
        n = temi.dal_report([{"doi": "10.9/x", "title": "Reducing vocal stereotypies at school", "abstract": "",
                              "rivista": "JABA", "authors": []},
                             {"doi": "10.9/y", "title": "Token economies", "abstract": "", "rivista": "JABA", "authors": []}])
        self.assertEqual(n[tid], 1)
        self.assertEqual(temi.elenco()[0]["nuovi"], 1)
        self.assertEqual(temi.dal_report([{"doi": "10.9/x", "title": "Reducing vocal stereotypies at school"}])[tid], 0)
        pagina = self.c.get(f"/report/tema/{tid}")
        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Reducing vocal stereotypies at school", pagina.text)
        self.assertIn("Dalle tue riviste", pagina.text)
        self.assertEqual(temi.elenco()[0]["nuovi"], 0)           # aperto il pannello: visti
        self.assertIn("Stereotipia vocale", self.c.get("/report").text)
        # aggiungere alla libreria dal pannello
        with mock.patch("scaricatore.trova_e_scarica") as scarica:
            scarica.return_value = mock.Mock(pdf=None, pmcid=None, url=None, fonte=None, link_gratuito=None,
                                             riepilogo=lambda: {})
            esiti = self.aspetta(self.c.post(f"/api/temi/{tid}/aggiungi", json={"chiave": "10.9/x"}).json()["lavoro"])
        self.assertEqual(esiti[0]["stato"], "da procurare")
        self.assertIn("Nella tua libreria", self.c.get(f"/report/tema/{tid}").text)
        # modifica e cancellazione
        self.assertEqual(self.c.post(f"/api/temi/{tid}", json={"parole": []}).status_code, 400)
        self.assertEqual(self.c.post(f"/api/temi/{tid}", json={"parole": ["rird", "rird"]}).json()["parole"], ["rird"])
        self.c.post(f"/api/temi/{tid}/togli", json={})
        self.assertEqual(temi.elenco(), [])
        self.assertEqual(self.c.get(f"/report/tema/{tid}", follow_redirects=False).status_code, 303)

    def test_report_aggiorna_i_temi(self):
        temi.crea("Stereotipia vocale", ["vocal stereotypy"])
        with mock.patch.object(report.riviste, "elenco", lambda: []), \
                mock.patch.object(report, "riprova_pdf_mancanti", lambda: []):
            esito = report.esegui(notifiche=False)
        self.assertEqual(esito["nuovi"], 0)
        self.assertEqual(len(temi.leggi(temi.elenco()[0]["id"])["articoli"]), 2)


if __name__ == "__main__":
    unittest.main()
