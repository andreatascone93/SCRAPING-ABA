"""Prove dell'accesso da fuori casa (Cloudflare Tunnel + Access). Si lanciano con:

    ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest discover -s tests

Niente rete e niente Cloudflare: i gettoni di login sono firmati qui con una chiave di prova, e `launchctl`
è finto. Si controlla che dal Mac si entri liberamente, che da fuori entri solo chi ha un login valido per
questa app e con un'email autorizzata, e che le azioni che aprono programmi sul Mac da fuori siano rifiutate.
"""

from __future__ import annotations

import os
import plistlib
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import jwt  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

import accesso  # noqa: E402
import attivita  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import motori  # noqa: E402
import pianifica  # noqa: E402
from aiuti import fai_pdf  # noqa: E402

try:
    import httpx  # noqa: F401
    from fastapi.testclient import TestClient
    import server
except ImportError:          # pragma: no cover - senza httpx si saltano solo le prove delle pagine
    TestClient = None

SQUADRA = "squadradiprova.cloudflareaccess.com"
AUD = "a" * 64
EMAIL = "andrea@esempio.it"
INDIRIZZO = "libreria.esempio.it"
CHIAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CHIAVE_ALTRUI = rsa.generate_private_key(public_exponent=65537, key_size=2048)
TOKEN_TUNNEL = "eyJ" + "x" * 150


def gettone(chiave=CHIAVE, kid="chiave-1", **modifiche) -> str:
    adesso = int(time.time())
    dati = {"aud": [AUD], "iss": f"https://{SQUADRA}", "email": EMAIL, "iat": adesso, "nbf": adesso,
            "exp": adesso + 600, "sub": "utente-1", "type": "app"}
    dati.update(modifiche)
    return jwt.encode({k: v for k, v in dati.items() if v is not None}, chiave, algorithm="RS256",
                      headers={"kid": kid})


def da_cloudflare(token: str | None = None, **altre) -> dict:
    """Le intestazioni di una richiesta che arriva dal tunnel."""
    h = {"host": INDIRIZZO, "cf-ray": "8f0000000000-MXP", "cf-connecting-ip": "203.0.113.7", **altre}
    if token is not None:
        h["cf-access-jwt-assertion"] = token
    return h


class _Launchctl:
    """Finto launchctl: ricorda i comandi e quali agenti sono caricati."""

    def __init__(self):
        self.caricati: set[str] = set()
        self.comandi: list[tuple] = []

    def __call__(self, *args):
        self.comandi.append(args)
        esito = 0
        if args[0] == "bootstrap":
            self.caricati.add(Path(args[2]).stem)
        elif args[0] == "bootout":
            self.caricati.discard(args[1].split("/")[-1])
        elif args[0] == "print":
            esito = 0 if args[1].split("/")[-1] in self.caricati else 113
        return subprocess.CompletedProcess(args, esito, "", "")


