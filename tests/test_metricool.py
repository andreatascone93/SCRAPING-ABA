"""Divulgazione → Metricool: collegamento, invio di un post, stato nel calendario (Metricool finto, niente rete).

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_metricool
"""
from __future__ import annotations

import json
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (riuso il suo setUp: libreria, report e motore simulato)

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import metricool as mc  # noqa: E402
import ricava  # noqa: E402
import sistema  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200


class Risposta:
    def __init__(self, stato=200, dati=None, testo=None, intestazioni=None):
        self.status_code = stato
        self._dati = dati
        self.text = testo if testo is not None else json.dumps(dati if dati is not None else {})
        self.headers = {"Content-Type": "application/json", **(intestazioni or {})}

    def json(self):
        if self._dati is None:
            return json.loads(self.text)
        return self._dati


class MetricoolFinto:
    """Quel tanto di Metricool che serve: permesso, connettore, e il sito di passaggio per le immagini."""

    def __init__(self):
        self.post: dict[str, dict] = {}        # uuid -> post programmato
        self.chiamate: list[tuple[str, dict]] = []
        self.caricate: list[str] = []
        self.token = "tok-1"
        self.rifiuta_token = False
        self.cade_appoggio = False
        self.cade_litterbox = False
        self.pesi: dict[str, int] = {}         # indirizzo sul sito di passaggio -> byte arrivati
        self.file_vuoti = 0                    # quante volte il sito tiene un file vuoto prima di tenerlo intero
        self.alla_copia = None                 # cosa fa Metricool quando va a prendersi i file (per le prove)
        self.inciampi = 0                      # quante volte Metricool inciampa copiando i file prima di riuscire
        self.vuoti = 0                         # quante volte il sito di passaggio risponde a vuoto prima di riuscire
        self.flusso = False                    # risponde come flusso di eventi invece che JSON
        self.n = 0
        self.marche = [{"id": 8858779, "label": "variabile.indipendente", "timezone": "Europe/Rome",
                        "networksData": {"instagramData": "variabile.indipendente"}}]

    # ---- requests.request (permesso e connettore)
    def request(self, metodo, url, **kw):
        if url.endswith("/oauth/register"):
            return Risposta(201, {"client_id": "cli-1"})
        if url.endswith("/oauth/token"):
            d = kw["data"]
            if d["grant_type"] == "authorization_code":
                assert d["code"] == "codice-buono" and d["code_verifier"] and d["client_id"] == "cli-1"
            else:
                assert d["refresh_token"] == "rinnovo-1"
                self.token = "tok-2"
            return Risposta(200, {"access_token": self.token, "refresh_token": "rinnovo-1", "expires_in": 3600})
        assert url == mc.MCP, url
        if self.rifiuta_token or kw["headers"]["Authorization"] != f"Bearer {self.token}":
            return Risposta(401, {})
        m = kw["json"]
        if m["method"] == "initialize":
            return Risposta(200, {"jsonrpc": "2.0", "id": m["id"], "result": {"protocolVersion": mc.VERSIONE_MCP}},
                            intestazioni={"Mcp-Session-Id": "sess-1"})
        if m["method"] == "notifications/initialized":
            return Risposta(202, {})
        assert kw["headers"]["Mcp-Session-Id"] == "sess-1"
        nome, arg = m["params"]["name"], m["params"]["arguments"]
        self.chiamate.append((nome, arg))
        try:
            ris = {"content": [{"type": "text", "text": json.dumps(getattr(self, nome)(arg))}]}
        except ValueError as e:
            ris = {"content": [{"type": "text", "text": str(e)}], "isError": True}
        corpo = {"jsonrpc": "2.0", "id": m["id"], "result": ris}
        if self.flusso:
            return Risposta(200, testo=f"event: message\ndata: {json.dumps(corpo)}\n\n",
                            intestazioni={"Content-Type": "text/event-stream"})
        return Risposta(200, corpo)

    def get(self, url, **kw):                  # la scoperta degli indirizzi: come se non rispondesse
        return Risposta(404, {})

    def head(self, url, **kw):                 # requests.head: il controllo che il file sia arrivato intero
        if self.file_vuoti:
            self.file_vuoti -= 1
            return Risposta(200, {}, intestazioni={"Content-Length": "0"})
        return Risposta(200, {}, intestazioni={"Content-Length": str(self.pesi.get(url, -1))})

    def post_file(self, url, **kw):            # requests.post: il sito di passaggio
        if self.cade_appoggio or (self.cade_litterbox and "litterbox" in url):
            return Risposta(500, testo="giù")
        nome = kw["files"]["fileToUpload"][0]
        assert kw["headers"]["User-Agent"].startswith("Postilla/")     # col nome predefinito Litterbox risponde 412
        if self.vuoti:
            self.vuoti -= 1
            return Risposta(200, testo="")
        if url.startswith("https://catbox.moe/"):
            u = f"https://files.catbox.moe/{len(self.caricate)}-{nome}"
            self.pesi[u] = len(kw["files"]["fileToUpload"][1])
            self.caricate.append(u)
            return Risposta(200, testo=u)
        assert kw["data"]["time"] == "1h"
        u = f"https://litter.catbox.moe/{len(self.caricate)}-{nome}"
        self.pesi[u] = len(kw["files"]["fileToUpload"][1])
        self.caricate.append(u)
        return Risposta(200, testo=u)

    # ---- gli strumenti del connettore
    def getBrandSettings(self, arg):
        return {"data": self.marche}

    def _salva(self, uuid, arg):
        info = json.loads(arg["info"])
        if self.alla_copia:
            self.alla_copia(info)
        if self.inciampi:
            self.inciampi -= 1
            raise ValueError("Metricool hit an internal error while storing the media at 'https://files.catbox.moe/x.jpg'. "
                             "This is not caused by the link; retry the request in a few seconds.")
        if not info["media"]:
            raise ValueError("Instagram posts need at least one image")
        self.n += 1
        self.post[uuid] = {"id": 1000 + self.n, "uuid": uuid, "text": info["text"], "draft": info["draft"],
                           "publicationDate": info["publicationDate"], "autoPublish": info["autoPublish"],
                           "tipo": info["instagramData"]["type"], "videoThumbnailUrl": info.get("videoThumbnailUrl", ""),
                           "origine": list(info["media"]),
                           "media": [f"https://static.metricool.com/planner/{uuid}-{i}.jpeg" for i, _ in enumerate(info["media"])],
                           "providers": [{"network": "instagram", "status": "PENDING"}]}
        return self.post[uuid]

    def createScheduledPost(self, arg):
        assert arg["blogId"] == "8858779" and arg["date"].endswith(("+01:00", "+02:00"))
        p = self._salva(f"u{len(self.post) + 1}", arg)
        return {"data": {"id": p["id"], "uuid": p["uuid"], "plannerUrl": "https://app.metricool.com/planner?post=1"}}

    def updateScheduledPost(self, arg):
        if arg["uuid"] not in self.post or str(self.post[arg["uuid"]]["id"]) != arg["id"]:
            raise ValueError("Post not found")
        p = self._salva(arg["uuid"], arg)
        return {"data": {"id": p["id"], "uuid": p["uuid"]}}

    def getScheduledPosts(self, arg):
        da, a = arg["fromDate"][:10], arg["toDate"][:10]
        return {"data": [p for p in self.post.values() if da <= p["publicationDate"]["dateTime"][:10] <= a]}


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Metricool(unittest.TestCase):
    aspetta = td.Divulgazione.aspetta
    prepara = td.Divulgazione.prepara

    def setUp(self):
        td.Divulgazione.setUp(self)
        self.m = MetricoolFinto()
        self.toppe = [mock.patch.object(mc.requests, "request", self.m.request), mock.patch.object(mc.requests, "get", self.m.get),
                      mock.patch.object(mc.requests, "head", self.m.head),
                      mock.patch.object(mc.requests, "post", self.m.post_file), mock.patch.object(sistema, "apri", lambda u: None)]
        for t in self.toppe:
            t.start()
        mc._sessione.clear()
        mc._ultimo_controllo = 0.0
        mc.PAUSA_RIPROVA = 0

    def tearDown(self):
        for t in self.toppe:
            t.stop()
        td.Divulgazione.tearDown(self)

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def no(self, r, pezzo=""):
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn(pezzo, r.json()["errore"])
        return r.json()["errore"]

    def collega(self):
        url = self.ok(self.c.post("/api/metricool/collega", json={}))["url"]
        q = parse_qs(urlparse(url).query)
        self.assertEqual((q["code_challenge_method"], q["client_id"], q["resource"]), (["S256"], ["cli-1"], [mc.MCP]))
        self.assertTrue(q["redirect_uri"][0].endswith("/metricool/ritorno"))
        return q["state"][0]

    def collegato(self):
        r = self.c.get("/metricool/ritorno", params={"code": "codice-buono", "state": self.collega()})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Metricool è collegato", r.text)
        self.assertTrue(mc.stato()["collegato"])

    def post_in_calendario(self, giorni=3, ora="13:00"):
        """Un post approvato, in calendario tra `giorni` giorni."""
        s = self.prepara()
        sid, p = s["id"], s["post"][0]
        self.ok(self.c.post("/api/bozze/sposta", json={"settimana": sid, "post": p["id"]}))
        self.ok(self.c.post(f"/api/divulgazione/bozze/{p['id']}", json={"stato": "approvato"}))
        d = date.today() + timedelta(days=giorni)
        r = self.ok(self.c.post("/api/calendario/metti", json={"post": p["id"], "data": d.isoformat(), "ora": ora}))
        return r["settimana"], r["post"], d

    def manda(self, sid, pid, n=3, ora=None):
        r = self.c.post(f"/api/metricool/{sid}/{pid}/manda", files=[("slide", (f"slide-{i}.jpg", JPEG, "image/jpeg")) for i in range(n)],
                        data={"ora": ora} if ora else {})
        self.assertEqual(r.status_code, 200, r.text)
        return self.aspetta(r.json()["lavoro"])

    def scheda(self, sid, pid):
        return dv._trova(dv.leggi(sid), pid).get("metricool")

    # ------------------------------------------------------------------ collegamento
    def test_collegamento(self):
        self.assertFalse(mc.stato()["collegato"])
        self.assertIn("Collega Metricool", self.c.get("/divulgazione/impostazioni").text)
        self.collegato()
        st = mc.stato()
        self.assertEqual((st["instagram"], st["fuso"]), ("variabile.indipendente", "Europe/Rome"))
        self.assertEqual(oct(mc._file().stat().st_mode & 0o777), "0o600")
        html = self.c.get("/divulgazione/impostazioni").text
        self.assertIn("@variabile.indipendente", html)
        self.assertNotIn('id="mc-collega"', html)
        # un ritorno con lo stato sbagliato non collega niente
        self.ok(self.c.post("/api/metricool/scollega", json={}))
        self.collega()
        r = self.c.get("/metricool/ritorno", params={"code": "codice-buono", "state": "altro"})
        self.assertIn("non è riuscito", r.text)
        self.assertFalse(mc.stato()["collegato"])

    def test_piu_profili_si_sceglie(self):
        self.m.marche.append({"id": 2, "label": "altro", "timezone": "Europe/Rome", "networksData": {"instagramData": "altro.ig"}})
        self.m.marche.append({"id": 3, "label": "senza", "timezone": "Europe/Rome", "networksData": {}})
        self.c.get("/metricool/ritorno", params={"code": "codice-buono", "state": self.collega()})
        st = mc.stato()
        self.assertEqual((st["collegato"], st["da_scegliere"], len(st["marche"])), (False, True, 3))
        self.no(self.c.post("/api/metricool/marca", json={"id": "3"}), "Instagram")
        self.assertEqual(self.ok(self.c.post("/api/metricool/marca", json={"id": "2"}))["instagram"], "altro.ig")

    def test_permesso_rinnovato_e_flusso_di_eventi(self):
        self.collegato()
        d = mc._leggi()
        d["token"]["scade"] = 0                       # scaduto: lo rinnova da solo
        mc._scrivi(d)
        self.m.flusso = True
        self.assertEqual(self.ok(self.c.post("/api/metricool/prova", json={}))["instagram"], "variabile.indipendente")
        self.assertEqual(mc._leggi()["token"]["access_token"], "tok-2")
        self.m.rifiuta_token = True                   # il permesso è stato tolto dal lato di Metricool
        self.no(self.c.post("/api/metricool/prova", json={}), "Collega Metricool")

    # ------------------------------------------------------------------ mandare
    def test_senza_collegamento_o_fuori_posto_non_parte(self):
        sid, pid, _ = self.post_in_calendario()
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/prima", json={}), "non è collegato")
        self.assertNotIn("mc-riga", self.c.get(f"/divulgazione/post/{sid}/{pid}").text)
        self.collegato()
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{pid}", json={"stato": "bozza"}))
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/prima", json={}), "approvalo")
        self.ok(self.c.post("/api/calendario/togli", json={"settimana": sid, "post": pid}))
        self.no(self.c.post(f"/api/metricool/bozze/{pid}/prima", json={}), "calendario")
        self.assertEqual(self.m.chiamate, [("getBrandSettings", {})])

    def test_manda_e_stato(self):
        self.collegato()
        sid, pid, d = self.post_in_calendario(ora="")
        r = self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/prima", json={}))
        self.assertEqual((r["ora"], r["quando"], r["gia"], r["instagram"]), ("", "", False, "variabile.indipendente"))
        self.assertIn("Manda a Metricool", self.c.get(f"/divulgazione/post/{sid}/{pid}").text)
        # le slide si disegnano dagli stessi dati del banco: nome della rubrica (e della serie) compreso
        atteso = bozze._per_js(bozze._per_pagina(json.loads(json.dumps(dv._trova(dv.leggi(sid), pid))), sid))
        r = self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/prima", json={}))
        self.assertEqual(r["post"], json.loads(json.dumps(atteso)))
        self.assertTrue(r["post"]["rubrica_nome"])
        # senza l'ora non parte; un'immagine che non è un JPEG nemmeno
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/manda", files=[("slide", ("a.jpg", JPEG, "image/jpeg"))]), "ora")
        r = self.c.post(f"/api/metricool/{sid}/{pid}/manda", files=[("slide", ("a.png", b"\x89PNG....", "image/png"))], data={"ora": "13:00"})
        self.assertEqual(self.aspetta(r.json()["lavoro"])["stato"], "errore")
        self.assertEqual(self.m.post, {})
        s = self.manda(sid, pid, n=3, ora="13:00")
        self.assertEqual(s["stato"], "fatto", s)
        self.assertIn("alle 13:00", s["risultato"]["messaggio"])
        remoto = self.m.post["u1"]
        p = dv._trova(dv.leggi(sid), pid)
        self.assertEqual(remoto["publicationDate"], {"dateTime": f"{d.isoformat()}T13:00:00", "timezone": "Europe/Rome"})
        self.assertEqual((remoto["draft"], remoto["autoPublish"], len(remoto["media"])), (False, True, 3))
        self.assertEqual(remoto["text"], dv.testo_da_copiare(dv.arricchisci(json.loads(json.dumps(p)), sid)))
        self.assertEqual(len(self.m.caricate), 3)
        m = p["metricool"]
        self.assertEqual((m["uuid"], m["quando"], m["slide"], len(m["media"])), ("u1", f"{d.isoformat()}T13:00", 3, 3))
        self.assertEqual(mc.stato_post(p, sid)["stato"], "programmato")
        self.assertIn("Su Metricool", self.c.get(f"/divulgazione?m={d.isoformat()[:7]}").text)
        html = self.c.get(f"/divulgazione/post/{sid}/{pid}").text
        self.assertIn("lo pubblica Metricool da solo", html)
        self.assertNotIn('data-mc="manda"', html)
        # cambio il testo: è da aggiornare, e l'aggiornamento riscrive lo stesso post (stesso uuid)
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{pid}", json={"didascalia": "Una didascalia nuova."}))
        self.assertEqual(mc.stato_post(dv._trova(dv.leggi(sid), pid), sid)["stato"], "da_aggiornare")
        self.assertIn("Aggiorna su Metricool", self.c.get(f"/divulgazione/post/{sid}/{pid}").text)
        self.assertEqual(self.manda(sid, pid, n=4)["stato"], "fatto")
        self.assertEqual(list(self.m.post), ["u1"])
        self.assertIn("Una didascalia nuova.", self.m.post["u1"]["text"])
        self.assertEqual(len(self.m.post["u1"]["media"]), 4)
        self.assertEqual(mc.stato_post(dv._trova(dv.leggi(sid), pid), sid)["stato"], "programmato")

    def test_passato_e_didascalia_lunga(self):
        self.collegato()
        sid, pid, _ = self.post_in_calendario(giorni=0, ora="00:00")
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/manda", files=[("slide", ("a.jpg", JPEG, "image/jpeg"))]), "passati")
        self.ok(self.c.post("/api/calendario/sposta", json={"settimana": sid, "post": pid,
                                                            "data": (date.today() + timedelta(days=2)).isoformat()}))
        sid = dv.settimana_di(date.today() + timedelta(days=2))
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{pid}", json={"didascalia": "x" * 2190}))
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/prima", json={}), "2200")

    def test_sito_di_passaggio_giu(self):
        self.collegato()
        sid, pid, _ = self.post_in_calendario()
        self.m.cade_appoggio = True
        with mock.patch.object(mc, "APPOGGI", (("Litterbox", mc._litterbox, None),)):
            s = self.manda(sid, pid)
        self.assertEqual(s["stato"], "errore")
        self.assertIn("sito di passaggio", s["messaggio"])
        self.assertIsNone(self.scheda(sid, pid))
        self.assertEqual(self.m.post, {})

    def test_sito_di_riserva_da_l_indirizzo_diretto(self):
        """Con Litterbox giù si passa da Catbox, che dà indirizzi diretti."""
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        self.m.cade_litterbox = True
        self.assertEqual(self.manda(sid, pid, n=2)["stato"], "fatto")
        self.assertEqual(self.m.post["u1"]["origine"], ["https://files.catbox.moe/0-slide-01.jpg",
                                                        "https://files.catbox.moe/1-slide-02.jpg"])

    def test_riprova_da_solo(self):
        """Il sito di passaggio che risponde a vuoto e Metricool che inciampa sui file: Postilla riprova da sé."""
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        self.m.cade_litterbox, self.m.vuoti, self.m.inciampi = True, 2, 2
        self.assertEqual(self.manda(sid, pid, n=2)["stato"], "fatto")
        self.assertEqual(list(self.m.post), ["u1"])
        # il sito che accetta il caricamento ma tiene un file vuoto: si ricarica, a Metricool va quello intero
        self.m.file_vuoti = 1
        self.assertEqual(self.manda(sid, pid, n=2)["stato"], "fatto")
        self.m.file_vuoti = 99
        s0 = self.manda(sid, pid, n=2)
        self.assertEqual(s0["stato"], "errore")
        self.assertIn("sito di passaggio", json.dumps(s0, ensure_ascii=False))
        self.m.file_vuoti = 0
        # se continua a inciampare, alla fine lo dice con le parole di Metricool e non resta niente a metà
        sid2, pid2, d2 = sid, pid, d
        self.m.inciampi = 9
        s2 = self.manda(sid2, pid2, n=2)
        self.assertEqual(s2["stato"], "errore")
        self.assertIn("internal error", json.dumps(s2))

    def test_i_file_partono_dal_mac(self):
        """Con Tailscale i file li serve Postilla stessa, solo per il tempo dell'invio; i siti restano di riserva."""
        import urllib.error
        import urllib.request
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        aperto, presi = [], []

        def copia(info):                       # Metricool che scarica i file mentre programma il post
            for u in info["media"]:
                self.assertTrue(u.startswith("https://mac-di-prova.ts.net:8443/"), u)
                locale = u.replace("https://mac-di-prova.ts.net:8443", f"http://127.0.0.1:{mc._dal_mac['porta']}")
                with urllib.request.urlopen(locale, timeout=5) as r:
                    presi.append((r.headers["Content-Type"], r.read()))
        self.m.alla_copia = copia
        with mock.patch.object(mc, "_apri_funnel", lambda porta: aperto.append(porta) or "https://mac-di-prova.ts.net:8443"), \
                mock.patch.object(mc, "_chiudi_funnel", lambda: aperto.append("chiuso")), mock.patch.object(mc, "PAUSA_FUNNEL", 0):
            self.assertEqual(self.manda(sid, pid, n=2)["stato"], "fatto")
            self.assertEqual(presi, [("image/jpeg", JPEG), ("image/jpeg", JPEG)])
            self.assertEqual((aperto[-1], self.m.caricate), ("chiuso", []))          # passaggio richiuso, nessun sito usato
            # finito l'invio lo sportello non dà più niente, nemmeno all'indirizzo di prima
            vecchio = self.m.post["u1"]["origine"][0].replace("https://mac-di-prova.ts.net:8443", f"http://127.0.0.1:{mc._dal_mac['porta']}")
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(vecchio, timeout=5)
            self.assertEqual(mc._dal_mac["file"], {})
            # se Metricool non riesce a prenderli dal Mac, si passa dai siti e il post parte lo stesso
            def rifiuta(info):
                if "ts.net" in info["media"][0]:
                    raise ValueError("The media at 'https://mac-di-prova.ts.net:8443/x.jpg' could not be downloaded")
            self.m.alla_copia = rifiuta
            self.assertEqual(self.manda(sid, pid, n=2)["stato"], "fatto")
            self.assertTrue(self.m.post["u1"]["origine"][0].startswith("https://litter.catbox.moe/"))
            # un rifiuto che non riguarda i file resta un rifiuto: niente secondo giro
            self.m.alla_copia = lambda info: (_ for _ in ()).throw(ValueError("You have reached the limit of 20 scheduled posts"))
            prima = len(self.m.caricate)
            self.assertEqual(self.manda(sid, pid, n=2)["stato"], "errore")
            self.assertEqual(len(self.m.caricate), prima)

    def test_aspetta_che_il_mac_si_veda_da_fuori(self):
        """Aperto il passaggio, il nome del Mac compare su internet dopo un po': prima di allora non si manda niente."""
        visto = iter([False, False, True, True, True])
        with mock.patch.object(mc, "_nome_visibile", lambda nome, dns: next(visto)), mock.patch.object(mc.time, "sleep", lambda s: None):
            self.assertTrue(mc._attendi_nome("mac-di-prova.ts.net"))
        with mock.patch.object(mc, "_nome_visibile", lambda nome, dns: False), mock.patch.object(mc.time, "sleep", lambda s: None), \
                mock.patch.object(mc, "ATTESA_NOME", 0):
            self.assertFalse(mc._attendi_nome("mac-di-prova.ts.net"))

    def test_rifiuto_di_metricool_con_le_sue_parole(self):
        self.collegato()
        sid, pid, _ = self.post_in_calendario()
        with mock.patch.object(self.m, "createScheduledPost", mock.Mock(side_effect=ValueError("You have reached the limit of 20 scheduled posts"))):
            s = self.manda(sid, pid)
        self.assertEqual(s["stato"], "errore")
        self.assertIn("limit of 20 scheduled posts", s["messaggio"])
        self.assertIsNone(self.scheda(sid, pid))

    # ------------------------------------------------------------------ dopo l'invio
    def test_spostare_nel_calendario_sposta_anche_su_metricool(self):
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        self.manda(sid, pid)
        nuova = d + timedelta(days=9)
        r = self.ok(self.c.post("/api/calendario/sposta", json={"settimana": sid, "post": pid, "data": nuova.isoformat(), "ora": "18:30"}))
        self.assertTrue(r["metricool"]["ok"], r)
        self.assertEqual(self.m.post["u1"]["publicationDate"]["dateTime"], f"{nuova.isoformat()}T18:30:00")
        self.assertEqual(len(self.m.post["u1"]["media"]), 3)             # con le immagini che Metricool aveva già
        self.assertEqual(self.m.caricate.__len__(), 3)
        p = dv._trova(dv.leggi(r["settimana"]), r["post"])
        self.assertEqual(mc.stato_post(p, r["settimana"])["stato"], "programmato")
        # se Metricool non risponde lo spostamento in Postilla vale lo stesso, e il post resta segnato
        self.m.rifiuta_token = True
        r2 = self.ok(self.c.post("/api/calendario/sposta", json={"settimana": r["settimana"], "post": r["post"],
                                                                 "data": (nuova + timedelta(days=1)).isoformat()}))
        self.assertFalse(r2["metricool"]["ok"])
        p = dv._trova(dv.leggi(r2["settimana"]), r2["post"])
        self.assertEqual(mc.stato_post(p, r2["settimana"])["stato"], "data_diversa")
        self.m.rifiuta_token = False
        mc._sessione.clear()
        self.assertTrue(self.ok(self.c.post(f"/api/metricool/{r2['settimana']}/{r2['post']}/sposta", json={}))["ok"])
        self.assertEqual(self.m.post["u1"]["publicationDate"]["dateTime"][:10], (nuova + timedelta(days=1)).isoformat())

    def test_togliere_dal_calendario_lo_ferma(self):
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        self.manda(sid, pid)
        # se non riesco a fermarlo su Metricool, il post resta in calendario
        self.m.rifiuta_token = True
        self.no(self.c.post("/api/calendario/togli", json={"settimana": sid, "post": pid}), "non riesco a fermarlo")
        self.assertTrue(any(x["id"] == pid for x in dv.leggi(sid)["post"]))
        self.m.rifiuta_token = False
        mc._sessione.clear()
        self.ok(self.c.post("/api/calendario/togli", json={"settimana": sid, "post": pid}))
        self.assertTrue(self.m.post["u1"]["draft"])
        p = dv._trova(bozze.bozze(), pid)
        self.assertEqual(mc.stato_post(p, dv.BOZZE)["stato"], "fermo")
        # rimesso in calendario e rimandato: torna in programma, sempre lo stesso post
        r = self.ok(self.c.post("/api/calendario/metti", json={"post": pid, "data": d.isoformat(), "ora": "09:00"}))
        self.assertEqual(self.manda(r["settimana"], r["post"])["stato"], "fatto")
        self.assertEqual((list(self.m.post), self.m.post["u1"]["draft"]), (["u1"], False))

    def test_tornato_da_rivedere_va_fermato(self):
        self.collegato()
        sid, pid, _ = self.post_in_calendario()
        self.manda(sid, pid)
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{pid}", json={"stato": "bozza"}))
        self.assertEqual(mc.stato_post(dv._trova(dv.leggi(sid), pid), sid)["stato"], "da_fermare")
        self.assertIn("uscirà lo stesso", self.c.get(f"/divulgazione/post/{sid}/{pid}").text)
        self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/ferma", json={}))
        self.assertTrue(self.m.post["u1"]["draft"])
        # il cestino: un post in programma viene fermato prima
        sid2, pid2 = sid, pid
        self.ok(self.c.post(f"/api/metricool/{sid2}/{pid2}/dimentica", json={}))
        self.assertIsNone(self.scheda(sid2, pid2))

    def test_pubblicato_da_metricool(self):
        self.collegato()
        sid, pid, _ = self.post_in_calendario()
        self.manda(sid, pid)
        self.assertEqual(self.ok(self.c.post("/api/metricool/controlla", json={"forza": True}))["cambiati"], 0)
        self.m.post["u1"]["providers"] = [{"network": "instagram", "status": "PUBLISHED", "publicUrl": "https://www.instagram.com/p/X/"}]
        self.assertEqual(self.ok(self.c.post("/api/metricool/controlla", json={}))["cambiati"], 0)      # da poco: non richiedo
        self.assertEqual(self.ok(self.c.post("/api/metricool/controlla", json={"forza": True}))["cambiati"], 1)
        p = dv._trova(dv.leggi(sid), pid)
        self.assertEqual((p["stato"], mc.stato_post(p, sid)["stato"], p["metricool"]["pubblico"]),
                         ("pubblicato", "pubblicato", "https://www.instagram.com/p/X/"))
        self.assertIn("Vedi su Instagram", self.c.get(f"/divulgazione/post/{sid}/{pid}").text)

    def test_tolto_da_metricool_a_mano(self):
        self.collegato()
        sid, pid, _ = self.post_in_calendario()
        self.manda(sid, pid)
        self.m.post.clear()
        self.assertEqual(self.ok(self.c.post("/api/metricool/controlla", json={"forza": True}))["cambiati"], 1)
        self.assertEqual(mc.stato_post(dv._trova(dv.leggi(sid), pid), sid)["stato"], "sparito")
        self.assertEqual(self.manda(sid, pid)["stato"], "fatto")           # rimandarlo ne crea uno nuovo
        self.assertEqual(mc.stato_post(dv._trova(dv.leggi(sid), pid), sid)["stato"], "programmato")
        self.assertEqual(len(self.m.post), 1)


    # ------------------------------------------------------------------ reel e storie
    def con_reel_e_storie(self, sid, pid, video=True, storie=2):
        """Mette sul post un reel esportato (video e copertina nella sua cartella) e qualche storia."""
        cartella = ricava.cartella_post(sid, pid)
        cartella.mkdir(parents=True, exist_ok=True)
        if video:
            (cartella / "reel.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 500)
            (cartella / "reel-copertina.jpg").write_bytes(JPEG)

        def cambia(p):
            p["reel"] = {"scene": [{"tipo": "titolo", "testo": "Prova"}]}
            if video:
                p["reel_video"] = {"cartella": str(cartella), "durata": 21.0, "copione": ricava.impronta(p["reel"])}
            p["storie"] = [{"id": f"st{i}", "formato": "richiamo", "testo": f"Storia {i}"} for i in range(1, storie + 1)]
        mc._segna(sid, pid, cambia)

    def altri(self, sid, pid):
        return self.ok(self.c.get(f"/api/metricool/{sid}/{pid}/altri"))

    def manda_storie(self, sid, pid, ids, giorno, ora="18:00", da_solo="1"):
        return self.c.post(f"/api/metricool/{sid}/{pid}/storie/manda", data={"id": ids, "giorno": giorno, "ora": ora, "da_solo": da_solo},
                           files=[("storia", (f"{i}.jpg", JPEG, "image/jpeg")) for i in ids])

    def test_reel(self):
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        dopo = (d + timedelta(days=2)).isoformat()
        self.con_reel_e_storie(sid, pid, video=False)
        pagina = self.c.get(f"/divulgazione/post/{sid}/{pid}/reel").text
        self.assertIn('id="mc-ricava"', pagina)
        self.assertIn("metricool.js", pagina)
        a = self.altri(sid, pid)
        self.assertEqual((a["collegato"], a["approvato"], a["reel"]["video"], a["reel"]["stato"]), (True, True, False, None))
        # senza video, senza giorno o nel passato non parte
        r = self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/reel/manda", json={"giorno": dopo, "ora": "18:30"}))
        self.assertIn("esporta il video", json.dumps(self.aspetta(r["lavoro"]), ensure_ascii=False))
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/reel/manda", json={"ora": "18:30"}), "giorno")
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/reel/manda", json={"giorno": "2020-01-01", "ora": "18:30"}), "passati")
        self.assertEqual(self.m.post, {})
        self.con_reel_e_storie(sid, pid)
        r = self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/reel/manda", json={"giorno": dopo, "ora": "18:30"}))
        s = self.aspetta(r["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        remoto = self.m.post["u1"]
        self.assertEqual((remoto["tipo"], remoto["autoPublish"], remoto["draft"]), ("REEL", True, False))
        self.assertEqual(remoto["publicationDate"]["dateTime"], f"{dopo}T18:30:00")
        self.assertTrue(remoto["origine"][0].endswith("reel.mp4") and remoto["videoThumbnailUrl"].endswith("reel-copertina.jpg"))
        p = dv._trova(dv.leggi(sid), pid)
        self.assertEqual(remoto["text"], dv.testo_da_copiare(dv.arricchisci(json.loads(json.dumps(p)), sid), reel=True))
        self.assertEqual(p["stato"], "approvato")
        self.assertIsNone(p.get("metricool"))          # il carosello resta una cosa a sé
        self.assertEqual(self.altri(sid, pid)["reel"]["stato"]["stato"], "programmato")
        # la didascalia del reel o la copertina cambiate dopo l'invio: là c'è quella di prima
        self.c.post(f"/api/ricava/{sid}/{pid}/reel/didascalia", json={"testo": "Scritta per il reel."})
        self.assertEqual(self.altri(sid, pid)["reel"]["stato"]["stato"], "superato")
        self.c.post(f"/api/ricava/{sid}/{pid}/reel/didascalia", json={"testo": ""})
        self.assertEqual(self.altri(sid, pid)["reel"]["stato"]["stato"], "programmato")
        copertina = ricava.file_copertina(dv._trova(dv.leggi(sid), pid))
        vecchia = copertina.read_bytes()
        copertina.write_bytes(vecchia + b"\0")
        self.assertEqual(self.altri(sid, pid)["reel"]["stato"]["stato"], "superato")
        copertina.write_bytes(vecchia)
        # un invio di prima di questo controllo (senza impronte) guarda solo il copione
        mc._segna(sid, pid, lambda q: [q["metricool_altri"]["reel"].pop(k) for k in ("testo", "copertina")])
        self.c.post(f"/api/ricava/{sid}/{pid}/reel/didascalia", json={"testo": "Scritta per il reel."})
        self.assertEqual(self.altri(sid, pid)["reel"]["stato"]["stato"], "programmato")
        # video esportato di nuovo dopo l'invio: lo dice, e rimandarlo riscrive lo stesso post
        mc._segna(sid, pid, lambda q: q["reel_video"].update({"copione": "altro"}))
        self.assertEqual(self.altri(sid, pid)["reel"]["stato"]["stato"], "superato")
        r = self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/reel/manda", json={"giorno": dopo, "ora": "19:00"}))
        self.assertEqual(self.aspetta(r["lavoro"])["stato"], "fatto")
        self.assertEqual((list(self.m.post), self.m.post["u1"]["publicationDate"]["dateTime"][11:16]), (["u1"], "19:00"))
        # fermato: là è una bozza, sempre un reel
        self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/altro/ferma", json={"cosa": "reel"}))
        self.assertEqual((self.m.post["u1"]["draft"], self.m.post["u1"]["tipo"]), (True, "REEL"))
        self.assertEqual(self.altri(sid, pid)["reel"]["stato"]["stato"], "fermo")

    def test_reel_di_un_post_non_approvato(self):
        self.collegato()
        s = self.prepara()
        sid, pid = s["id"], s["post"][0]["id"]
        self.con_reel_e_storie(sid, pid)
        domani = (date.today() + timedelta(days=1)).isoformat()
        self.no(self.c.post(f"/api/metricool/{sid}/{pid}/reel/manda", json={"giorno": domani, "ora": "18:30"}), "approva")
        self.no(self.manda_storie(sid, pid, ["st1"], domani), "approva")
        self.assertEqual(self.m.post, {})

    def test_storie(self):
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        self.con_reel_e_storie(sid, pid, video=False, storie=3)
        g = (d + timedelta(days=1)).isoformat()
        r = self.manda_storie(sid, pid, ["st1", "inventata"], g)
        self.assertIn("non c'è più", json.dumps(self.aspetta(self.ok(r)["lavoro"]), ensure_ascii=False))
        r = self.c.post(f"/api/metricool/{sid}/{pid}/storie/manda", data={"id": ["st1"], "giorno": g, "ora": "18:00"},
                        files=[("storia", ("a.png", b"\x89PNG....", "image/png"))])
        self.assertEqual(self.aspetta(self.ok(r)["lavoro"])["stato"], "errore")
        self.assertEqual(self.m.post, {})
        s = self.aspetta(self.ok(self.manda_storie(sid, pid, ["st1", "st3"], g))["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        self.assertIn("2 storie programmate", s["risultato"]["messaggio"])
        self.assertEqual([(x["tipo"], x["text"], x["autoPublish"], x["publicationDate"]["dateTime"][11:16], len(x["media"]))
                          for x in self.m.post.values()], [("STORY", "", True, "18:00", 1), ("STORY", "", True, "18:01", 1)])
        a = self.altri(sid, pid)["storie"]
        self.assertEqual((a["st1"]["stato"], a["st2"], a["st3"]["stato"]), ("programmato", None, "programmato"))
        # la storia cambiata dopo l'invio si vede; una sola, con la notifica sul telefono
        mc._segna(sid, pid, lambda q: q["storie"][0].update({"testo": "Cambiata"}))
        self.assertEqual(self.altri(sid, pid)["storie"]["st1"]["stato"], "superato")
        s = self.aspetta(self.ok(self.manda_storie(sid, pid, ["st2"], g, ora="20:00", da_solo="0"))["lavoro"])
        self.assertIn("notifica", s["risultato"]["messaggio"])
        self.assertEqual((self.m.post["u3"]["autoPublish"], self.altri(sid, pid)["storie"]["st2"]["da_solo"]), (False, False))
        # uscita su Instagram: lo vede il controllo, senza cambiare lo stato del post
        self.m.post["u2"]["providers"] = [{"network": "instagram", "status": "PUBLISHED", "publicUrl": "https://instagram.com/stories/x"}]
        self.assertEqual(self.ok(self.c.post("/api/metricool/controlla", json={"forza": True}))["cambiati"], 1)
        self.assertEqual(self.altri(sid, pid)["storie"]["st3"]["stato"], "pubblicato")
        self.assertEqual(dv._trova(dv.leggi(sid), pid)["stato"], "approvato")

    def test_togliere_il_post_ferma_anche_reel_e_storie(self):
        self.collegato()
        sid, pid, d = self.post_in_calendario()
        self.con_reel_e_storie(sid, pid)
        g = (d + timedelta(days=1)).isoformat()
        self.aspetta(self.ok(self.c.post(f"/api/metricool/{sid}/{pid}/reel/manda", json={"giorno": g, "ora": "18:30"}))["lavoro"])
        self.aspetta(self.ok(self.manda_storie(sid, pid, ["st1"], g))["lavoro"])
        self.assertEqual([x["draft"] for x in self.m.post.values()], [False, False])
        self.ok(self.c.post("/api/calendario/togli", json={"settimana": sid, "post": pid}))
        self.assertEqual([x["draft"] for x in self.m.post.values()], [True, True])


if __name__ == "__main__":
    unittest.main()
