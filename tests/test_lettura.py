"""Modalità Focus: salvataggio delle sessioni di lettura, conti e pagina dei dati.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_lettura
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import accesso  # noqa: E402
import attivita  # noqa: E402
import impostazioni  # noqa: E402
import lettura  # noqa: E402
import libreria as lib  # noqa: E402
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


def ms(d: datetime) -> int:
    return int(d.timestamp() * 1000)


@unittest.skipIf(TestClient is None, "serve httpx")
class Lettura(unittest.TestCase):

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
        pdf.write_bytes(fai_pdf(["Vocal stereotypy and RIRD"] + ["testo " * 30] * 3))
        c = lib.aggiungi_articolo(pdf, {"title": "Vocal stereotypy and RIRD", "year": 2024, "topic": "Stereotipie"})
        self.uid = lib.leggi_meta(c)["id"]
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def sessione(self, inizio: datetime, minuti=20, pause=(), parole=4000, versione="or", finito=True, sid=None, t=None, **extra):
        i = ms(inizio)
        s = {"id": sid or f"l-{i}-ab12", "uid": self.uid, "versione": versione, "t": t or i + minuti * MIN, "inizio": i,
             "fine": i + minuti * MIN, "stato": "finita",
             "pause": [{"da": i + a * MIN, "a": i + b * MIN, "motivo": "pausa"} for a, b in pause],
             "pagina_inizio": 0, "pagina_max": 3 if finito else 1, "npag": 4, "finito": finito, "parole": parole, "parole_doc": 4000}
        s.update(extra)
        return s

    def test_misure(self):
        s = self.sessione(datetime(2026, 12, 7, 10), minuti=30, pause=[(10, 15), (20, 22)], parole=4600)
        m = lettura.misure(s)
        self.assertEqual(m["interruzioni"], 2)
        self.assertEqual(m["lettura"], 23 * 60)
        self.assertEqual(m["pausa"], 7 * 60)
        self.assertEqual(m["di_fila"], 10 * 60)
        self.assertEqual(m["ppm"], 200)
        # meno di 2 minuti o velocità impossibile: niente parole al minuto
        self.assertIsNone(lettura.misure(self.sessione(datetime(2026, 12, 7, 10), minuti=1))["ppm"])
        self.assertIsNone(lettura.misure(self.sessione(datetime(2026, 12, 7, 10), minuti=2, parole=9000))["ppm"])

    def test_salvataggio_e_vince_il_piu_recente(self):
        s = self.sessione(datetime(2026, 12, 7, 10), stato="lettura", fine=None)
        r = self.c.put("/api/lettura", json=s)
        self.assertEqual(r.status_code, 200, r.text)
        vecchia = dict(s, t=s["t"] - 5000, stato="finita")
        self.c.put("/api/lettura", json=vecchia)
        self.assertEqual(lettura.tutte()[s["id"]]["stato"], "lettura")
        self.c.put("/api/lettura", json=dict(s, t=s["t"] + 1, stato="finita", fine=s["inizio"] + 10 * MIN))
        self.assertEqual(lettura.tutte()[s["id"]]["stato"], "finita")
        # scartata: sparisce
        self.c.put("/api/lettura", json=dict(s, t=s["t"] + 2, stato="scartata"))
        self.assertNotIn(s["id"], lettura.tutte())

    def test_rifiuta_sessioni_sbagliate(self):
        buona = self.sessione(datetime(2026, 12, 7, 10))
        for cattiva in (dict(buona, id="../x"), dict(buona, uid="sconosciuto"), dict(buona, stato="boh"),
                        dict(buona, fine=buona["inizio"] - 1), dict(buona, pause=[{"da": 1, "a": 2}])):
            self.assertEqual(self.c.put("/api/lettura", json=cattiva).status_code, 400, cattiva)
        self.assertEqual(self.c.put("/api/lettura", content=b"non json").status_code, 400)
        self.assertEqual(lettura.tutte(), {})

    def test_riepilogo_settimane_e_velocita(self):
        oggi = date(2026, 12, 12)                                  # sabato
        lun = datetime(2026, 12, 7, 9)
        for i, (giorni, ore, ver) in enumerate([(0, 9, "or"), (2, 21, "it"), (4, 9, "or"), (-7, 9, "or"), (-14, 21, "it")]):
            d = lun + timedelta(days=giorni, hours=ore - 9)
            self.c.put("/api/lettura", json=self.sessione(d, minuti=20, pause=[(5, 7)], parole=3600, versione=ver, sid=f"l-{ms(d)}-x{i}"))
        r = lettura.riepilogo(oggi)
        self.assertEqual(r["n"], 5)
        self.assertEqual(r["questa"]["sessioni"], 3)
        self.assertEqual(r["questa"]["minuti"], 54)               # 3 x 18 minuti di lettura vera
        self.assertEqual(r["di_fila"], 3)
        self.assertEqual(r["ppm"], 200)
        self.assertEqual(r["interruzioni_media"], 1)
        self.assertEqual(r["pausa_media"], 120)
        self.assertEqual(r["ppm_versione"]["it"], 200)
        self.assertEqual({f["nome"] for f in r["fasce"]}, {"mattina", "sera"})

    def test_per_lingua(self):
        oggi = date(2026, 12, 12)
        d0 = datetime(2026, 11, 1, 9)
        # inglese: da 150 a 210 parole al minuto; italiano fisso a 250 (vecchie sessioni senza lingua: vale la versione)
        for i in range(10):
            d = d0 + timedelta(days=i * 3)
            self.c.put("/api/lettura", json=self.sessione(d, minuti=20, parole=(150 + i * 6) * 20, lingua="en", sid=f"l-{ms(d)}-e{i}"))
            d2 = d + timedelta(hours=10)
            self.c.put("/api/lettura", json=self.sessione(d2, minuti=20, parole=250 * 20, versione="it", sid=f"l-{ms(d2)}-i{i}"))
        r = lettura.riepilogo(oggi)
        en, it = r["lingue"]["per"]["en"], r["lingue"]["per"]["it"]
        self.assertEqual((en["n"], it["n"]), (10, 10))
        self.assertEqual(en["k"], 5)
        self.assertEqual(en["inizio"], 162)                     # media di 150..174
        self.assertEqual(en["adesso"], 192)                     # media di 180..204
        self.assertEqual(en["guadagno"], 30)
        self.assertEqual(it["guadagno"], 0)
        self.assertLess(r["lingue"]["confronto"]["rapporto_inizio"], r["lingue"]["confronto"]["rapporto_adesso"])
        self.assertEqual(len(r["grafico"]["serie"]), 2)
        solo = lettura.riepilogo(oggi, lingua="en")
        self.assertEqual(solo["n"], 10)
        self.assertEqual(solo["n_tutte"], 20)
        self.assertEqual([x["lingua"] for x in solo["grafico"]["serie"]], ["en"])
        # pagine
        r = self.c.get("/studio/dati")
        self.assertIn("Inglese e italiano a confronto", r.text)
        self.assertIn("la distanza si sta accorciando", r.text)
        r = self.c.get("/studio/dati?lingua=it")
        self.assertIn("solo le letture in italiano", r.text)
        self.assertNotIn("Inglese e italiano a confronto", r.text)
        self.assertEqual(self.c.get("/studio/dati?lingua=xx").status_code, 200)
        # lingua non valida in una sessione: ignorata
        d = datetime(2026, 12, 1, 9)
        self.c.put("/api/lettura", json=self.sessione(d, lingua="fr", sid=f"l-{ms(d)}-zz"))
        self.assertIsNone(lettura.tutte()[f"l-{ms(d)}-zz"]["lingua"])

    def test_completa_lettura(self):
        self.assertEqual(lettura.intervalli([4, 5, 6, 9]), "pagine 5–7 e 10")
        self.assertEqual(lettura.intervalli([2]), "pagina 3")
        d = datetime(2026, 12, 10, 9)
        # prima lettura: pagine 1-4 di 10, bibliografia dalla 9 (ultima utile = indice 7)
        self.c.put("/api/lettura", json=self.sessione(d, finito=False, pagina_max=3, npag=10, ultima_utile=7, sid=f"l-{ms(d)}-p1"))
        c = self.c.get(f"/api/lettura/copertura/{self.uid}").json()
        self.assertEqual(c["mancanti"], [4, 5, 6, 7])
        self.assertFalse(c["completo"])
        dc = lettura.da_completare()
        self.assertEqual(len(dc), 1)
        self.assertEqual(dc[0]["testo_mancanti"], "pagine 5–8")
        self.assertEqual(dc[0]["perc"], 50)
        r = self.c.get("/studio/dati")
        self.assertIn("Da completare", r.text)
        self.assertIn(f"/studio/{self.uid}?completa=1", r.text)
        self.assertIn("Ti mancano le pagine 5–8", r.text)
        # completamento: legge solo le pagine 5-8 (salta la bibliografia)
        d2 = d + timedelta(days=1)
        self.c.put("/api/lettura", json=self.sessione(d2, finito=True, pagina_inizio=4, pagina_max=7, npag=10, ultima_utile=7,
                                                      pagine_viste=[4, 5, 6, 7], completa=True, sid=f"l-{ms(d2)}-p2"))
        c = self.c.get(f"/api/lettura/copertura/{self.uid}").json()
        self.assertTrue(c["completo"])
        self.assertEqual(lettura.da_completare(), [])
        r = self.c.get("/studio/dati")
        self.assertNotIn("Da completare", r.text)
        self.assertIn("poi completato", r.text)
        # anche senza «finito», le pagine sommate bastano
        self.assertTrue(lettura.copertura(self.uid, [dict(lettura.tutte()[f"l-{ms(d)}-p1"]),
                                                     dict(lettura.tutte()[f"l-{ms(d2)}-p2"], finito=False)])["completo"])
        self.assertEqual(self.c.get("/api/lettura/copertura/sconosciuto").status_code, 404)

    def test_letto_tutto_fino_alla_bibliografia(self):
        import liste
        d = datetime(2026, 12, 10, 9)
        # letto fino a pagina 11 di 13, senza segno «finito»: incompleto finché non si sa dov'è la bibliografia
        s = self.sessione(d, finito=False, pagina_max=10, npag=13, sid=f"l-{ms(d)}-b1")
        self.c.put("/api/lettura", json=s)
        self.assertFalse(liste.letti()[0]["finito"])
        self.c.put("/api/lettura", json=dict(s, ultima_utile=10, t=s["t"] + 1))
        self.assertTrue(liste.letti()[0]["finito"])
        self.assertIn("Letto tutto", self.c.get("/studio?f=letti").text)

    def test_pagine(self):
        r = self.c.get("/studio/dati")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Ancora nessuna lettura misurata", r.text)
        self.c.put("/api/lettura", json=self.sessione(datetime.now() - timedelta(hours=1), parole=4000))
        r = self.c.get("/studio/dati")
        self.assertIn("I tuoi dati di lettura", r.text)
        self.assertIn("Vocal stereotypy and RIRD", r.text)
        self.assertIn("200", r.text)
        r = self.c.get("/studio")
        self.assertIn('href="/studio/dati"', r.text)
        r = self.c.get(f"/studio/{self.uid}")
        self.assertIn('id="f-avvia"', r.text)
        self.assertIn('id="f-velo"', r.text)


if __name__ == "__main__":
    unittest.main()
