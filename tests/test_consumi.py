"""Prove della barra dei consumi del piano Claude (sessione di 5 ore e settimana). Si lanciano con:

    ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest discover -s tests

Il programma `claude` è finto: scrive le stesse righe di quello vero in modalità `stream-json`, compresa la riga
`rate_limit_event` con i limiti dell'abbonamento (niente rete, niente abbonamento).
"""

from __future__ import annotations

import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import consumi  # noqa: E402
import impostazioni  # noqa: E402
import motori  # noqa: E402
from test_attivita import TestClient, _ConCartella  # noqa: E402

if TestClient is not None:
    import server

ORA = 1_800_000_000          # un istante fisso, usato dal finto claude per gli orari di azzeramento

# Le righe del finto claude. L'evento "allowed" ha la forma vista con Claude Code 2.1.259 e successivi:
# percentuali per finestra dentro `unifiedWindows`, come frazione (0.24 = 24%).
FINTO_CLAUDE = r'''#!{python}
import json, sys, time
from pathlib import Path
qui = Path(__file__).resolve().parent
modo = (qui / "modo.txt").read_text().strip()
args = sys.argv[1:]
if args[:1] == ["--version"]:
    print("9.9.9 (Claude Code)"); sys.exit(0)
if args[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai"})); sys.exit(0)
(qui / "chiamata.json").write_text(json.dumps({"args": args, "stdin": sys.stdin.read()}))
tra = time.time()
def scrivi(d): print(json.dumps(d))
def evento(**info): scrivi({"type": "rate_limit_event", "rate_limit_info": info, "uuid": "u", "session_id": "s"})
risultato = {"type": "result", "subtype": "success", "is_error": False, "result": "ok",
             "modelUsage": {"claude-haiku-5-5": {}}, "usage": {"input_tokens": 9, "output_tokens": 4}}
scrivi({"type": "system", "subtype": "init", "slash_commands": ["login"], "apiKeySource": "none"})
if modo == "flusso":
    evento(status="allowed", resetsAt=tra + 7200, rateLimitType="five_hour", overageStatus="allowed", isUsingOverage=False,
           unifiedWindows={"five_hour": {"utilization": 0.24, "resetsAt": tra + 7200},
                           "seven_day": {"utilization": 0.13, "resetsAt": tra + 300000},
                           "seven_day_opus": {"utilization": 0.4, "resetsAt": tra + 300000}})
    scrivi({"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}})
    scrivi(risultato)
    scrivi({"type": "system", "subtype": "post_turn_summary"})       # qualcosa dopo il risultato non deve confondere
elif modo == "solo_tipo":       # forma più vecchia: una sola finestra, senza unifiedWindows
    evento(status="allowed_warning", resetsAt=tra + 3600, rateLimitType="seven_day", utilization=0.81)
    scrivi(risultato)
elif modo == "rifiutato":
    evento(status="rejected", resetsAt=tra + 1800, rateLimitType="five_hour", overageStatus="rejected", isUsingOverage=False)
    scrivi({**risultato, "is_error": True, "result": "Claude AI usage limit reached", "api_error_status": 429}); sys.exit(1)
elif modo == "extra":
    evento(status="allowed", resetsAt=tra + 1800, rateLimitType="five_hour", overageStatus="allowed", isUsingOverage=True,
           unifiedWindows={"five_hour": {"utilization": 1.0, "resetsAt": tra + 1800},
                           "seven_day": {"utilization": 0.6, "resetsAt": tra + 300000}})
    scrivi(risultato)
elif modo == "muto":            # risponde ma non dice niente sui limiti
    scrivi(risultato)
elif modo == "troncato":        # si ferma prima del risultato
    scrivi({"type": "assistant", "message": {"content": []}}); sys.exit(1)
elif modo == "non_collegato":
    scrivi({**risultato, "is_error": True, "result": "Not logged in · Please run /login", "api_error": "no_credential"})
    sys.exit(1)
'''


