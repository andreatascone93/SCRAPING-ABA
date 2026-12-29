"""Divulgazione: tre caroselli a settimana per Instagram (motore simulato, niente rete).

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_divulgazione
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import accesso  # noqa: E402
import attivita  # noqa: E402
import divulgazione as dv  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import liste  # noqa: E402
import motori  # noqa: E402
import report  # noqa: E402
import studio  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover
    TestClient = None

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@unittest.skipIf(TestClient is None, "serve httpx")
class Divulgazione(unittest.TestCase):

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
            mock.patch.dict(os.environ, {"ABA_SIMULATO_ATTESA": "0"}),
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False, "divulgazione_profilo": "aba.semplice"})
        lib.allinea_catalogo()
        pdf = self.radice / "a.pdf"
        pdf.write_bytes(fai_pdf(["Vocal stereotypy"] + ["response interruption reduced vocal stereotypy " * 6] * 3))
        c = lib.aggiungi_articolo(pdf, {"title": "Vocal stereotypy and RIRD", "year": 2024, "journal": "JABA",
                                        "authors": ["Anna Rossi", "Bea Verdi"], "doi": "10.1/letto"})
        self.uid = lib.leggi_meta(c)["id"]
        self.letti = mock.patch.object(liste, "letti", lambda: [{**lib.articolo(self.uid), "finito": True}])
        self.letti.start()
        # report di ieri con tre novità (una senza abstract: non si usa)
        (self.radice / "Report").mkdir()
        ieri = (date.today() - timedelta(days=1)).isoformat()
        art = [{"doi": f"10.2/n{i}", "title": f"Novità {i}", "authors": [{"given": "C", "family": f"Autore{i}"}],
                "year": 2026, "rivista": "Behavior Analysis in Practice", "abstract": f"Abstract della novità {i}.",
                "interessi": i == 2} for i in range(3)]
        art.append({"doi": "10.2/vuoto", "title": "Senza abstract", "authors": [], "year": 2026, "rivista": "JABA", "abstract": ""})
        (self.radice / "Report" / f"{ieri}.json").write_text(json.dumps({"data": ieri, "articoli": art}), encoding="utf-8")
        self.c = TestClient(server.app)

    def tearDown(self):
        self.letti.stop()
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

    def prepara(self):
        r = self.c.post("/api/divulgazione/prepara", json={})
        s = self.aspetta(r.json()["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        return dv.leggi(dv.settimana_di())

    def test_candidati(self):
        c = dv.candidati()
        self.assertEqual(c[0]["fonte"], "letto")
        self.assertEqual(c[1]["doi"], "10.2/n2")           # nei miei interessi: prima delle altre novità
        self.assertNotIn("10.2/vuoto", [x["doi"] for x in c])
        self.assertEqual(len(c), 4)

    def test_prepara_e_pagina(self):
        s = self.prepara()
        self.assertEqual(len(s["post"]), 3)
        p = s["post"][0]
        self.assertEqual(p["stato"], "bozza")
        self.assertTrue(p["gancio"] and len(p["slide"]) == 5 and p["didascalia"])
        self.assertEqual([x.get("visivo") for x in p["slide"]], [None, None, "calo", None, None])  # quelli sconosciuti no
        self.assertEqual(p["hashtag"], ["ABA", "autismo", "behavioranalysis"])     # senza # e senza doppioni
        self.assertEqual(len({x["colore"] for x in s["post"]}), 3)
        self.assertIn("letto", [x["articolo"]["fonte"] for x in s["post"]])
        self.assertEqual(len(s["candidati"]), 1)
        html = self.c.get("/divulgazione/settimana").text
        self.assertIn("Divulgazione", html)
        self.assertIn("Letto da te", html)
        self.assertIn("divulgazione.js", html)
        self.assertIn('"profilo": "aba.semplice"', html)
        # nel registro dell'agente
        self.assertTrue(any(v["tipo"] == "divulgazione" and v["stato"] == "fatto" for v in attivita.elenco(n=10)))

    def test_testo_completo_per_gli_articoli_letti(self):
        s = self.prepara()
        letto = next(x for x in s["post"] if x["articolo"]["fonte"] == "letto")
        nov = next(x for x in s["post"] if x["articolo"]["fonte"] == "novita")
        self.assertEqual(letto["basato_su"], "testo completo")
        self.assertEqual(nov["basato_su"], "solo abstract")

    def test_modifica_e_stato(self):
        s = self.prepara()
        pid = s["post"][0]["id"]
        r = self.c.post(f"/api/divulgazione/{s['id']}/{pid}", json={
            "gancio": "  Nuovo   titolo ", "hashtag": "#uno, due #tre", "colore": "rosa",
            "slide": [{"titolo": "A", "testo": "B", "visivo": "vero"}, {"titolo": "", "testo": ""}], "layout": "scheda"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("#uno #due #tre", r.json()["da_copiare"])
        self.assertIn("Fonte:", r.json()["da_copiare"])
        p = dv.leggi(s["id"])["post"][0]
        self.assertEqual((p["gancio"], p["colore"], len(p["slide"])), ("Nuovo titolo", "rosa", 1))
        self.assertEqual((p["slide"][0]["visivo"], p["layout"]), ("vero", "matita"))   # «scheda» (poi «postit») è diventata «matita»
        r = self.c.post(f"/api/divulgazione/{s['id']}/{pid}", json={"stato": "approvato"})
        self.assertEqual(r.json()["stato"], "approvato")
        self.assertEqual(self.c.post(f"/api/divulgazione/{s['id']}/{pid}", json={"stato": "boh"}).status_code, 400)
        self.assertEqual(self.c.post(f"/api/divulgazione/{s['id']}/{pid}", json={"slide": []}).status_code, 400)
        # rifare la settimana tiene i post approvati
        r = self.c.post("/api/divulgazione/prepara", json={})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        dopo = dv.leggi(s["id"])["post"]
        self.assertEqual(dopo[0]["id"], pid)
        self.assertEqual(dopo[0]["gancio"], "Nuovo titolo")

    def test_titolo_chiusura_e_slide_lunghe(self):
        s = self.prepara()
        pid = s["post"][0]["id"]
        url = f"/api/divulgazione/{s['id']}/{pid}"
        self.assertEqual(self.c.post(url, json={"titolo_chiusura": "In sintesi"}).status_code, 200)
        self.assertEqual(dv.titolo_chiusura(dv.leggi(s["id"])["post"][0]), "In sintesi")
        self.c.post(url, json={"titolo_chiusura": "Boh"})          # un valore sconosciuto torna a «In pratica»
        p = dv.leggi(s["id"])["post"][0]
        self.assertNotIn("titolo_chiusura", p)
        self.assertEqual(dv.titolo_chiusura(p), "In pratica")
        dieci = [{"titolo": f"T{i}", "testo": f"Testo {i}"} for i in range(10)]
        self.c.post(url, json={"slide": dieci})                      # più di 8 slide non vengono tagliate
        self.assertEqual(len(dv.leggi(s["id"])["post"][0]["slide"]), 10)

    def test_cambia_articolo_rifai_e_togli(self):
        s = self.prepara()
        pid = s["post"][1]["id"]
        vecchio = s["post"][1]["articolo"]["titolo"]
        nuovo = s["candidati"][0]["titolo"]
        r = self.c.post(f"/api/divulgazione/{s['id']}/{pid}/rifai", json={"candidato": 0})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        s2 = dv.leggi(s["id"])
        self.assertEqual(s2["post"][1]["id"], pid)
        self.assertEqual(s2["post"][1]["articolo"]["titolo"], nuovo)
        self.assertEqual(s2["candidati"][0]["titolo"], vecchio)        # torna tra quelli da scegliere
        r = self.c.post(f"/api/divulgazione/{s['id']}/{pid}/rifai", json={})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        self.assertEqual(dv.leggi(s["id"])["post"][1]["articolo"]["titolo"], nuovo)
        self.assertEqual(self.c.post(f"/api/divulgazione/{s['id']}/{pid}/togli").status_code, 200)
        self.assertEqual(len(dv.leggi(s["id"])["post"]), 2)
        self.assertEqual(self.c.post(f"/api/divulgazione/{s['id']}/nessuno/rifai", json={}).status_code, 400)

    def test_immagini_sul_mac(self):
        s = self.prepara()
        pid = s["post"][0]["id"]
        files = [("slide", (f"slide-{i}.png", PNG, "image/png")) for i in range(3)]
        r = self.c.post(f"/api/divulgazione/{s['id']}/{pid}/immagini", files=files)
        self.assertEqual(r.status_code, 200, r.text)
        dest = Path(r.json()["cartella"])
        self.assertEqual(dest.parent, self.radice / "Divulgazione" / s["id"])
        self.assertEqual(sorted(x.name for x in dest.iterdir()),
                         ["didascalia.txt", "slide-01.png", "slide-02.png", "slide-03.png"])
        r = self.c.post(f"/api/divulgazione/{s['id']}/{pid}/immagini", files=[("slide", ("x.png", b"GIF89a", "image/png"))])
        self.assertEqual(r.status_code, 400)

    def test_settimana_automatica_col_report(self):
        self.assertFalse(dv.preferenze()["auto"])         # spenta finché Andrea non la accende
        self.assertIsNone(dv.prepara_se_serve())
        impostazioni.salva({"divulgazione_auto": True})   # la vecchia impostazione non la riaccende
        self.assertIsNone(dv.prepara_se_serve())
        self.c.post("/api/divulgazione/preferenze", json={"auto": True})
        self.assertIsNone(dv.prepara_se_serve())          # dal 20/12 niente più bozze automatiche

    def test_opus_per_la_divulgazione(self):
        visti = []
        vero = motori.Simulato.chiedi

        def spia(self_, prompt, **kw):
            visti.append((kw.get("modello"), kw.get("sforzo"), prompt))
            return vero(self_, prompt, **kw)
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            self.prepara()
        self.assertTrue(visti)
        self.assertTrue(all(m == "opus" for m, _, _ in visti))
        scrittura = [p for _, sf, p in visti if "FORMATO_JSON_DIVULGA_POST" in p]
        self.assertTrue(scrittura and all("COME COSTRUIRE IL CAROSELLO" in p and "REGISTRO" in p for p in scrittura))

    def test_settimana_a_mano(self):
        r = self.c.post("/api/divulgazione/imposta", json={})
        self.assertEqual(r.json()["post"], 3)
        s = dv.leggi(dv.settimana_di())
        self.assertEqual([p["stato"] for p in s["post"]], ["da_scrivere"] * 3)
        self.assertFalse(any(v["tipo"] == "divulgazione" for v in attivita.elenco(n=10)))   # Claude non lavora
        self.assertEqual(len(s["candidati"]), 4)
        html = self.c.get("/divulgazione/settimana").text
        self.assertIn("Scrivi questo post", html)
        self.assertIn("Scrivi tutti i post vuoti (3)", html)
        self.assertEqual(self.c.post("/api/divulgazione/imposta", json={}).status_code, 400)   # già tutti lì
        # il primo (lunedì, articolo singolo): scelgo io l'articolo e scrivo un'indicazione
        lun = s["post"][0]
        k = next(i for i, c in enumerate(s["candidati"]) if c["doi"] == "10.2/n1")
        visti = []
        vero = motori.Simulato.chiedi

        def spia(self_, prompt, **kw):
            visti.append(prompt)
            return vero(self_, prompt, **kw)
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            r = self.c.post(f"/api/divulgazione/{s['id']}/{lun['id']}/scrivi",
                            json={"candidato": str(k), "indicazioni": "Concentrati sull'assenso"})
            self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        self.assertIn("INDICAZIONI DI ANDREA PER QUESTO POST", visti[-1])
        self.assertIn("Concentrati sull'assenso", visti[-1])
        s = dv.leggi(s["id"])
        p = s["post"][0]
        self.assertEqual((p["id"], p["stato"], p["articolo"]["doi"], p["slot"], p["perche"]),
                         (lun["id"], "bozza", "10.2/n1", 0, "Scelto da te"))
        self.assertEqual(p["numero"], 1)
        self.assertNotIn("10.2/n1", [c["doi"] for c in s["candidati"]])
        # già scritto: non si riscrive da qui
        r = self.c.post(f"/api/divulgazione/{s['id']}/{lun['id']}/scrivi", json={})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "errore")
        # «Scrivi tutti i post vuoti»: gli altri due, la bozza resta com'è
        r = self.c.post("/api/divulgazione/prepara", json={"solo_da_scrivere": True})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        s = dv.leggi(s["id"])
        self.assertEqual([x["stato"] for x in s["post"]], ["bozza"] * 3)
        self.assertEqual(s["post"][0]["creato"], p["creato"])

    def test_slide_del_master(self):
        import zipfile
        import master
        self.assertEqual(master.stato()["slide"], 0)
        self.assertEqual(master.blocco_prompt("stereotipia vocale"), "")
        master.cartella().mkdir(parents=True)
        a = '<p:sld xmlns:p="x" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>{}</a:t></a:r></a:p></p:sld>'
        with zipfile.ZipFile(master.cartella() / "Lezione 3.pptx", "w") as z:
            z.writestr("ppt/slides/slide1.xml", a.format("Rinforzo automatico: il comportamento produce da sé la sua conseguenza rinforzante"))
            z.writestr("ppt/slides/slide2.xml", a.format("Estinzione: si interrompe il rinforzo che manteneva il comportamento"))
            z.writestr("ppt/slides/slide10.xml", a.format("Stereotipia vocale e rinforzo automatico: perché l'estinzione sociale non basta"))
        (master.cartella() / "rotto.pdf").write_bytes(b"non un pdf")
        st = master.stato()
        self.assertEqual((st["file"], st["slide"]), (2, 3))
        self.assertEqual(st["errori"], ["rotto.pdf: " + st["errori"][0].split(": ")[1]])
        scelte = master.pertinenti("Response interruption for vocal stereotypy: stereotipia vocale")
        self.assertEqual([x["n"] for x in scelte], [10])
        self.assertIn("SLIDE DEL MASTER DI ANDREA", master.blocco_prompt("rinforzo automatico"))
        visti = []
        vero = motori.Simulato.chiedi

        def spia(self_, prompt, **kw):
            visti.append(prompt)
            return vero(self_, prompt, **kw)
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            self.prepara()      # il letto parla di «vocal stereotypy»
        self.assertTrue(any("Lezione 3.pptx · slide 10" in p for p in visti if "FORMATO_JSON_DIVULGA_POST" in p))
        self.assertIn("3 slide", self.c.get("/divulgazione/settimana").text)

    def test_gruppo_scelto_in_un_post_vuoto(self):
        self.c.post("/api/divulgazione/imposta", json={})
        s = dv.leggi(dv.settimana_di())
        ven = s["post"][2]
        lib.aggiungi_articolo(None, {"title": "Secondo articolo", "year": 2025, "journal": "BAP", "authors": ["Ugo Neri"],
                                     "abstract": "Un abstract.", "doi": "10.1/secondo"})
        uids = [self.uid, lib.cerca_articoli(testo="Secondo articolo")[0]["uid"]]
        r = self.c.post("/api/divulgazione/scelti", json={"uids": uids, "sostituisci": ven["id"], "indicazioni": "Confronta i due"})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        p = dv._trova(dv.leggi(s["id"]), ven["id"])
        self.assertEqual((p["tipo"], p["stato"], p["slot"], p["giorno"], p["indicazioni"]),
                         ("gruppo", "bozza", 2, ven["giorno"], "Confronta i due"))
        self.assertTrue(p["articoli"])
        self.assertIn("Oppure scegli tu uno o più articoli", self.c.get("/divulgazione/settimana").text)

    def test_serie_e_calendario(self):
        r = self.c.post("/api/divulgazione/serie", json={"nome": "Operanti verbali", "rubrica": "glossario",
                                                          "episodi": ["1. Mand", "", "- Tatto", "Ecoico"]})
        se = r.json()
        self.assertEqual(se["episodi"], ["Mand", "Tatto", "Ecoico"])
        self.assertEqual(self.c.post("/api/divulgazione/serie", json={"nome": " "}).status_code, 400)
        # proposta di Claude
        r = self.c.post("/api/divulgazione/serie-proponi", json={"nome": "Operanti verbali", "rubrica": "glossario"})
        st = self.aspetta(r.json()["lavoro"])
        self.assertEqual(st["risultato"]["episodi"][1], "Tatto (tact)")
        # piano fisso: lunedì la serie, mercoledì un mito; la settimana prossima solo la serie due volte
        self.c.post("/api/divulgazione/preferenze", json={"piano": [{"giorno": 0, "tipo": "serie", "serie": se["id"]},
                                                                      {"giorno": 2, "tipo": "mito", "argomento": "x"},
                                                                      {"giorno": 4, "tipo": "serie", "serie": "inesistente"}]})
        self.assertEqual([v["tipo"] for v in dv.preferenze()["piano"]], ["serie", "mito"])
        prossima = dv.settimana_di(date.today() + timedelta(weeks=1))
        r = self.c.post("/api/divulgazione/calendario", json={"settimana": prossima, "piano": [
            {"giorno": 1, "tipo": "serie", "serie": se["id"]}, {"giorno": 3, "tipo": "serie", "serie": se["id"]}]})
        self.assertEqual(r.status_code, 200)
        cal = dv.calendario(3)
        self.assertEqual([v["testo"] for v in cal[0]["voci"]], ["Operanti verbali · ep. 1: Mand", "Mito o evidenza?: x"])
        self.assertEqual([v["testo"] for v in cal[1]["voci"]], ["Operanti verbali · ep. 2: Tatto", "Operanti verbali · ep. 3: Ecoico"])
        self.assertEqual(cal[2]["voci"][0]["testo"], "Operanti verbali: episodi finiti")
        self.assertTrue(cal[1]["personalizzata"])
        # preparo e scrivo questa settimana: il post della serie porta il suo episodio e il suo numero
        self.c.post("/api/divulgazione/imposta", json={})
        s = dv.leggi(dv.settimana_di())
        lun = s["post"][0]
        self.assertEqual((lun["rubrica"], lun["argomento"], lun["serie"], lun["episodio"]), ("glossario", "Mand", se["id"], 0))
        visti = []
        vero = motori.Simulato.chiedi

        def spia(self_, prompt, **kw):
            visti.append(prompt)
            return vero(self_, prompt, **kw)
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            r = self.c.post(f"/api/divulgazione/{s['id']}/{lun['id']}/scrivi", json={})
            self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        self.assertTrue(any("«Mand»" in p for p in visti))
        p = dv._trova(dv.leggi(s["id"]), lun["id"])
        self.assertEqual((p["serie"], p["episodio"], p["numero"]), (se["id"], 0, 1))
        html = self.c.get("/divulgazione/settimana").text
        self.assertIn("Glossario ABA · Operanti verbali", html)
        self.assertIn("Linea editoriale", html)
        # la settimana prossima ora parte dall'episodio 2 (il primo è usato) e la serie mostra lo stato
        self.assertEqual(dv.calendario(2)[1]["voci"][0]["testo"], "Operanti verbali · ep. 2: Tatto")
        self.assertEqual(dv.stato_serie()[0]["stati"][:2], ["bozza", ""])
        # torno al piano fisso ed elimino la serie: sparisce dal piano
        self.c.post("/api/divulgazione/calendario", json={"settimana": prossima, "piano": None})
        self.assertFalse(dv.calendario(2)[1]["personalizzata"])
        self.c.post(f"/api/divulgazione/serie/{se['id']}/elimina", json={})
        self.assertEqual([v["tipo"] for v in dv.preferenze()["piano"]], ["mito"])

    def test_chiedi_una_modifica(self):
        s = self.prepara()
        p = s["post"][0]
        self.c.post(f"/api/divulgazione/{s['id']}/{p['id']}", json={"stato": "approvato"})
        r = self.c.post(f"/api/divulgazione/{s['id']}/{p['id']}/modifica", json={"richiesta": "  "})
        self.assertEqual(r.status_code, 400)
        r = self.c.post(f"/api/divulgazione/{s['id']}/{p['id']}/modifica", json={"richiesta": "Il gancio è vago"})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        q = dv._trova(dv.leggi(s["id"]), p["id"])
        self.assertEqual(q["gancio"], "Gancio modificato")
        self.assertEqual(q["slide"][-1]["testo"], "Con una fonte inventata.")        # [9] non esiste: tolto
        self.assertEqual(q["slide"][0]["testo"], p["slide"][0]["testo"])            # il resto resta
        self.assertEqual((q["stato"], q.get("articoli"), q["revisioni"][-1]["richiesta"]), ("bozza", p.get("articoli"), "Il gancio è vago"))

    def test_niente_da_raccontare(self):
        self.letti.stop()
        with mock.patch.object(liste, "letti", lambda: []):
            for f in (self.radice / "Report").glob("*.json"):
                f.unlink()
            r = self.c.post("/api/divulgazione/prepara", json={})
            s = self.aspetta(r.json()["lavoro"])
        self.letti.start()
        self.assertEqual(s["stato"], "errore")
        self.assertIn("non ho candidati", s["messaggio"])
        self.assertFalse(s["messaggio"].startswith("Qualcosa"))

    def test_non_ripete_articoli_gia_usati(self):
        s = self.prepara()
        usati = {x["articolo"]["titolo"] for x in s["post"]}
        prossima = dv.settimana_di(date.today() + timedelta(days=7))
        c = dv.candidati(escludi=dv._gia_usati(tranne=prossima))
        self.assertFalse(usati & {x["titolo"] for x in c})

    def raccolta(self, n=3):
        for i in range(n):
            lib.aggiungi_articolo(None, {"title": f"Studio sul rinforzo {i}", "year": 2018 + i, "journal": "JABA",
                                         "authors": [f"Nome Cognome{i}", "Altro Autore"], "doi": f"10.3/r{i}",
                                         "abstract": f"Abstract del rinforzo {i}.", "tags": ["Rinforzo"]})

    def test_post_di_gruppo(self):
        self.raccolta()
        disp = self.c.get("/divulgazione/settimana").text
        self.assertIn('"nome": "Rinforzo", "valore": "Rinforzo"', disp)
        r = self.c.post("/api/divulgazione/gruppo", json={"tipo": "tag", "valore": "Rinforzo"})
        s = self.aspetta(r.json()["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        p = dv.leggi(dv.settimana_di())["post"][-1]
        self.assertEqual(p["tipo"], "gruppo")
        self.assertEqual(p["articolo"]["titolo"], "Rinforzo")
        # elenco dato a Claude: r2, r1, r0 (dal più recente); usati [3, 2] dichiarati + 1 citato solo nel testo
        self.assertEqual([a["doi"] for a in p["articoli"]], ["10.3/r0", "10.3/r1", "10.3/r2"])
        self.assertEqual(p["slide"][0]["testo"], "Concordano [1] e anche [1, 3].")
        self.assertEqual(p["slide"][2]["testo"], "Numero inventato.")          # numeri fuori elenco tolti
        self.assertEqual(p["articolo"]["anno"], "2018–2020")
        testo = dv.testo_da_copiare(p)
        self.assertIn("[1] Cognome0 e Autore (2018), JABA doi.org/10.3/r0", testo)
        # la didascalia del reel è la stessa, senza la riga che manda alla slide della sintesi
        con_riga = {**p, "didascalia": "Prima riga inventata.\n\n🔖 Alla slide 7 trovi la sintesi: salva il post per ripassarla.\n\nUltima riga."}
        self.assertIn("🔖 Alla slide 7", dv.testo_da_copiare(con_riga))
        del_reel = dv.testo_da_copiare(con_riga, reel=True)
        self.assertNotIn("🔖", del_reel)
        self.assertTrue(del_reel.startswith("Prima riga inventata.\n\nUltima riga.\n\n📄 Fonti:"), del_reel)
        self.assertEqual(dv.testo_da_copiare(p, reel=True), testo)        # senza quella riga non cambia niente
        html = self.c.get("/divulgazione/settimana").text
        self.assertIn("Cosa dice la ricerca · N°1", html)
        self.assertIn("3 studi</span>", html)
        self.assertIn("Cosa dice la ricerca su «Rinforzo»", html)
        # riscrivere la sintesi tiene il gruppo
        r = self.c.post(f"/api/divulgazione/{dv.settimana_di()}/{p['id']}/rifai", json={})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        self.assertEqual(dv.leggi(dv.settimana_di())["post"][-1]["tipo"], "gruppo")
        # gruppo troppo piccolo
        r = self.c.post("/api/divulgazione/gruppo", json={"tipo": "tag", "valore": "Inesistente"})
        s = self.aspetta(r.json()["lavoro"])
        self.assertEqual(s["stato"], "errore")
        self.assertIn("troppo pochi", s["messaggio"])
        self.assertEqual(self.c.post("/api/divulgazione/gruppo", json={"tipo": "boh", "valore": "x"}).status_code, 400)

    def test_settimana_con_sintesi(self):
        self.raccolta()
        s = self.prepara()                 # piano predefinito: singolo, argomento scelto da Claude, singolo
        self.assertEqual([p.get("tipo", "singolo") for p in s["post"]], ["singolo", "gruppo", "singolo"])
        self.assertEqual([p["giorno"] for p in s["post"]], [0, 2, 4])
        self.assertIn("Lunedì", self.c.get("/divulgazione/settimana").text)
        # la settimana dopo la stessa raccolta non si ripete
        prossima = dv.settimana_di(date.today() + timedelta(days=7))
        self.assertIsNone(dv.scegli_argomento_auto(dv._gruppi_recenti(tranne=prossima)))

    def test_piano_senza_raccolte(self):
        s = self.prepara()                 # nessuna raccolta: l'argomento diventa un articolo singolo
        self.assertEqual([p.get("tipo", "singolo") for p in s["post"]], ["singolo", "singolo", "singolo"])
        self.assertTrue(any("al suo posto un articolo singolo" in e for e in s["errori"]))

    def test_piano_con_argomento_e_articoli_scelti(self):
        self.raccolta()
        piano = [{"giorno": 1, "tipo": "scelti"}, {"giorno": 3, "tipo": "argomento", "argomento": "tag|Rinforzo"},
                 {"giorno": 9, "tipo": "boh"}]
        r = self.c.post("/api/divulgazione/preferenze", json={"profilo": "x", "piano": piano})
        self.assertEqual(r.json()["piano"], [{"giorno": 1, "tipo": "scelti", "argomento": ""},
                                             {"giorno": 3, "tipo": "argomento", "argomento": "tag|Rinforzo"}])
        self.assertEqual(self.c.post("/api/divulgazione/preferenze", json={"piano": []}).status_code, 400)
        s = self.prepara()
        attesa, sintesi = s["post"]
        self.assertEqual((attesa["stato"], attesa["slot"]), ("da_scegliere", 0))
        self.assertEqual((sintesi["tipo"], sintesi["gruppo"]["valore"]), ("gruppo", "Rinforzo"))
        self.assertIn("Articoli che scegli tu", self.c.get("/divulgazione/settimana").text)
        # ricerca nella libreria
        trovati = self.c.get("/api/divulgazione/articoli", params={"q": "rinforzo"}).json()["articoli"]
        self.assertEqual(len(trovati), 3)
        # due articoli scelti → sintesi al posto del segnaposto, col tema dato da Claude
        uids = [a["uid"] for a in trovati[:2]]
        r = self.c.post("/api/divulgazione/scelti", json={"uids": uids, "sostituisci": attesa["id"]})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        p = dv.leggi(s["id"])["post"][0]
        self.assertEqual((p["id"], p["slot"], p["giorno"], p["tipo"]), (attesa["id"], 0, 1, "gruppo"))
        self.assertEqual(p["articolo"]["titolo"], "Tema di prova")
        # rifare la settimana non tocca il post sugli articoli scelti
        r = self.c.post("/api/divulgazione/prepara", json={})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        self.assertEqual(dv.leggi(s["id"])["post"][0]["id"], attesa["id"])
        # un articolo solo → post singolo, fuori piano
        r = self.c.post("/api/divulgazione/scelti", json={"uids": [self.uid]})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        p = dv.leggi(s["id"])["post"][-1]
        self.assertEqual((p["articolo"]["fonte"], p["basato_su"], p.get("slot")), ("scelto", "testo completo", None))
        self.assertEqual(self.c.post("/api/divulgazione/scelti", json={"uids": []}).status_code, 400)

    def test_rubriche_numerate(self):
        self.raccolta()
        sid = dv.settimana_di()
        # glossario: tema proposto da Claude, fonti cercate in libreria con le sue parole chiave
        r = self.c.post("/api/divulgazione/rubrica", json={"rubrica": "glossario"})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        p = dv.leggi(sid)["post"][-1]
        self.assertEqual((p["rubrica"], p["numero"], p["layout"]), ("glossario", 1, "quaderno"))
        self.assertEqual(p["articolo"]["titolo"], "Rinforzo positivo")
        self.assertTrue(p["articoli"])
        self.assertTrue(all(a["doi"].startswith("10.3/") for a in p["articoli"]))
        r = self.c.post("/api/divulgazione/rubrica", json={"rubrica": "glossario", "argomento": "estinzione"})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        p2 = dv.leggi(sid)["post"][-1]
        self.assertEqual((p2["numero"], p2["articolo"]["titolo"], p2["perche"]), (2, "estinzione", "Tema scelto da te"))
        # cosa sto studiando: dai Letti; uscite del mese: dal report
        for rub, attesa in (("studio", "10.1/letto"), ("uscite", "10.2/n2")):
            r = self.c.post("/api/divulgazione/rubrica", json={"rubrica": rub})
            self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto", rub)
            q = dv.leggi(sid)["post"][-1]
            self.assertEqual((q["rubrica"], q["numero"]), (rub, 1))
            self.assertIn(attesa, [a["doi"] for a in q["articoli"]])
        # procedura in pillole: un articolo della libreria col PDF
        r = self.c.post("/api/divulgazione/rubrica", json={"rubrica": "procedura", "argomento": "stereotypy"})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        q = dv.leggi(sid)["post"][-1]
        self.assertEqual((q["rubrica"], q["articolo"]["uid"], q["layout"]), ("procedura", self.uid, "quadretti"))
        # riscrivere tiene numero e impaginazione; il layout si cambia
        self.c.post(f"/api/divulgazione/{sid}/{p['id']}", json={"layout": "poster"})
        r = self.c.post(f"/api/divulgazione/{sid}/{p['id']}/rifai", json={})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "fatto")
        p = next(x for x in dv.leggi(sid)["post"] if x["id"] == p["id"])
        self.assertEqual((p["numero"], p["layout"], p["rubrica"]), (1, "poster", "glossario"))
        html = self.c.get("/divulgazione/settimana").text
        self.assertIn("Glossario ABA · N°2", html)
        self.assertEqual(self.c.post("/api/divulgazione/rubrica", json={"rubrica": "singolo"}).status_code, 400)

    def test_rubriche_nel_piano(self):
        self.c.post("/api/divulgazione/preferenze", json={"profilo": "x", "piano": [
            {"giorno": 0, "tipo": "mito", "argomento": "  il rinforzo è corruzione "}, {"giorno": 3, "tipo": "singolo"}]})
        self.assertEqual(dv.preferenze()["piano"][0]["argomento"], "il rinforzo è corruzione")
        s = self.prepara()
        self.assertEqual([dv.rubrica_di(p) for p in s["post"]], ["mito", "singolo"])
        self.assertEqual([p["numero"] for p in s["post"]], [1, 1])
        self.assertEqual((s["post"][0]["articoli"], s["post"][0]["basato_su"]), ([], "senza fonti"))   # niente in libreria

    def test_preferenze(self):
        r = self.c.post("/api/divulgazione/preferenze", json={"profilo": "@mio profilo!", "pubblico": "", "auto": True})
        self.assertEqual(r.json()["profilo"], "mioprofilo")
        self.assertEqual(r.json()["pubblico"], dv.PUBBLICO_PREDEFINITO)


if __name__ == "__main__":
    unittest.main()
