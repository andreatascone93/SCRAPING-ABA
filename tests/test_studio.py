"""Sezione Studio: scaffale, lettore, salvataggio degli appunti, versione italiana, operaio e manifesto.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_studio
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
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover - senza httpx si saltano le prove delle pagine
    TestClient = None


def tratto(x=10.0, colore="#1D1D1F"):
    return {"t": "pen", "c": colore, "w": 1.9, "p": [[x, 20.0, 0.5], [x + 5, 25.5, 0.62]]}


@unittest.skipIf(TestClient is None, "serve httpx")
class Studio(unittest.TestCase):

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
            mock.patch.object(studio.shutil, "which", lambda nome: None),   # niente Quick Look fuori dal Mac
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False})
        lib.allinea_catalogo()
        pdf = self.radice / "a.pdf"
        pdf.write_bytes(fai_pdf(["Vocal stereotypy and RIRD", "Method"] + ["testo " * 30] * 10))
        c = lib.aggiungi_articolo(pdf, {"title": "Vocal stereotypy and RIRD", "year": 2024, "authors": ["A Rossi", "B Bianchi"],
                                        "journal": "JABA", "topic": "Stereotipie"})
        self.cartella = c
        self.uid = lib.leggi_meta(c)["id"]
        c2 = lib.aggiungi_articolo(None, {"title": "Articolo senza PDF", "year": 2020, "topic": "Stereotipie"})
        self.uid_senza = lib.leggi_meta(c2)["id"]
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def metti(self, corpo, uid=None):
        return self.c.put(f"/api/studio/{uid or self.uid}", json=corpo)

    # ---- asterischi e post-it -----------------------------------------------------------------------------

    def test_postit_salvati_contati_ed_eliminati(self):
        pi = {"pagina": 2, "x": 100.5, "y": 300, "c": "#FFE57F", "w": 270, "h": 240, "t": 1000}
        r = self.metti({"postit": {"k3x9q2ab": pi, "zz11yy22": {**pi, "pagina": 0, "x": 500}},
                        "superfici": {"n:k3x9q2ab": {"t": 1000, "tratti": [tratto(5)]}}})
        self.assertEqual(r.status_code, 200, r.text)
        s = self.c.get(f"/api/studio/{self.uid}").json()
        self.assertEqual(s["postit"]["k3x9q2ab"]["c"], "#ffe57f")
        self.assertEqual(s["superfici"]["n:k3x9q2ab"]["tratti"][0]["p"][0][0], 5)
        a = lib.articolo(self.uid)
        self.assertEqual(studio._info(a)["n_postit"], 2)
        self.assertTrue(studio._info(a)["ha_appunti"])
        self.assertIn("2 post-it", self.c.get("/studio").text)
        # eliminato altrove (più recente): l'eliminazione vince; una copia vecchia non lo riporta in vita
        self.metti({"postit": {"zz11yy22": {"via": True, "t": 2000}}})
        self.metti({"postit": {"zz11yy22": {**pi, "t": 1500}}})
        self.assertEqual(studio._info(a)["n_postit"], 1)
        self.assertTrue(self.c.get(f"/api/studio/{self.uid}").json()["postit"]["zz11yy22"]["via"])

    def test_postit_non_validi(self):
        pi = {"pagina": 0, "x": 1, "y": 1, "c": "#ffe57f", "w": 270, "h": 240, "t": 1}
        for corpo in ({"postit": {"NO!": pi}}, {"postit": {"abcd1234": {**pi, "c": "giallo"}}},
                      {"postit": {"abcd1234": {**pi, "w": 5}}}, {"postit": {"abcd1234": {**pi, "pagina": -1}}},
                      {"superfici": {"n:NO!": {"t": 1, "tratti": []}}}, {"postit": ["x"]}):
            self.assertEqual(self.metti(corpo).status_code, 400, corpo)

    def test_lettore_ha_asterisco_e_tavolozza(self):
        h = self.c.get(f"/studio/{self.uid}").text
        for pezzo in ('data-tool="ast"', 'id="tavolozza"', 'id="pop-tavolozza"', 'id="asterischi"', 'id="postit-strato"', "asterisco-svg"):
            self.assertIn(pezzo, h)


    # ---- scaffale e lettore -------------------------------------------------------------------------------

    def test_scaffale_solo_articoli_con_pdf(self):
        r = self.c.get("/studio")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Vocal stereotypy and RIRD", r.text)
        self.assertNotIn("Articolo senza PDF", r.text)
        self.assertIn(f'href="/studio/{self.uid}"', r.text)
        self.assertIn('class="attivo"', r.text.split('href="/studio"')[1][:40] if 'href="/studio"' in r.text else "")

    # ---- il mazzetto: materiale dell'agente accanto al PDF -----------------------------------------------

    def test_mazzetto_materiale_dell_agente(self):
        import ia
        r = self.c.get("/studio")
        self.assertNotIn('class="top mazzo"', r.text)                 # senza materiale: la copertina sola
        (self.cartella / "riassunto.md").write_text(
            "# Riassunto dettagliato\n\n**Vocal stereotypy and RIRD**\n*A Rossi · 2024 · JABA*\n\n> Generato da Claude il 10/12/2026\n\n"
            "## Obiettivo\nValutare RIRD sulla stereotipia vocale.\n", encoding="utf-8")
        (self.cartella / "scheda-procedura.md").write_text("---\nforma: x\n---\n# RIRD a 3 domande\n\n## Fasi\n1. Interrompi.\n", encoding="utf-8")
        (self.cartella / "traduzione.md").write_text("vecchia traduzione", encoding="utf-8")
        meta = lib.leggi_meta(self.cartella)
        meta["riassunto"] = {"creato": "2026-12-10T18:00:00", "motore": "Claude", "lunghezza": "dettagliato"}
        meta["note"] = [{"id": "ab12", "data": "2026-12-12T09:00:00", "domanda": ia.PRESET["procedura"], "risposta": "1. Passo uno", "motore": "Claude"},
                        {"id": "cd34", "data": "2026-12-12T10:00:00", "domanda": "Quanti bambini?", "risposta": "Quattro (p. 3).", "motore": "Claude"}]
        lib.scrivi_meta(self.cartella, meta)
        a = lib.articolo(self.uid)
        m = studio.materiali(a)
        self.assertEqual([x["chiave"] for x in m], ["riassunto", "scheda-1", "nota-ab12", "risposte"])
        self.assertTrue(m[0]["anteprima"].startswith("Obiettivo Valutare RIRD"))   # senza titolo, autori e «Generato da»
        self.assertEqual(m[1]["sotto"], "RIRD a 3 domande")
        r = self.c.get("/studio")
        self.assertIn('class="top mazzo" data-n="4"', r.text)
        self.assertIn(f'data-href="/studio/{self.uid}/m/riassunto"', r.text)
        self.assertIn("+1", r.text)                                  # quattro materiali: tre carte e «+1»
        # il lettore porta le anteprime del resto del materiale
        r = self.c.get(f"/studio/{self.uid}")
        self.assertIn('class="mini-mazzo"', r.text)
        self.assertIn(f'href="/studio/{self.uid}/m/scheda-1"', r.text)
        # ogni materiale si apre nello Studio, con le anteprime degli altri (PDF compreso) e non la sua
        r = self.c.get(f"/studio/{self.uid}/m/riassunto")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Valutare RIRD", r.text)
        self.assertNotIn("Generato da", r.text)
        self.assertIn(f'href="/studio/{self.uid}" style', r.text)
        self.assertNotIn(f'href="/studio/{self.uid}/m/riassunto"', r.text)
        self.assertIn("Interrompi", self.c.get(f"/studio/{self.uid}/m/scheda-1").text)
        self.assertIn("Passo uno", self.c.get(f"/studio/{self.uid}/m/nota-ab12").text)
        r = self.c.get(f"/studio/{self.uid}/m/risposte")
        self.assertIn("Quanti bambini?", r.text)
        self.assertNotIn("<p>Passo uno", r.text.split("mat-scroll")[1])   # la procedura ha la sua carta
        # chiavi sconosciute o fuori forma: torna al lettore
        for k in ("traduzione", "scheda-9", "nota-zz", "..%2Fmetadati"):
            r = self.c.get(f"/studio/{self.uid}/m/{k}", follow_redirects=False)
            self.assertIn(r.status_code, (302, 307, 404), k)

    def test_lettore(self):
        r = self.c.get(f"/studio/{self.uid}")
        self.assertEqual(r.status_code, 200)
        self.assertIn(f'data-uid="{self.uid}"', r.text)
        self.assertIn('data-ha-it="0"', r.text)
        self.assertIn("/static/studio.js", r.text)
        self.assertNotIn('id="v-it"', r.text)            # niente scelta della versione se l'italiano non c'è
        # senza PDF o articolo sconosciuto: si torna allo scaffale
        for uid in (self.uid_senza, "sconosciuto"):
            r = self.c.get(f"/studio/{uid}", follow_redirects=False)
            self.assertIn(r.status_code, (302, 307))
            self.assertEqual(r.headers["location"], "/studio")

    def test_continua_da_dove_eri(self):
        self.c.get(f"/studio/{self.uid}")
        self.metti({"ultima": {"pagina": 4, "versione": "or", "t": 1000}})
        r = self.c.get("/studio")
        self.assertIn("Continua da dove eri", r.text)
        self.assertIn("Riprendi da pagina 5", r.text)

    # ---- appunti ------------------------------------------------------------------------------------------

    def test_appunti_vuoti_e_salvataggio(self):
        r = self.c.get(f"/api/studio/{self.uid}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["superfici"], {})
        self.assertIn("no-store", r.headers["cache-control"])
        r = self.metti({"superfici": {"p:or:0": {"t": 1000, "tratti": [tratto()]}, "s:0": {"t": 1000, "tratti": [tratto(50)]}},
                        "fogli": {"0": {"carta": "righe", "lunghezza": 2, "t": 1000}}})
        self.assertEqual(r.status_code, 200, r.text)
        f = self.cartella / "Studio" / "appunti.json"
        self.assertTrue(f.exists())
        dati = json.loads(f.read_text())
        self.assertEqual(dati["superfici"]["p:or:0"]["tratti"][0]["c"], "#1d1d1f")     # colore normalizzato
        self.assertEqual(dati["fogli"]["0"]["carta"], "righe")
        self.assertEqual(self.c.get(f"/api/studio/{self.uid}").json()["superfici"]["s:0"]["tratti"][0]["p"][0][0], 50)
        # la cartella Studio non confonde la ricerca del PDF dell'articolo
        self.assertEqual(lib.trova_pdf(self.cartella).parent, self.cartella)

    def test_vince_il_piu_recente(self):
        self.metti({"superfici": {"p:or:0": {"t": 2000, "tratti": [tratto(1)]}}})
        self.metti({"superfici": {"p:or:0": {"t": 1500, "tratti": [tratto(2)]},      # più vecchio: ignorato
                                  "p:or:1": {"t": 1500, "tratti": [tratto(3)]}}})    # nuovo: aggiunto
        s = self.c.get(f"/api/studio/{self.uid}").json()["superfici"]
        self.assertEqual(s["p:or:0"]["tratti"][0]["p"][0][0], 1)
        self.assertEqual(s["p:or:1"]["tratti"][0]["p"][0][0], 3)
        self.metti({"superfici": {"p:or:0": {"t": 3000, "tratti": []}}})            # cancellare è una modifica
        self.assertEqual(self.c.get(f"/api/studio/{self.uid}").json()["superfici"]["p:or:0"]["tratti"], [])

    def test_appunti_non_validi(self):
        casi = [
            {"superfici": {"x:0": {"t": 1, "tratti": []}}},
            {"superfici": {"p:or:0": {"t": 1, "tratti": [{"t": "pen", "c": "red", "w": 2, "p": [[1, 2, 0.5]]}]}}},
            {"superfici": {"p:or:0": {"t": 1, "tratti": [{"t": "pen", "c": "#000000", "w": 2, "p": [[1, 2]]}]}}},
            {"superfici": {"p:or:0": {"t": 1, "tratti": [{"t": "pen", "c": "#000000", "w": 2, "p": [[1, 2, 7]]}]}}},
            {"superfici": {"p:or:0": {"t": 1, "tratti": [{"t": "matita", "c": "#000000", "w": 2, "p": [[1, 2, 0.5]]}]}}},
            {"fogli": {"0": {"carta": "pergamena", "t": 1}}},
            {"ultima": {"pagina": 1, "versione": "fr", "t": 1}},
            [],
        ]
        for corpo in casi:
            r = self.metti(corpo)
            self.assertEqual(r.status_code, 400, corpo)
        r = self.c.put(f"/api/studio/{self.uid}", content=b"{non json", headers={"content-type": "application/json"})
        self.assertEqual(r.status_code, 400)
        self.assertFalse((self.cartella / "Studio" / "appunti.json").exists())
        self.assertEqual(self.metti({"superfici": {}}, uid="sconosciuto").status_code, 404)

    def test_troppo_grande(self):
        with mock.patch.object(studio, "MAX_CORPO", 200):
            r = self.metti({"superfici": {"p:or:0": {"t": 1, "tratti": [tratto(i) for i in range(20)]}}})
        self.assertEqual(r.status_code, 413)

    def test_file_rovinato_messo_da_parte(self):
        d = self.cartella / "Studio"
        d.mkdir()
        (d / "appunti.json").write_text("{rotto")
        self.assertEqual(self.c.get(f"/api/studio/{self.uid}").json()["superfici"], {})
        self.assertTrue(any(p.name.startswith("appunti-rovinato-") for p in d.iterdir()))

    def test_da_un_altro_sito_non_si_scrive(self):
        r = self.c.put(f"/api/studio/{self.uid}", json={"superfici": {}}, headers={"origin": "https://sito-qualunque.example"})
        self.assertEqual(r.status_code, 403)

    # ---- versione italiana --------------------------------------------------------------------------------

    def test_versione_italiana(self):
        self.assertEqual(self.c.get(f"/studio/file/{self.uid}/italiano.pdf").status_code, 404)
        d = self.cartella / "Studio"
        d.mkdir(exist_ok=True)
        (d / "italiano.pdf").write_bytes(fai_pdf(["Stereotipia vocale e RIRD"]))
        r = self.c.get(f"/studio/file/{self.uid}/italiano.pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/pdf")
        lettore = self.c.get(f"/studio/{self.uid}").text
        self.assertIn('data-ha-it="1"', lettore)
        self.assertIn('id="v-it"', lettore)
        self.assertRegex(lettore, r'data-v-it="\d+-\d+"')
        # l'originale resta l'originale
        self.assertEqual(lib.trova_pdf(self.cartella).name, lib.leggi_meta(self.cartella).get("pdf_file") or lib.trova_pdf(self.cartella).name)
        self.assertNotEqual(lib.trova_pdf(self.cartella).parent.name, "Studio")
        self.assertIn("In italiano", self.c.get("/studio").text)

    # ---- per l'iPad: operaio, manifesto, miniature ---------------------------------------------------------

    def test_operaio_e_manifesto(self):
        r = self.c.get("/sw.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("javascript", r.headers["content-type"])
        self.assertIn("no-cache", r.headers["cache-control"])
        self.assertEqual(r.headers.get("service-worker-allowed"), "/")
        self.assertIn("aba-pdf-1", r.text)
        m = self.c.get("/manifest.webmanifest")
        self.assertEqual(m.status_code, 200)
        self.assertEqual(m.json()["start_url"], "/studio")
        self.assertEqual(m.json()["display"], "standalone")

    def test_file_statici_dello_studio(self):
        for f, tipo in (("/static/studio.js", "javascript"), ("/static/studio.css", "css"),
                        ("/static/pdfjs/pdf.min.js", "javascript"), ("/static/pdfjs/pdf.worker.min.js", "javascript")):
            r = self.c.get(f)
            self.assertEqual(r.status_code, 200, f)
            self.assertIn(tipo, r.headers["content-type"], f)

    def test_miniatura(self):
        self.assertEqual(self.c.get(f"/studio/miniatura/{self.uid}.png").status_code, 404)   # niente Quick Look qui
        dest = studio.cartella_miniature() / f"{self.uid}.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"\x89PNG\r\n\x1a\nfinta")
        r = self.c.get(f"/studio/miniatura/{self.uid}.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "image/png")

    def test_miniatura_con_quick_look(self):
        finto = self.radice / "qlmanage"
        finto.write_text('#!/bin/sh\nwhile [ "$1" != "-o" ]; do shift; done\nprintf "\\211PNG finta" > "$2/pagina.png"\n')
        finto.chmod(0o755)
        with mock.patch.object(studio.shutil, "which", lambda nome: str(finto)):
            r = self.c.get(f"/studio/miniatura/{self.uid}.png")
            self.assertEqual(r.status_code, 200)
            self.assertTrue((studio.cartella_miniature() / f"{self.uid}.png").exists())
            finto.unlink()                                   # la seconda volta basta la copia
            self.assertEqual(self.c.get(f"/studio/miniatura/{self.uid}.png").status_code, 200)

    def test_file_di_icloud_non_scaricato(self):
        class Finto:
            def __init__(self, flags):
                self.flags = flags

            def stat(self):
                return mock.Mock(st_flags=self.flags)
        self.assertTrue(studio.non_scaricato(Finto(0x40000000)))
        self.assertFalse(studio.non_scaricato(Finto(0)))

    def test_registro_del_lettore(self):
        r = self.c.post("/api/studio/registro", json={"evento": "penna", "via": "touch", "pronto": True, "lista": [1, 2]})
        self.assertEqual(r.status_code, 200)
        righe = (motori.LOG / "studio.log").read_text().splitlines()
        voce = json.loads(righe[-1])
        self.assertEqual((voce["evento"], voce["via"], voce["pronto"], voce["da"]), ("penna", "touch", True, "mac"))
        self.assertNotIn("lista", voce)                      # solo valori semplici
        self.assertEqual(self.c.post("/api/studio/registro", json=[1]).status_code, 400)
        r = self.c.post("/api/studio/registro", json={"evento": "x"}, headers={"origin": "https://sito-qualunque.example"})
        self.assertEqual(r.status_code, 403)

    def test_studia_dalla_scheda_articolo(self):
        r = self.c.get(f"/articolo/{self.uid}")
        self.assertIn(f'href="/studio/{self.uid}"', r.text)


class Unione(unittest.TestCase):
    """La regola che decide quale copia degli appunti tenere (iPad senza rete contro Mac)."""

    def test_ultima_pagina(self):
        salvati = {"superfici": {}, "fogli": {}, "ultima": {"pagina": 2, "versione": "or", "t": 50}}
        out = studio.unisci(salvati, studio.controlla({"ultima": {"pagina": 7, "versione": "it", "t": 40}}))
        self.assertEqual(out["ultima"]["pagina"], 2)
        out = studio.unisci(salvati, studio.controlla({"ultima": {"pagina": 7, "versione": "it", "t": 60}}))
        self.assertEqual(out["ultima"], {"pagina": 7, "versione": "it", "t": 60})

    def test_chiavi_sconosciute_ignorate(self):
        c = studio.controlla({"superfici": {}, "altro": 1})
        self.assertEqual(set(c), {"superfici", "fogli", "ultima", "postit"})


if __name__ == "__main__":
    unittest.main()
