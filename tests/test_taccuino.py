"""Taccuino dello Studio: note di testo per articolo, taccuini di argomento, ricerca, pagina Taccuino.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_taccuino
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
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
import studio  # noqa: E402
import taccuino as tac  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover
    TestClient = None


def nota(testo="Una nota", pagina=0, t=1000, **altro):
    return {"testo": testo, "pagina": pagina, "tipo": "", "citazione": None, "creata": t, "t": t, **altro}


@unittest.skipIf(TestClient is None, "serve httpx")
class Taccuino(unittest.TestCase):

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
        pdf.write_bytes(fai_pdf(["Teaching multiply controlled tacting", "Method"] + ["testo " * 30] * 4))
        c = lib.aggiungi_articolo(pdf, {"title": "Teaching multiply controlled tacting", "year": 2020, "authors": ["A Rossi"],
                                        "journal": "EJOBA", "topic": "Verbale", "tags": ["Tact", "Comportamento verbale"]})
        self.uid = lib.leggi_meta(c)["id"]
        self.a = lib.articolo(self.uid)
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def metti(self, note, uid=None):
        return self.c.put(f"/api/taccuino/{uid or self.uid}", json={"note": note})

    def test_salva_legge_e_unisce_per_nota(self):
        self.assertEqual(self.metti({"abcd1": nota("prima", 2, 1000), "abcd2": nota("seconda", 3, 1000)}).status_code, 200)
        f = lib.LIBRERIA / self.a["cartella"] / "Studio" / "taccuino.json"
        self.assertTrue(f.exists())
        # una versione più vecchia non sovrascrive, una più nuova sì; l'eliminazione vince
        self.metti({"abcd1": nota("vecchia", 2, 500), "abcd2": {"via": True, "t": 2000}})
        d = self.c.get(f"/api/taccuino/{self.uid}").json()
        self.assertEqual(d["note"]["abcd1"]["testo"], "prima")
        self.assertTrue(d["note"]["abcd2"]["via"])
        self.assertIn("Tact", d["argomenti"])
        self.assertEqual(tac.conta(self.a), 1)

    def test_rifiuta_dati_sbagliati(self):
        self.assertEqual(self.metti({"AB": nota()}).status_code, 400)
        self.assertEqual(self.metti({"abcd1": nota(tipo="boh")}).status_code, 400)
        self.assertEqual(self.metti({"abcd1": nota(pagina=-1)}).status_code, 400)
        self.assertEqual(self.metti({"abcd1": nota("x" * 30000)}).status_code, 400)
        self.assertEqual(self.c.put("/api/taccuino/nessuno", json={"note": {}}).status_code, 404)

    def test_citazione_e_tipo(self):
        self.metti({"cit01": nota("Da mettere nel «Perché»", 3, tipo="idea", citazione={"testo": "the child was asked", "versione": "or"})})
        n = tac.note_articolo(self.uid)[0]
        self.assertEqual(n["citazione"]["testo"], "the child was asked")
        self.assertEqual(n["tipo_nome"], "Idea per un post")

    def test_hashtag_e_argomenti(self):
        self.assertEqual(tac.hashtag("vedi #estinzione e #comportamento_verbale, non mail@x.it#no"), ["estinzione", "comportamento verbale"])
        self.metti({"h0001": nota("Collegare a #estinzione"), "h0002": nota("Niente tag qui", 1)})
        self.assertEqual(len(tac.note_argomento("Estinzione")), 1)
        self.assertEqual(len(tac.note_argomento("tact")), 2)              # i tag dell'articolo valgono per tutte
        self.assertEqual(len(tac.note_argomento("comportamento verbale")), 2)

    def test_taccuino_di_argomento(self):
        r = self.c.post("/api/taccuini", json={"nome": "Operanti verbali"})
        self.assertEqual(r.json()["slug"], "operanti-verbali")
        self.assertEqual(self.c.put("/api/taccuini/operanti-verbali", json={"note": {"ov001": nota("Il mand", None)}}).status_code, 200)
        # niente pagine nei taccuini di argomento
        self.assertEqual(self.c.put("/api/taccuini/operanti-verbali", json={"note": {"ov002": nota("x", 2)}}).status_code, 400)
        self.assertEqual(self.c.put("/api/taccuini/non-esiste", json={"note": {}}).status_code, 404)
        self.assertEqual(self.c.put("/api/taccuini/..%2Fx", json={"note": {}}).status_code, 404)
        self.assertEqual(tac.argomenti()[0]["n"], 1)
        self.assertEqual([n["testo"] for n in tac.note_argomento("operanti verbali")], ["Il mand"])

    def test_ricerca_senza_accenti(self):
        self.metti({"r0001": nota("La cornice è parte fissa"), "r0002": nota("Altro", 1, tipo="dubbio")})
        self.assertEqual(len(tac.cerca("CORNICE e")), 1)
        self.assertEqual(len(tac.cerca(tipo="dubbio")), 1)
        self.assertEqual(len(tac.cerca("multiply")), 2)                   # anche il titolo dell'articolo

    def test_pagine(self):
        self.metti({"p0001": nota("Una nota sul #tact", 3, tipo="pratica")})
        self.c.post("/api/taccuini", json={"nome": "Selezionismo"})
        r = self.c.get("/studio/taccuino")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Una nota sul #tact", r.text)
        self.assertIn("Selezionismo", r.text)
        self.assertIn(f"/studio/{self.uid}?pagina=4", r.text)
        for q in ("?q=nulla", "?argomento=Tact", "?tipo=pratica", f"?articolo={self.uid}", "?t=selezionismo", "?argomento=Nuovo%20tema", "?t=..x"):
            self.assertEqual(self.c.get("/studio/taccuino" + q).status_code, 200, q)
        self.assertIn("Nessuna nota corrisponde", self.c.get("/studio/taccuino?q=nulla").text)
        self.assertIn("Scrivi nel taccuino «Nuovo tema»", self.c.get("/studio/taccuino?argomento=Nuovo%20tema").text)
        lettore = self.c.get(f"/studio/{self.uid}").text
        self.assertIn('id="tac-testo"', lettore)
        self.assertIn("1 nota", self.c.get("/studio").text)


if __name__ == "__main__":
    unittest.main()
