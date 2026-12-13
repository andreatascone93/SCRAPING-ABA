"""Prove del filtro "con PDF / senza PDF", del registro dell'agente e del motore Claude. Si lanciano con:

    ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest discover -s tests

Il motore Claude è provato con un finto programma `claude` che risponde come quello vero (niente rete, niente
abbonamento). Le prove delle pagine usano il motore simulato e servono httpx (altrimenti vengono saltate).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import attivita  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import motori  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:          # pragma: no cover - senza httpx si saltano solo le prove delle pagine
    TestClient = None

FINTO_CLAUDE = r'''#!{python}
import json, os, sys, time
from pathlib import Path
qui = Path(__file__).resolve().parent
modo = (qui / "modo.txt").read_text().strip()
args = sys.argv[1:]
if args[:1] == ["--version"]:
    print("9.9.9 (Claude Code)"); sys.exit(0)
if args[:2] == ["auth", "status"]:
    metodo = {"collegato": "claude.ai", "consumo": "api_key"}.get(modo)
    print(json.dumps({"loggedIn": bool(metodo), "authMethod": metodo or "none", "apiProvider": "firstParty"}))
    sys.exit(0 if metodo else 1)
dati = sys.stdin.read()
(qui / "chiamata.json").write_text(json.dumps({
    "args": args, "stdin": dati[:200], "cwd": os.getcwd(),
    "env": {k: os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT",
                                           "CLAUDE_CODE_OAUTH_TOKEN")}}))
base = {"type": "result", "subtype": "success", "is_error": False, "result": "funziona",
        "modelUsage": {"claude-sonnet-5-5": {}}}
if modo == "ok":
    print("una riga qualsiasi prima del risultato"); print(json.dumps(base))
elif modo == "non_collegato":
    print(json.dumps({**base, "is_error": True, "result": "Not logged in · Please run /login",
                      "api_error": "no_credential", "terminal_reason": "api_error"})); sys.exit(1)
elif modo == "limite":
    print(json.dumps({**base, "is_error": True, "result": "Claude AI usage limit reached", "api_error_status": 429}))
    sys.exit(1)
elif modo == "opzione":
    print("error: unknown option '--tools'", file=sys.stderr); sys.exit(1)
elif modo == "vuoto":
    print(json.dumps({**base, "result": ""}))
elif modo == "lento":
    time.sleep(5); print(json.dumps(base))
'''


def _chiudi_registro():
    log = logging.getLogger("aba.ia")
    for h in list(log.handlers):
        h.close()
        log.removeHandler(h)


class _ConCartella(unittest.TestCase):
    """Impostazioni, registri e libreria in una cartella temporanea."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        (self.radice / "Libreria").mkdir()
        _chiudi_registro()
        self.patch = [
            mock.patch.object(impostazioni, "FILE", self.radice / "impostazioni.json"),
            mock.patch.object(motori, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "FILE", self.radice / "logs" / "attivita_ia.jsonl"),
            mock.patch.object(lib, "LIBRERIA", self.radice / "Libreria"),
            mock.patch.object(lib, "DB_PATH", self.radice / "dati" / "catalogo.db"),
        ]
        for p in self.patch:
            p.start()
        attivita._attivi.clear()

    def tearDown(self):
        for p in self.patch:
            p.stop()
        _chiudi_registro()
        self.tmp.cleanup()


