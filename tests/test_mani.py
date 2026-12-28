"""«Mani e voce»: il reel senza volto, con il foglio ripreso dall'alto e la voce registrata a parte.

Claude e l'ascolto sono simulati (le parole si leggono dal file accanto alla registrazione); ffmpeg è vero.

    ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_mani
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import test_divulgazione as td  # noqa: E402
import test_presenza as tp  # noqa: E402
import mani_di_prova  # noqa: E402
import mano  # noqa: E402
import montaggio as mo  # noqa: E402
import presenza  # noqa: E402
import ricava  # noqa: E402

FPS = mo.FPS


class Motore(unittest.TestCase):
    """Le parti pure: chi sta sotto quale tratto di voce, e le pause che scorrono veloci."""

    SCENE = [{"id": "a", "t0": 0.0, "t1": 2.0}, {"id": "b", "t0": 2.0, "t1": 6.0}, {"id": "c", "t0": 6.0, "t1": 9.0}]

    def test_un_video_per_scena_alla_velocita_che_serve(self):
        clip = [{"id": "x", "durata": 6.0}, {"id": "y", "durata": 10.0}, {"id": "z", "durata": 1.5}]
        g = mo.mani_sulla_voce(self.SCENE, clip, 270)
        self.assertEqual([(t["clip"], t["scene"], t["n"]) for t in g], [("x", ["a"], 60), ("y", ["b"], 120), ("z", ["c"], 90)])
        self.assertEqual([t["passo"] for t in g], [3.0, 2.5, 1.0])              # 6 s in 2, 10 in 4; il terzo al naturale
        self.assertEqual([t["fermo"] for t in g], [0.0, 0.0, 1.5])              # e poi fermo sul disegno finito
        self.assertEqual(sum(t["n"] for t in g), 270)
        self.assertEqual([t["o0"] for t in g], [0.0, 2.0, 6.0])

    def test_un_video_solo_copre_tutto(self):
        g = mo.mani_sulla_voce(self.SCENE, [{"id": "x", "durata": 27.0}], 270)
        self.assertEqual([(t["clip"], t["scene"], t["n"], t["passo"]) for t in g], [("x", ["a", "b", "c"], 270, 3.0)])

    def test_meno_video_che_scene_e_scene_scelte_a_mano(self):
        # due video per tre scene: il primo la prima, l'ultimo le altre due
        g = mo.mani_sulla_voce(self.SCENE, [{"id": "x", "durata": 4.0}, {"id": "y", "durata": 7.0}], 270)
        self.assertEqual([(t["clip"], t["scene"]) for t in g], [("x", ["a"]), ("y", ["b", "c"])])
        # scelte a mano: y per la prima scena, x per il resto; da/a tolgono la mano che entra e che esce
        g = mo.mani_sulla_voce(self.SCENE, [{"id": "x", "durata": 9.0, "da": 1.0, "a": 8.0}, {"id": "y", "durata": 7.0, "scene": ["a", "a"]}], 270)
        self.assertEqual([(t["clip"], t["scene"], t["t0"], t["t1"]) for t in g], [("y", ["a"], 0.0, 7.0), ("x", ["b", "c"], 1.0, 8.0)])
        self.assertEqual(g[1]["passo"], 1.0)                                    # 7 secondi di video per 7 di voce
        # un video con scene che non ci sono più resta fuori; uno in più non serve
        g = mo.mani_sulla_voce(self.SCENE, [{"id": "x", "durata": 9.0, "scene": ["q", "q"]}, {"id": "y", "durata": 9.0}], 270)
        self.assertEqual([(t["clip"], t["scene"]) for t in g], [("y", ["a", "b", "c"])])
        self.assertEqual(mo.mani_sulla_voce(self.SCENE, [], 270), [])
        self.assertEqual(mo.mani_sulla_voce([], [{"id": "x", "durata": 9.0}], 0), [])

    def test_le_pause_in_cui_si_scrive_scorrono_veloci(self):
        parole = [{"w": w, "t0": t, "t1": t + .3} for w, t in (("uno", 1.0), ("due", 1.4), ("tre", 8.0), ("quattro", 8.4))]
        ril, att = mo.varchi(parole, [[.95, 1.75], [7.95, 8.75]], 12.0)
        clip = [{"id": "c", "durata": 12.0, "parole": parole, "ril": ril, "att": att}]
        presa = lambda da, a: {"prese": [{"clip": "c", "da": da, "a": a, "completa": True, "voto": 1,
                                         "parole": [{"w": parole[i]["w"], "i": i} for i in range(da, a)]}], "scelta": 0}
        bb, stato = [{"id": "p", "testo": "uno due"}, {"id": "s", "testo": "tre quattro"}], {"p": presa(0, 2), "s": presa(2, 4)}
        taglia = mo.piano(bb, clip, stato)
        self.assertEqual((len(taglia["unita"]), taglia["veloci"]), (2, []))
        self.assertEqual(taglia["unita"][1]["zoom"], mo.TAGLI["stacco"])       # uno stacco, come nel reel con il volto
        veloce = mo.piano(bb, clip, stato, {"veloci": 3, "stacco": 1.0})
        u = veloce["unita"]
        self.assertEqual([bool(x.get("passo")) for x in u], [False, True, False])
        self.assertEqual((u[1]["t0"], u[1]["t1"]), (u[0]["t1"], u[2]["t0"]))    # il tratto in mezzo c'è tutto
        self.assertAlmostEqual(u[1]["n"] / FPS, (u[1]["t1"] - u[1]["t0"]) / u[1]["passo"], delta=.02)
        self.assertEqual([x["zoom"] for x in u], [1.0, 1.0, 1.0])
        self.assertLessEqual(u[1]["n"] / FPS, mo.TAGLI["tetto"] + .02)          # sei secondi di pausa: non più di due e mezzo
        self.assertGreaterEqual(u[1]["passo"], 3)
        self.assertEqual(veloce["fotogrammi"], sum(x["n"] for x in u))
        self.assertEqual(len(veloce["veloci"]), 1)
        # le parole della seconda battuta arrivano dopo il tratto veloce
        self.assertAlmostEqual(veloce["battute"][1]["o0"], u[2]["o0"], delta=.01)

    def test_l_inquadratura_intera_sta_dentro_il_formato(self):
        c = {"larghezza": 2388, "altezza": 1668}
        self.assertEqual(len(mo.ritaglio(c, None)), 4)
        rit = mo.ritaglio(c, None, intera=True)
        self.assertEqual(rit, (2388, 1668, 0, 0, "intera"))
        filtro = mo._filtro_video(c, rit, "cubo.cube")
        self.assertIn("scale=1080:754", filtro)
        self.assertIn("pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0xfffdf8", filtro)


class Script(unittest.TestCase):
    prepara = td.Divulgazione.prepara
    setUp, tearDown = tp.Pagine.setUp, tp.Pagine.tearDown
    aspetta, ok, no, fatto, stato, salva = tp.Pagine.aspetta, tp.Pagine.ok, tp.Pagine.no, tp.Pagine.fatto, tp.Pagine.stato, tp.Pagine.salva

    def nuovo(self, scrivi=True):
        r = self.ok(self.c.post("/api/presente/crea", json={"tipo": "mani", "scrivi": scrivi,
                                                            "origine": {"tipo": "nuovo", "argomento": "Rinforzo negativo e punizione"}}))
        if scrivi:
            self.assertEqual(self.aspetta(r["lavoro"])["stato"], "fatto")
        return r["id"]

    def test_claude_scrive_cosa_dire_e_cosa_disegnare(self):
        pid = self.nuovo()
        s = self.stato(pid)
        self.assertEqual((s["formato"], s["mani"]["pause"], s["voce_a_parte"]), ("mani", "veloci", False))
        scene = s["copione"]["scene"]
        self.assertEqual([x["tipo"] for x in scene], ["apertura", "catena", "chiusura"])
        self.assertTrue(all(x.get("mano") for x in scene))
        self.assertIn("RINFORZO NEGATIVO", scene[0]["mano"])
        self.assertEqual(scene[1]["voci"], ["Segnale", "Cintura", "Silenzio"])
        chiesto = presenza.prompt_copione(presenza.leggi(pid))
        for pezzo in ("FORMATO_MANI_COPIONE", "UN SOLO FOGLIO", "<mano>", "registrata a parte", "TRE parole", "restano VUOTI"):
            self.assertIn(pezzo, chiesto)
        self.assertNotIn("guardando in camera", chiesto)
        # l'indicazione per le mani si corregge a mano e resta entro la sua misura
        scene[0]["mano"] = "Scrivi in alto la parola chiave " + "x" * 400
        s = self.salva(pid, copione={"scene": scene})
        self.assertLessEqual(len(s["copione"]["scene"][0]["mano"]), presenza.MAX_MANO * 2)
        # il reel con il volto non cambia: niente «mano» nella richiesta, e la sua pagina ha i suoi tipi
        volto = tp.Pagine.nuovo(self)
        self.assertNotIn("<mano>", presenza.prompt_copione(presenza.leggi(volto)))
        self.assertEqual(self.stato(volto)["formato"], "volto")

    def test_le_pagine(self):
        pid = self.nuovo()
        h = self.c.get("/divulgazione/presente").text
        for pezzo in ('data-tipo="mani"', "Mani e voce", "registrata a parte con il microfono"):
            self.assertIn(pezzo, h)
        h = self.c.get(f"/divulgazione/presente/{pid}").text
        for pezzo in ('id="p-guida"', "Guida al disegno", "La mano la disegna Postilla", "La voce (e, se vuoi, i video delle mani)",
                      'id="p-guida-velo"', "Pennarello nero a punta media", 'id="p-intera"', 'id="p-pause"', "Che cosa fanno le mani"):
            self.assertIn(pezzo, h)
        volto = tp.Pagine.nuovo(self)
        h = self.c.get(f"/divulgazione/presente/{volto}").text
        for pezzo in ('id="p-guida"', 'id="p-guida-velo"', 'id="p-intera"', "Che cosa fanno le mani"):
            self.assertNotIn(pezzo, h)
        # nella raccolta dei reel e nell'elenco si riconosce
        self.assertEqual(sorted(x["tipo_nome"] for x in presenza.elenco()), ["Mani e voce", "Reel"])

    def test_le_scelte_restano_nei_limiti(self):
        pid = self.nuovo(scrivi=False)
        s = self.salva(pid, mani={"pause": "tagliate", "passo": 40, "intera": 1, "segno": False})
        self.assertEqual(s["mani"], {"pause": "tagliate", "passo": 8.0, "intera": True, "segno": False})
        s = self.salva(pid, mani={"pause": "boh", "passo": "x"})
        self.assertEqual((s["mani"]["pause"], s["mani"]["passo"]), ("tagliate", 8.0))
        volto = tp.Pagine.nuovo(self)
        self.assertIsNone(self.salva(volto, mani={"pause": "tagliate"})["mani"])


class ManoAnimata(unittest.TestCase):
    """Che cosa scrive la mano e quando: solo conti, niente immagini."""

    SCENE = [{"id": "a", "tipo": "apertura", "titolo": "Il rinforzo negativo è una punizione?"},
             {"id": "b", "tipo": "catena", "voci": ["Segnale", "Cintura", "Silenzio"]},
             {"id": "c", "tipo": "confronto", "colonne": ["Rinforzo", "Punizione"], "voci": ["aumenta", "diminuisce"]},
             {"id": "d", "tipo": "matrice", "righe": ["Positivo", "Negativo"], "colonne": ["Rinforzo", "Punizione"],
              "voci": ["aggiungo, aumenta", "aggiungo, cala", "tolgo, aumenta", "tolgo, cala"]},
             {"id": "e", "tipo": "elenco", "titolo": "Tre cose", "voci": ["Il comportamento aumenta", "Uno stimolo viene tolto"]},
             {"id": "f", "tipo": "grafico", "titolo": "Che cosa succede", "grafico": "burst"},
             {"id": "g", "tipo": "volto"},
             {"id": "h", "tipo": "volto", "scritta": "tolto"},
             {"id": "i", "tipo": "chiusura", "testo": "Negativo vuol dire tolto, non cattivo"}]

    def test_ogni_scena_sta_nel_foglio(self):
        d = mano.fogli(self.SCENE)
        self.assertEqual([x["id"] for x in d], list("abcdefhi"))               # la scena senza niente da scrivere non c'è
        for x in d:
            punti = [p for e in x["elementi"] for t in e["tratti"] for p in t]
            self.assertGreaterEqual(min(p[0] for p in punti), mano.X0 - 25, x["id"])
            self.assertLessEqual(max(p[0] for p in punti), mano.X1 + 25, x["id"])
            self.assertGreaterEqual(min(p[1] for p in punti), mano.Y0 - 40, x["id"])
            self.assertLessEqual(max(p[1] for p in punti), mano.Y1 + 25, x["id"])     # mai sotto i sottotitoli
        fogli = [x["foglio"] for x in d]
        self.assertEqual(fogli, sorted(fogli))
        self.assertGreater(fogli[-1], fogli[-2])                                # la chiusura ha un foglio suo
        self.assertEqual(mano.fogli(self.SCENE), d)                             # lo stesso script, lo stesso disegno

    def test_le_lettere(self):
        self.assertEqual(mano._lettere("perché"), [("P", ""), ("E", ""), ("R", ""), ("C", ""), ("H", ""), ("E", "´")])
        self.assertEqual([c for c, _ in mano._lettere("«più» 🙂 ABA")], list("PIUABA"))     # quello che non si sa scrivere si salta
        for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;?!'-()/%+=":
            self.assertIn(c, mano.LETTERE)
        lunga = {"id": "x", "tipo": "apertura", "titolo": "Elettroencefalograficamente parlando di comportamentismo radicale"}
        punti = [p for e in mano.fogli([lunga])[0]["elementi"] for t in e["tratti"] for p in t]
        self.assertLessEqual(max(p[1] for p in punti), mano.Y1 + 25)

    def test_ogni_parola_aspetta_di_essere_detta(self):
        d = mano.fogli(self.SCENE[:2])
        nel_tempo = [{"id": "a", "t0": 0.0, "t1": 4.0}, {"id": "b", "t0": 4.0, "t1": 20.0}]
        parole = {"b": [{"w": "Il", "t": 4.2}, {"w": "segnale,", "t": 5.0}, {"w": "la", "t": 9.6}, {"w": "cintura", "t": 10.0},
                        {"w": "e", "t": 14.4}, {"w": "il", "t": 14.6}, {"w": "silenzio.", "t": 15.0}]}
        el = mano.tempi(d, nel_tempo, parole, 20.0)
        for a, b in zip(el, el[1:]):
            self.assertLessEqual(a["t1"], b["t0"] + .002)                      # una cosa alla volta
        prima, dopo = [e for e in el if e["t1"] <= 4.0], [e for e in el if e["t0"] >= 4.0]
        self.assertEqual(len(prima) + len(dopo), len(el))                       # il titolo finisce prima che cominci la catena
        self.assertLessEqual(max(e["t1"] for e in el), 20.0 - .2)
        # nella catena: riquadro, parola, freccia, riquadro, parola, freccia, riquadro, parola
        cintura, silenzio = dopo[4], dopo[7]
        self.assertAlmostEqual(cintura["t0"], 10.0 - .12, delta=.05)
        self.assertAlmostEqual(silenzio["t0"], 15.0 - .12, delta=.05)
        stretto = mano.tempi(d, [{"id": "a", "t0": 0.0, "t1": 1.0}, {"id": "b", "t0": 1.0, "t1": 2.5}], parole, 2.5)
        self.assertLessEqual(max(e["t1"] for e in stretto), 2.5)               # scena corta: la mano va più svelta, ma finisce
        self.assertNotEqual(mano.impronta(self.SCENE, nel_tempo, parole, 360), mano.impronta(self.SCENE, nel_tempo, {}, 360))


@unittest.skipUnless(ricava.ffmpeg(), "serve ffmpeg")
class Montaggio(unittest.TestCase):
    prepara = td.Divulgazione.prepara
    setUp, tearDown = tp.Pagine.setUp, tp.Pagine.tearDown
    aspetta, ok, no, fatto, stato, salva = tp.Pagine.aspetta, tp.Pagine.ok, tp.Pagine.no, tp.Pagine.fatto, tp.Pagine.stato, tp.Pagine.salva
    nuovo = Script.nuovo

    @classmethod
    def setUpClass(cls):
        cls.girato = Path(tempfile.mkdtemp(prefix="postilla-mani-"))
        cls.file = mani_di_prova.crea(cls.girato, piccolo=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.girato, ignore_errors=True)

    def percorsi(self, pid, *file):
        return self.c.post(f"/api/presente/{pid}/clip/percorsi", json={"percorsi": [str(x) for x in file]})

    def piano(self, pid):
        return self.ok(self.c.get(f"/api/presente/{pid}/piano"))

    def con_titolo(self, pid, titolo):
        copione = self.stato(pid)["copione"]
        copione["scene"][0]["titolo"] = titolo
        return copione

    def sonda(self, video: Path) -> str:
        return subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(video), "-map", "0:v:0", "-f", "null", "-"],
                              capture_output=True, text=True, timeout=300).stderr

    def test_la_voce_a_parte_e_le_mani_che_la_seguono(self):
        pid = self.nuovo()
        # un video senza audio in un reel con il volto non entra; qui sì, e la registrazione audio pure
        volto = tp.Pagine.nuovo(self)
        self.no(self.percorsi(volto, self.file["mani"][0]), "non ha l'audio")
        self.no(self.percorsi(volto, self.file["voce"]), "non è un video che conosco")
        s = self.ok(self.percorsi(pid, self.file["voce"]))
        self.assertEqual([(c["nome"], c["ruolo"]) for c in s["clip"]], [("voce.wav", "voce")])
        self.assertTrue(s["voce_a_parte"])
        # solo la voce basta: la mano la disegna Postilla, lunga quanto la voce tagliata
        self.assertTrue(s["animata"])
        self.fatto(self.c.post(f"/api/presente/{pid}/prepara"))
        pi = self.piano(pid)
        self.assertTrue(pi["animata"])
        self.assertEqual((pi["mani"], pi["veloci"], pi["da_rimontare"]), ([], [], False))
        montato = presenza.file_montato(presenza.leggi(pid))
        self.assertRegex(self.sonda(montato), rf"frame=\s*{pi['fotogrammi']}\b")
        self.assertIn("1080x1920", self.sonda(montato))
        self.salva(pid, copione=self.con_titolo(pid, "Un titolo diverso"))          # cambia quello che la mano scrive: si rimonta
        self.assertTrue(self.piano(pid)["da_rimontare"])
        self.salva(pid, copione=self.con_titolo(pid, "Il rinforzo negativo è una punizione?"))
        self.assertFalse(self.piano(pid)["da_rimontare"])
        s = self.ok(self.percorsi(pid, *self.file["mani"]))
        self.assertEqual([c["ruolo"] for c in s["clip"]], ["voce", "mani", "mani", "mani"])
        self.assertFalse(s["animata"])                                          # con i suoi video si usano quelli
        self.assertEqual([c["audio"] for c in s["clip"]], [True, False, False, False])
        self.assertEqual(self.c.get(f"/api/presente/{pid}/clip/{s['clip'][0]['id']}/fotogramma").status_code, 404)   # la voce non ha immagini
        self.assertEqual(self.c.get(f"/api/presente/{pid}/clip/{s['clip'][1]['id']}/fotogramma?t=1").status_code, 200)

        esito = self.fatto(self.c.post(f"/api/presente/{pid}/prepara"))["risultato"]
        self.assertEqual((esito["battute"], esito["trovate"], esito["mancanti"]), (3, 3, []))
        s = self.stato(pid)
        self.assertEqual((s["tempo"], [c["analizzata"] for c in s["clip"]]), ("montato", [True, False, False, False]))
        ids = [b["id"] for x in s["copione"]["scene"] for b in x["battute"]]
        stato = s["montaggio"]["battute"]
        self.assertEqual([len(stato[b]["prese"]) for b in ids], [1, 3, 1])     # la falsa partenza e le due riprese della seconda
        self.assertEqual([stato[b]["scelta"] for b in ids], [0, 2, 0])
        pi = self.piano(pid)
        voce, mani = s["clip"][0]["id"], [c["id"] for c in s["clip"][1:]]
        self.assertEqual({u["clip"] for u in pi["unita"]}, {voce})             # si taglia solo la voce
        self.assertEqual([g["clip"] for g in pi["mani"]], mani)                # un video per scena, in ordine
        self.assertEqual(sum(g["n"] for g in pi["mani"]), pi["fotogrammi"])
        self.assertFalse(pi["da_rimontare"])
        g1, g2, g3 = pi["mani"]
        self.assertGreater(g1["passo"], 1.5)                                    # 6 secondi di disegno per una battuta: accelerato
        self.assertGreater(g2["passo"], 1.5)
        self.assertEqual((g3["passo"], g3["fermo"] > 0), (1.0, False) if g3["n"] / FPS <= 4 else (1.0, True))
        self.assertEqual([round(v["o0"], 2) for v in pi["veloci"]], [round(g1["o0"], 2), round(g2["o0"], 2)])
        self.assertEqual(pi["montato"]["veloci"], pi["veloci"])

        montato = presenza.file_montato(presenza.leggi(pid))
        detto = self.sonda(montato)
        self.assertRegex(detto, r"Video: h264.*yuv420p\(tv, bt709.*1080x1920")
        self.assertRegex(detto, r"Audio: aac.*48000 Hz, stereo")
        self.assertRegex(detto, rf"frame=\s*{pi['fotogrammi']}\b")
        # il disegno finisce con la voce: il quadrato in fondo a destra c'è solo a nove decimi del video delle mani
        quadrato = lambda t: sum(tp.colore(montato, t, 870, 1550))
        fine1 = g2["o0"]
        self.assertGreater(quadrato(g1["o0"] + .2), 500)                        # all'inizio il foglio è bianco
        self.assertLess(quadrato(fine1 - .08), 200)                             # alla fine della prima scena il disegno è finito
        self.assertGreater(quadrato(fine1 + .25), 500)                          # e la seconda riparte da un foglio suo
        self.assertLess(quadrato(g3["o0"] - .08), 200)

        # a mano: il secondo video per tutte le scene, usato da 1 a 9 secondi
        s = self.salva(pid, mani_video={mani[1]: {"da": 1, "a": 9, "scene": [s["copione"]["scene"][0]["id"], s["copione"]["scene"][2]["id"]]}})
        pi = self.piano(pid)
        self.assertTrue(pi["da_rimontare"])
        self.assertEqual([(g["clip"], g["t0"], g["t1"], len(g["scene"])) for g in pi["mani"]], [(mani[1], 1.0, 9.0, 3)])
        self.fatto(self.c.post(f"/api/presente/{pid}/monta"))
        pi = self.piano(pid)
        self.assertFalse(pi["da_rimontare"])
        self.assertRegex(self.sonda(presenza.file_montato(presenza.leggi(pid))), rf"frame=\s*{pi['fotogrammi']}\b")
        # «da sé»: tornano a prendersi le scene in ordine
        self.salva(pid, mani_video={mani[1]: {"scene": None}})
        self.assertEqual([g["clip"] for g in self.piano(pid)["mani"]], mani)
        # l'inquadratura intera cambia il montato
        self.salva(pid, mani={"intera": True})
        self.assertTrue(self.piano(pid)["da_rimontare"])

    def test_la_voce_nel_video_e_le_pause_veloci(self):
        pid = self.nuovo()
        s = self.ok(self.percorsi(pid, self.file["con_voce"]))
        self.assertEqual(([c["ruolo"] for c in s["clip"]], s["voce_a_parte"]), (["mani"], False))
        esito = self.fatto(self.c.post(f"/api/presente/{pid}/prepara"))["risultato"]
        self.assertEqual((esito["trovate"], esito["mancanti"]), (3, []))
        pi = self.piano(pid)
        self.assertNotIn("mani", pi)
        self.assertEqual([bool(u.get("passo")) for u in pi["unita"]], [False, True, False, True, False])
        self.assertEqual(len(pi["veloci"]), 2)
        self.assertTrue(all(v["o1"] - v["o0"] <= mo.TAGLI["tetto"] + .05 for v in pi["veloci"]))
        veloce = pi["durata"]
        self.assertRegex(self.sonda(presenza.file_montato(presenza.leggi(pid))), rf"frame=\s*{pi['fotogrammi']}\b")
        # «si taglia»: le pause spariscono e il video si accorcia
        self.salva(pid, mani={"pause": "tagliate"})
        pi = self.piano(pid)
        self.assertEqual((pi["veloci"], pi["da_rimontare"]), ([], True))
        self.assertLess(pi["durata"], veloce - 2)
        # più veloce: i tratti durano meno
        self.salva(pid, mani={"pause": "veloci", "passo": 6})
        self.assertLess(self.piano(pid)["durata"], veloce)


if __name__ == "__main__":
    unittest.main()
