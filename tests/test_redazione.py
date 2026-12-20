"""Divulgazione dal 20/12/2026: Nuovo contenuto (dossier -> scaletta -> carosello), calendario, voce di Andrea.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_redazione
"""
from __future__ import annotations

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import motori  # noqa: E402
import voce  # noqa: E402


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Redazione(unittest.TestCase):
    setUp = td.Divulgazione.setUp
    tearDown = td.Divulgazione.tearDown
    aspetta = td.Divulgazione.aspetta

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def fatto(self, r):
        s = self.aspetta(self.ok(r)["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        return s

    def idea(self, pid):
        return dv._trova(bozze.bozze(), pid)

    # ------------------------------------------------------------------ pagine
    def test_pagine(self):
        for url, testo in (("/divulgazione", "Pronti da programmare"), ("/divulgazione/nuovo", "Cosa vuoi dire"),
                           ("/divulgazione/impostazioni", "La tua voce"), ("/divulgazione/bozze", "Nuovo contenuto")):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertIn(testo, r.text, url)
        self.assertEqual(self.c.get("/divulgazione?m=2027-02").status_code, 200)
        self.assertIn("Febbraio 2027", self.c.get("/divulgazione?m=2027-02").text)

    def test_niente_bozze_automatiche(self):
        self.c.post("/api/divulgazione/preferenze", json={"auto": True})
        self.assertIsNone(dv.prepara_se_serve())

    # ------------------------------------------------------------------ nuovo contenuto
    def test_nuovo_post_scaletta_e_carosello(self):
        self.assertEqual(self.c.post("/api/redazione/post", json={}).status_code, 400)
        r = self.ok(self.c.post("/api/redazione/post", json={
            "rubrica": "singolo", "argomento": "Interruzione della risposta", "appunto": "Cosa cambia davvero",
            "indicazioni": "Tono sobrio", "annotazioni": "Un caso dalla pratica", "uids": [self.uid],
            "layout": "margini", "chiusura_scura": True, "n_slide": 5}))
        pid = r["post"]
        p = self.idea(pid)
        self.assertEqual((p["stato"], p["layout"], p["chiusura_scura"], p["n_slide"], p["uids"]),
                         ("idea", "margini", True, 5, [self.uid]))
        # 1. dossier e scaletta
        visti = []
        vero = motori.Simulato.chiedi

        def spia(s, prompt, *a, **k):
            visti.append(prompt)
            return vero(s, prompt, *a, **k)
        motori.Simulato.chiedi = spia
        try:
            self.fatto(self.c.post(f"/api/redazione/{pid}/scaletta"))
        finally:
            motori.Simulato.chiedi = vero
        self.assertIn("FORMATO_JSON_DIVULGA_SCALETTA", visti[-1])
        self.assertIn("Un caso dalla pratica", visti[-1])
        p = self.idea(pid)
        self.assertEqual(len(p["scaletta"]), 4)
        self.assertEqual(p["scaletta_idea"], "Idea di prova")
        self.assertTrue(p["dossier"])
        self.assertEqual(p["da_verificare"], ["Un numero da controllare"])
        # Andrea corregge la scaletta
        nuova = p["scaletta"][:3] + [{"titolo": "Una domanda etica", "punti": "Chi decide?", "fonti": [], "visivo": "bilancia"}]
        self.ok(self.c.post(f"/api/redazione/{pid}/scaletta/salva", json={"scaletta": nuova}))
        self.assertEqual(self.idea(pid)["scaletta"][-1]["titolo"], "Una domanda etica")
        # 2. carosello, nella voce di Andrea
        motori.Simulato.chiedi = spia
        try:
            self.fatto(self.c.post(f"/api/redazione/{pid}/scrivi"))
        finally:
            motori.Simulato.chiedi = vero
        self.assertIn("LA VOCE DI ANDREA", visti[-1])
        self.assertIn("Chi decide?", visti[-1])
        q = self.idea(pid)
        self.assertEqual(q["stato"], "bozza")
        self.assertEqual(q["gancio"], "Cosa cambia davvero?")
        self.assertEqual((q["layout"], q["chiusura_scura"], q["annotazioni"]), ("margini", True, "Un caso dalla pratica"))
        self.assertNotIn("[", "".join(s["testo"] for s in q["slide"]))      # una sola fonte: niente numeri
        self.assertEqual(q["slide"][1].get("visivo"), "calo")                 # il disegno della scaletta resta
        self.assertEqual(self.c.post(f"/api/redazione/{pid}/scrivi").status_code, 400)   # non è più un'idea
        self.assertEqual(self.c.get(f"/divulgazione/post/bozze/{pid}").status_code, 200)

    def test_nuovo_post_scritto_subito(self):
        r = self.ok(self.c.post("/api/redazione/post", json={"argomento": "Rinforzo", "uids": [self.uid], "subito": "scrivi"}))
        self.aspetta(r["lavoro"])
        self.assertEqual(self.idea(r["post"])["stato"], "bozza")

    def test_serie(self):
        self.assertEqual(self.c.post("/api/redazione/serie", json={}).status_code, 400)
        s = self.fatto(self.c.post("/api/redazione/serie", json={
            "nome": "Programmi di rinforzo", "rubrica": "glossario", "episodi": "1. Continuo\n2. Rapporto fisso\n- Intervallo"}))
        se = dv.stato_serie()[0]
        self.assertEqual(se["episodi"], ["Continuo", "Rapporto fisso", "Intervallo"])
        idee = [x for x in bozze.bozze()["post"] if x.get("serie") == se["id"]]
        self.assertEqual(sorted(x["episodio"] for x in idee), [0, 1, 2])
        self.assertTrue(all(x["stato"] == "idea" for x in idee))
        self.assertTrue(s)
        # episodio in più dalla pagina Nuovo contenuto
        r = self.ok(self.c.post("/api/redazione/post", json={"serie": se["id"], "argomento": "Intervallo variabile"}))
        self.assertEqual(self.idea(r["post"])["episodio"], 3)
        self.assertEqual(dv.stato_serie()[0]["episodi"][-1], "Intervallo variabile")
        # senza episodi li propone Claude
        self.fatto(self.c.post("/api/redazione/serie", json={"nome": "Operanti", "rubrica": "glossario"}))
        self.assertEqual(len([x for x in bozze.bozze()["post"] if x.get("argomento") == "Ecoico"]), 1)

    # ------------------------------------------------------------------ calendario
    def pronto(self):
        r = self.ok(self.c.post("/api/redazione/post", json={"argomento": "Rinforzo", "uids": [self.uid], "subito": "scrivi"}))
        self.aspetta(r["lavoro"])
        return r["post"]

    def test_calendario(self):
        pid = self.pronto()
        giorno = date.today() + timedelta(days=3)
        # prima va approvato
        self.assertEqual(self.c.post("/api/calendario/metti", json={"post": pid, "data": giorno.isoformat()}).status_code, 400)
        self.ok(self.c.post(f"/api/divulgazione/bozze/{pid}", json={"stato": "approvato"}))
        self.assertIn(pid, self.c.get("/divulgazione").text)                   # tra i pronti da programmare
        self.assertEqual(self.c.post("/api/calendario/metti", json={"post": pid, "data": "ieri"}).status_code, 400)
        r = self.ok(self.c.post("/api/calendario/metti", json={"post": pid, "data": giorno.isoformat(), "ora": "18:30"}))
        sid = dv.settimana_di(giorno)
        p = dv._trova(dv.leggi(sid), pid)
        self.assertEqual((p["giorno"], p["ora"], r["data"]), (giorno.weekday(), "18:30", giorno.isoformat()))
        self.assertEqual(bozze.bozze()["post"], [])
        m = bozze.calendario_mese(giorno.year, giorno.month)
        celle = [c for c in m["giorni"] if c["data"] == giorno.isoformat()]
        self.assertEqual([x["id"] for x in celle[0]["post"]], [pid])
        self.assertEqual(bozze.prossimi()[0]["id"], pid)
        # sposto di due settimane, cambia la settimana
        dopo = giorno + timedelta(days=14)
        self.ok(self.c.post("/api/calendario/sposta", json={"settimana": sid, "post": pid, "data": dopo.isoformat(), "ora": ""}))
        sid2 = dv.settimana_di(dopo)
        self.assertNotIn(pid, [x["id"] for x in dv.leggi(sid)["post"]])
        p = dv._trova(dv.leggi(sid2), pid)
        self.assertEqual((p["giorno"], p.get("ora")), (dopo.weekday(), None))
        # pubblicato: non si toglie
        self.ok(self.c.post("/api/calendario/pubblicato", json={"settimana": sid2, "post": pid}))
        self.assertEqual(self.c.post("/api/calendario/togli", json={"settimana": sid2, "post": pid}).status_code, 400)
        self.ok(self.c.post("/api/calendario/pubblicato", json={"settimana": sid2, "post": pid, "pubblicato": False}))
        # tolto: torna nelle bozze
        self.ok(self.c.post("/api/calendario/togli", json={"settimana": sid2, "post": pid}))
        self.assertEqual(dv.leggi(sid2)["post"], [])
        self.assertEqual([x["id"] for x in bozze.bozze()["post"]], [pid])

    # ------------------------------------------------------------------ grafica e voce
    def test_layout_e_disegni(self):
        self.assertEqual(dv.layout_di({"layout": "postit"}), "matita")
        self.assertEqual(dv.layout_di({"layout": "scheda"}), "matita")
        self.assertNotIn("postit", dv.LAYOUT)
        self.assertGreaterEqual(len(dv.CATALOGO_VISIVI), 30)
        r = self.ok(self.c.post("/api/divulgazione/visivi", json={"visivi": ["calo", "abc", "inventato"]}))
        self.assertEqual(r["visivi"], ["calo", "abc"])
        self.assertEqual(dv.visivi_attivi(), ["calo", "abc"])

    def test_simboli(self):
        self.assertEqual(len(dv.LAYOUT), 11)
        self.assertGreaterEqual(len(dv.simboli()), 40)
        sl = dv._slide_pulita({"titolo": "T", "testo": "Tre punti:\n:casa:   a casa\n\n:scuola: a scuola", "simbolo": "casa"})
        self.assertEqual((sl["testo"], sl["simbolo"]), ("Tre punti:\n:casa: a casa\n:scuola: a scuola", "casa"))
        self.assertNotIn("simbolo", dv._slide_pulita({"titolo": "T", "testo": "x", "simbolo": "inventato"}))
        pid = self.pronto()
        self.ok(self.c.post(f"/api/divulgazione/bozze/{pid}", json={"simbolo": "chiave", "simbolo_pratica": "idea", "layout": "rivista"}))
        q = self.idea(pid)
        self.assertEqual((q["simbolo"], q["simbolo_pratica"], q["layout"]), ("chiave", "idea", "rivista"))
        self.ok(self.c.post(f"/api/divulgazione/bozze/{pid}", json={"simbolo": ""}))
        self.assertNotIn("simbolo", self.idea(pid))
        self.assertIn("simbolo_pratica", dv.formato_uscita())

    def test_voce(self):
        self.assertIn("quindi", voce.blocco_prompt())
        self.ok(self.c.post("/api/divulgazione/voce", json={"profilo": "Scrivo breve.", "esempi": "Una frase mia.",
                                                             "attiva": True}))
        self.assertIn("Scrivo breve.", voce.blocco_prompt())
        prima = {"gancio": "Il rinforzo funziona sempre!", "slide": [{"titolo": "A", "testo": "Testo uguale."}]}
        dopo = {"gancio": "Il rinforzo, in realtà, dipende dal contesto", "slide": [{"titolo": "A", "testo": "Testo uguale."}]}
        voce.registra_post(prima, dopo)
        self.assertEqual(len(voce.correzioni()), 1)
        self.assertIn("dipende dal contesto", voce.blocco_prompt())
        self.ok(self.c.post("/api/divulgazione/voce/correzione/0/togli"))
        self.assertEqual(voce.correzioni(), [])
        self.ok(self.c.post("/api/divulgazione/voce", json={"attiva": False}))
        self.assertNotIn("LA VOCE DI ANDREA", voce.blocco_prompt())


if __name__ == "__main__":
    unittest.main()
