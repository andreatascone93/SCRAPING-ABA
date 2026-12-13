"""Traduzione del PDF con l'impaginato originale: ponte verso Claude, Studio/italiano.pdf e ITA_ in ARTICOLI.

BabelDOC qui è finto (uno script che fa tre domande al ponte e copia il PDF): la prova vera si fa sul Mac.
Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_traduzione_pdf
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
os.environ["ABA_SIMULATO_ATTESA"] = "0.01"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import accesso  # noqa: E402
import articoli  # noqa: E402
import attivita  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import motori  # noqa: E402
import studio  # noqa: E402
import traduzione_pdf as tp  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:  # pragma: no cover
    TestClient = None

BABELDOC_FINTO = r'''#!/usr/bin/env python3
import json, os, sys, urllib.request, urllib.error
a = sys.argv[1:]
v = lambda k: a[a.index(k) + 1]
base, chiave, src, out = v("--openai-base-url"), v("--openai-api-key"), v("--files"), v("--output")
assert "ABA" in v("--custom-system-prompt")
if os.environ.get("FINTO_ESITO") == "scansione":
    print("ERROR: The document appears to be a scanned PDF"); sys.exit(1)
def chiedi(testo, k=chiave):
    r = urllib.request.Request(base + "/chat/completions", method="POST",
        data=json.dumps({"model": "claude", "messages": [{"role": "system", "content": "Translate to Italian."},
                         {"role": "user", "content": [{"type": "text", "text": testo}]}]}).encode(),
        headers={"Authorization": "Bearer " + k, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=20).read())
try:
    chiedi("x", "chiave-sbagliata"); sys.exit("il ponte accetta chiunque")
except urllib.error.HTTPError as e:
    assert e.code == 401
m = urllib.request.Request(base + "/models", headers={"Authorization": "Bearer " + chiave})
assert json.loads(urllib.request.urlopen(m).read())["data"][0]["id"] == "claude"
for t in ("Method", "Results", "Discussion"):
    assert chiedi(t)["choices"][0]["message"]["content"]
os.makedirs(out, exist_ok=True)
stem = os.path.splitext(os.path.basename(src))[0]
open(os.path.join(out, stem + ".no_watermark.it.mono.pdf"), "wb").write(open(src, "rb").read() + b"%ITALIANO\n")
print("Translate Paragraphs ━━━━━ 3/3")
'''


# Il Python del traduttore, finto: "-c ..." è il controllo di pyphen; altrimenti fa la parte di sillabazione.py
PYTHON_FINTO = r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
if "-c" in a:
    sys.exit(0)
entrata, uscita = a[2], a[3]
assert a[1].endswith("sillabazione.py")
if os.environ.get("FINTO_A_CAPO") == "rotto":
    sys.exit("Traceback: qualcosa non va")
open(uscita, "wb").write(open(entrata, "rb").read() + b"%ACAPO\n")
print(json.dumps({"spezzate": 2, "su": 1, "giu": 0, "trattino": 1, "lasciate": 0, "esempi": ["for|ma -> for-|ma"]}))
'''


class Traduzione(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        (self.radice / "Libreria").mkdir()
        self.A = self.radice / "ARTICOLI"
        self.A.mkdir()
        finto = self.radice / "bin" / "babeldoc"
        finto.parent.mkdir()
        finto.write_text(BABELDOC_FINTO.replace("/usr/bin/env python3", sys.executable, 1))
        finto.chmod(finto.stat().st_mode | stat.S_IEXEC)
        self.finto = finto
        self.patch = [
            mock.patch.object(impostazioni, "FILE", self.radice / "impostazioni.json"),
            mock.patch.object(motori, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "FILE", self.radice / "logs" / "attivita_ia.jsonl"),
            mock.patch.object(lib, "LIBRERIA", self.radice / "Libreria"),
            mock.patch.object(lib, "DB_PATH", self.radice / "dati" / "catalogo.db"),
            mock.patch.object(articoli, "PREDEFINITA", self.A),
            mock.patch.object(articoli, "VISTI", self.radice / "dati" / "visti.json"),
            mock.patch.object(tp, "CANDIDATI", [finto]),
            mock.patch.object(accesso, "trova_tailscale", lambda: None),
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False, "cartella_articoli": str(self.A)})
        lib.allinea_catalogo()
        pdf = self.radice / "a.pdf"
        pdf.write_bytes(fai_pdf(["Vocal stereotypy", "Method"] + ["testo " * 30] * 5))
        self.cartella = lib.aggiungi_articolo(pdf, {"title": "An analysis of vocal stereotypy and therapist fading",
                                                    "year": 2008, "authors": ["Athens"], "journal": "JABA"})
        self.uid = lib.leggi_meta(self.cartella)["id"]

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def test_traduce_e_salva_nello_studio_e_in_articoli(self):
        r = tp.traduci(self.uid)
        it = self.cartella / studio.CARTELLA / studio.FILE_ITALIANO
        self.assertTrue(it.read_bytes().endswith(b"%ITALIANO\n"))
        nome = "ITA_An Analysis Of Vocal Stereotypy And Therapist Fading.pdf"
        self.assertEqual(r["articoli"], nome)
        self.assertEqual((self.A / nome).read_bytes(), it.read_bytes())
        self.assertEqual(sorted(p.name for p in self.A.iterdir()),
                         ["An Analysis Of Vocal Stereotypy And Therapist Fading.pdf", nome])
        meta = lib.leggi_meta(self.cartella)["traduzione_pdf"]
        self.assertEqual((meta["parti"], meta["articoli"], meta["motore"]), (3, nome, "Simulato"))
        self.assertIn("3 richieste a Claude", (self.radice / "logs" / tp.LOG_FILE).read_text())
        # rifatta: sovrascrive la vecchia, niente "ITA_... (2)"
        tp.traduci(self.uid)
        self.assertEqual(len(list(self.A.iterdir())), 2)

    def _python_finto(self, esito=""):
        py = self.finto.parent / "python"
        py.write_text(PYTHON_FINTO.replace("/usr/bin/env python3", sys.executable, 1))
        py.chmod(py.stat().st_mode | stat.S_IEXEC)
        os.environ["FINTO_A_CAPO"] = esito
        self.addCleanup(os.environ.pop, "FINTO_A_CAPO", None)
        return py

    def test_sistema_gli_a_capo_dopo_la_traduzione(self):
        self._python_finto()
        tp.traduci(self.uid)
        it = self.cartella / studio.CARTELLA / studio.FILE_ITALIANO
        self.assertTrue(it.read_bytes().endswith(b"%ITALIANO\n%ACAPO\n"))
        nome = "ITA_An Analysis Of Vocal Stereotypy And Therapist Fading.pdf"
        self.assertEqual((self.A / nome).read_bytes(), it.read_bytes())
        a_capo = lib.leggi_meta(self.cartella)["traduzione_pdf"]["a_capo"]
        self.assertEqual((a_capo["spezzate"], a_capo["trattino"]), (2, 1))
        self.assertNotIn("esempi", a_capo)
        self.assertIn("a capo:", (self.radice / "logs" / tp.LOG_FILE).read_text())

    def test_se_gli_a_capo_non_riescono_resta_la_traduzione(self):
        self._python_finto("rotto")
        tp.traduci(self.uid)
        it = self.cartella / studio.CARTELLA / studio.FILE_ITALIANO
        self.assertTrue(it.read_bytes().endswith(b"%ITALIANO\n"))
        self.assertNotIn("a_capo", lib.leggi_meta(self.cartella)["traduzione_pdf"])
        self.assertIn("a capo non riuscito", (self.radice / "logs" / tp.LOG_FILE).read_text())
        self.assertEqual(list(it.parent.glob(".*a_capo*")), [])

    def test_ripara_le_traduzioni_fatte_prima(self):
        tp.traduci(self.uid)                       # traduzione "vecchia": senza il Python del traduttore
        self.assertNotIn("a_capo", lib.leggi_meta(self.cartella)["traduzione_pdf"])
        self._python_finto()
        self.assertEqual(tp.ripara_traduzioni_vecchie(), 1)
        it = self.cartella / studio.CARTELLA / studio.FILE_ITALIANO
        self.assertTrue(it.read_bytes().endswith(b"%ACAPO\n"))
        nome = "ITA_An Analysis Of Vocal Stereotypy And Therapist Fading.pdf"
        self.assertEqual((self.A / nome).read_bytes(), it.read_bytes())
        self.assertEqual(lib.leggi_meta(self.cartella)["traduzione_pdf"]["a_capo"]["spezzate"], 2)
        self.assertEqual(tp.ripara_traduzioni_vecchie(), 0)      # una volta sola

    def test_ripara_non_rimette_un_ita_cancellato(self):
        tp.traduci(self.uid)
        nome = "ITA_An Analysis Of Vocal Stereotypy And Therapist Fading.pdf"
        (self.A / nome).unlink()
        self._python_finto()
        self.assertEqual(tp.ripara_traduzioni_vecchie(), 1)
        self.assertFalse((self.A / nome).exists())

    def test_il_ponte_usa_le_regole_della_traduzione(self):
        visti = []
        vero = motori.Simulato.chiedi

        def spia(self_, prompt, **kw):
            visti.append((prompt, kw.get("regole")))
            return vero(self_, prompt, **kw)
        with mock.patch.object(motori.Simulato, "chiedi", spia):
            tp.traduci(self.uid)
        self.assertEqual(len(visti), 3)
        self.assertEqual(visti[0][0], "Translate to Italian.\n\nMethod")
        self.assertIs(visti[0][1], tp.REGOLE)

    def test_claude_non_collegato_ferma_tutto(self):
        with mock.patch.dict(os.environ, {"ABA_SIMULATO_ERRORE": "non_collegato"}):
            with self.assertRaises(motori.ErroreMotore) as e:
                tp.traduci(self.uid)
        self.assertEqual(e.exception.tipo, "non_collegato")
        self.assertFalse((self.cartella / studio.CARTELLA / studio.FILE_ITALIANO).exists())
        self.assertEqual(tp.in_corso, {})

    def test_scansione(self):
        with mock.patch.dict(os.environ, {"FINTO_ESITO": "scansione"}):
            with self.assertRaises(tp.ErroreTraduzione) as e:
                tp.traduci(self.uid)
        self.assertIn("scansione", e.exception.messaggio)

    def test_non_installato(self):
        with mock.patch.object(tp, "CANDIDATI", [self.radice / "manca"]):
            with self.assertRaises(tp.ErroreTraduzione) as e:
                tp.traduci(self.uid)
        self.assertIn("Installa il traduttore", e.exception.messaggio)

    def test_ponte_chiuso_agli_altri(self):
        p = tp.Ponte()
        try:
            self.assertTrue(p.url.startswith("http://127.0.0.1:"))
            req = urllib.request.Request(p.url + "/chat/completions", data=b"{}", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(e.exception.code, 401)
            self.assertEqual(p.chiamate, 0)
        finally:
            p.chiudi()

    @unittest.skipIf(TestClient is None, "serve httpx")
    def test_pulsante_nella_pagina_e_lavoro(self):
        c = TestClient(server.app)
        r = c.get(f"/articolo/{self.uid}")
        self.assertIn("Traduci il PDF (stesso impaginato)", r.text)
        self.assertIn("con ITA_ davanti", r.text)
        jid = c.post(f"/api/ia/{self.uid}/traduzione-pdf", json={}).json()["lavoro"]
        for _ in range(100):
            s = c.get(f"/api/lavori/{jid}").json()
            if s["stato"] != "in corso":
                break
            time.sleep(0.1)
        self.assertEqual(s["stato"], "fatto", s)
        r = c.get(f"/articolo/{self.uid}")
        self.assertIn("Traduci di nuovo", r.text)
        self.assertIn("Mostra in ARTICOLI", r.text)
        self.assertIn("ITA_An Analysis Of Vocal Stereotypy And Therapist Fading.pdf", r.text)
        self.assertTrue(any(v.get("tipo") == "traduzione_pdf" and v.get("stato") == "fatto"
                            for v in attivita.elenco(self.uid, n=5)))
        with mock.patch.object(tp, "CANDIDATI", [self.radice / "manca"]):
            r = c.get(f"/articolo/{self.uid}")
            self.assertIn("Installa il traduttore", r.text)
            self.assertEqual(c.post(f"/api/ia/{self.uid}/traduzione-pdf", json={}).status_code, 409)
        r = c.get("/impostazioni")
        self.assertIn("Cartella ARTICOLI (iCloud)", r.text)
        self.assertIn("Traduttore dei PDF pronto", r.text)


if __name__ == "__main__":
    unittest.main()
