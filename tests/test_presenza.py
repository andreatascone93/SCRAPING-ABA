"""«Con te presente»: il reel parlato, dallo script al video finito (motore simulato, niente rete).

Claude è simulato e così l'ascolto della voce, che legge le parole dal file accanto a ogni clip; ffmpeg invece è
quello vero: il girato finto lo fa `clip_di_prova.py`, in piccolo, e il giro completo (ascolto, tagli, montato,
grafiche, reel) si prova fino al file MP4.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_presenza
"""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (riuso il suo setUp: libreria, report e motore simulato)

import clip_di_prova  # noqa: E402
import divulgazione as dv  # noqa: E402
import impostazioni  # noqa: E402
import montaggio as mo  # noqa: E402
import presenza  # noqa: E402
import ricava  # noqa: E402
import sistema  # noqa: E402
import trascrizione  # noqa: E402

W, H = mo.W, mo.H


def png(fascia: tuple | None = None) -> bytes:
    """Un fotogramma di grafiche come lo manda il browser: 1080×1920 trasparente, con una fascia piena se chiesta
    (fascia = (y0, y1, (r, g, b)))."""
    vuota = b"\x00" + b"\x00\x00\x00\x00" * W
    piena = (b"\x00" + bytes([*fascia[2], 255]) * W) if fascia else b""
    righe = b"".join(piena if fascia and fascia[0] <= y < fascia[1] else vuota for y in range(H))

    def pezzo(tipo: bytes, dati: bytes) -> bytes:
        return struct.pack(">I", len(dati)) + tipo + dati + struct.pack(">I", zlib.crc32(tipo + dati) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + pezzo(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0))
            + pezzo(b"IDAT", zlib.compress(righe, 1)) + pezzo(b"IEND", b""))


