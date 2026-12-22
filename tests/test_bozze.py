"""Divulgazione: bozze senza data, banco del post, ritagli e cestino (motore simulato, niente rete).

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_bozze
"""
from __future__ import annotations

import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (riuso il suo setUp: libreria, report e motore simulato)

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import impostazioni  # noqa: E402
import motori  # noqa: E402


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Bozze(unittest.TestCase):
    setUp = td.Divulgazione.setUp
    tearDown = td.Divulgazione.tearDown
    aspetta = td.Divulgazione.aspetta
    prepara = td.Divulgazione.prepara

    def fatto(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        s = self.aspetta(r.json()["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        return s

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    # ------------------------------------------------------------------ spostare
    def test_dalla_settimana_alle_bozze_e_ritorno(self):
        s = self.prepara()
        sid, p = s["id"], s["post"][0]
        self.assertEqual((p["slot"], p["numero"]), (0, 1))
        r = self.ok(self.c.post("/api/bozze/sposta", json={"settimana": sid, "post": p["id"]}))
        b = dv.leggi(dv.BOZZE)
        q = b["post"][0]
        self.assertEqual((q["id"], q["gancio"], q["da_settimana"]), (p["id"], p["gancio"], sid))
        self.assertNotIn("slot", q)
        self.assertNotIn("numero", q)                             # il N° lo prende quando lo programmi
        w = dv.leggi(sid)
        self.assertIsNone(r["posto"])                              # dal 20/12 niente riquadro vuoto al suo posto
        self.assertNotIn(p["id"], [x["id"] for x in w["post"]])
        # l'articolo nelle bozze non torna tra i candidati delle settimane
        self.assertIn(p["articolo"]["doi"] or p["articolo"]["uid"], dv._gia_usati())
        # pagine
        html = self.c.get("/divulgazione/bozze").text
        self.assertIn(p["gancio"], html)
        self.assertIn("carosello.js", html)
        self.assertIn("Dalla settimana", html)
        self.assertIn('dv-conta">1<', self.c.get(f"/divulgazione?s={sid}").text)
        self.assertEqual(self.c.get(f"/divulgazione/post/bozze/{p['id']}").status_code, 200)
        # torno al suo posto: riprende il riquadro e il numero
        self.ok(self.c.post("/api/bozze/programma", json={"post": p["id"], "settimana": sid, "giorno": "0"}))
        w = dv.leggi(sid)
        q = dv._trova(w, p["id"])
        self.assertEqual((q["giorno"], q["numero"]), (0, 1))
        self.assertNotIn("da_settimana", q)
        self.assertEqual(dv.leggi(dv.BOZZE)["post"], [])
        # i pubblicati non si spostano
        altro = next(x for x in w["post"] if x["id"] != p["id"])
        self.c.post(f"/api/divulgazione/{sid}/{altro['id']}", json={"stato": "pubblicato"})
        self.assertEqual(self.c.post("/api/bozze/sposta", json={"settimana": sid, "post": altro["id"]}).status_code, 400)

    def test_programma_al_posto_di_un_post_scritto_e_in_piu(self):
        s = self.prepara()
        sid = s["id"]
        a, b = s["post"][0], s["post"][1]
        self.ok(self.c.post("/api/bozze/sposta", json={"settimana": sid, "post": a["id"]}))
        # al posto di un post già scritto: quello va nelle bozze
        r = self.ok(self.c.post("/api/bozze/programma", json={"post": a["id"], "settimana": sid, "al_posto_di": b["id"]}))
        self.assertEqual(r["messo_da_parte"], b["id"])
        w = dv.leggi(sid)
        self.assertEqual(dv._trova(w, a["id"])["slot"], b["slot"])
        self.assertNotIn(b["id"], [x["id"] for x in w["post"]])
        self.assertEqual([x["id"] for x in dv.leggi(dv.BOZZE)["post"]], [b["id"]])
        # in più, fuori piano, il giovedì della settimana prossima
        prossima = dv.settimana_di(date.today() + timedelta(weeks=1))
        self.ok(self.c.post("/api/bozze/programma", json={"post": b["id"], "settimana": prossima, "giorno": "3"}))
        w2 = dv.leggi(prossima)
        self.assertEqual((w2["post"][0]["id"], w2["post"][0]["slot"], w2["post"][0]["giorno"]), (b["id"], None, 3))
        self.assertEqual(self.c.post("/api/bozze/programma", json={"post": "nessuno", "settimana": sid}).status_code, 400)

    def test_programma_in_una_settimana_non_preparata(self):
        b = self.ok(self.c.post("/api/bozze/idea", json={"appunto": "L'estinzione non è ignorare", "rubrica": "mito",
                                                          "argomento": "estinzione"}))
        sett = self.ok(self.c.get("/api/bozze/settimane"))["settimane"]
        self.assertEqual(len(sett), bozze.SETTIMANE_PROGRAMMA)
        prossima = sett[1]
        self.assertFalse(prossima["preparata"])
        self.assertEqual([x["slot"] for x in prossima["posti"]], [0, 1, 2])        # il piano fisso
        self.ok(self.c.post("/api/bozze/programma", json={"post": b["post"], "settimana": prossima["id"], "slot": 1}))
        w = dv.leggi(prossima["id"])
        self.assertEqual(len(w["post"]), 3)                        # la settimana si è preparata da sola (senza Claude)
        q = w["post"][1]
        self.assertEqual((q["id"], q["stato"], q["slot"], q["rubrica"], q["appunto"]),
                         (b["post"], "da_scrivere", 1, "mito", "L'estinzione non è ignorare"))
        # e si scrive come gli altri riquadri: l'idea di Andrea arriva a Claude
        visti = []
        vero = motori.Simulato.chiedi

        def spia(self_, prompt, **kw):
            visti.append(prompt)
            return vero(self_, prompt, **kw)
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            self.fatto(self.c.post(f"/api/divulgazione/{prossima['id']}/{b['post']}/scrivi", json={}))
        self.assertIn("L'idea di Andrea per questo post: L'estinzione non è ignorare", visti[-1])
        q = dv._trova(dv.leggi(prossima["id"]), b["post"])
        self.assertEqual((q["stato"], q["slot"], q["appunto"], q["numero"]), ("bozza", 1, "L'estinzione non è ignorare", 1))

    def test_variante_cestino_e_ripristino(self):
        s = self.prepara()
        sid, p = s["id"], s["post"][0]
        r = self.ok(self.c.post("/api/bozze/variante", json={"settimana": sid, "post": p["id"]}))
        v = dv._trova(dv.leggi(dv.BOZZE), r["post"])
        self.assertNotEqual(v["id"], p["id"])
        self.assertEqual((v["gancio"], v["stato"], v["variante_di"]["pid"]), (p["gancio"], "bozza", p["id"]))
        self.assertEqual(len(dv.leggi(sid)["post"]), 3)                 # l'originale resta
        # nel cestino e di nuovo nelle bozze
        self.ok(self.c.post(f"/api/divulgazione/bozze/{v['id']}/togli"))
        self.assertEqual(dv.leggi(dv.BOZZE)["post"], [])
        c = dv.leggi(dv.CESTINO)["post"]
        self.assertEqual((c[0]["id"], c[0]["cestinato_da"]), (v["id"], "bozze"))
        self.assertIn("Cestino · 1", self.c.get("/divulgazione/bozze").text)
        # dal cestino non si modifica
        self.assertEqual(self.c.post(f"/api/divulgazione/cestino/{v['id']}", json={"gancio": "x"}).status_code, 400)
        self.ok(self.c.post("/api/bozze/ripristina", json={"post": v["id"]}))
        self.assertEqual(dv.leggi(dv.BOZZE)["post"][0]["gancio"], p["gancio"])
        self.assertEqual(dv.leggi(dv.CESTINO)["post"], [])
        # anche «Togli» nella settimana passa dal cestino; i riquadri vuoti no
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{p['id']}/togli"))
        self.assertEqual(dv.leggi(dv.CESTINO)["post"][0]["id"], p["id"])
        # dopo 30 giorni sparisce da solo
        c = dv.leggi(dv.CESTINO)
        c["post"][0]["cestinato_il"] = (date.today() - timedelta(days=31)).isoformat() + "T10:00:00"
        dv._scrivi(c)
        self.assertEqual(bozze.svuota_cestino_vecchio(), 1)

    # ------------------------------------------------------------------ idee
    def test_idea_con_articolo_scritta_nelle_bozze(self):
        self.assertEqual(self.c.post("/api/bozze/idea", json={"appunto": "  "}).status_code, 400)
        r = self.ok(self.c.post("/api/bozze/idea", json={"appunto": "Perché RIRD funziona", "uids": [self.uid, "nessuno"],
                                                          "indicazioni": "un esempio a scuola"}))
        p = dv._trova(dv.leggi(dv.BOZZE), r["post"])
        self.assertEqual((p["stato"], p["uids"], p["rubrica"]), ("idea", [self.uid], "singolo"))
        html = self.c.get(f"/divulgazione/post/bozze/{p['id']}").text
        self.assertIn("Ancora da scrivere", html)
        self.assertIn("Vocal stereotypy and RIRD", html)
        # una settimana vuota offre le bozze
        self.c.post("/api/divulgazione/imposta", json={})
        self.assertIn("Oppure metti qui una delle tue bozze", self.c.get("/divulgazione/settimana").text)
        self.fatto(self.c.post(f"/api/divulgazione/bozze/{p['id']}/scrivi", json={}))
        q = dv._trova(dv.leggi(dv.BOZZE), p["id"])
        self.assertEqual((q["stato"], q["articolo"]["uid"], q["appunto"], q["indicazioni"]),
                         ("bozza", self.uid, "Perché RIRD funziona", "un esempio a scuola"))
        self.assertNotIn("numero", q)
        self.assertEqual(q["basato_su"], "testo completo")
        # senza articolo, un post su un articolo singolo nelle bozze non si scrive
        r = self.ok(self.c.post("/api/bozze/idea", json={"appunto": "Un'idea", "rubrica": "singolo"}))
        st = self.aspetta(self.c.post(f"/api/divulgazione/bozze/{r['post']}/scrivi", json={}).json()["lavoro"])
        self.assertEqual(st["stato"], "errore")

    # ------------------------------------------------------------------ banco del post
    def test_slide_bloccate_versioni_e_una_slide_sola(self):
        s = self.prepara()
        sid, p = s["id"], s["post"][0]
        slide = p["slide"]
        slide[1]["bloccata"] = True
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{p['id']}", json={"slide": slide}))
        q = dv._trova(dv.leggi(sid), p["id"])
        self.assertTrue(q["slide"][1]["bloccata"])
        self.assertEqual(q["versioni"][-1]["tipo"], "mano")                 # com'era prima delle correzioni
        # una seconda correzione subito dopo non crea un'altra versione
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{p['id']}", json={"gancio": "Un altro gancio"}))
        self.assertEqual(len(dv._trova(dv.leggi(sid), p["id"])["versioni"]), 1)
        # «Chiedi una modifica»: la slide bloccata resta identica e al suo posto
        visti = []
        vero = motori.Simulato.chiedi

        def spia(self_, prompt, **kw):
            visti.append(prompt)
            return vero(self_, prompt, **kw)
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            self.fatto(self.c.post(f"/api/divulgazione/{sid}/{p['id']}/modifica", json={"richiesta": "Più breve"}))
        self.assertIn("bloccata", visti[-1])
        q = dv._trova(dv.leggi(sid), p["id"])
        self.assertEqual(q["gancio"], "Gancio modificato")
        self.assertEqual({k: v for k, v in q["slide"][1].items() if k != "id"}, slide[1])   # dal 22/12 ogni scheda ha un id
        self.assertEqual(q["versioni"][-1]["testo"]["gancio"], "Un altro gancio")
        # riscrivo da capo: la bloccata resta, le versioni restano
        self.fatto(self.c.post(f"/api/divulgazione/{sid}/{p['id']}/rifai", json={}))
        q = dv._trova(dv.leggi(sid), p["id"])
        self.assertEqual({k: v for k, v in q["slide"][1].items() if k != "id"}, slide[1])
        self.assertEqual((q["slot"], q["numero"]), (p["slot"], p["numero"]))
        self.assertEqual(q["versioni"][-1]["testo"]["gancio"], "Gancio modificato")
        # una slide bloccata non si riscrive da sola; una libera sì, e i rimandi inventati spariscono
        r = self.c.post(f"/api/banco/{sid}/{p['id']}/slide/1/riscrivi", json={})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "errore")
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            self.fatto(self.c.post(f"/api/banco/{sid}/{p['id']}/slide/0/riscrivi", json={"richiesta": "più concreta"}))
        self.assertIn("FORMATO_JSON_DIVULGA_SLIDE", visti[-1])
        self.assertIn("più concreta", visti[-1])
        self.assertIn("FONTE DEL POST", visti[-1])                     # le fonti, per non inventare
        self.assertIn("response interruption reduced vocal stereotypy", visti[-1])   # senza abstract: il testo
        q = dv._trova(dv.leggi(sid), p["id"])
        self.assertEqual(q["slide"][0], {"titolo": "Slide riscritta", "testo": "Testo riscritto più chiaro e."})
        self.assertEqual(q["revisioni"][-1]["richiesta"], "Slide 2: più concreta")
        # torno alla versione di prima della riscrittura della slide
        k = len(q["versioni"]) - 1
        self.ok(self.c.post(f"/api/banco/{sid}/{p['id']}/versione/{k}"))
        q = dv._trova(dv.leggi(sid), p["id"])
        self.assertNotEqual(q["slide"][0]["titolo"], "Slide riscritta")
        self.assertEqual(q["versioni"][-1]["motivo"], "Prima di tornare a una versione precedente")
        self.assertEqual(self.c.post(f"/api/banco/{sid}/{p['id']}/versione/99").status_code, 400)
        html = self.c.get(f"/divulgazione/post/{sid}/{p['id']}").text
        self.assertIn("Versioni", html)
        self.assertIn("banco.js", html)
        self.assertIn("Togli dal calendario", html)

    def test_ritagli(self):
        s = self.prepara()
        sid, a, b = s["id"], s["post"][0], s["post"][1]
        r = self.ok(self.c.post("/api/bozze/ritaglio", json={"settimana": sid, "post": a["id"], "slide": 2}))
        self.assertEqual((r["tipo"], r["slide"]["titolo"], r["da"]["pid"]), ("slide", a["slide"][2]["titolo"], a["id"]))
        t = self.ok(self.c.post("/api/bozze/ritaglio", json={"settimana": sid, "post": a["id"], "testo": "  Una frase buona. "}))
        self.assertEqual(t["testo"], "Una frase buona.")
        self.assertEqual(self.c.post("/api/bozze/ritaglio", json={"settimana": sid, "post": a["id"], "testo": ""}).status_code, 400)
        self.assertEqual([x["id"] for x in bozze.ritagli()], [t["id"], r["id"]])
        self.assertIn("Una frase buona.", self.c.get("/divulgazione/bozze").text)
        # nel post b, dopo la prima slide
        n = len(b["slide"])
        self.ok(self.c.post(f"/api/banco/{sid}/{b['id']}/ritaglio/{r['id']}", json={"dopo": 0}))
        q = dv._trova(dv.leggi(sid), b["id"])
        self.assertEqual((len(q["slide"]), q["slide"][1]["titolo"]), (n + 1, a["slide"][2]["titolo"]))
        self.assertEqual(q["versioni"][-1]["motivo"], "Prima di inserire un ritaglio")
        self.ok(self.c.post(f"/api/bozze/ritaglio/{r['id']}/togli"))
        self.assertEqual([x["id"] for x in bozze.ritagli()], [t["id"]])

    # ------------------------------------------------------------------ serie e post importati
    def test_episodio_nelle_bozze_resta_preso(self):
        se = self.ok(self.c.post("/api/divulgazione/serie", json={"nome": "Operanti verbali", "rubrica": "glossario",
                                                                   "episodi": ["Mand", "Tatto", "Ecoico"]}))
        self.c.post("/api/divulgazione/preferenze", json={"piano": [{"giorno": 0, "tipo": "serie", "serie": se["id"]}]})
        self.c.post("/api/divulgazione/imposta", json={})
        s = dv.leggi(dv.settimana_di())
        lun = s["post"][0]
        self.fatto(self.c.post(f"/api/divulgazione/{s['id']}/{lun['id']}/scrivi", json={}))
        self.ok(self.c.post("/api/bozze/sposta", json={"settimana": s["id"], "post": lun["id"]}))
        q = dv.leggi(dv.BOZZE)["post"][0]
        self.assertEqual((q["serie"], q["episodio"], q["numero"]), (se["id"], 0, 1))     # la serie tiene il suo N°
        self.assertEqual(dv.leggi(s["id"])["post"], [])          # dal 20/12 nessun riquadro vuoto al suo posto
        self.assertEqual(dv.stato_serie()[0]["stati"][:1], ["nelle bozze"])

    def test_post_importati_passano_nelle_bozze_una_volta(self):
        sid = dv.settimana_di()
        self.c.post("/api/divulgazione/imposta", json={})
        importato = {"id": "imp00001", "importato": "operanti-verbali-1", "tipo": "gruppo", "stato": "bozza", "colore": "lilla",
                     "rubrica": "glossario", "layout": "quaderno", "numero": 1, "gruppo": {"tipo": "rubrica", "valore": "Mand"},
                     "articoli": [], "articolo": {"fonte": "gruppo", "titolo": "Mand", "autori": []}, "gancio": "Il mand",
                     "sottotitolo": "", "slide": [{"titolo": "Cos'è", "testo": "Una richiesta."}], "in_pratica": "",
                     "didascalia": "", "hashtag": []}
        s = dv.leggi(sid)
        s["post"].append(importato)
        dv._scrivi(s)
        self.assertIn("Il mand", self.c.get("/divulgazione/bozze").text)
        self.assertEqual(len(dv.leggi(sid)["post"]), 3)
        q = dv.leggi(dv.BOZZE)["post"][0]
        self.assertEqual((q["id"], q["numero"], q["da_settimana"]), ("imp00001", 1, sid))
        backup = dv.cartella() / "backup" / f"{sid}-prima-delle-bozze.json"
        self.assertEqual(len(json.loads(backup.read_text())["post"]), 4)
        self.assertTrue(impostazioni.leggi()["divulgazione_bozze_migrate"])
        # una volta sola: se lo riprogrammo fuori piano non torna nelle bozze
        self.ok(self.c.post("/api/bozze/programma", json={"post": "imp00001", "settimana": sid}))
        self.c.get("/divulgazione/bozze")
        self.assertEqual(dv.leggi(dv.BOZZE)["post"], [])
        self.assertEqual(dv._trova(dv.leggi(sid), "imp00001")["numero"], 1)


if __name__ == "__main__":
    unittest.main()
