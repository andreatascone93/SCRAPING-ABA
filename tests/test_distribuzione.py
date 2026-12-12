"""Prove della distribuzione: sito costruito, installazione degli aggiornamenti, protezioni del server locale.

    ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest discover -s tests

Niente rete: il "sito" è una cartella costruita da `sito/costruisci.py` e le richieste HTTP sono finte.
La prova completa con l'installatore vero (`sito/installa.sh`) è descritta in `docs/distribuzione.md`.
"""

from __future__ import annotations

import io
import json
import os
import plistlib
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(REPO / "sito"))

import aggiornamenti  # noqa: E402
import costruisci  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import motori  # noqa: E402
import pianifica  # noqa: E402
import sicurezza  # noqa: E402

try:
    import httpx  # noqa: F401  (serve a TestClient)
    from fastapi.testclient import TestClient
    import server
except ImportError:          # pragma: no cover
    TestClient = None

SITO = "https://aba-libreria.prova.workers.dev"


def costruisci_sito(cartella: Path, versione: str) -> dict:
    return costruisci.costruisci(SITO, cartella, versione=versione, anche_con_modifiche=True)


class FintoSito:
    """Risponde a requests.get con i file di una cartella costruita da costruisci.py."""

    def __init__(self, cartella: Path):
        self.cartella = cartella
        self.richieste: list[str] = []

    def __call__(self, url, **kw):
        self.richieste.append(url)
        assert url.startswith(SITO + "/"), url
        f = self.cartella / url[len(SITO) + 1:]
        return _Risposta(f.read_bytes() if f.is_file() else None)


