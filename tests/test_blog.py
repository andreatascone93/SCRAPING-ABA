"""Blog «Variabile indipendente»: approfondimenti dai caroselli e sito statico (motore simulato, niente rete).

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_blog
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (riuso il suo setUp: libreria, report e motore simulato)

import blog  # noqa: E402
import divulgazione as dv  # noqa: E402
import impostazioni  # noqa: E402


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Blog(unittest.TestCase):
    setUp = td.Divulgazione.setUp
    tearDown = td.Divulgazione.tearDown
    aspetta = td.Divulgazione.aspetta
    prepara = td.Divulgazione.prepara

    def scrivi(self, post):
        r = self.c.post("/api/blog/da-post", json={"settimana": dv.settimana_di(), "post": post["id"]})
        s = self.aspetta(r.json()["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        return blog.leggi(s["risultato"]["articolo"])

    def test_blog_approfondimento_da_carosello(self):
        s = self.prepara()
        letto = next(x for x in s["post"] if x["articolo"]["fonte"] == "letto")
        a = self.scrivi(letto)
        self.assertEqual(a["titolo"], "Un approfondimento di prova")
        self.assertEqual(a["stato"], "bozza")
        self.assertNotIn("Titolo da togliere", a["testo"])            # niente H1
        self.assertIn("[1]", a["testo"])
        self.assertNotIn("[99]", a["testo"])                          # citazioni inventate tolte
        self.assertEqual([f["doi"] for f in a["fonti"]], ["10.1/letto"])
        self.assertEqual(a["slug"], "un-approfondimento-di-prova")
        self.assertEqual(a["post"]["pid"], letto["id"])
        # la seconda volta riscrive lo stesso articolo
        b = self.scrivi(letto)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(blog.elenco()), 1)
        # il banco del post mostra il collegamento
        self.assertIn(f"/blog/{a['id']}", self.c.get(f"/divulgazione/post/{s['id']}/{letto['id']}").text)
        # pagine dell'app
        self.assertIn("Un approfondimento di prova", self.c.get("/blog").text)
        self.assertIn("Approva per il sito", self.c.get(f"/blog/{a['id']}").text)

    def test_blog_modifica_stato_e_sito(self):
        s = self.prepara()
        arts = [self.scrivi(p) for p in s["post"][:2]]
        a = arts[0]
        r = self.c.post(f"/api/blog/{a['id']}", json={"titolo": "  Titolo   nuovo ", "stato": "approvato"})
        self.assertEqual(r.json()["stato"], "approvato")
        self.assertEqual(self.c.post(f"/api/blog/{a['id']}", json={"stato": "strano"}).status_code, 400)
        self.assertEqual(self.c.post(f"/api/blog/{a['id']}", json={"titolo": ""}).status_code, 400)
        impostazioni.salva({})
        self.c.post("/api/blog/preferenze", json={"autore": "Andrea Prova", "piva": "12345678901",
                                                  "ordine": "Ordine degli Psicologi, n. 1"})
        self.assertEqual(self.c.post("/api/blog/preferenze", json={"piva": "123"}).status_code, 400)
        dest = Path(self.tmp.name) / "sito"
        esito = blog.costruisci(dest, "/", "https://prova.pages.dev")
        self.assertEqual(esito["articoli"], 1)                              # solo gli approvati
        pagina = (dest / "articoli" / a["slug"] / "index.html").read_text()
        self.assertIn("Titolo nuovo", pagina)
        self.assertIn('<sup class="rimando"><a href="#fonte-1">1</a></sup>', pagina)
        self.assertIn('id="fonte-1"', pagina)
        self.assertIn("doi.org/10.", pagina)
        self.assertIn("P.IVA 12345678901", pagina)
        self.assertIn("casi composti", pagina)
        self.assertEqual((dest / "index.html").read_text().count('class="scheda '), 1)    # la bozza non c'è
        self.assertFalse((dest / "articoli" / arts[1]["slug"]).exists())
        self.assertIn("Ordine degli Psicologi", (dest / "chi-sono" / "index.html").read_text())
        self.assertIn("non usa cookie", (dest / "note" / "index.html").read_text())
        self.assertIn("https://prova.pages.dev/articoli/", (dest / "sitemap.xml").read_text())
        self.assertIn("<item>", (dest / "feed.xml").read_text())
        self.assertTrue((dest / "font" / "bricolage-800.woff2").exists())
        self.assertIn("script-src 'none'", (dest / "_headers").read_text())
        # niente HTML grezzo dal testo
        blog.modifica(a["id"], {"testo": "Prova <script>alert(1)</script> " + "parola " * 120})
        blog.costruisci(dest, "/", "https://prova.pages.dev")
        self.assertNotIn("<script>", (dest / "articoli" / a["slug"] / "index.html").read_text())
        # anteprima nell'app: anche le bozze, coi link sotto /blog/anteprima/
        r = self.c.get("/blog/anteprima/")
        self.assertEqual(r.status_code, 200)
        self.assertIn('href="/blog/anteprima/stile.css"', r.text)
        self.assertEqual(r.text.count('class="scheda '), 2)
        self.assertEqual(self.c.get("/blog/anteprima/stile.css").status_code, 200)
        self.assertEqual(self.c.get("/blog/anteprima/../../impostazioni.json").status_code, 404)

    def test_blog_pubblica(self):
        s = self.prepara()
        a = self.scrivi(s["post"][0])
        chiamate = []

        def finto(*args, **kw):
            chiamate.append(args)
            if args[0] == "whoami":
                return subprocess.CompletedProcess(args, 0, "You are logged in with an OAuth Token, associated with the email a@b.it.\n", "")
            if args[:3] == ("pages", "project", "create"):
                return subprocess.CompletedProcess(args, 0, "Successfully created the 'variabile-indipendente' project. "
                                                   "It will be available at https://variabile-indipendente-3x.pages.dev/\n", "")
            return subprocess.CompletedProcess(args, 0, "✨ Deployment complete! https://ab12cd.variabile-indipendente-3x.pages.dev\n", "")
        with mock.patch.object(blog, "npx", lambda: "/usr/bin/npx"), mock.patch.object(blog, "_wrangler", finto):
            self.assertRaises(dv.NonSiPuo, blog.pubblica)                   # niente di approvato
            blog.modifica(a["id"], {"stato": "approvato"})
            esito = blog.pubblica()
            self.assertEqual(esito["indirizzo"], "https://variabile-indipendente-3x.pages.dev")
            self.assertEqual(blog.preferenze()["indirizzo"], esito["indirizzo"])
            self.assertTrue(blog.leggi(a["id"])["pubblicato"])
            deploy = chiamate[-1]
            self.assertEqual(deploy[:2], ("pages", "deploy"))
            self.assertIn("variabile-indipendente", deploy)
            # la seconda volta non ricrea il progetto
            chiamate.clear()
            blog.pubblica()
            self.assertFalse(any(c[:2] == ("pages", "project") for c in chiamate))
        # lo slug di un articolo online non cambia più
        blog.modifica(a["id"], {"slug": "altro-nome"})
        self.assertEqual(blog.leggi(a["id"])["slug"], a["slug"])

    def test_blog_non_collegato(self):
        s = self.prepara()
        a = self.scrivi(s["post"][0])
        blog.modifica(a["id"], {"stato": "approvato"})
        with mock.patch.object(blog, "npx", lambda: None):
            with self.assertRaisesRegex(dv.NonSiPuo, "Node"):
                blog.pubblica()
        no = subprocess.CompletedProcess((), 1, "", "You are not authenticated. Please run `wrangler login`.")
        with mock.patch.object(blog, "npx", lambda: "/usr/bin/npx"), mock.patch.object(blog, "_wrangler", lambda *a, **k: no):
            with self.assertRaisesRegex(dv.NonSiPuo, "Collega Cloudflare"):
                blog.pubblica()

    def test_blog_indirizzo(self):
        self.assertEqual(blog._indirizzo_da("https://ab12.nome-x.pages.dev"), "https://nome-x.pages.dev")
        self.assertEqual(blog._indirizzo_da("at https://nome.pages.dev/"), "https://nome.pages.dev")
        self.assertEqual(blog.slug("L'estinzione è «davvero» neutra?"), "l-estinzione-e-davvero-neutra")


if __name__ == "__main__":
    unittest.main()