class Registro(_ConCartella):

    def test_inizio_avanzamento_fine(self):
        v = attivita.inizia("riassunto", "Riassunto breve", "u1", "Un articolo", "Claude")
        self.assertEqual([x["id"] for x in attivita.in_corso()], [v])
        attivita.progresso(v, "Claude sta scrivendo il riassunto…")
        self.assertEqual(attivita.in_corso()[0]["messaggio"], "Claude sta scrivendo il riassunto…")
        attivita.concludi(v, "fatto", "Riassunto pronto", link="/lettura/u1/riassunto")
        self.assertEqual(attivita.in_corso(), [])
        voce = attivita.elenco("u1")[0]
        self.assertEqual((voce["stato"], voce["link"], voce["messaggio"]), ("fatto", "/lettura/u1/riassunto", "Riassunto pronto"))
        self.assertIn("durata", voce)
        self.assertEqual(attivita.elenco("altro"), [])

    def test_errore_e_risposta_conservati(self):
        v = attivita.inizia("domanda", "Domanda: quanti partecipanti?", "u1", "Art", "Claude", domanda="Quanti?")
        attivita.concludi(v, "fatto", "Risposta pronta", risposta="Tre bambini (p. 2).")
        e = attivita.inizia("scheda", "Scheda procedura", "u1", "Art", "Claude")
        attivita.concludi(e, "errore", "Claude non è collegato", "api_error=no_credential")
        voci = {x["id"]: x for x in attivita.elenco("u1")}
        self.assertEqual(voci[v]["risposta"], "Tre bambini (p. 2).")
        self.assertEqual(voci[v]["domanda"], "Quanti?")
        self.assertEqual((voci[e]["stato"], voci[e]["dettaglio"]), ("errore", "api_error=no_credential"))

    def test_app_chiusa_a_metà_diventa_interrotto(self):
        morto = subprocess.Popen([sys.executable, "-c", "pass"])
        morto.wait()
        attivita.LOG.mkdir(exist_ok=True)
        with open(attivita.FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": "vecchio", "tipo": "riassunto", "etichetta": "Riassunto breve", "uid": "u1",
                                "inizio": "2026-12-08T20:30:00", "stato": "in corso", "pid": morto.pid}) + "\n")
        voce = attivita.elenco("u1")[0]
        self.assertEqual(voce["stato"], "interrotto")
        self.assertIn("chiusa", voce["messaggio"])
        self.assertEqual(attivita.in_corso(), [])


class MotoreClaude(_ConCartella):
    """Il comando vero, con un finto `claude` al posto di quello installato."""

    def setUp(self):
        super().setUp()
        casa = self.radice / "casa"
        self.bin = casa / ".local" / "bin"
        self.bin.mkdir(parents=True)
        self.claude = self.bin / "claude"
        self.claude.write_text(FINTO_CLAUDE.replace("{python}", sys.executable), encoding="utf-8")
        self.claude.chmod(0o755)
        for p in (mock.patch.object(motori, "HOME", casa), mock.patch.object(motori, "BIN", self.bin),
                  mock.patch.object(motori, "PATH_BASE", [str(self.bin), "/usr/bin", "/bin"])):
            p.start()
            self.patch.append(p)
        motori.Claude._versioni.clear()

    def modo(self, m: str) -> None:
        (self.bin / "modo.txt").write_text(m)

    def chiamata(self) -> dict:
        return json.loads((self.bin / "chiamata.json").read_text())

    def test_risposta_e_abbonamento(self):
        self.modo("ok")
        prima = {p.name for p in Path(tempfile.gettempdir()).glob("aba_ia_*")}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-segreta", "CLAUDECODE": "1",
                                          "CLAUDE_CODE_OAUTH_TOKEN": "abbonamento"}):
            r = motori.Claude().chiedi("<documento>\nprova\n</documento>", timeout=30, etichetta="prova")
        self.assertEqual(r, "funziona")
        c = self.chiamata()
        self.assertIsNone(c["env"]["ANTHROPIC_API_KEY"], "la chiave API a consumo non deve passare")
        self.assertIsNone(c["env"]["CLAUDECODE"])
        self.assertEqual(c["env"]["CLAUDE_CODE_OAUTH_TOKEN"], "abbonamento")
        self.assertEqual(c["args"][c["args"].index("--model") + 1], "sonnet")          # predefinito: veloce
        self.assertEqual(json.loads(c["args"][c["args"].index("--settings") + 1]), {"effortLevel": "medium"})
        self.assertEqual(c["args"][c["args"].index("--tools") + 1], "")
        dopo = {p.name for p in Path(tempfile.gettempdir()).glob("aba_ia_*")}
        self.assertEqual(dopo - prima, set(), "la cartella temporanea va tolta")
        log = (motori.LOG / "ia.log").read_text(encoding="utf-8")
        self.assertIn("inizio prova", log)
        self.assertIn("fatto prova", log)

    def test_velocità(self):
        self.modo("ok")
        impostazioni.salva({"claude_modo": "accurato"})
        motori.Claude().chiedi("x", timeout=30)
        a = self.chiamata()["args"]
        self.assertEqual(a[a.index("--model") + 1], "opus")
        self.assertEqual(json.loads(a[a.index("--settings") + 1]), {"effortLevel": "high"})
        impostazioni.salva({"claude_modo": "claude_code"})
        motori.Claude().chiedi("x", timeout=30)
        a = self.chiamata()["args"]
        self.assertNotIn("--model", a)
        self.assertNotIn("--settings", a)

    def test_errori_tradotti(self):
        casi = {"non_collegato": ("non_collegato", "Collega Claude"), "limite": ("limite", "limite"),
                "opzione": ("altro", "unknown option"), "vuoto": ("altro", "vuota")}
        for m, (tipo, frase) in casi.items():
            with self.subTest(m):
                self.modo(m)
                with self.assertRaises(motori.ErroreMotore) as e:
                    motori.Claude().chiedi("x", timeout=30, etichetta=m)
                self.assertEqual(e.exception.tipo, tipo)
                self.assertIn(frase, e.exception.messaggio)
                self.assertTrue(e.exception.dettaglio)
        log = (motori.LOG / "ia.log").read_text(encoding="utf-8")
        self.assertIn("unknown option", log)
        self.assertIn("no_credential", log)

    def test_tempo_scaduto(self):
        self.modo("lento")
        with self.assertRaises(motori.ErroreMotore) as e:
            motori.Claude().chiedi("x", timeout=1)
        self.assertEqual(e.exception.tipo, "tempo")

    def test_stato(self):
        self.modo("collegato")
        s = motori.Claude().stato()
        self.assertTrue(s["collegato"])
        self.assertEqual(s["versione"], "9.9.9 (Claude Code)")
        self.assertFalse(s.get("a_consumo"))
        self.modo("consumo")
        self.assertTrue(motori.Claude().stato()["a_consumo"])
        self.modo("nessuno")
        self.assertFalse(motori.Claude().stato()["collegato"])

    def test_non_installato(self):
        self.claude.unlink()
        with self.assertRaises(motori.ErroreMotore) as e:
            motori.Claude().chiedi("x")
        self.assertIn("non è installato", e.exception.messaggio)


