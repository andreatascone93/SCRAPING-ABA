"""Tag a famiglie, messi da Claude, raccolte dai tag e «I miei interessi».

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_tag
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import accesso  # noqa: E402
import attivita  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import motori  # noqa: E402
import report  # noqa: E402
import studio  # noqa: E402
import tag as tg  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover
    TestClient = None


@unittest.skipIf(TestClient is None, "serve httpx")
class Tag(unittest.TestCase):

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
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False})
        lib.allinea_catalogo()
        pdf = self.radice / "a.pdf"
        pdf.write_bytes(fai_pdf(["Articolo"] + ["testo " * 30] * 3))
        self.uid = {}
        articoli = [
            ("Vocal stereotypy and RIRD", "A single-case multiple baseline on vocal stereotypy in autism.", ["vocal stereotypy"]),
            ("Intraverbal research review", "A systematic review of intraverbal behavior in autism.", []),
            ("Token economies in classrooms", "We teach skills with a token economy.", []),
        ]
        for titolo, abstract, tags in articoli:
            c = lib.aggiungi_articolo(pdf, {"title": titolo, "year": 2024, "abstract": abstract, "tags": tags})
            self.uid[titolo.split()[0]] = lib.leggi_meta(c)["id"]
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def tags(self, chiave):
        return tg.ordina(lib.articolo(self.uid[chiave])["tags"])

    def metti_tag(self):
        self.assertEqual(tg.ETICHETTATORE.avvia(), 3)
        for _ in range(100):
            if not tg.ETICHETTATORE.istantanea()["in_corso"]:
                break
            time.sleep(0.05)

    # ---- elenco e regole ----

    def test_normalizza(self):
        self.assertEqual(tg.normalizza(["vocal stereotypy", "review", "Autismo", "RIRD"]),
                         ["Review", "Riduzione", "Stereotipia vocale", "Autismo", "RIRD"])
        self.assertEqual(tg.normalizza(["Intraverbali", "intraverbali"]), ["Apprendimento", "Intraverbali"])

    def test_interessi_tra_famiglie(self):
        scelti = ["Riduzione", "Intraverbali", "Review"]
        self.assertTrue(tg.corrisponde(["Review", "Apprendimento", "Intraverbali"], scelti))
        self.assertFalse(tg.corrisponde(["Sperimentale", "Riduzione"], scelti))   # serve anche «Review»
        self.assertFalse(tg.corrisponde(["Review", "Valutazione"], scelti))
        self.assertTrue(tg.corrisponde(["Sperimentale", "Riduzione", "Stereotipia vocale"], ["Riduzione"]))
        self.assertFalse(tg.corrisponde(["Riduzione"], []))
        self.assertEqual(tg.descrizione(scelti), "Riduzione o Intraverbali · solo Review")
        # in rete guardo il testo
        self.assertTrue(tg.corrisponde_testo("A systematic review of intraverbal training", scelti))
        self.assertFalse(tg.corrisponde_testo("An experimental analysis of intraverbal training", scelti))
        # un tag senza parole non si riconosce dal testo: quel gruppo non conta
        tg.modifica("Sperimentale", parole="")
        self.assertTrue(tg.corrisponde_testo("Reducing vocal stereotypy", ["Stereotipia vocale", "Sperimentale"]))

    # ---- Claude mette i tag ----

    def test_claude_mette_i_tag(self):
        self.metti_tag()
        self.assertEqual(self.tags("Vocal"), ["Sperimentale", "Riduzione", "Stereotipia vocale", "Autismo"])
        self.assertIn("Review", self.tags("Intraverbal"))
        self.assertIn("Intraverbali", self.tags("Intraverbal"))
        meta = lib.leggi_meta(lib.LIBRERIA / lib.articolo(self.uid["Vocal"])["cartella"])
        self.assertIn("quando", meta["tag_ia"])
        # i tag stanno nei metadati: sopravvivono a una ricostruzione del catalogo
        lib.ricostruisci_catalogo()
        self.assertIn("Stereotipia vocale", self.tags("Vocal"))
        # chi ha già i tag di Claude non viene ritoccato
        self.assertEqual(tg.ETICHETTATORE.da_fare(), [])
        # un tag tolto a mano non torna
        a = lib.articolo(self.uid["Vocal"])
        self.c.post(f"/api/articolo/{a['uid']}", json={"tags": ["Riduzione", "Stereotipia vocale"]})
        self.assertEqual(tg.ETICHETTATORE.avvia(), 0)
        self.assertEqual(self.tags("Vocal"), ["Riduzione", "Stereotipia vocale"])

    def test_argomento_proposto(self):
        self.metti_tag()
        proposti = tg.elenco()["proposti"]
        self.assertEqual([p["nome"] for p in proposti], ["Token economy"])
        self.assertEqual(proposti[0]["uids"], [self.uid["Token"]])
        r = self.c.post("/api/tag", json={"azione": "accetta", "nome": "Token economy", "area": "Apprendimento"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Token economy", self.tags("Token"))
        self.assertIn("Apprendimento", self.tags("Token"))
        self.assertEqual(tg.elenco()["proposti"], [])

    def test_rinomina_e_togli(self):
        self.metti_tag()
        tg.salva_interessi(["Stereotipia vocale"])
        r = self.c.post("/api/tag", json={"azione": "modifica", "nome": "Stereotipia vocale", "nuovo_nome": "Stereotipie vocali"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Stereotipie vocali", self.tags("Vocal"))
        self.assertEqual(tg.interessi()["tag"], ["Stereotipie vocali"])
        self.assertEqual(self.c.post("/api/tag", json={"azione": "aggiungi", "famiglia": "argomento",
                                                       "nome": "Pica"}).status_code, 400)  # manca l'area
        self.c.post("/api/tag", json={"azione": "togli", "nome": "Autismo"})
        self.assertNotIn("Autismo", self.tags("Vocal"))
        self.assertIsNone(tg.famiglia_di("Autismo"))

    # ---- pagine ----

    def test_pagine(self):
        self.metti_tag()
        tg.salva_interessi(["Riduzione"])
        home = self.c.get("/libreria").text
        self.assertIn("Tipo di studio", home)                       # raccolte dai tag a sinistra
        self.assertIn('/libreria?tag=Stereotipia%20vocale', home)
        self.assertNotIn("raccolta=Da%20classificare", home)        # «Da classificare» non compare più
        r = self.c.get("/libreria", params={"tag": "Autismo"})
        self.assertIn("Raccolta · Popolazione", r.text)
        self.assertIn("Trova articoli per questa raccolta", r.text)
        self.assertEqual(r.text.count('class="scheda '), 2)
        t = self.c.get("/tag")
        self.assertEqual(t.status_code, 200, t.text)
        self.assertIn("Token economy", t.text)
        s = self.c.get("/studio").text
        self.assertIn('data-f="interessi"', s)
        self.assertIn("★ I tuoi interessi adesso", s)
        self.assertEqual(s.count('data-interessi="1"'), 1)
        self.assertIn('data-raccolta="Stereotipia vocale"', s)
        self.assertEqual(self.c.get("/studio", params={"tag": "Review"}).text.count('class="st-box"'), 1)
        c = self.c.get("/cerca", params={"tag": "Intraverbali"}).text
        self.assertIn('value="intraverbal"', c)
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(self.c.get(f"/articolo/{self.uid['Vocal']}").status_code, 200)

    def test_interessi_api(self):
        r = self.c.post("/api/interessi", json={"tag": ["review", "Inventato", "Intraverbali"]})
        self.assertEqual(r.json()["tag"], ["Review", "Intraverbali"])
        self.assertEqual(r.json()["descrizione"], "Intraverbali · solo Review")
        j = self.c.post("/api/interessi/da-testo", json={"testo": "sto lavorando sulla vocal stereotypy"}).json()
        for _ in range(100):
            s = self.c.get(f"/api/lavori/{j['lavoro']}").json()
            if s["stato"] != "in corso":
                break
            time.sleep(0.05)
        self.assertIn("Stereotipia vocale", s["risultato"]["tag"])

    def test_report_con_interessi(self):
        self.metti_tag()
        tg.salva_interessi(["Stereotipia vocale"])
        report.REPORT_DIR.mkdir(parents=True)
        (report.REPORT_DIR / "2026-12-12.json").write_text(json.dumps({
            "data": "2026-12-12", "generato": "2026-12-12T20:00:00", "dal": "2026-12-11", "riviste_controllate": 1,
            "errori": [], "articoli": [
                {"doi": "10.1/a", "rivista": "JABA", "title": "Teaching tacts", "abstract": "", "authors": [], "topic_affini": []},
                {"doi": "10.1/b", "rivista": "JABA", "title": "Reducing vocal stereotypy", "abstract": "", "authors": [],
                 "topic_affini": ["Stereotipia vocale"]}]}), encoding="utf-8")
        t = self.c.get("/report/2026-12-12").text
        self.assertIn("★ 1 nei tuoi interessi", t)
        self.assertLess(t.index("Reducing vocal stereotypy"), t.index("Teaching tacts"))   # in cima
        self.assertEqual(tg.argomenti_affini("New data on vocal stereotypy"), ["Stereotipia vocale"])


if __name__ == "__main__":
    unittest.main()