def riga(**info) -> str:
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": info})


class _ConConsumi(_ConCartella):
    """Come le altre prove, più il file dei consumi in una cartella temporanea."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(consumi, "FILE", self.radice / "dati" / "consumi.json")
        p.start()
        self.patch.append(p)
        consumi._mem.update(in_corso=False, tentativo=0.0, errore=None)

    def finestra(self, nome: str) -> dict:
        return next(f for f in consumi.stato()["finestre"] if f["id"] == nome)

    def scrivi(self, letto: float, **finestre) -> None:
        consumi.FILE.parent.mkdir(parents=True, exist_ok=True)
        consumi.FILE.write_text(json.dumps({"letto": letto, "finestre": finestre, "extra": {}}))


class Lettura(_ConConsumi):
    """Dalle righe di Claude Code ai numeri della barra."""

    def test_finestre_dalla_riga_di_claude_code(self):
        tra = time.time()
        uscita = "\n".join(['{"type":"system","subtype":"init"}', "una riga che non è JSON", riga(
            status="allowed", resetsAt=tra + 7200, rateLimitType="five_hour", isUsingOverage=False,
            unifiedWindows={"five_hour": {"utilization": 0.24, "resetsAt": tra + 7200},
                            "seven_day": {"utilization": 0.126, "resetsAt": tra + 300000}})])
        self.assertTrue(consumi.registra(uscita))
        s = consumi.stato()
        cinque, sette = self.finestra("five_hour"), self.finestra("seven_day")
        self.assertEqual((cinque["usato"], cinque["resta"], cinque["livello"]), (24, 76, "ok"))
        self.assertEqual((sette["usato"], sette["nome"]), (13, "Settimana"))
        self.assertAlmostEqual(cinque["azzera"], tra + 7200, delta=1)
        self.assertLess(s["eta"], 5)
        self.assertFalse(s["limite_raggiunto"] or s["extra_in_uso"] or s["da_aggiornare"])

    def test_niente_da_leggere(self):
        self.assertFalse(consumi.registra('{"type":"result","result":"ok"}\n'))
        self.assertFalse(consumi.registra(""))
        s = consumi.stato()
        self.assertIsNone(s["letto"])
        self.assertEqual([(f["id"], f["usato"]) for f in s["finestre"]], [("five_hour", None), ("seven_day", None)])
        self.assertTrue(s["da_aggiornare"], "mai letto: alla prima occasione va chiesto")

    def test_forma_vecchia_una_finestra_alla_volta(self):
        tra = time.time()
        consumi.registra(riga(status="allowed_warning", rateLimitType="seven_day", utilization=0.81, resetsAt=tra + 9000))
        consumi.registra(riga(status="allowed", rateLimitType="five_hour", resetsAt=tra + 600))
        self.assertEqual((self.finestra("seven_day")["usato"], self.finestra("seven_day")["livello"]), (81, "attenzione"))
        cinque = self.finestra("five_hour")          # senza percentuale: resta l'orario, la percentuale non si inventa
        self.assertIsNone(cinque["usato"])
        self.assertAlmostEqual(cinque["azzera"], tra + 600, delta=1)

    def test_percentuale_o_millisecondi_non_confondono(self):
        tra = time.time()
        consumi.registra(riga(status="allowed", unifiedWindows={
            "five_hour": {"utilization": 37.5, "resetsAt": (tra + 600) * 1000},      # già in percento e in millisecondi
            "seven_day": {"utilization": "tanto", "resetsAt": None}}))
        self.assertEqual(self.finestra("five_hour")["usato"], 38)
        self.assertAlmostEqual(self.finestra("five_hour")["azzera"], tra + 600, delta=1)
        self.assertIsNone(self.finestra("seven_day")["usato"])

    def test_limite_raggiunto(self):
        tra = time.time()
        consumi.registra(riga(status="rejected", rateLimitType="five_hour", resetsAt=tra + 1800, isUsingOverage=False))
        s = consumi.stato()
        self.assertTrue(s["limite_raggiunto"])
        self.assertEqual((self.finestra("five_hour")["usato"], self.finestra("five_hour")["livello"]), (100, "pieno"))
        self.assertFalse(s["da_aggiornare"], "a limite raggiunto non si chiede ancora")

    def test_periodo_finito_riparte_da_zero(self):
        ora = time.time()
        self.scrivi(ora - 4000, five_hour={"usato": 88.0, "azzera": ora - 60},
                    seven_day={"usato": 91.0, "azzera": ora + 5000})
        cinque = self.finestra("five_hour")
        self.assertEqual((cinque["usato"], cinque["azzerata"], cinque["azzera"]), (0, True, None))
        self.assertEqual(self.finestra("seven_day")["livello"], "critico")
        # la lettura successiva non riporta in vita la finestra scaduta
        consumi.registra(riga(status="allowed", unifiedWindows={"seven_day": {"utilization": 0.92, "resetsAt": ora + 5000}}))
        self.assertIsNone(self.finestra("five_hour")["usato"])
        self.assertEqual(self.finestra("seven_day")["usato"], 92)

    def test_quando_rileggere_da_soli(self):
        ora = time.time()
        vive = {"five_hour": {"usato": 20.0, "azzera": ora + 5000}, "seven_day": {"usato": 10.0, "azzera": ora + 90000}}
        self.scrivi(ora - 60, **vive)
        self.assertFalse(consumi.stato()["da_aggiornare"], "lettura di un minuto fa: basta")
        self.scrivi(ora - 16 * 60, **vive)
        self.assertTrue(consumi.stato()["da_aggiornare"], "più di un quarto d'ora: va riletta")
        impostazioni.salva({"consumi_auto": False})
        s = consumi.stato()
        self.assertFalse(s["da_aggiornare"] or s["automatico"], "aggiornamento automatico spento")
        impostazioni.salva({"consumi_auto": True, "consumi_minuti": 30})
        self.assertFalse(consumi.stato()["da_aggiornare"])
        self.assertEqual(consumi.stato()["ogni_minuti"], 30)

    def test_consumo_extra_niente_letture_da_soli(self):
        tra = time.time()
        consumi.registra(riga(status="allowed", isUsingOverage=True, overageStatus="allowed", unifiedWindows={
            "five_hour": {"utilization": 0.99, "resetsAt": tra + 1800}, "seven_day": {"utilization": 0.5, "resetsAt": tra + 90000}}))
        d = json.loads(consumi.FILE.read_text())
        d["letto"] = tra - 3600                                      # anche se la lettura è vecchia
        consumi.FILE.write_text(json.dumps(d))
        s = consumi.stato()
        self.assertTrue(s["extra_in_uso"])
        self.assertFalse(s["da_aggiornare"], "con il consumo extra ogni richiesta si paga")
        d["finestre"]["five_hour"]["azzera"] = tra - 10              # la sessione si è azzerata: si torna al piano
        consumi.FILE.write_text(json.dumps(d))
        s = consumi.stato()
        self.assertFalse(s["extra_in_uso"])
        self.assertTrue(s["da_aggiornare"])


class ConClaudeFinto(_ConConsumi):
    """Il comando vero, con un finto `claude` che scrive le righe di quello vero."""

    def setUp(self):
        super().setUp()
        casa = self.radice / "casa"
        self.bin = casa / ".local" / "bin"
        self.bin.mkdir(parents=True)
        claude = self.bin / "claude"
        claude.write_text(FINTO_CLAUDE.replace("{python}", sys.executable), encoding="utf-8")
        claude.chmod(0o755)
        for p in (mock.patch.object(motori, "HOME", casa), mock.patch.object(motori, "BIN", self.bin),
                  mock.patch.object(motori, "PATH_BASE", [str(self.bin), "/usr/bin", "/bin"]),
                  mock.patch.object(motori, "attivo", lambda: motori.MOTORI["claude"])):
            p.start()
            self.patch.append(p)

    def modo(self, m: str) -> None:
        (self.bin / "modo.txt").write_text(m)

    def chiamata(self) -> dict:
        return json.loads((self.bin / "chiamata.json").read_text())

    def aspetta(self) -> dict:
        for _ in range(100):
            s = consumi.stato()
            if not s["in_aggiornamento"]:
                return s
            time.sleep(0.05)
        self.fail("la lettura dei consumi non finisce")

    def test_ogni_richiesta_porta_i_consumi(self):
        self.modo("flusso")
        r = motori.Claude().chiedi("<documento>\nprova\n</documento>", timeout=30, etichetta="prova")
        self.assertEqual(r, "ok", "il risultato si trova anche se non è l'ultima riga")
        a = self.chiamata()["args"]
        self.assertEqual(a[a.index("--output-format") + 1], "stream-json")
        self.assertIn("--verbose", a)
        self.assertEqual(a[a.index("--tools") + 1], "")
        s = consumi.stato()
        self.assertEqual([(f["id"], f["usato"]) for f in s["finestre"]],
                         [("five_hour", 24), ("seven_day", 13), ("seven_day_opus", 40)])
        self.assertEqual(s["finestre"][2]["nome"], "Settimana, solo Opus")
        self.assertIn("token letti", (motori.LOG / "ia.log").read_text(encoding="utf-8"))

    def test_lettura_con_una_parola(self):
        self.modo("flusso")
        self.assertTrue(motori.Claude().leggi_consumi(timeout=30))
        c = self.chiamata()
        a = c["args"]
        self.assertEqual(c["stdin"], "ok")
        self.assertEqual(a[a.index("--model") + 1], "haiku", "il modello più piccolo")
        self.assertEqual(json.loads(a[a.index("--settings") + 1]), {"effortLevel": "low"})
        self.assertEqual(a[a.index("--tools") + 1], "")
        self.assertIn("lettura dei consumi", (motori.LOG / "ia.log").read_text(encoding="utf-8"))

    def test_aggiorna_a_mano(self):
        self.modo("solo_tipo")
        self.assertTrue(consumi.aggiorna(forza=True)["in_aggiornamento"])
        s = self.aspetta()
        self.assertIsNone(s["errore"])
        self.assertEqual(self.finestra("seven_day")["usato"], 81)
        self.assertFalse(consumi.aggiorna(forza=True)["in_aggiornamento"], "non due letture a pochi secondi di distanza")

    def test_non_parte_se_non_serve(self):
        self.modo("flusso")
        ora = time.time()
        self.scrivi(ora - 30, five_hour={"usato": 5.0, "azzera": ora + 900})
        self.assertFalse(consumi.aggiorna()["in_aggiornamento"])
        self.assertFalse((self.bin / "chiamata.json").exists(), "lettura recente: Claude non va disturbato")

    def test_limite_raggiunto_non_è_un_errore(self):
        self.modo("rifiutato")
        consumi.aggiorna(forza=True)
        s = self.aspetta()
        self.assertTrue(s["limite_raggiunto"])
        self.assertIsNone(s["errore"])
        with self.assertRaises(motori.ErroreMotore) as e:      # una richiesta vera resta un errore, spiegato
            motori.Claude().chiedi("x", timeout=30)
        self.assertEqual(e.exception.tipo, "limite")

    def test_consumo_extra(self):
        self.modo("extra")
        consumi.aggiorna(forza=True)
        s = self.aspetta()
        self.assertTrue(s["extra_in_uso"] and s["limite_raggiunto"])

    def test_claude_code_che_non_comunica_i_consumi(self):
        self.modo("muto")
        consumi.aggiorna(forza=True)
        s = self.aspetta()
        self.assertEqual(s["errore"]["tipo"], "senza_dati")
        self.assertIsNone(s["letto"])
        self.assertFalse(s["da_aggiornare"], "non insisto subito")
        self.assertEqual(motori.Claude().chiedi("x", timeout=30), "ok", "le richieste normali funzionano lo stesso")

    def test_non_collegato(self):
        self.modo("non_collegato")
        consumi.aggiorna(forza=True)
        s = self.aspetta()
        self.assertEqual(s["errore"]["tipo"], "non_collegato")
        self.assertIn("Collega Claude", s["errore"]["messaggio"])

    def test_uscita_troncata(self):
        self.modo("troncato")
        with self.assertRaises(motori.ErroreMotore) as e:
            motori.Claude().chiedi("x", timeout=30)
        self.assertEqual(e.exception.tipo, "altro")
        self.assertIn("senza dare un risultato", e.exception.messaggio)


@unittest.skipIf(TestClient is None, "serve httpx: uv run --with httpx …")
class Pagine(_ConConsumi):

    def setUp(self):
        super().setUp()
        impostazioni.salva({"report_attivo": False})
        server.lib.allinea_catalogo()
        import pianifica
        collegato = {"installato": True, "collegato": True, "versione": "9.9.9", "dettaglio": "Collegato con l'abbonamento Claude"}
        for p in (mock.patch.object(pianifica, "caricato", lambda: False),          # launchctl c'è solo sul Mac
                  mock.patch.object(motori.Claude, "stato", lambda self: dict(collegato))):
            p.start()
            self.patch.append(p)
        self.c = TestClient(server.app)

    def test_barra_in_ogni_pagina(self):
        for indirizzo in ("/", "/libreria", "/cerca", "/elaborazioni", "/impostazioni"):
            h = self.c.get(indirizzo).text
            self.assertTrue('<section class="consumi" id="consumi"' in h and "avviaConsumi({" in h, indirizzo)
        self.assertTrue('id="consumi_auto" checked' in self.c.get("/impostazioni").text, "interruttore acceso in Impostazioni")

    def test_lettura_dalla_barra(self):
        s = self.c.get("/api/consumi").json()
        self.assertIsNone(s["letto"])
        self.assertTrue(s["da_aggiornare"])
        with mock.patch.dict(os.environ, {"ABA_SIMULATO_CONSUMI": "62,78"}):
            self.assertTrue(self.c.post("/api/consumi/aggiorna", json={}).json()["in_aggiornamento"])
            for _ in range(100):
                s = self.c.get("/api/consumi").json()
                if not s["in_aggiornamento"]:
                    break
                time.sleep(0.05)
        self.assertEqual([(f["usato"], f["livello"]) for f in s["finestre"]], [(62, "ok"), (78, "attenzione")])
        self.assertFalse(s["da_aggiornare"])
        self.assertTrue('"usato": 62' in self.c.get("/libreria").text, "la pagina nasce già con i numeri")

    def test_interruttore(self):
        self.assertEqual(self.c.post("/api/impostazioni", json={"consumi_auto": False}).status_code, 200)
        s = self.c.get("/api/consumi").json()
        self.assertFalse(s["automatico"] or s["da_aggiornare"])
        self.assertFalse(self.c.post("/api/consumi/aggiorna", json={}).json()["in_aggiornamento"], "spento: da solo non parte")
        h = self.c.get("/impostazioni").text
        self.assertTrue('id="consumi_auto"' in h and 'id="consumi_auto" checked' not in h, "interruttore spento in Impostazioni")
        self.assertTrue(self.c.post("/api/consumi/aggiorna", json={"forza": True}).json()["in_aggiornamento"], "a mano sì")
        for _ in range(100):          # lascio finire la lettura prima di togliere la cartella temporanea
            if not consumi.stato()["in_aggiornamento"]:
                break
            time.sleep(0.05)
        self.assertEqual(consumi.stato()["finestre"][0]["usato"], 24)


if __name__ == "__main__":
    unittest.main()