def colore(video: Path, t: float, x: int, y: int) -> tuple[int, int, int]:
    """Il colore di un punto del video al secondo t."""
    r = subprocess.run([ricava.ffmpeg()["exe"], "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"crop=8:8:{x}:{y},scale=1:1:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, timeout=120)
    return tuple(r.stdout[:3])


COPIONE = {"scene": [
    {"tipo": "apertura", "occhiello": "Un equivoco diffuso", "titolo": "Il rinforzo negativo è una punizione?",
     "battute": [{"testo": clip_di_prova.BATTUTE_BREVI[0]}]},
    {"tipo": "elenco", "titolo": "Rinforzo", "voci": ["Il comportamento aumenta", "Vale per positivo e negativo"],
     "battute": [{"testo": clip_di_prova.BATTUTE_BREVI[1]}]},
    {"tipo": "chiusura", "testo": "Negativo vuol dire tolto, non cattivo", "battute": [{"testo": clip_di_prova.BATTUTE_BREVI[2]}]},
]}


class Copione(unittest.TestCase):
    """Le funzioni pure: quello che arriva dal browser o da Claude diventa uno script che si può girare e disegnare."""

    def test_scena_solo_i_campi_del_suo_tipo(self):
        usati: set = set()
        self.assertIsNone(presenza.pulisci_scena({"tipo": "inventata"}, usati))
        self.assertIsNone(presenza.pulisci_scena("non un dizionario", usati))
        s = presenza.pulisci_scena({"id": "abc123", "tipo": "apertura", "occhiello": "  Un   equivoco ", "titolo": "Titolo",
                                    "scritta": "via", "voci": ["non di questo tipo"], "grafico": "calo",
                                    "battute": [{"id": "def456", "testo": " Prima  battuta. "}, "Seconda battuta.", {"testo": ""}, 7]}, usati)
        self.assertEqual({k: v for k, v in s.items() if k != "battute"},
                         {"id": "abc123", "tipo": "apertura", "occhiello": "Un equivoco", "titolo": "Titolo"})
        self.assertEqual([b["testo"] for b in s["battute"]], ["Prima battuta.", "Seconda battuta.", "7"])
        self.assertEqual(s["battute"][0]["id"], "def456")
        self.assertEqual(len({b["id"] for b in s["battute"]} | {s["id"]}), 4)              # ognuno il suo id
        doppia = presenza.pulisci_scena({"id": "abc123", "tipo": "volto", "battute": [{"id": "def456", "testo": "x"}]}, usati)
        self.assertNotIn(doppia["id"], ("abc123", "def456"))                                # un id già usato non si ripete
        self.assertNotIn(doppia["battute"][0]["id"], ("abc123", "def456"))

    def test_schemi_voci_intestazioni_e_ritocchi(self):
        e = presenza.pulisci_scena({"tipo": "elenco", "titolo": "T", "voci": ["Uno", " ", "Due", 3, "Tre", "Quattro", "Cinque"],
                                    "ritocchi": [0.5, "boh", -9]}, set())
        self.assertEqual(e["voci"], ["Uno", "Due", "Tre", "Quattro"])                       # al massimo quattro, senza vuote
        self.assertEqual(e["ritocchi"], [0.5, 0.0, -4.0, 0.0])                              # uno per voce, entro quattro secondi
        self.assertNotIn("ritocchi", presenza.pulisci_scena({"tipo": "elenco", "voci": ["Uno", "Due"], "ritocchi": [0, 0]}, set()))
        m = presenza.pulisci_scena({"tipo": "matrice", "righe": ["Aggiunto"], "colonne": ["Aumenta", "Diminuisce", "Terza"],
                                    "voci": ["a", "b", "c", "d", "e"]}, set())
        self.assertEqual((m["righe"], m["colonne"], m["voci"]), (["Aggiunto", ""], ["Aumenta", "Diminuisce"], ["a", "b", "c", "d"]))
        g = presenza.pulisci_scena({"tipo": "grafico", "titolo": "T", "grafico": "inventato"}, set())
        self.assertEqual(g["grafico"], "aumento")
        self.assertEqual(presenza.pulisci_scena({"tipo": "grafico", "grafico": "burst"}, set())["grafico"], "burst")
        self.assertNotIn("voci", presenza.pulisci_scena({"tipo": "volto", "voci": ["x", "y"]}, set()))

    def test_limiti_del_copione(self):
        tante = {"scene": [{"tipo": "volto", "battute": [f"Battuta {i} della scena {k}." for i in range(5)]} for k in range(20)]}
        c = presenza.pulisci_copione(tante)
        self.assertEqual(len(c["scene"]), presenza.MAX_SCENE)
        self.assertEqual(len(presenza.battute_di(c)), presenza.MAX_BATTUTE)
        ids = [b["id"] for b in presenza.battute_di(c)] + [s["id"] for s in c["scene"]]
        self.assertEqual(len(ids), len(set(ids)))
        lunga = presenza.pulisci_copione({"scene": [{"tipo": "volto", "battute": ["parola " * 200]}]})
        self.assertLessEqual(len(presenza.battute_di(lunga)[0]["testo"]), presenza.MAX_BATTUTA)
        self.assertEqual(presenza.pulisci_copione(None), {"scene": []})
        self.assertEqual(presenza.pulisci_copione({"scene": "rotte"}), {"scene": []})
        self.assertEqual(presenza.pulisci_copione(c), c)                                    # pulire due volte non cambia niente

    def test_misura_e_impronta(self):
        c = presenza.pulisci_copione(COPIONE)
        m = presenza.misura(c)
        parole = sum(len(t.split()) for t in clip_di_prova.BATTUTE_BREVI)
        self.assertEqual((m["battute"], m["parole"]), (3, parole))
        self.assertEqual(m["secondi"], round(parole / presenza.PAROLE_AL_SECONDO + .35 * 3))
        impronta = presenza.impronta_testi(c)
        c["scene"][1]["titolo"] = "Un altro titolo"                                         # le grafiche non toccano l'ascolto
        self.assertEqual(presenza.impronta_testi(c), impronta)
        c["scene"][1]["battute"][0]["testo"] += " Davvero."
        self.assertNotEqual(presenza.impronta_testi(c), impronta)

    def test_la_risposta_di_claude_diventa_uno_script(self):
        letto = presenza.leggi_copione(presenza.risposta_di_prova(""))
        self.assertEqual([s["tipo"] for s in letto["copione"]["scene"]], ["apertura", "confronto", "volto", "catena", "chiusura"])
        self.assertEqual(len(presenza.battute_di(letto["copione"])), 9)
        self.assertEqual(letto["nome"], "Il rinforzo negativo non è una punizione")
        self.assertTrue(letto["risposta"].startswith("Ho tenuto l'equivoco"))
        self.assertTrue(letto["didascalia"].startswith("Rinforzo negativo e punizione"))
        confronto = letto["copione"]["scene"][1]
        self.assertEqual((confronto["colonne"], confronto["voci"]),
                         (["Rinforzo", "Punizione"], ["Il comportamento aumenta", "Il comportamento diminuisce"]))
        self.assertEqual(letto["copione"]["scene"][3]["voci"], ["Segnale acustico", "Allacciare la cintura", "Il segnale smette"])

    def test_una_risposta_malmessa_si_legge_per_quello_che_ha(self):
        testo = ("Ecco lo script.\n<risposta>Due   frasi.</risposta><nome>" + "Titolo lunghissimo " * 9 + "</nome>\n"
                 "<scena tipo=\"APERTURA\"><titolo>Un\n titolo</titolo><battuta> Prima   battuta. </battuta></scena>\n"
                 "<scena tipo=\"fumetto\"><battuta>Di un tipo che non esiste.</battuta></scena>\n"
                 "<scena tipo='elenco'><voce>Uno</voce><voce>Due</voce><battuta>Seconda battuta.</battuta>\n"          # non chiusa
                 "<scena tipo=\"chiusura\"><testo>Fine</testo><battuta>Terza battuta.</battuta></scena>\n")
        letto = presenza.leggi_copione(testo)
        self.assertEqual([s["tipo"] for s in letto["copione"]["scene"]], ["apertura", "elenco"])
        self.assertEqual(letto["copione"]["scene"][0]["titolo"], "Un titolo")
        self.assertEqual([b["testo"] for b in presenza.battute_di(letto["copione"])][:2], ["Prima battuta.", "Seconda battuta."])
        self.assertEqual(letto["risposta"], "Due frasi.")
        self.assertLessEqual(len(letto["nome"]), 80)
        self.assertEqual(presenza.leggi_copione("niente etichette")["copione"], {"scene": []})
        self.assertEqual(presenza.leggi_copione(None)["copione"], {"scene": []})


class Versioni(unittest.TestCase):
    def test_i_file_condivisi_hanno_lo_stesso_numero_in_tutte_le_pagine(self):
        """carosello.js, verticale.js e ricava.css servono a più pagine («Reel e storie», «Con te presente», Banco…):
        con numeri diversi, in una delle pagine il browser potrebbe tenere il file di prima."""
        modelli = Path(presenza.__file__).parent / "templates"
        for nome in ("carosello.js", "verticale.js", "ricava.css"):
            visti: dict = {}
            for f in sorted(modelli.glob("*.html")):
                for v in re.findall(rf"/static/{re.escape(nome)}\?v=([A-Za-z0-9]+)", f.read_text(encoding="utf-8")):
                    visti.setdefault(v, []).append(f.name)
            self.assertEqual(len(visti), 1, f"{nome}: {visti}")


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Pagine(unittest.TestCase):
    """Dal browser: le pagine, lo script con Claude (simulato), i salvataggi."""
    prepara = td.Divulgazione.prepara

    def setUp(self):
        td.Divulgazione.setUp(self)
        presenza.ESPORTAZIONI.clear()
        presenza._analisi.clear()
        self.aperte = []
        self.toppa = mock.patch.object(sistema, "mostra", lambda x: self.aperte.append(str(x)))
        self.toppa.start()

    def tearDown(self):
        for eid in list(presenza.ESPORTAZIONI):
            presenza.annulla_video(eid)
        self.toppa.stop()
        td.Divulgazione.tearDown(self)

    def aspetta(self, jid, secondi=180):
        fine = time.monotonic() + secondi
        while time.monotonic() < fine:
            s = self.c.get(f"/api/lavori/{jid}").json()
            if s["stato"] != "in corso":
                return s
            time.sleep(0.05)
        self.fail("lavoro non finito")

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def no(self, r, pezzo="", stato=400):
        self.assertEqual(r.status_code, stato, r.text)
        self.assertIn(pezzo, r.json()["errore"])

    def fatto(self, r):
        s = self.aspetta(self.ok(r)["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        return s

    def nuovo(self, scrivi=False, **origine):
        origine = origine or {"tipo": "nuovo", "argomento": "Rinforzo negativo e punizione"}
        r = self.ok(self.c.post("/api/presente/crea", json={"tipo": "reel", "origine": origine, "scrivi": scrivi}))
        if scrivi:
            s = self.aspetta(r["lavoro"])
            self.assertEqual(s["stato"], "fatto", s)
        else:
            self.assertNotIn("lavoro", r)
        return r["id"]

    def stato(self, pid):
        return self.ok(self.c.get(f"/api/presente/{pid}"))

    def salva(self, pid, **dati):
        return self.ok(self.c.post(f"/api/presente/{pid}/salva", json=dati))

    # ------------------------------------------------------------------ pagine
    def test_il_tasto_sta_in_divulgazione_accanto_a_nuovo_contenuto(self):
        for indirizzo in ("/divulgazione", "/divulgazione/bozze"):
            pagina = self.c.get(indirizzo)
            self.assertEqual(pagina.status_code, 200, indirizzo)
            for pezzo in ('href="/divulgazione/presente"', "Con te presente", "Nuovo contenuto"):
                self.assertIn(pezzo, pagina.text, indirizzo)
        r = self.c.get("/divulgazione/presente")
        self.assertEqual(r.status_code, 200, r.text[:300])
        for pezzo in ("Con te presente", "presenza.js", "Reel", "Post singolo", "Carosello", "Da un contenuto pubblicato",
                      "Da una bozza", "Da zero", "Fai scrivere lo script a Claude"):
            self.assertIn(pezzo, r.text)

    def test_si_parte_da_zero_e_claude_scrive_lo_script(self):
        self.no(self.c.post("/api/presente/crea", json={"tipo": "storia", "origine": {"tipo": "nuovo", "argomento": "Tema"}}),
                "Da qui si preparano il reel, il post singolo e il carosello")      # i post con le foto: test_presenza_foto.py
        self.no(self.c.post("/api/presente/crea", json={"tipo": "reel", "origine": {"tipo": "nuovo", "argomento": "ab"}}),
                "Scrivi l'argomento")
        self.assertEqual(presenza.elenco(), [])
        pid = self.nuovo(scrivi=True, tipo="nuovo", argomento="Rinforzo negativo e punizione", note="Parti dall'equivoco.", colore="menta")
        s = self.stato(pid)
        self.assertEqual((s["tempo"], s["colore"], s["origine"]["argomento"]), ("script", "menta", "Rinforzo negativo e punizione"))
        self.assertEqual(s["titolo"], "Il rinforzo negativo non è una punizione")          # il titolo di lavoro lo dà Claude
        self.assertEqual((s["misura"]["battute"], len(s["copione"]["scene"])), (9, 5))
        self.assertTrue(s["risposta"] and s["didascalia"])
        self.assertFalse(s["c_e_prima"])
        self.assertEqual((s["clip"], s["video"], s["montaggio"]["base"]), ([], None, None))
        # l'attività di Claude porta alla pagina dello script
        ultima = self.c.get("/api/ia/attivita").json()
        self.assertIn(f"/divulgazione/presente/{pid}", json.dumps(ultima))
        # la pagina di lavoro e l'elenco
        pagina = self.c.get(f"/divulgazione/presente/{pid}")
        self.assertEqual(pagina.status_code, 200, pagina.text[:300])
        for pezzo in ("parlato.js", "presenza.js", "verticale.js", "Video registrato", "Gobbo", "Monta il video", "Esporta il reel"):
            self.assertIn(pezzo, pagina.text)
        voce = presenza.elenco()[0]
        self.assertEqual((voce["id"], voce["tempo"], voce["tipo_nome"]), (pid, "script", "Reel"))
        self.assertIn("9 battute", voce["cosa"])
        self.assertIn("Il rinforzo negativo non è una punizione", self.c.get("/divulgazione/presente").text)

    def test_la_richiesta_a_claude_dice_le_regole_del_profilo(self):
        pid = self.nuovo(tipo="nuovo", argomento="Estinzione e burst", note="Solo i concetti di base.")
        p = presenza.prompt_copione(presenza.leggi(pid))
        for pezzo in ("FORMATO_PRESENZA_COPIONE", "<argomento>\nEstinzione e burst\n</argomento>", "Solo i concetti di base.",
                      "in formazione", "Nessuno studio, autore, dato o percentuale", "COME SI SCRIVE PER LA VOCE", "<battuta>",
                      dv.regole().strip()[:60]):
            self.assertIn(pezzo, p)
        self.assertNotIn("<copione>", p)
        self.assertNotIn("ANDREA SCRIVE", p)
        self.salva(pid, copione=COPIONE)
        p = presenza.prompt_copione(presenza.leggi(pid), "Più corto, e togli l'elenco")
        for pezzo in ("ANDREA SCRIVE\n«Più corto, e togli l'elenco»", "<copione>", clip_di_prova.BATTUTE_BREVI[0], "le battute che non c'entrano"):
            self.assertIn(pezzo, p)
        self.assertNotIn('"id"', p[p.index("<copione>"):p.index("</copione>")])             # gli id non servono a Claude

    def test_si_parte_da_un_post(self):
        s = self.prepara()
        sid, post = s["id"], s["post"][0]
        da_qui = presenza.contenuti()
        self.assertIn((sid, post["id"]), [(x["sid"], x["pid"]) for x in da_qui["bozze"]])
        self.assertEqual(da_qui["pubblicati"], [])
        self.no(self.c.post("/api/presente/crea", json={"tipo": "reel", "origine": {"tipo": "post", "sid": sid, "pid": "nessuno"}}))
        pid = self.nuovo(tipo="post", sid=sid, pid=post["id"])
        pr = presenza.leggi(pid)
        self.assertEqual((pr["titolo"], pr["origine"]["tipo"], pr["origine"]["pid"]), (post["gancio"], "post", post["id"]))
        self.assertEqual(pr["fonti"], ricava.fonti_corte(post, 4))
        p = presenza.prompt_copione(pr)
        self.assertIn("<carosello>", p)
        self.assertIn(post["gancio"], p)
        self.assertNotIn("<argomento>", p)
        # la didascalia finale porta in fondo fonti e hashtag del post
        self.salva(pid, didascalia="Due righe sul video.")
        intera = presenza.didascalia_intera(presenza.leggi(pid))
        self.assertTrue(intera.startswith("Due righe sul video.\n\n"))
        self.assertIn(dv.testo_da_copiare({**post, "didascalia": ""}).strip(), intera)
        # un post pubblicato passa nell'altro elenco
        dv.modifica(sid, post["id"], {"stato": "pubblicato"})
        self.assertIn(post["id"], [x["pid"] for x in presenza.contenuti()["pubblicati"]])

    # ------------------------------------------------------------------ lo script
    def test_lo_script_si_corregge_a_mano(self):
        pid = self.nuovo()
        s = self.salva(pid, copione=COPIONE, titolo="  Il mio   reel ", didascalia=" Una didascalia. ", colore="pesca", sottotitoli=False)
        self.assertEqual((s["titolo"], s["didascalia"], s["colore"], s["sottotitoli"]), ("Il mio reel", "Una didascalia.", "pesca", False))
        self.assertEqual([x["tipo"] for x in s["copione"]["scene"]], ["apertura", "elenco", "chiusura"])
        ids = [b["id"] for x in s["copione"]["scene"] for b in x["battute"]]
        # salvando di nuovo quello che la pagina ha ricevuto, gli id restano (su quelli si appoggia il montaggio)
        s["copione"]["scene"][1]["voci"].append("Una voce in più")
        dopo = self.salva(pid, copione=s["copione"])
        self.assertEqual([b["id"] for x in dopo["copione"]["scene"] for b in x["battute"]], ids)
        self.assertEqual(len(dopo["copione"]["scene"][1]["voci"]), 3)
        self.assertEqual(self.salva(pid, colore="fucsia")["colore"], "pesca")              # un colore che non c'è non passa
        self.assertEqual(self.salva(pid, titolo="  ")["titolo"], "Il mio reel")
        # il titolo dato a mano resta anche quando Claude riscrive
        self.fatto(self.c.post(f"/api/presente/{pid}/copione/chiedi", json={"richiesta": "Più corto."}))
        s = self.stato(pid)
        self.assertEqual((s["titolo"], s["misura"]["battute"], s["c_e_prima"]), ("Il mio reel", 9, True))
        self.assertEqual(s["didascalia"], "Una didascalia.")                               # e la didascalia già scritta pure
        # «Torna alla versione di prima» scambia le due versioni
        s = self.ok(self.c.post(f"/api/presente/{pid}/copione/torna"))
        self.assertEqual(([b["id"] for x in s["copione"]["scene"] for b in x["battute"]], s["c_e_prima"]), (ids, True))
        self.assertEqual(self.ok(self.c.post(f"/api/presente/{pid}/copione/torna"))["misura"]["battute"], 9)
        vuoto = self.nuovo()
        self.no(self.c.post(f"/api/presente/{vuoto}/copione/torna"), "Non c'è una versione di prima")

    def test_aspetto_inquadratura_e_copertina_restano_nei_limiti(self):
        pid = self.nuovo()
        s = self.salva(pid, aspetto={"resa": "inchiostro", "forza": 7, "ev": -9, "calore": "x", "uniforma": False}, fuoco=3, copertina="2.345")
        self.assertEqual(s["aspetto"], {"resa": "inchiostro", "forza": 1, "ev": -1.5, "calore": 0, "uniforma": False})
        self.assertEqual((s["fuoco"], s["copertina"]), (.85, 2.35))                        # 2,345 → due decimali
        s = self.salva(pid, aspetto={"resa": "fluo"}, copertina=None)
        self.assertEqual((s["aspetto"]["resa"], s["aspetto"]["uniforma"], s["copertina"]), ("carta", False, None))
        self.assertEqual(self.salva(pid, fuoco="automatico")["fuoco"], .45)                # tolto: torna quello di base
        self.assertEqual(s["alto"], 0)                                                     # i cartellini: di serie in alto
        self.assertEqual((self.salva(pid, alto=.5)["alto"], self.salva(pid, alto=7)["alto"], self.salva(pid, alto=-1)["alto"]), (.5, 1, 0))

    def test_quello_che_non_c_e(self):
        self.no(self.c.get("/api/presente/00000000"), "Contenuto non trovato")
        self.no(self.c.get("/api/presente/NONVALIDO"), "Contenuto non trovato")           # un id è fatto di otto cifre esadecimali
        self.assertEqual(self.c.get("/api/presente/..%2F..%2Fimpostazioni").status_code, 404)
        self.no(self.c.post("/api/presente/00000000/salva", json={}), "Contenuto non trovato")
        self.no(self.c.post("/api/presente/00000000/copione/chiedi", json={}), "Contenuto non trovato")
        self.no(self.c.post("/api/presente/00000000/prepara"), "Contenuto non trovato")
        self.no(self.c.post("/api/presente/00000000/elimina"), "Contenuto non trovato")
        self.no(self.c.get("/api/presente/00000000/montato.mp4"), "Contenuto non trovato", 404)
        self.no(self.c.get("/api/presente/00000000/reel.mp4"), "Contenuto non trovato", 404)
        r = self.c.get("/divulgazione/presente/00000000", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (303, "/divulgazione/presente"))
        pid = self.nuovo()
        self.no(self.c.post(f"/api/presente/{pid}/prepara"), "Prima indica i video girati")
        self.no(self.c.post(f"/api/presente/{pid}/video/inizia", json={"geometria": [], "fotogrammi": 30}), "Prima va montato")
        self.no(self.c.get(f"/api/presente/{pid}/montato.mp4"), "non è ancora stato montato", 404)
        self.no(self.c.get(f"/api/presente/{pid}/reel.mp4"), "non è ancora stato esportato", 404)
        self.no(self.c.get(f"/api/presente/{pid}/reel-copertina.jpg"), "non è ancora stato esportato", 404)
        self.no(self.c.post(f"/api/presente/{pid}/apri"), "non è ancora stato esportato")
        self.no(self.c.post("/api/presente/video/nessuna/chiudi", json={}), "non c'è più")
        self.ok(self.c.post("/api/presente/video/nessuna/annulla"))
        self.assertEqual(self.ok(self.c.get(f"/api/presente/{pid}/piano"))["unita"], [])
        self.ok(self.c.post(f"/api/presente/{pid}/elimina"))
        self.assertEqual(presenza.elenco(), [])
        self.no(self.c.get(f"/api/presente/{pid}"), "Contenuto non trovato")

    def test_il_modello_della_voce_si_sceglie(self):
        self.assertEqual(trascrizione.scelto(), "accurata")
        s = self.ok(self.c.post("/api/presente/voce", json={"modello": "rapida"}))
        self.assertEqual((s["modello"], s["etichetta"], impostazioni.leggi()["presenza_trascrizione"]), ("rapida", "Rapida", "rapida"))
        self.assertEqual(self.ok(self.c.post("/api/presente/voce", json={"modello": "enorme"}))["modello"], "rapida")
        self.assertEqual([m["id"] for m in s["modelli"]], ["accurata", "rapida"])

    def test_senza_riconoscimento_della_voce_lo_dice(self):
        with mock.patch.object(trascrizione, "simulata", lambda: False), \
                mock.patch.object(trascrizione.importlib.util, "find_spec", lambda nome: None):
            self.assertFalse(trascrizione.stato()["installato"])
        with mock.patch.object(trascrizione, "simulata", lambda: False), mock.patch.dict(sys.modules, {"faster_whisper": None}):
            with self.assertRaises(dv.NonSiPuo) as e:
                trascrizione.trascrivi(Path("niente.wav"))
            self.assertIn("manca il riconoscimento della voce", str(e.exception))


@unittest.skipIf(td.TestClient is None, "serve httpx")
@unittest.skipUnless(ricava.ffmpeg(), "serve ffmpeg")
class Montaggio(unittest.TestCase):
    """Il giro vero: i video, l'ascolto (simulato), i tagli, il montato, le grafiche e il reel finito."""
    prepara = td.Divulgazione.prepara
    aspetta, ok, no, fatto, nuovo, stato, salva = (Pagine.aspetta, Pagine.ok, Pagine.no, Pagine.fatto, Pagine.nuovo,
                                                   Pagine.stato, Pagine.salva)

    @classmethod
    def setUpClass(cls):
        cls.girato = Path(tempfile.mkdtemp(prefix="postilla-girato-"))
        cls.clip = [Path(x["file"]) for x in clip_di_prova.crea(cls.girato, breve=True, piccolo=True)]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.girato, ignore_errors=True)

    setUp = Pagine.setUp
    tearDown = Pagine.tearDown

    def con_girato(self):
        pid = self.nuovo()
        self.salva(pid, copione=COPIONE, didascalia="Rinforzo negativo e punizione vengono confusi spesso.")
        s = self.ok(self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(x) for x in self.clip]}))
        self.assertEqual([c["nome"] for c in s["clip"]], ["clip-A.mp4", "clip-B.mp4"])
        return pid, s

    def piano(self, pid):
        return self.ok(self.c.get(f"/api/presente/{pid}/piano"))

    def manda(self, eid, immagini, ripeti):
        return self.c.post(f"/api/presente/video/{eid}/fotogrammi", data={"ripeti": json.dumps(ripeti)},
                           files=[("f", (f"{i}.png", img, "image/png")) for i, img in enumerate(immagini)])

    def test_i_video_si_indicano_si_caricano_e_si_tolgono(self):
        pid, s = self.con_girato()
        a, b = s["clip"]
        self.assertEqual((a["larghezza"], a["altezza"], b["larghezza"], b["altezza"]), (270, 480, 480, 270))   # la prima è girata in verticale
        self.assertEqual((a["fps"], b["fps"], a["analizzata"], a["c_e"]), (30.0, 25.0, False, True))
        self.assertEqual(s["tempo"], "girato")
        # lo stesso file non entra due volte; quello che non è un video, o non c'è, viene detto
        self.assertEqual(len(self.ok(self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(self.clip[0])]}))["clip"]), 2)
        testo = self.girato / "appunti.txt"
        testo.write_text("non sono un video")
        self.no(self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(testo)]}), "non è un video che conosco")
        self.no(self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(self.girato / "manca.mp4")]}), "non è un video")
        finto = self.girato / "finto.mp4"
        finto.write_bytes(b"non sono un video nemmeno io" * 50)
        self.no(self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(finto)]}), "non sembra un video")
        # l'ordine si cambia, ma solo con tutti e soli i video che ci sono
        s = self.ok(self.c.post(f"/api/presente/{pid}/clip/ordina", json={"ordine": [b["id"], a["id"]]}))
        self.assertEqual([c["id"] for c in s["clip"]], [b["id"], a["id"]])
        self.no(self.c.post(f"/api/presente/{pid}/clip/ordina", json={"ordine": [a["id"]]}), "L'ordine dei video non torna")
        # caricato dal browser (dall'iPad): finisce accanto alla produzione, e togliendolo se ne va anche il file
        r = self.ok(self.c.put(f"/api/presente/{pid}/clip/carica?nome=../../Dal%20telefono.MP4", content=self.clip[1].read_bytes()))
        self.assertEqual(len(r["clip"]), 3)
        caricata = r["clip"][-1]
        self.assertTrue(caricata["nome"].endswith("-Dal telefono.MP4"))
        dove = Path(caricata["cartella"])
        self.assertEqual(dove, presenza.cartella_lavoro(pid) / "clip")
        self.assertTrue((dove / caricata["nome"]).is_file())
        self.no(self.c.put(f"/api/presente/{pid}/clip/carica?nome=virus.exe", content=b"MZ"), "non è un video che conosco")
        self.no(self.c.put(f"/api/presente/{pid}/clip/carica?nome=rotto.mp4", content=b"niente" * 100), "non sembra un video")
        with mock.patch.object(presenza, "MAX_CARICO", 1000):                               # un video troppo pesante si ferma a metà
            self.no(self.c.put(f"/api/presente/{pid}/clip/carica?nome=enorme.mp4", content=self.clip[1].read_bytes()), "pesa più di")
        self.assertEqual([x.name for x in dove.iterdir()], [caricata["nome"]])              # i caricamenti falliti non lasciano resti
        s = self.ok(self.c.post(f"/api/presente/{pid}/clip/{caricata['id']}/togli"))
        self.assertEqual(len(s["clip"]), 2)
        self.assertEqual(list(dove.iterdir()), [])
        s = self.ok(self.c.post(f"/api/presente/{pid}/clip/{a['id']}/togli"))               # un video indicato resta dov'è
        self.assertEqual([c["id"] for c in s["clip"]], [b["id"]])
        self.assertTrue(self.clip[0].is_file())

    def test_dal_girato_al_reel(self):
        pid, s = self.con_girato()
        ids = [b["id"] for x in s["copione"]["scene"] for b in x["battute"]]
        # «Video registrato»: ascolta, ritrova le battute, monta
        esito = self.fatto(self.c.post(f"/api/presente/{pid}/prepara"))["risultato"]
        self.assertEqual((esito["battute"], esito["trovate"], esito["mancanti"]), (3, 3, []))
        s = self.stato(pid)
        self.assertEqual((s["tempo"], [c["analizzata"] for c in s["clip"]]), ("montato", [True, True]))
        stato = s["montaggio"]["battute"]
        # la prima è detta una volta; la seconda ha una falsa partenza e due riprese intere: vale l'ultima;
        # la terza è detta con altre parole, e nei sottotitoli c'è quello che è stato detto
        self.assertEqual([len(stato[b]["prese"]) for b in ids], [1, 3, 1])
        self.assertEqual([stato[b]["scelta"] for b in ids], [0, 2, 0])
        self.assertEqual([p["completa"] for p in stato[ids[1]]["prese"]], [False, True, True])
        self.assertEqual(" ".join(w["w"] for w in stato[ids[2]]["prese"][0]["parole"]), "Negativo, quindi, non vuol dire cattivo: significa tolto.")
        pi = self.piano(pid)
        self.assertEqual((pi["mancanti"], pi["da_rimontare"], [b["id"] for b in pi["battute"]]), ([], False, ids))
        self.assertEqual(pi["fotogrammi"], sum(u["n"] for u in pi["unita"]))
        self.assertEqual((pi["montato"]["fotogrammi"], pi["montato"]["impronta"]), (pi["fotogrammi"], pi["impronta"]))
        self.assertEqual(pi["montato"]["battute"], pi["battute"])                           # i tempi delle parole di QUESTO montato
        self.assertLess(pi["durata"], 14)                                                   # 22 secondi di girato, meno di 14 di video
        n = pi["fotogrammi"]
        # il montato è un video verticale vero, lungo quanto dice il piano, con la voce
        montato = presenza.file_montato(presenza.leggi(pid))
        r = self.c.get(f"/api/presente/{pid}/montato.mp4")
        self.assertEqual((r.status_code, r.headers["content-type"], len(r.content)), (200, "video/mp4", montato.stat().st_size))
        detto = subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(montato), "-map", "0:v:0", "-f", "null", "-"],
                               capture_output=True, text=True, timeout=300).stderr
        self.assertRegex(detto, r"Video: h264.*yuv420p\(tv, bt709.*1080x1920")
        self.assertRegex(detto, r"Audio: aac.*48000 Hz, stereo")
        self.assertRegex(detto, rf"frame=\s*{n}\b")
        # un fotogramma di una clip, con la resa della produzione o con una di prova
        a = s["clip"][0]["id"]
        foto = self.c.get(f"/api/presente/{pid}/clip/{a}/fotogramma?t=1")
        self.assertEqual((foto.status_code, foto.headers["content-type"], foto.content[:3]), (200, "image/jpeg", b"\xff\xd8\xff"))
        altra = self.c.get(f"/api/presente/{pid}/clip/{a}/fotogramma?t=1&resa=inchiostro&forza=1&iz=2&ix=.5&iy=.3")
        self.assertEqual(altra.status_code, 200)
        self.assertNotEqual(altra.content, foto.content)
        self.assertEqual(self.c.get(f"/api/presente/{pid}/clip/nessuna/fotogramma").status_code, 404)

        # ---- il reel: le grafiche arrivano dal browser come PNG trasparenti, il video si ritira in un riquadro e torna
        pieno = {"x": 0, "y": 0, "w": W, "h": H}
        finestra = {"x": 240, "y": 1026, "w": 600, "h": 1066}
        geometria = [{"t": 0, **pieno}, {"t": 2, **pieno}, {"t": 2.5, **finestra}, {"t": 5, **finestra}, {"t": 5.5, **pieno}]
        self.no(self.c.post(f"/api/presente/{pid}/video/inizia", json={"geometria": geometria, "fotogrammi": n + 1}), "Il montato è cambiato")
        eid = self.ok(self.c.post(f"/api/presente/{pid}/video/inizia", json={"geometria": geometria, "fotogrammi": n}))["id"]
        vuoto, rosso = png(), png((100, 300, (255, 0, 0)))
        self.no(self.manda(eid, [vuoto], [1, 2]), "Fotogrammi non validi")
        self.assertEqual(self.ok(self.manda(eid, [vuoto, rosso], [30, 30])), {"scritti": 60, "attesi": n})
        # un secondo tentativo butta via il primo, lasciato a metà
        vecchia, eid = eid, self.ok(self.c.post(f"/api/presente/{pid}/video/inizia", json={"geometria": geometria, "fotogrammi": n}))["id"]
        self.assertEqual(list(presenza.ESPORTAZIONI), [eid])
        self.no(self.manda(vecchia, [vuoto], [1]), "non c'è più")
        # quello che non è un PNG ferma tutto
        self.no(self.manda(eid, [b"\xff\xd8\xff" + b"un jpeg" * 30], [5]), "non è un'immagine PNG")
        self.assertEqual(presenza.ESPORTAZIONI, {})
        eid = self.ok(self.c.post(f"/api/presente/{pid}/video/inizia", json={"geometria": geometria, "fotogrammi": n}))["id"]
        self.ok(self.manda(eid, [vuoto, rosso], [30, 30]))
        # se non arrivano tutti i fotogrammi il video non si chiude
        s2 = self.aspetta(self.ok(self.c.post(f"/api/presente/video/{eid}/chiudi", json={}))["lavoro"])
        self.assertEqual(s2["stato"], "errore", s2)
        self.assertIn("Non sono arrivati tutti i fotogrammi", s2["messaggio"])
        self.assertIsNone(self.stato(pid)["video"])
        # quello buono: mezzo secondo senza grafiche, poi la fascia rossa fino alla fine (l'ultimo conta anche oltre il dovuto)
        eid = self.ok(self.c.post(f"/api/presente/{pid}/video/inizia", json={"geometria": geometria, "fotogrammi": n}))["id"]
        self.ok(self.manda(eid, [vuoto], [15]))
        self.assertEqual(self.ok(self.manda(eid, [rosso], [n + 500]))["scritti"], n)
        esito = self.fatto(self.c.post(f"/api/presente/video/{eid}/chiudi", json={"copertina": 1.0}))["risultato"]
        self.assertEqual(presenza.ESPORTAZIONI, {})
        dest = Path(esito["cartella"])
        self.assertEqual(dest.parent, dv.cartella_immagini() / "Con te presente")
        self.assertEqual(sorted(x.name for x in dest.iterdir()), ["reel-copertina.jpg", "reel-didascalia.txt", "reel.mp4"])
        self.assertEqual((dest / "reel-didascalia.txt").read_text(encoding="utf-8"), "Rinforzo negativo e punizione vengono confusi spesso.\n")
        self.assertEqual((dest / "reel-copertina.jpg").read_bytes()[:3], b"\xff\xd8\xff")
        video = self.stato(pid)["video"]
        self.assertEqual((video["durata"], video["peso"], video["cartella"], video["vecchio"]),
                         (pi["durata"], (dest / "reel.mp4").stat().st_size, str(dest), False))
        self.assertEqual((self.stato(pid)["tempo"], presenza.elenco()[0]["tempo_nome"]), ("pronto", "Pronto"))
        detto = subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(dest / "reel.mp4"), "-map", "0:v:0", "-f", "null", "-"],
                               capture_output=True, text=True, timeout=300).stderr
        self.assertRegex(detto, r"Video: h264 \(High\).*yuv420p\(tv, bt709.*1080x1920.*30 fps")
        self.assertRegex(detto, r"Audio: aac")
        self.assertRegex(detto, rf"frame=\s*{n}\b")
        # dentro il video: la fascia rossa delle grafiche c'è solo dopo il primo mezzo secondo; quando il volto è nel
        # riquadro, fuori dal riquadro c'è la carta e dentro il video
        reel = dest / "reel.mp4"
        prima, dopo = colore(reel, .2, 540, 200), colore(reel, 1.2, 540, 200)
        self.assertFalse(prima[0] > 200 and prima[1] < 70, prima)
        self.assertTrue(dopo[0] > 200 and dopo[1] < 70 and dopo[2] < 70, dopo)
        carta = colore(reel, 3.5, 60, 700)
        self.assertTrue(all(abs(a - b) <= 6 for a, b in zip(carta, (255, 253, 248))), carta)
        dentro = colore(reel, 3.5, 540, 1500)
        self.assertFalse(all(abs(a - b) <= 6 for a, b in zip(dentro, (255, 253, 248))), dentro)
        fuori_tutto_schermo = colore(reel, 1.2, 60, 700)
        self.assertFalse(all(abs(a - b) <= 6 for a, b in zip(fuori_tutto_schermo, (255, 253, 248))), fuori_tutto_schermo)
        # il reel si guarda, si scarica e si mostra nel Finder
        r = self.c.get(f"/api/presente/{pid}/reel.mp4")
        self.assertEqual((r.status_code, r.headers["content-type"], len(r.content)), (200, "video/mp4", video["peso"]))
        self.assertIn("attachment", self.c.get(f"/api/presente/{pid}/reel.mp4?scarica=1").headers["content-disposition"])
        copertina = self.c.get(f"/api/presente/{pid}/reel-copertina.jpg")     # la pagina la mostra finché il video non parte
        self.assertEqual((copertina.status_code, copertina.headers["content-type"], copertina.content[:3]),
                         (200, "image/jpeg", b"\xff\xd8\xff"))
        self.ok(self.c.post(f"/api/presente/{pid}/apri"))
        self.assertEqual(self.aperte, [str(reel)])

        # ---- la revisione: quello che cambia i tagli chiede di rimontare, e il reel già fatto risulta di prima
        self.salva(pid, battute={ids[2]: {"detto": "Negativo, quindi, non vuol dire cattivo: vuol dire tolto."}})
        pi2 = self.piano(pid)
        self.assertFalse(pi2["da_rimontare"])                                               # correggere un sottotitolo non tocca il video
        self.assertEqual(pi2["battute"][2]["parole"][-1]["w"], "tolto.")
        self.assertEqual(len(pi2["battute"][2]["parole"]), 9)
        s = self.salva(pid, battute={ids[1]: {"scelta": 1, "fine": .2}, ids[0]: {"inizio": 9, "scelta": 5}, "nessuna": {"scelta": 0}})
        self.assertEqual((s["montaggio"]["battute"][ids[1]]["scelta"], s["montaggio"]["battute"][ids[1]]["fine"]), (1, .2))
        self.assertEqual((s["montaggio"]["battute"][ids[0]]["scelta"], s["montaggio"]["battute"][ids[0]]["inizio"]), (0, 2.0))
        self.salva(pid, battute={ids[0]: {"inizio": 0}})
        pi3 = self.piano(pid)
        self.assertTrue(pi3["da_rimontare"])
        self.assertNotEqual(pi3["impronta"], pi["impronta"])
        self.assertEqual(pi3["montato"]["impronta"], pi["impronta"])                        # finché non si rimonta c'è il video di prima
        self.fatto(self.c.post(f"/api/presente/{pid}/monta"))
        pi4 = self.piano(pid)
        self.assertEqual((pi4["da_rimontare"], pi4["montato"]["impronta"]), (False, pi3["impronta"]))
        self.assertTrue(5 <= pi4["fotogrammi"] - n <= 7, (pi4["fotogrammi"], n))            # due decimi di secondo in più
        self.assertTrue(self.stato(pid)["video"]["vecchio"])
        self.assertEqual([f.name for f in presenza.cartella_lavoro(pid).glob("montato-*.mp4")], [pi4["montato"]["file"]])
        # il colore: cambiarlo chiede di rimontare, e i pezzi già resi con l'altro colore non si riusano
        self.salva(pid, aspetto={"resa": "pastello"})
        self.assertTrue(self.piano(pid)["da_rimontare"])
        self.salva(pid, aspetto={"resa": "carta"})
        self.assertFalse(self.piano(pid)["da_rimontare"])
        # l'inquadratura di un video: anche questa
        s = self.salva(pid, inquadrature={a: {"x": .5, "y": .2, "zoom": 9}})
        self.assertEqual(s["clip"][0]["inquadratura"], {"x": .5, "y": .2, "zoom": 3.0})
        self.assertTrue(self.piano(pid)["da_rimontare"])
        # una battuta tolta dal video e una riscritta: lo script cambiato si riconfronta da solo col girato
        self.salva(pid, battute={ids[0]: {"attiva": False}})
        self.assertEqual([b["id"] for b in self.piano(pid)["battute"]], ids[1:])
        copione = self.stato(pid)["copione"]
        copione["scene"][0]["battute"][0]["testo"] = "Una frase che nel girato non c'è proprio."
        self.salva(pid, copione=copione, battute={ids[0]: {"attiva": True}})
        pi5 = self.piano(pid)
        self.assertEqual(pi5["mancanti"], [ids[0]])
        s = self.stato(pid)
        self.assertEqual(s["montaggio"]["battute"][ids[0]]["prese"], [])
        self.assertEqual((s["montaggio"]["battute"][ids[1]]["scelta"], s["montaggio"]["battute"][ids[1]].get("a_mano")), (1, True))   # la scelta a mano resta
        self.assertEqual(len(s["montaggio"]["avanzi"]), 1)                                  # e la frase rimasta fuori si vede tra gli avanzi
        self.assertIn("Il rinforzo negativo non è una punizione.", s["montaggio"]["avanzi"][0]["testo"])
        # tolto un video, le battute che stavano lì restano senza ripresa
        s = self.ok(self.c.post(f"/api/presente/{pid}/clip/{s['clip'][1]['id']}/togli"))
        self.assertEqual(s["montaggio"]["battute"][ids[2]]["prese"], [])
        self.assertEqual(self.piano(pid)["mancanti"], [ids[0], ids[2]])
        # eliminata la produzione spariscono i pezzi di lavoro; il reel esportato e il girato restano dove sono
        lavoro = presenza.cartella_lavoro(pid)
        self.assertTrue(lavoro.is_dir())
        self.ok(self.c.post(f"/api/presente/{pid}/elimina"))
        self.assertFalse(lavoro.exists())
        self.assertTrue(reel.is_file())
        self.assertTrue(all(x.is_file() for x in self.clip))

    def test_un_lavoro_alla_volta_sulla_stessa_produzione(self):
        pid, s = self.con_girato()
        presenza._al_lavoro.add(pid)                                # come se un montaggio fosse in corso
        try:
            for indirizzo in ("prepara", "monta", f"clip/{s['clip'][0]['id']}/togli", "elimina"):
                self.no(self.c.post(f"/api/presente/{pid}/{indirizzo}"), "Sto già lavorando su questo video")
            self.assertEqual(self.salva(pid, colore="menta")["colore"], "menta")        # il resto si può fare
        finally:
            presenza._al_lavoro.discard(pid)
        # un lavoro finito male lascia libera la produzione
        s = self.aspetta(self.ok(self.c.post(f"/api/presente/{pid}/monta"))["lavoro"])
        self.assertEqual(s["stato"], "errore", s)
        self.assertEqual(presenza._al_lavoro, set())
        self.ok(self.c.post(f"/api/presente/{pid}/elimina"))

    def test_un_girato_che_non_c_entra(self):
        pid = self.nuovo()
        self.salva(pid, copione={"scene": [{"tipo": "volto", "battute": ["Una frase che nel girato non viene mai detta da nessuno."]}]})
        self.ok(self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(self.clip[1])]}))
        esito = self.fatto(self.c.post(f"/api/presente/{pid}/prepara"))["risultato"]
        self.assertEqual((esito["trovate"], len(esito["mancanti"])), (0, 1))
        self.assertEqual(self.stato(pid)["tempo"], "girato")                                # niente da montare
        s = self.aspetta(self.ok(self.c.post(f"/api/presente/{pid}/monta"))["lavoro"])
        self.assertEqual(s["stato"], "errore", s)
        self.assertIn("non ho ritrovato nessuna battuta", s["messaggio"])
        # il video sparisce dal disco dopo essere stato indicato: lo dice, senza rompersi
        sparito = self.girato / "sparito.mp4"
        shutil.copy(self.clip[1], sparito)
        s = self.ok(self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(sparito)]}))
        sparito.unlink()
        self.assertEqual([c["c_e"] for c in self.stato(pid)["clip"]], [True, False])
        s = self.aspetta(self.ok(self.c.post(f"/api/presente/{pid}/prepara"))["lavoro"])
        self.assertEqual(s["stato"], "errore", s)
        self.assertIn("Non trovo più «sparito.mp4»", s["messaggio"])


if __name__ == "__main__":
    unittest.main()