@unittest.skipIf(TestClient is None, "serve httpx: uv run --with httpx …")
class Pagine(_ConCartella):

    def setUp(self):
        super().setUp()
        impostazioni.salva({"report_attivo": False})
        lib.allinea_catalogo()
        pdf = self.radice / "a.pdf"
        testo = ["Method", "Three children with autism participated."] + ["testo dell'articolo " * 12] * 10
        uids = []
        for i, titolo in enumerate(["Primo articolo con PDF", "Secondo articolo con PDF"]):
            pdf.write_bytes(fai_pdf([titolo] + testo))
            c = lib.aggiungi_articolo(pdf, {"title": titolo, "year": 2020 + i, "authors": ["A Rossi"], "journal": "JABA",
                                            "topic": "Mand"})
            uids.append(lib.leggi_meta(c)["id"])
        c = lib.aggiungi_articolo(None, {"title": "Articolo senza PDF", "year": 2019, "authors": ["B Bianchi"],
                                         "journal": "BAP", "topic": "Mand", "abstract": "An abstract."})
        self.uid, self.uid_senza = uids[0], lib.leggi_meta(c)["id"]
        self.c = TestClient(server.app)

    def aspetta(self, jid: str) -> dict:
        for _ in range(100):
            s = self.c.get(f"/api/lavori/{jid}").json()
            if s["stato"] != "in corso":
                return s
            time.sleep(0.1)
        self.fail("il lavoro non finisce")

    def test_filtro_pdf(self):
        h = self.c.get("/libreria").text
        self.assertIn('class="segmenti"', h)
        self.assertEqual(h.count('class="scheda-box"'), 3)
        si = self.c.get("/libreria?pdf=si").text
        self.assertEqual(si.count('class="scheda-box"'), 2)
        self.assertNotIn("Articolo senza PDF", si)
        self.assertIn('value="si" checked', si)
        no = self.c.get("/libreria?pdf=no&raccolta=Mand").text
        self.assertEqual(no.count('class="scheda-box"'), 1)
        self.assertIn("Articolo senza PDF", no)
        self.assertIn('<span class="n">3</span>', no)       # i conteggi restano quelli di tutta la vista
        self.assertIn("Azzera", no)
        # «Da procurare» e «Da verificare» sono voci della stessa fila (i vecchi indirizzi ci portano lì)
        proc = self.c.get("/libreria?stato=procurare").text
        self.assertIn('value="no" checked', proc)
        self.assertEqual(proc.count('class="scheda-box"'), 1)
        self.assertIn("Cerco di nuovo i PDF gratuiti?", proc)
        self.assertNotIn('value="verificare"', h)                # nessuno da verificare: la voce non c'è
        lib.aggiorna_articolo(lib.articolo(self.uid)["cartella"], {"da_verificare": True})
        ver = self.c.get("/libreria?stato=verificare").text
        self.assertIn('value="verificare" checked', ver)
        self.assertEqual(ver.count('class="scheda-box"'), 1)
        self.assertEqual(self.c.get("/libreria?pdf=boh").text.count('class="scheda-box"'), 3)

    def test_filtri_agente(self):
        """Riassunto, PDF in italiano e procedura: un segno sulla scheda e un filtro in Libreria."""
        a = lib.articolo(self.uid)
        cartella = lib.LIBRERIA / a["cartella"]
        (cartella / "riassunto.md").write_text("# Riassunto", encoding="utf-8")
        (cartella / "scheda-procedura.md").write_text("# Scheda", encoding="utf-8")
        (cartella / "traduzione.md").write_text("vecchia traduzione in testo", encoding="utf-8")
        meta = lib.leggi_meta(cartella)
        meta["traduzione"] = {"creato": "2026-12-01T10:00:00"}
        lib.scrivi_meta(cartella, meta)
        lib.registra(cartella, meta)
        a = lib.articolo(self.uid)
        self.assertEqual((a["ha_riassunto"], a["ha_traduzione"], a["ha_scheda"]), (1, 0, 1))   # la vecchia traduzione non conta
        (cartella / "Studio").mkdir()
        (cartella / "Studio" / "italiano.pdf").write_bytes(fai_pdf(["Pagina in italiano"]))
        meta["traduzione_pdf"] = {"creato": "2026-12-02T10:00:00"}
        lib.scrivi_meta(cartella, meta)
        lib.registra(cartella, meta)
        self.assertEqual(lib.articolo(self.uid)["ha_traduzione"], 1)
        h = self.c.get("/libreria").text
        self.assertEqual(h.count('class="segno s-riassunto"'), 1)
        self.assertEqual(h.count('class="segno s-italiano"'), 1)
        self.assertEqual(h.count('class="segno s-procedura"'), 1)
        for filtro in ("riassunto", "traduzione", "procedura"):
            r = self.c.get(f"/libreria?agente={filtro}").text
            self.assertEqual(r.count('class="scheda-box"'), 1, filtro)
            self.assertIn(f'value="{filtro}" checked', r)
        self.assertEqual(self.c.get("/libreria?agente=riassunto&pdf=no").text.count('class="scheda-box"'), 0)
        # la vecchia traduzione in testo non si apre più: si torna all'articolo
        r = self.c.get(f"/lettura/{self.uid}/traduzione", follow_redirects=False)
        self.assertEqual(r.headers["location"], f"/articolo/{self.uid}")
        self.assertEqual(self.c.post(f"/api/ia/{self.uid}/traduzione", json={}).status_code, 404)
        art = self.c.get(f"/articolo/{self.uid}").text
        self.assertNotIn("Solo abstract", art)
        self.assertIn("PDF in italiano", art)

    def test_catalogo_vecchio_si_ricostruisce(self):
        with lib.connetti() as con:
            con.execute("UPDATE info SET valore = '1' WHERE chiave = 'versione'")
        self.assertFalse(lib.catalogo_allineato())
        lib.allinea_catalogo()
        self.assertTrue(lib.catalogo_allineato())
        self.assertEqual(len(lib.cerca_articoli()), 3)

    def test_menu_e_dashboard(self):
        d = self.c.get("/")
        self.assertEqual(d.status_code, 200, d.text)
        h = d.text
        self.assertIn('class="tasto-casa attivo"', h)
        self.assertNotIn('class="ricerca-grande"', h)            # una Dashboard vera: niente barra di ricerca
        for voce in ("Sto studiando", "La tua lettura", "Novità dalle riviste", "Pannello utilizzo agente"):
            self.assertIn(voce, h)
        nav = h[h.index('<aside class="laterale">'):h.index("</aside>")]
        ordine = [nav.index(x) for x in ('href="/libreria"', 'class="voce-raccolte"', 'href="/studio"', 'href="/report"',
                                         'href="/cerca"', 'href="/agente"', 'href="/impostazioni"')]
        self.assertEqual(ordine, sorted(ordine))
        for vecchia in ("Riassunti e traduzioni", "Importa PDF", "Da sistemare", "Cerca nuovi articoli", "Tutta la libreria"):
            self.assertNotIn(vecchia, nav)
        self.assertEqual(self.c.get("/elaborazioni", follow_redirects=False).headers["location"], "/libreria?agente=riassunto")
        ag = self.c.get("/agente").text
        self.assertIn("Il tuo piano Claude", ag)
        self.assertIn("Riassumi tutta una raccolta", ag)
        self.assertIn("Importa PDF", self.c.get("/libreria").text)

    def test_riassunto_lascia_traccia(self):
        jid = self.c.post(f"/api/ia/{self.uid}/riassunto", json={"lunghezza": "breve"}).json()["lavoro"]
        s = self.aspetta(jid)
        self.assertEqual(s["stato"], "fatto")
        self.assertIn("trascorsi", s)
        v = self.c.get(f"/api/ia/attivita?uid={self.uid}").json()["voci"][0]
        self.assertEqual((v["id"], v["tipo"], v["stato"], v["link"]), (jid, "riassunto", "fatto", f"/lettura/{self.uid}/riassunto"))
        self.assertEqual(v["etichetta"], "Riassunto breve")
        art = self.c.get(f"/articolo/{self.uid}").text
        self.assertIn("Ultime richieste per questo articolo", art)
        self.assertIn("Estrai la procedura", art)
        el = self.c.get("/agente").text
        self.assertIn("Registro dell'agente", el)
        self.assertIn("Primo articolo con PDF", el)
        self.assertIn("Primo articolo con PDF", self.c.get("/libreria?agente=riassunto").text)

    def test_errore_visibile(self):
        with mock.patch.dict(os.environ, {"ABA_SIMULATO_ERRORE": "non_collegato"}):
            jid = self.c.post(f"/api/ia/{self.uid}/riassunto", json={}).json()["lavoro"]
            s = self.aspetta(jid)
        self.assertEqual(s["stato"], "errore")
        self.assertIn("non è collegato", s["messaggio"])
        self.assertEqual(s["dettaglio"], "errore di prova")
        v = attivita.elenco(self.uid)[0]
        self.assertEqual((v["stato"], v["dettaglio"]), ("errore", "errore di prova"))
        self.assertIn("non riuscito", (motori.LOG / "ia.log").read_text(encoding="utf-8"))
        self.assertIn("Non riuscito", self.c.get(f"/articolo/{self.uid}").text)

    def test_lavoro_in_corso_visibile_ovunque(self):
        with mock.patch.dict(os.environ, {"ABA_SIMULATO_ATTESA": "1.5"}):
            jid = self.c.post(f"/api/ia/{self.uid}/scheda").json()["lavoro"]
            time.sleep(0.3)
            altra = self.c.get("/libreria").text
            self.assertIn('class="ia-indicatore "', altra)                 # visibile, non nascosto
            self.assertIn('"etichetta": "Scheda procedura per Misurazioni"', altra)
            art = self.c.get(f"/articolo/{self.uid}").text
            self.assertIn(f'seguiIA("{jid}", "scheda")', art)              # tornando sull'articolo lo riprende
            self.aspetta(jid)
        self.assertIn('class="ia-indicatore nascosto"', self.c.get("/libreria").text)
        self.assertEqual(attivita.elenco(self.uid)[0]["link"], f"/scheda/{self.uid}")

    def test_domanda_conservata(self):
        jid = self.c.post(f"/api/ia/{self.uid_senza}/chiedi", json={"preset": "semplice"}).json()["lavoro"]
        self.assertEqual(self.aspetta(jid)["stato"], "fatto")
        v = attivita.elenco(self.uid_senza)[0]
        self.assertEqual(v["etichetta"], "Spiegamelo in parole semplici")
        self.assertTrue(v["risposta"])
        self.assertIn("Salva come nota", self.c.get(f"/articolo/{self.uid_senza}").text)

    def test_scelta_velocità(self):
        self.assertEqual(self.c.post("/api/impostazioni", json={"claude_modo": "accurato"}).status_code, 200)
        self.assertEqual(impostazioni.leggi()["claude_modo"], "accurato")
        self.assertEqual(self.c.post("/api/impostazioni", json={"claude_modo": "turbo"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
