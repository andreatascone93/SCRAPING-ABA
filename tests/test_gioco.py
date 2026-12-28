"""Il carosello-gioco (28/12/2026): scene, scelta della risposta, soluzione nella slide dopo.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_gioco
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import gioco  # noqa: E402
import motori  # noqa: E402
import schede  # noqa: E402


class Slide(unittest.TestCase):
    def test_scelte_pulite(self):
        s = dv._slide_pulita({"titolo": "Scena 1", "testo": "x", "scelte": [" Fuga ", "", "Attenzione", 7], "giusta": "attenzione"})
        self.assertEqual(s["scelte"], ["Fuga", "Attenzione", "7"])
        self.assertEqual(s["giusta"], 1)
        self.assertNotIn("giusta", dv._slide_pulita({"titolo": "a", "testo": "b", "scelte": "Sì\nNo"}))
        self.assertEqual(dv._slide_pulita({"titolo": "a", "testo": "b", "scelte": "Sì\nNo", "giusta": 0})["giusta"], 0)
        for x in ({"scelte": ["una sola"]}, {"scelte": None, "giusta": 2}, {"giusta": 1}):
            s = dv._slide_pulita({"titolo": "a", "testo": "b", **x})
            self.assertNotIn("scelte", s)
            self.assertNotIn("giusta", s)
        self.assertNotIn("giusta", dv._slide_pulita({"titolo": "a", "testo": "b", "scelte": ["a", "b"], "giusta": 5}))
        self.assertEqual(len(dv._slide_pulita({"titolo": "a", "testo": "b", "scelte": list("abcdefghij")})["scelte"]), dv.MAX_SCELTE)

    def test_impostazioni(self):
        i = gioco.impostazioni({})
        self.assertEqual((i["domanda"], len(i["scelte"]), i["scene"]), ("Quale funzione?", 4, 3))
        i = gioco.impostazioni({"domanda": "Quale operante verbale", "scelte": "Mand\nTact", "scene": 9, "filo": " la stessa  parola "})
        self.assertEqual(i, {"domanda": "Quale operante verbale?", "scelte": ["Mand", "Tact"], "scene": gioco.MAX_SCENE,
                             "filo": "la stessa parola"})
        self.assertEqual(gioco.impostazioni({"tipo": "operante"})["scelte"][0], "Mand")

    def test_scheletro(self):
        s = gioco.scheletro(gioco.impostazioni({"scene": 2}))
        self.assertEqual([x["titolo"] for x in s[:5]], ["Come si gioca", "Scena 1", "Risposta: ", "Scena 2", "Risposta: "])
        self.assertEqual(len(s), 1 + 2 * 2 + 2)
        self.assertIn("? Domanda: quale funzione?", s[1]["testo"])
        self.assertNotIn("giusta", s[1])
        self.assertIn("giusta", s[2])

    def test_monta(self):
        imp = gioco.impostazioni({})
        dati = {"come_si_gioca": "Tre scene.", "scene": [
            {"quando": "lunedì, 9:40", "testo": "Arriva una mail.", "giusta": "fuga", "perche": "Il compito."},
            {"quando": "", "testo": "C'è Marta.", "giusta": "1", "perche": "L'interazione."}],
            "dopo": [{"titolo": "Stessa forma", "testo": "Funzioni diverse."}]}
        s = gioco.monta(dati, imp)
        self.assertEqual([x["titolo"] for x in s], ["Come si gioca", "Scena 1: lunedì, 9:40", "Risposta: fuga", "Scena 2",
                                                    "Risposta: attenzione", "Stessa forma"])
        self.assertTrue(s[1]["testo"].endswith("? Domanda: quale funzione?"))
        self.assertEqual((s[2]["giusta"], s[4]["giusta"]), (1, 0))
        self.assertNotIn("giusta", s[1])                       # la soluzione sta solo nella slide dopo
        self.assertTrue(all(x.get("id") for x in s))
        with self.assertRaises(motori.ErroreMotore):
            gioco.monta({**dati, "scene": [{"testo": "x", "giusta": "boh", "perche": "y"}] * 2}, imp)
        with self.assertRaises(motori.ErroreMotore):
            gioco.monta({**dati, "scene": dati["scene"][:1]}, imp)


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Gioco(unittest.TestCase):
    setUp = td.Divulgazione.setUp
    tearDown = td.Divulgazione.tearDown
    aspetta = td.Divulgazione.aspetta

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def post(self, pid):
        return dv._trova(bozze.bozze(), pid)

    def test_pagina(self):
        r = self.c.get("/divulgazione/nuovo")
        self.assertEqual(r.status_code, 200)
        for testo in ("Un carosello-gioco", "Risposte tra cui scegliere", "Quale operante verbale?"):
            self.assertIn(testo, r.text)

    def test_claude_scrive_il_gioco(self):
        r = self.ok(self.c.post("/api/redazione/post", json={
            "rubrica": "glossario", "argomento": "Funzioni del comportamento", "uids": [self.uid], "subito": "scrivi",
            "gioco": {"domanda": "Quale funzione?", "scelte": "Attenzione\nFuga\nAccesso a tangibili\nRinforzo automatico", "scene": 3}}))
        self.assertEqual(self.aspetta(r["lavoro"])["stato"], "fatto")
        p = self.post(r["post"])
        self.assertEqual(p["stato"], "bozza")
        self.assertTrue(p["carosello_gioco"])
        self.assertEqual(p["gioco"]["scene"], 3)
        self.assertEqual((p["obiettivo"], p["struttura"], p["titolo_chiusura"]), ("Applicare", "Carosello-gioco", "In sintesi"))
        s = p["slide"]
        self.assertEqual(len(s), 1 + 3 * 2 + 2)
        self.assertEqual([x.get("giusta") for x in s[:7]], [None, None, 0, None, 1, None, 2])
        self.assertEqual(s[2]["titolo"], "Risposta: attenzione")
        self.assertTrue(all(x["scelte"] == p["gioco"]["scelte"] for x in s[:7]))
        self.assertNotIn("[1]", s[2]["testo"])                 # una fonte sola: niente numeri
        self.assertEqual(len(p["articoli"]), 1)

    def test_scrivo_io_e_banco(self):
        r = self.ok(self.c.post("/api/redazione/post", json={
            "argomento": "Mand o tact", "subito": "io", "gioco": {"tipo": "operante", "scene": 2}}))
        p = self.post(r["post"])
        self.assertEqual(p["stato"], "bozza")
        self.assertEqual([x["titolo"] for x in p["slide"][:3]], ["Come si gioca", "Scena 1", "Risposta:"])
        self.assertEqual(p["slide"][1]["scelte"], ["Mand", "Tact", "Ecoico", "Intraverbale"])
        # dal banco: si cambia la risposta giusta e si tolgono i riquadri da una scheda; il resto resta
        slide = [dict(x) for x in p["slide"]]
        slide[2].update(titolo="Risposta: tact", testo="Lo controlla lo stimolo non verbale.", giusta=1)
        slide[0].pop("scelte")
        self.ok(self.c.post(f"/api/divulgazione/bozze/{p['id']}", json={"slide": slide}))
        p = self.post(p["id"])
        self.assertEqual(p["slide"][2]["giusta"], 1)
        self.assertNotIn("scelte", p["slide"][0])
        self.assertEqual(p["slide"][3]["scelte"][1], "Tact")
        # una riscrittura della scheda (Claude dal banco) non perde i riquadri
        nuova = schede._scheda(p["slide"][2], {"testo": "Testo riscritto."})
        self.assertEqual((nuova["giusta"], nuova["scelte"][0]), (1, "Mand"))

    def test_spunto_e_struttura(self):
        r = self.ok(self.c.post("/api/redazione/post", json={"argomento": "Programmi di rinforzo", "struttura": "gioco"}))
        p = self.post(r["post"])
        self.assertEqual(p["stato"], "idea")
        self.assertTrue(p["carosello_gioco"])
        self.assertEqual(p["gioco"]["domanda"], "Quale funzione?")
        self.ok(self.c.post(f"/api/redazione/{p['id']}/scrivo-io", json={}))
        self.assertEqual(len(self.post(p["id"])["slide"]), 9)


if __name__ == "__main__":
    unittest.main()
