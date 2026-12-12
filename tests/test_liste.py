"""Liste «Letti» e «Da studiare».

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_liste
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import accesso  # noqa: E402
import attivita  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import liste  # noqa: E402
import lettura  # noqa: E402
import motori  # noqa: E402
import studio  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover
    TestClient = None

MIN = 60_000


@unittest.skipIf(TestClient is None, "serve httpx")
class Liste(unittest.TestCase):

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
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False})
        lib.allinea_catalogo()
        pdf = self.radice / "a.pdf"
        pdf.write_bytes(fai_pdf(["Articolo"] + ["testo " * 30] * 3))
        self.uid = {}
        for titolo, topic, tags in (("Vocal stereotypy and RIRD", "Stereotipie", ["RIRD", "autismo"]),
                                    ("Teaching intraverbals", "Linguaggio", ["intraverbali"]),
                                    ("Functional analysis of SIB", "Stereotipie", [])):
            c = lib.aggiungi_articolo(pdf, {"title": titolo, "year": 2024, "topic": topic, "tags": tags})
            self.uid[titolo.split()[0]] = lib.leggi_meta(c)["id"]
        c = lib.aggiungi_articolo(None, {"title": "Senza PDF", "year": 2023, "topic": "Linguaggio"})
        self.uid["Senza"] = lib.leggi_meta(c)["id"]
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def segna(self, chiave, si=True):
        return self.c.post("/api/da-studiare", json={"uid": self.uid[chiave], "si": si})

    def test_da_studiare_segno(self):
        r = self.segna("Vocal")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"uid": self.uid["Vocal"], "da_studiare": True, "n": 1})
        self.segna("Teaching")
        # il segno sta nei metadati: sopravvive a una ricostruzione del catalogo
        lib.ricostruisci_catalogo()
        self.assertEqual(liste.conta_da_studiare(), 2)
        self.assertEqual(self.segna("Vocal", False).json()["n"], 1)
        self.assertNotIn("da_studiare", lib.leggi_meta(lib.LIBRERIA / lib.articolo(self.uid["Vocal"])["cartella"]))

    def test_segue_l_articolo_se_cambia_raccolta(self):
        self.segna("Vocal")
        a = lib.articolo(self.uid["Vocal"])
        lib.aggiorna_articolo(a["cartella"], {"topic": "Linguaggio"})
        self.assertEqual(lib.articolo(self.uid["Vocal"])["topic"], "Linguaggio")
        self.assertTrue(lib.articolo(self.uid["Vocal"])["da_studiare"])

    def test_senza_pdf_non_si_puo(self):
        r = self.segna("Senza")
        self.assertEqual(r.status_code, 400)
        self.assertIn("PDF", r.json()["errore"])
        self.assertEqual(self.c.post("/api/da-studiare", json={"uid": "boh", "si": True}).status_code, 400)

    def sessione(self, chiave, inizio, minuti=20, finito=True, stato="finita", n=0):
        i = int(inizio.timestamp() * 1000)
        return {"id": f"l-{i}-a{n}", "uid": self.uid[chiave], "versione": "or", "t": i + minuti * MIN, "inizio": i,
                "fine": i + minuti * MIN, "stato": stato, "pause": [], "pagina_inizio": 0,
                "pagina_max": 3 if finito else 1, "npag": 4, "finito": finito, "parole": 4000, "parole_doc": 4000}

    def test_letti(self):
        ora = datetime.now().replace(microsecond=0)
        for n, s in enumerate([self.sessione("Vocal", ora - timedelta(days=3), finito=False),
                               self.sessione("Vocal", ora - timedelta(days=1), finito=True),
                               self.sessione("Teaching", ora - timedelta(hours=2), finito=False),
                               self.sessione("Functional", ora - timedelta(hours=1), minuti=0.3),   # per sbaglio
                               self.sessione("Functional", ora - timedelta(minutes=50), stato="lettura")]):
            s["id"] = s["id"][:-1] + str(n)
            self.assertEqual(self.c.put("/api/lettura", json=s).status_code, 200)
        l = liste.letti()
        self.assertEqual([x["uid"] for x in l], [self.uid["Teaching"], self.uid["Vocal"]])
        v = l[1]
        self.assertEqual(v["sessioni"], 2)
        self.assertTrue(v["finito"])
        self.assertEqual(round(v["secondi"]), 40 * 60)
        self.assertEqual(l[0]["fino_a"], 0.5)

    def test_filtri_dello_studio(self):
        self.segna("Vocal")
        self.c.put("/api/lettura", json=self.sessione("Teaching", datetime.now() - timedelta(hours=1)))
        h = self.c.get("/studio").text
        self.assertIn('data-f="studiare"', h)
        self.assertIn('data-f="letti"', h)
        self.assertNotIn("Le mie liste", h)
        self.assertNotIn("st-schede", h)
        self.assertIn('id="n-studiare">1<', h)
        self.assertRegex(h, r'data-f="letti"[^>]*>Letti<span class="n">1<')
        self.assertRegex(h, r'data-uid="%s"[^>]*\n\s*data-studiare="1"' % self.uid["Vocal"])
        self.assertIn("Letto tutto", h)
        for vecchio, nuovo in (("/da-studiare", "/studio?f=studiare"), ("/letti", "/studio?f=letti"),
                               ("/studio/da-studiare", "/studio?f=studiare"), ("/studio/letti", "/studio?f=letti")):
            self.assertEqual(self.c.get(vecchio, follow_redirects=False).headers["location"], nuovo)
        # libreria e scheda articolo: il segnalibro c'è, acceso, solo per chi ha il PDF
        r = self.c.get("/libreria")
        self.assertIn(f'data-studiare="{self.uid["Vocal"]}" aria-pressed="true"', r.text)
        self.assertNotIn(f'data-studiare="{self.uid["Senza"]}"', r.text)
        r = self.c.get(f"/articolo/{self.uid['Teaching']}")
        self.assertIn(f'data-studiare="{self.uid["Teaching"]}" aria-pressed="false"', r.text)

    def test_ricerca_sa_cosa_e_in_libreria(self):
        self.segna("Vocal")
        info = server._in_libreria(lib.articolo(self.uid["Vocal"])["cartella"])
        self.assertEqual(info, {"uid": self.uid["Vocal"], "ha_pdf": True, "da_studiare": True})
        self.assertFalse(server._in_libreria(lib.articolo(self.uid["Senza"])["cartella"])["ha_pdf"])
        self.assertEqual(server._in_libreria("")["uid"], None)


if __name__ == "__main__":
    unittest.main()