class _Risposta:
    def __init__(self, corpo: bytes | None):
        self.corpo, self.status_code = corpo, (200 if corpo is not None else 404)
        self.headers = {"content-length": str(len(corpo or b""))}

    def raise_for_status(self):
        if self.corpo is None:
            import requests
            raise requests.HTTPError("404")

    def json(self):
        return json.loads(self.corpo)

    def iter_content(self, n):
        for i in range(0, len(self.corpo), n):
            yield self.corpo[i:i + n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


# --------------------------------------------------------------------------- #

class Sito(unittest.TestCase):
    """Quello che finisce sul sito pubblico."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dist = Path(cls.tmp.name) / "dist"
        cls.annuncio = costruisci_sito(cls.dist, "2026.12.12.5")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_file_del_sito(self):
        nomi = sorted(p.name for p in self.dist.iterdir())
        self.assertEqual(nomi, sorted(["_headers", "aba-libreria-2026.12.12.5.tar.gz", "icona.png", "index.html",
                                       "installa.sh", "versione.json", "versione.txt"]))
        v = json.loads((self.dist / "versione.json").read_text())
        self.assertEqual((v["versione"], v["file"]), ("2026.12.12.5", "aba-libreria-2026.12.12.5.tar.gz"))
        self.assertNotIn("sito", v)
        riga = (self.dist / "versione.txt").read_text().split()
        self.assertEqual(riga, [v["file"], v["sha256"], v["versione"]])
        for nome in ("index.html", "installa.sh"):
            testo = (self.dist / nome).read_text()
            self.assertNotRegex(testo, r"__[A-Z]+__", nome)
            self.assertIn(f"{SITO}/installa.sh", testo)

    def test_archivio_solo_programma(self):
        with tarfile.open(self.dist / self.annuncio["file"]) as t:
            nomi = t.getnames()
            dist = json.loads(t.extractfile("aba-libreria/distribuzione.json").read())
            eseguibile = t.getmember("aba-libreria/ABA Libreria.app/Contents/MacOS/ABA Libreria")
        self.assertTrue(all(n == "aba-libreria" or n.startswith("aba-libreria/") for n in nomi))
        primi = {n.split("/")[1] for n in nomi if n.count("/") >= 1}
        self.assertEqual(primi, set(aggiornamenti.FILE_PROGRAMMA))
        for vietato in ("Libreria", "dati", "logs", "Report", "impostazioni.json", "tests", "test", "sito", ".git"):
            self.assertNotIn(vietato, primi)
        self.assertEqual((dist["versione"], dist["sito"]), ("2026.12.12.5", SITO))
        self.assertTrue(eseguibile.mode & 0o100)

    def test_indirizzo_non_valido(self):
        with self.assertRaises(SystemExit):
            costruisci.costruisci("http://sito-qualunque.example", Path(self.tmp.name) / "x", anche_con_modifiche=True)

    def test_versione_cresce_con_i_commit(self):
        v, data = costruisci.versione_da_git("HEAD")
        self.assertRegex(v, r"^\d{4}\.\d{2}\.\d{2}\.\d+$")
        self.assertGreater(aggiornamenti.numero(v), aggiornamenti.numero("2026.12.8.999"))


class _CopiaInstallata(unittest.TestCase):
    """Una copia di ABA Libreria "installata dal sito" in una cartella temporanea, con dentro dei dati."""

    VERSIONE = "2026.12.12.5"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        radice = Path(self.tmp.name)
        self.base = radice / "ABA Libreria"
        dist = radice / "vecchio"
        a = costruisci_sito(dist, self.VERSIONE)
        with tarfile.open(dist / a["file"]) as t:
            t.extractall(radice / "estratto", filter="data")
        (radice / "estratto" / "aba-libreria").rename(self.base)
        (self.base / "Libreria" / "Mand" / "2020_Rossi_Prova_JABA").mkdir(parents=True)
        (self.base / "Libreria" / "Mand" / "2020_Rossi_Prova_JABA" / "metadati.json").write_text('{"id": "x1"}')
        (self.base / "impostazioni.json").write_text('{"email_unpaywall": "prova@esempio.it"}')
        (self.base / "logs").mkdir()
        (self.base / "logs" / "app.log").write_text("vecchio registro")
        self.sito = radice / "sito"
        self.patch = [mock.patch.object(aggiornamenti, "BASE", self.base),
                      mock.patch.object(aggiornamenti, "FILE_DISTRIBUZIONE", self.base / "distribuzione.json"),
                      mock.patch.object(aggiornamenti, "FILE_STATO", self.base / "dati" / "aggiornamenti.json"),
                      mock.patch.object(aggiornamenti, "_uv", lambda: "/finto/uv")]
        for p in self.patch:
            p.start()

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def pubblica(self, versione: str) -> FintoSito:
        costruisci_sito(self.sito, versione)
        return FintoSito(self.sito)

    def dati_intatti(self):
        self.assertEqual((self.base / "Libreria" / "Mand" / "2020_Rossi_Prova_JABA" / "metadati.json").read_text(),
                         '{"id": "x1"}')
        self.assertEqual(json.loads((self.base / "impostazioni.json").read_text())["email_unpaywall"], "prova@esempio.it")
        self.assertEqual((self.base / "logs" / "app.log").read_text(), "vecchio registro")


class Aggiornamenti(_CopiaInstallata):

    def test_copia_di_sviluppo_non_si_aggiorna_da_sola(self):
        (self.base / ".git").mkdir()
        self.assertTrue(aggiornamenti.stato()["sviluppo"])
        with self.assertRaises(aggiornamenti.ErroreAggiornamento):
            aggiornamenti.installa()

    def test_nessuna_novita(self):
        with mock.patch.object(aggiornamenti.requests, "get", self.pubblica(self.VERSIONE)):
            s = aggiornamenti.controlla()
        self.assertFalse(s["disponibile"])
        self.assertEqual((s["versione"], s["data"]), (self.VERSIONE, "12 dicembre 2026"))

    def test_aggiornamento_completo(self):
        sito = self.pubblica("2026.12.20.9")
        with mock.patch.object(aggiornamenti.requests, "get", sito), \
                mock.patch.object(aggiornamenti, "_sync") as sync:
            s = aggiornamenti.controlla()
            self.assertTrue(s["disponibile"])
            self.assertEqual(s["nuova"]["versione"], "2026.12.20.9")
            r = aggiornamenti.installa()
        sync.assert_called_once_with("/finto/uv")
        self.assertEqual(r["versione"], "2026.12.20.9")
        self.assertEqual(aggiornamenti.installata()["versione"], "2026.12.20.9")
        self.assertEqual(aggiornamenti.installata()["sito"], SITO)
        self.assertTrue((self.base / "app" / "server.py").exists())
        self.assertTrue((self.base / ".aggiornamento-precedente" / "app" / "server.py").exists())
        self.assertFalse([p for p in self.base.iterdir() if p.name.startswith(".aggiornamento-") and
                          p.name != ".aggiornamento-precedente"])           # niente cartelle di lavoro rimaste
        self.dati_intatti()
        self.assertFalse(aggiornamenti.stato()["disponibile"])

    def test_impronta_sbagliata(self):
        sito = self.pubblica("2026.12.20.9")
        v = json.loads((self.sito / "versione.json").read_text())
        (self.sito / "versione.json").write_text(json.dumps({**v, "sha256": "0" * 64}))
        with mock.patch.object(aggiornamenti.requests, "get", sito), mock.patch.object(aggiornamenti, "_sync") as sync:
            with self.assertRaisesRegex(aggiornamenti.ErroreAggiornamento, "non corrisponde"):
                aggiornamenti.installa()
        sync.assert_not_called()
        self.assertEqual(aggiornamenti.installata()["versione"], self.VERSIONE)
        self.dati_intatti()

    def test_librerie_non_installabili_rimette_la_versione_di_prima(self):
        sito = self.pubblica("2026.12.20.9")
        prima = (self.base / "app" / "server.py").read_bytes()
        chiamate = []

        def sync(uv):
            chiamate.append(aggiornamenti.installata()["versione"])
            if len(chiamate) == 1:
                raise aggiornamenti.ErroreAggiornamento("librerie non installabili")

        with mock.patch.object(aggiornamenti.requests, "get", sito), mock.patch.object(aggiornamenti, "_sync", sync):
            with self.assertRaises(aggiornamenti.ErroreAggiornamento):
                aggiornamenti.installa()
        self.assertEqual(chiamate, ["2026.12.20.9", self.VERSIONE])     # la seconda rimette le librerie di prima
        self.assertEqual(aggiornamenti.installata()["versione"], self.VERSIONE)
        self.assertEqual((self.base / "app" / "server.py").read_bytes(), prima)
        self.dati_intatti()

    def test_annuncio_strano(self):
        self.pubblica("2026.12.20.9")
        v = json.loads((self.sito / "versione.json").read_text())
        for guasto in ({"file": "../../etc/passwd"}, {"versione": "nuova"}, {"sha256": "abc"}):
            (self.sito / "versione.json").write_text(json.dumps({**v, **guasto}))
            with mock.patch.object(aggiornamenti.requests, "get", FintoSito(self.sito)):
                with self.assertRaisesRegex(aggiornamenti.ErroreAggiornamento, "inatteso"):
                    aggiornamenti.controlla()

    def test_archivio_senza_l_app(self):
        sito = self.pubblica("2026.12.20.9")
        v = json.loads((self.sito / "versione.json").read_text())
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            dati = b"ciao"
            info = tarfile.TarInfo("aba-libreria/altro.txt")
            info.size = len(dati)
            t.addfile(info, io.BytesIO(dati))
        (self.sito / v["file"]).write_bytes(buf.getvalue())
        import hashlib
        (self.sito / "versione.json").write_text(json.dumps({**v, "sha256": hashlib.sha256(buf.getvalue()).hexdigest()}))
        with mock.patch.object(aggiornamenti.requests, "get", sito), mock.patch.object(aggiornamenti, "_sync"):
            with self.assertRaisesRegex(aggiornamenti.ErroreAggiornamento, "non contiene"):
                aggiornamenti.installa()
        self.assertEqual(aggiornamenti.installata()["versione"], self.VERSIONE)

    def test_sito_irraggiungibile(self):
        import requests
        with mock.patch.object(aggiornamenti.requests, "get", side_effect=requests.ConnectionError("rete")):
            with self.assertRaisesRegex(aggiornamenti.ErroreAggiornamento, "connessione"):
                aggiornamenti.controlla()
        self.assertIn("connessione", aggiornamenti.stato()["errore"])

    def test_confronto_versioni(self):
        n = aggiornamenti.numero
        self.assertGreater(n("2026.12.12.10"), n("2026.12.12.9"))
        self.assertGreater(n("2027.1.2.1"), n("2026.12.31.500"))
        self.assertLess(n("strana"), n("2026.1.1.1"))


@unittest.skipIf(TestClient is None, "serve httpx")
class Pagine(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = Path(self.tmp.name)
        (r / "Libreria").mkdir()
        self.patch = [mock.patch.object(impostazioni, "FILE", r / "impostazioni.json"),
                      mock.patch.object(lib, "LIBRERIA", r / "Libreria"),
                      mock.patch.object(lib, "DB_PATH", r / "dati" / "catalogo.db")]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False, "consumi_auto": False})
        lib.allinea_catalogo()
        self.c = TestClient(server.app)

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def test_solo_dal_mac(self):
        self.assertEqual(self.c.get("/").status_code, 200)
        r = self.c.get("/", headers={"host": "sito-qualunque.example:8510"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("solo dal Mac", r.text)          # pagina di rifiuto
        r = self.c.get("/api/aggiornamenti", headers={"host": "sito-qualunque.example:8510"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("solo dal Mac", r.json()["errore"])

    def test_un_altro_sito_non_comanda_l_app(self):
        for h in ({"origin": "https://sito-qualunque.example"}, {"origin": "null"}, {"sec-fetch-site": "cross-site"}):
            r = self.c.post("/api/raccolte", json={"nome": "Intrusa"}, headers=h)
            self.assertEqual(r.status_code, 403, h)
        self.assertNotIn("Intrusa", lib.elenco_topic())
        self.assertEqual(self.c.post("/api/raccolte", json={"nome": "Mia"}, headers={"origin": "http://testserver"}).status_code, 200)
        self.assertIn("Mia", lib.elenco_topic())

    def test_saluto_col_nome(self):
        impostazioni.salva({"nome": "Giulia"})
        self.assertIn("Giulia</div>", self.c.get("/").text)

    def test_copia_di_sviluppo_in_impostazioni(self):
        h = self.c.get("/impostazioni").text
        self.assertIn("copia di sviluppo", h)
        self.assertNotIn("Nuova versione disponibile", h)
        self.assertEqual(self.c.post("/api/aggiornamenti/installa").status_code, 409)

    def test_aggiornamento_disponibile_si_vede(self):
        stato = {"sviluppo": False, "versione": "2026.12.12.5", "data": "12 dicembre 2026", "disponibile": True,
                 "nuova": {"versione": "2026.12.20.9", "data_leggibile": "20 dicembre 2026", "novita": ["Barra dei consumi"]}}
        with mock.patch.object(aggiornamenti, "stato", return_value=stato):
            h = self.c.get("/impostazioni").text
        self.assertIn("Nuova versione disponibile", h)
        self.assertIn("È uscita la versione del 20 dicembre 2026", h)
        self.assertIn("Barra dei consumi", h)
        self.assertIn("Aggiorna adesso", h)

    def test_claude_da_installare(self):
        with mock.patch.object(motori.Claude, "eseguibile", return_value=None), \
                mock.patch.object(motori.Claude, "installa_con_finestra") as installa:
            h = self.c.get("/impostazioni").text
            self.assertIn("Installa e collega Claude", h)
            r = self.c.post("/api/motori/claude/collega")
        self.assertEqual(r.json(), {"avviato": True, "installazione": True})
        installa.assert_called_once()


class AgentiDelReport(unittest.TestCase):

    def test_claude_ritrova_il_login(self):
        dati = pianifica._plist("com.abalibreria.report", [], {})
        self.assertTrue({"HOME", "PATH", "USER", "LOGNAME", "SHELL"} <= set(dati["EnvironmentVariables"]))
        plistlib.dumps(dati)


class Riavvio(unittest.TestCase):

    def _riavvia(self, ambiente):
        with mock.patch.dict(os.environ, ambiente), mock.patch.object(aggiornamenti.subprocess, "Popen") as avvia, \
                mock.patch.object(aggiornamenti.threading, "Timer") as timer:
            aggiornamenti.riavvia()
        timer.assert_called_once()           # in ogni caso il server si chiude
        return avvia

    def test_con_la_finestra_riapre_l_app(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop(pianifica.VAR_AGENTE, None)
            avvia = self._riavvia({})
        avvia.assert_called_once()
        self.assertIn("ABA Libreria.app", avvia.call_args.args[0][-1])

    def test_in_sottofondo_ci_pensa_launchd(self):
        avvia = self._riavvia({pianifica.VAR_AGENTE: "1"})
        avvia.assert_not_called()            # niente seconda finestra: launchd riavvia il server da solo


class Protezioni(unittest.TestCase):

    def test_nomi_del_mac(self):
        for host in ("127.0.0.1:8510", "localhost:8510", "[::1]:8510", "127.0.0.1"):
            self.assertTrue(sicurezza.ospite_locale({"host": host}), host)
        for host in ("sito-qualunque.example:8510", "127.0.0.1.sito-qualunque.example", ""):
            self.assertFalse(sicurezza.ospite_locale({"host": host}), host)


if __name__ == "__main__":
    unittest.main()