class _ConCartella(unittest.TestCase):
    """Impostazioni, libreria, token e agenti in una cartella temporanea."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        (self.radice / "Libreria").mkdir()
        self.launchctl = _Launchctl()
        self.scaricamenti = 0

        def chiavi(squadra):
            self.scaricamenti += 1
            if squadra != SQUADRA:
                raise OSError("squadra sconosciuta")
            return {"chiave-1": CHIAVE.public_key()}

        self.patch = [
            mock.patch.object(impostazioni, "FILE", self.radice / "impostazioni.json"),
            mock.patch.object(motori, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "LOG", self.radice / "logs"),
            mock.patch.object(attivita, "FILE", self.radice / "logs" / "attivita_ia.jsonl"),
            mock.patch.object(lib, "LIBRERIA", self.radice / "Libreria"),
            mock.patch.object(lib, "DB_PATH", self.radice / "dati" / "catalogo.db"),
            mock.patch.object(accesso, "FILE_TOKEN", self.radice / "dati" / "tunnel-token"),
            mock.patch.object(accesso, "_scarica_chiavi", chiavi),
            mock.patch.object(accesso, "CAFFEINATE", str(self.radice / "non-c-e")),
            mock.patch.object(pianifica, "AGENTI", self.radice / "LaunchAgents"),
            mock.patch.object(pianifica, "BASE_DIR", self.radice),
            mock.patch.object(pianifica, "_launchctl", self.launchctl),
            mock.patch.object(pianifica, "trova_cloudflared", lambda: "/opt/homebrew/bin/cloudflared"),
            mock.patch.dict(os.environ, {pianifica.VAR_AGENTE: ""}),
        ]
        for p in self.patch:
            p.start()
        accesso.svuota_chiavi()
        attivita._attivi.clear()

    def tearDown(self):
        for p in self.patch:
            p.stop()
        accesso.svuota_chiavi()
        self.tmp.cleanup()

    def accendi(self, **altre):
        impostazioni.salva({"fuori_attivo": True, "fuori_indirizzo": INDIRIZZO, "fuori_squadra": SQUADRA,
                            "fuori_aud": AUD, "fuori_email": [EMAIL], **altre})


class Gettone(_ConCartella):

    def setUp(self):
        super().setUp()
        self.accendi()
        self.conf = accesso.configurazione()

    def rifiutato(self, token: str) -> str:
        with self.assertRaises(accesso.AccessoNegato) as e:
            accesso.verifica_gettone(token, self.conf)
        return str(e.exception)

    def test_login_valido(self):
        self.assertEqual(accesso.verifica_gettone(gettone(), self.conf), EMAIL)
        self.assertEqual(accesso.verifica_gettone(gettone(email="Andrea@Esempio.IT"), self.conf), EMAIL)

    def test_login_di_un_altra_app_o_squadra(self):
        self.assertIn("non è valido", self.rifiutato(gettone(aud=["b" * 64])))
        self.assertIn("non è valido", self.rifiutato(gettone(iss="https://altra.cloudflareaccess.com")))

    def test_login_scaduto(self):
        self.assertIn("scaduto", self.rifiutato(gettone(exp=int(time.time()) - 3600)))

    def test_firma_falsa(self):
        self.assertIn("non è valido", self.rifiutato(gettone(chiave=CHIAVE_ALTRUI)))
        self.assertIn("squadra", self.rifiutato(gettone(chiave=CHIAVE_ALTRUI, kid="chiave-inventata")))

    def test_senza_firma_o_illeggibile(self):
        senza_firma = jwt.encode({"aud": [AUD], "email": EMAIL, "exp": int(time.time()) + 600}, None,
                                 algorithm="none", headers={"kid": "chiave-1"})
        self.assertIn("tipo previsto", self.rifiutato(senza_firma))
        self.assertIn("leggibile", self.rifiutato("non-è-un-gettone"))
        self.assertIn("Manca", self.rifiutato(""))

    def test_email_non_autorizzata(self):
        self.assertIn("email", self.rifiutato(gettone(email="estraneo@esempio.it")))
        self.assertIn("email", self.rifiutato(gettone(email=None)))      # gettoni di servizio: nessuna persona

    def test_senza_scadenza(self):
        self.assertIn("non è valido", self.rifiutato(gettone(exp=None)))

    def test_chiave_sconosciuta_non_fa_riscaricare_a_raffica(self):
        accesso.verifica_gettone(gettone(), self.conf)
        for _ in range(5):
            self.rifiutato(gettone(chiave=CHIAVE_ALTRUI, kid="chiave-inventata"))
        self.assertEqual(self.scaricamenti, 1)

    def test_cloudflare_irraggiungibile(self):
        with mock.patch.object(accesso, "_scarica_chiavi", side_effect=OSError("rete assente")):
            self.assertIn("Riprova", self.rifiutato(gettone()))


class ChiBussa(unittest.TestCase):

    def test_dal_mac(self):
        for host in ("127.0.0.1:8510", "localhost:8510", "[::1]:8510", "127.0.0.1"):
            self.assertFalse(accesso.da_fuori(8510, {"host": host}), host)

    def test_da_fuori(self):
        self.assertTrue(accesso.da_fuori(accesso.PORTA_FUORI, {"host": "127.0.0.1:8511"}))      # porta del tunnel
        self.assertTrue(accesso.da_fuori(8510, {"host": "127.0.0.1:8510", "cf-ray": "x"}))     # passata da Cloudflare
        self.assertTrue(accesso.da_fuori(8510, {"host": "127.0.0.1:8510", "x-forwarded-for": "1.2.3.4"}))
        self.assertTrue(accesso.da_fuori(8510, {"host": "sito-qualunque.example:8510"}))        # DNS rebinding
        self.assertTrue(accesso.da_fuori(8510, {}))

    def test_origine(self):
        self.assertTrue(accesso.stessa_origine({"host": "127.0.0.1:8510", "origin": "http://127.0.0.1:8510"}))
        self.assertTrue(accesso.stessa_origine({"host": "127.0.0.1:8510"}))
        self.assertFalse(accesso.stessa_origine({"host": "127.0.0.1:8510", "origin": "https://sito-qualunque.example"}))
        self.assertFalse(accesso.stessa_origine({"host": "127.0.0.1:8510", "origin": "null"}))
        self.assertFalse(accesso.stessa_origine({"host": "127.0.0.1:8510", "sec-fetch-site": "cross-site"}))
        self.assertTrue(accesso.stessa_origine({"host": "127.0.0.1:8511", "origin": f"https://{INDIRIZZO}"}, INDIRIZZO))

    def test_dati_ripuliti(self):
        self.assertEqual(accesso.dominio_squadra("https://SquadraDiProva.cloudflareaccess.com/"), SQUADRA)
        self.assertEqual(accesso.dominio_squadra("squadradiprova"), SQUADRA)
        self.assertEqual(accesso.dominio_squadra("sito-qualunque.example/x"), "")
        self.assertEqual(accesso.pulisci_indirizzo("https://Libreria.Esempio.it/pagina"), INDIRIZZO)
        self.assertEqual(accesso.pulisci_indirizzo("localhost"), "")
        self.assertEqual(accesso.pulisci_email("A@b.it, c@d.com; non-email"), ["a@b.it", "c@d.com"])
        self.assertEqual(accesso.estrai_token(f"sudo cloudflared service install {TOKEN_TUNNEL}"), TOKEN_TUNNEL)
        self.assertEqual(accesso.estrai_token("ciao"), "")


@unittest.skipIf(TestClient is None, "serve httpx")
class Pagine(_ConCartella):

    def setUp(self):
        super().setUp()
        impostazioni.salva({"report_attivo": False})
        lib.allinea_catalogo()
        pdf = self.radice / "a.pdf"
        pdf.write_bytes(fai_pdf(["Un articolo con PDF", "Method", "Three children participated."] + ["testo " * 30] * 10))
        c = lib.aggiungi_articolo(pdf, {"title": "Un articolo con PDF", "year": 2021, "authors": ["A Rossi"],
                                        "journal": "JABA", "topic": "Mand"})
        self.uid = lib.leggi_meta(c)["id"]
        self.c = TestClient(server.app)

    # ---- dal Mac -------------------------------------------------------------------------------------------

    def test_dal_mac_nessun_login(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('class="da-fuori"', r.text)
        self.assertNotIn("no-store", r.headers.get("cache-control", ""))
        self.assertEqual(self.c.get(f"/articolo/{self.uid}").status_code, 200)
        self.assertEqual(self.c.post("/api/raccolte", json={"nome": "Tact"}).status_code, 200)

    def test_un_altro_sito_non_comanda_l_app(self):
        r = self.c.post("/api/raccolte", json={"nome": "Intrusa"}, headers={"origin": "https://sito-qualunque.example"})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("Intrusa", lib.elenco_topic())
        r = self.c.post("/api/raccolte", json={"nome": "Mia"}, headers={"origin": "http://testserver"})
        self.assertEqual(r.status_code, 200)

    def test_nome_del_mac_falsificato(self):
        r = self.c.get("/", headers={"host": "sito-qualunque.example:8510"})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("Un articolo con PDF", r.text)

    # ---- da fuori ------------------------------------------------------------------------------------------

    def test_da_fuori_spento(self):
        r = self.c.get("/", headers=da_cloudflare(gettone()))
        self.assertEqual(r.status_code, 403)
        self.assertIn("spento", r.text)
        self.assertNotIn("Un articolo con PDF", r.text)

    def test_da_fuori_senza_login(self):
        self.accendi()
        for percorso in ("/", "/libreria", f"/articolo/{self.uid}", f"/file/{self.uid}.pdf", "/impostazioni"):
            r = self.c.get(percorso, headers=da_cloudflare())
            self.assertEqual(r.status_code, 403, percorso)
            self.assertNotIn("Un articolo con PDF", r.text)
        r = self.c.get("/api/stato", headers=da_cloudflare())
        self.assertEqual((r.status_code, r.json()["app"]), (403, "ABA Libreria"))
        self.assertEqual(self.c.get("/static/app.js", headers=da_cloudflare()).status_code, 403)

    def test_da_fuori_con_login(self):
        self.accendi()
        r = self.c.get("/", headers=da_cloudflare(gettone()))
        self.assertEqual(r.status_code, 200)
        self.assertIn('class="da-fuori"', r.text)
        self.assertIn(EMAIL, r.text)
        self.assertIn("/cdn-cgi/access/logout", r.text)
        self.assertEqual(r.headers["cache-control"], "private, no-store")
        pdf = self.c.get(f"/file/{self.uid}.pdf", headers=da_cloudflare(gettone()))
        self.assertEqual((pdf.status_code, pdf.headers["cache-control"]), (200, "private, no-store"))
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        pagina = self.c.get(f"/articolo/{self.uid}", headers=da_cloudflare(gettone())).text
        self.assertIn("Apri il PDF", pagina)

    def test_da_fuori_login_sbagliato(self):
        self.accendi()
        for token in (gettone(chiave=CHIAVE_ALTRUI), gettone(aud=["b" * 64]), gettone(email="estraneo@esempio.it"),
                      gettone(exp=int(time.time()) - 3600)):
            r = self.c.get("/libreria", headers=da_cloudflare(token))
            self.assertEqual(r.status_code, 403)
            self.assertNotIn("Un articolo con PDF", r.text)

    def test_il_login_non_vale_nel_cookie(self):
        self.accendi()
        r = self.c.get("/", headers=da_cloudflare(cookie=f"CF_Authorization={gettone()}"))
        self.assertEqual(r.status_code, 403)

    def test_da_fuori_non_si_aprono_programmi_sul_mac(self):
        self.accendi()
        h = da_cloudflare(gettone(), origin=f"https://{INDIRIZZO}")
        with mock.patch.object(server.subprocess, "run") as esegui, mock.patch.object(server.subprocess, "Popen") as avvia:
            for percorso in (f"/api/articolo/{self.uid}/apri", "/api/apri-cartella", f"/api/articolo/{self.uid}/apri-copia",
                             "/api/libreria/scegli", "/api/ia/registro/apri", "/api/motori/claude/collega",
                             f"/api/esporta/{self.uid}/riassunto", "/api/accesso/prova",
                             "/api/aggiornamenti/installa", "/api/aggiornamenti/riavvia"):
                r = self.c.post(percorso, json={}, headers=h)
                self.assertEqual(r.status_code, 409, percorso)
                self.assertIn("solo dal Mac", r.json()["detail"])
            r = self.c.post("/api/libreria/cambia", json={"percorso": str(self.radice / "Altra"), "modo": "usa"}, headers=h)
            self.assertEqual(r.status_code, 409)
            esegui.assert_not_called()
            avvia.assert_not_called()
        self.assertEqual(lib.LIBRERIA, self.radice / "Libreria")

    def test_da_fuori_non_si_cambia_chi_entra(self):
        self.accendi()
        h = da_cloudflare(gettone(), origin=f"https://{INDIRIZZO}")
        r = self.c.post("/api/accesso", json={"email": "estraneo@esempio.it", "attivo": True}, headers=h)
        self.assertEqual(r.status_code, 409)
        r = self.c.post("/api/impostazioni", json={"fuori_email": ["estraneo@esempio.it"], "fuori_attivo": False}, headers=h)
        self.assertEqual(accesso.configurazione()["email"], [EMAIL])
        self.assertTrue(accesso.configurazione()["attivo"])
        pagina = self.c.get("/impostazioni", headers=da_cloudflare(gettone())).text
        self.assertNotIn('id="fuori_token"', pagina)
        self.assertNotIn(AUD, pagina)

    def test_da_fuori_richiesta_da_un_altro_sito(self):
        self.accendi()
        r = self.c.post("/api/raccolte", json={"nome": "Intrusa"},
                        headers=da_cloudflare(gettone(), origin="https://sito-qualunque.example"))
        self.assertEqual(r.status_code, 403)
        r = self.c.post("/api/raccolte", json={"nome": "Da fuori"},
                        headers=da_cloudflare(gettone(), origin=f"https://{INDIRIZZO}"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("Da fuori", lib.elenco_topic())

    # ---- impostazioni --------------------------------------------------------------------------------------

    def dati(self, **altri) -> dict:
        return {"indirizzo": f"https://{INDIRIZZO}/", "squadra": "squadradiprova", "aud": AUD, "email": EMAIL,
                "sveglio": True, "attivo": True, "token": f"sudo cloudflared service install {TOKEN_TUNNEL}", **altri}

    def test_accendere_senza_dati(self):
        r = self.c.post("/api/accesso", json={"attivo": True, "indirizzo": INDIRIZZO})
        self.assertEqual(r.status_code, 400)
        self.assertIn("manca ancora", r.json()["errore"])
        self.assertFalse(accesso.configurazione()["attivo"])
        self.assertEqual(accesso.configurazione()["indirizzo"], INDIRIZZO)      # quello che c'era è stato salvato
        self.assertEqual(self.launchctl.caricati, set())

    def test_accendere_e_spegnere(self):
        r = self.c.post("/api/accesso", json=self.dati())
        self.assertEqual(r.status_code, 200, r.text)
        stato = r.json()["stato"]
        self.assertTrue(stato["attivo"] and stato["tunnel"] and stato["server"] and stato["token"])
        self.assertEqual((stato["indirizzo"], stato["squadra"], stato["email"]), (INDIRIZZO, SQUADRA, [EMAIL]))
        # il token sta in un file che legge solo il proprietario, e non finisce da nessun'altra parte
        self.assertEqual(accesso.FILE_TOKEN.read_text().strip(), TOKEN_TUNNEL)
        self.assertEqual(stat.S_IMODE(accesso.FILE_TOKEN.stat().st_mode), 0o600)
        self.assertNotIn(TOKEN_TUNNEL, impostazioni.FILE.read_text())
        self.assertNotIn(TOKEN_TUNNEL, r.text)
        tunnel = plistlib.loads((pianifica.AGENTI / "com.abalibreria.tunnel.plist").read_bytes())
        self.assertEqual(tunnel["ProgramArguments"], ["/opt/homebrew/bin/cloudflared", "tunnel", "--no-autoupdate", "run",
                                                      "--token-file", str(accesso.FILE_TOKEN)])
        self.assertNotIn(TOKEN_TUNNEL, str(tunnel))
        app = plistlib.loads((pianifica.AGENTI / "com.abalibreria.server.plist").read_bytes())
        self.assertEqual(app["ProgramArguments"][-2:], [str(self.radice / "app" / "server.py"), "--attendi"])
        self.assertTrue(app["KeepAlive"] and app["RunAtLoad"])
        # Claude Code ritrova il login dell'abbonamento solo se sa chi è l'utente del Mac
        self.assertTrue({"HOME", "PATH", "USER", "LOGNAME", "SHELL"} <= set(app["EnvironmentVariables"]))
        self.assertEqual(app["EnvironmentVariables"][pianifica.VAR_AGENTE], "1")
        pagina = self.c.get("/impostazioni").text
        self.assertIn(INDIRIZZO, pagina)
        self.assertNotIn(TOKEN_TUNNEL, pagina)
        # e adesso da fuori si entra
        self.assertEqual(self.c.get("/", headers=da_cloudflare(gettone())).status_code, 200)

        r = self.c.post("/api/accesso", json={"attivo": False})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["stato"]["attivo"] or r.json()["stato"]["tunnel"] or r.json()["stato"]["server"])
        self.assertFalse((pianifica.AGENTI / "com.abalibreria.tunnel.plist").exists())
        self.assertEqual(self.c.get("/", headers=da_cloudflare(gettone())).status_code, 403)
        self.assertEqual(accesso.FILE_TOKEN.read_text().strip(), TOKEN_TUNNEL)      # il token resta per la prossima volta

    def test_salvare_di_nuovo_non_riavvia_l_app_in_sottofondo(self):
        self.c.post("/api/accesso", json=self.dati())
        self.launchctl.comandi.clear()
        r = self.c.post("/api/accesso", json={"attivo": True, "email": f"{EMAIL}, seconda@esempio.it"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(accesso.configurazione()["email"], [EMAIL, "seconda@esempio.it"])
        toccati = [c[-1] for c in self.launchctl.comandi if c[0] in ("bootout", "bootstrap")]
        self.assertFalse([c for c in toccati if "com.abalibreria.server" in c], toccati)

    def test_spegnere_dall_app_in_sottofondo_non_la_ferma(self):
        self.c.post("/api/accesso", json=self.dati())
        self.launchctl.comandi.clear()
        with mock.patch.dict(os.environ, {pianifica.VAR_AGENTE: "1"}):
            r = self.c.post("/api/accesso", json={"attivo": False})
        self.assertEqual(r.status_code, 200)
        fermati = [c[1] for c in self.launchctl.comandi if c[0] == "bootout"]
        self.assertEqual([f.split("/")[-1] for f in fermati], ["com.abalibreria.tunnel"])
        self.assertFalse((pianifica.AGENTI / "com.abalibreria.server.plist").exists())      # non riparte al prossimo login

    def test_senza_cloudflared(self):
        with mock.patch.object(pianifica, "trova_cloudflared", lambda: None):
            r = self.c.post("/api/accesso", json=self.dati())
        self.assertEqual(r.status_code, 500)
        self.assertIn("cloudflared", r.json()["errore"])
        self.assertFalse(accesso.configurazione()["attivo"])
        self.assertEqual(self.launchctl.caricati, set())

    def test_dati_sbagliati(self):
        self.assertEqual(self.c.post("/api/accesso", json={"indirizzo": "non un indirizzo"}).status_code, 400)
        self.assertEqual(self.c.post("/api/accesso", json={"squadra": "sito-qualunque.example/x"}).status_code, 400)
        self.assertEqual(self.c.post("/api/accesso", json={"token": "troppo-corto"}).status_code, 400)

    def test_prova_da_fuori(self):
        self.accendi()

        class R:
            def __init__(self, codice, location="", testo=""):
                self.status_code, self.headers, self.text = codice, {"location": location}, testo

        casi = [(R(302, f"https://{SQUADRA}/cdn-cgi/access/login/{INDIRIZZO}"), True, "chiede il login"),
                (R(403, testo='{"errore":"…","app":"ABA Libreria"}'), False, "senza passare dal login"),
                (R(200, testo='{"ok":true,"app":"ABA Libreria"}'), False, "manca la protezione"),
                (R(530), False, "non raggiunge il Mac"),
                (R(302, "https://sito-qualunque.example/"), False, "inattesa")]
        for risposta, ok, frase in casi:
            with mock.patch.object(accesso.requests, "get", return_value=risposta):
                esito = self.c.post("/api/accesso/prova", json={}).json()
            self.assertEqual(esito["ok"], ok, frase)
            self.assertIn(frase, esito["messaggio"])


@unittest.skipIf(TestClient is None, "serve httpx")
class DuePorte(_ConCartella):
    """Il server vero: sulla porta di casa si entra, su quella del tunnel solo con il login."""

    def test_porta_del_tunnel(self):
        import requests
        import uvicorn
        impostazioni.salva({"report_attivo": False})
        casa, tunnel = server._presa(0), server._presa(0)
        porta_casa, porta_tunnel = casa.getsockname()[1], tunnel.getsockname()[1]
        with mock.patch.object(accesso, "PORTA_FUORI", porta_tunnel):
            s = uvicorn.Server(uvicorn.Config(server.app, log_level="error"))
            filo = threading.Thread(target=s.run, kwargs={"sockets": [casa, tunnel]}, daemon=True)
            filo.start()
            try:
                for _ in range(100):
                    if s.started:
                        break
                    time.sleep(0.05)
                diretto = requests.Session()
                diretto.trust_env = False        # niente proxy: parlo con questo computer
                self.assertEqual(diretto.get(f"http://127.0.0.1:{porta_casa}/api/stato", timeout=5).status_code, 200)
                # stessa richiesta, identica, ma sulla porta del tunnel: senza login non passa
                self.assertEqual(diretto.get(f"http://127.0.0.1:{porta_tunnel}/api/stato", timeout=5).status_code, 403)
                self.accendi()
                r = diretto.get(f"http://127.0.0.1:{porta_tunnel}/api/stato", timeout=5,
                                headers={"Cf-Access-Jwt-Assertion": gettone()})
                self.assertEqual(r.status_code, 200)
                r = diretto.get(f"http://127.0.0.1:{porta_tunnel}/api/stato", timeout=5,
                                headers={"Cf-Access-Jwt-Assertion": gettone(chiave=CHIAVE_ALTRUI)})
                self.assertEqual(r.status_code, 403)
            finally:
                s.should_exit = True
                filo.join(timeout=10)


if __name__ == "__main__":
    unittest.main()
