"""Il motore del montaggio di «Con te presente»: tutto quello che non tocca ffmpeg.

Il girato qui è fatto di sole parole con i loro tempi (come le darebbe il riconoscimento della voce): si prova che
il copione viene ritrovato nel parlato, che si tiene la ripresa giusta, che i tagli cadono nelle pause e che i
conti dei fotogrammi tornano.

    python -m unittest tests.test_montaggio
"""
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import montaggio as mo  # noqa: E402


def parlato(frasi, inizio=0.5, parola=0.30, spazio=0.06):
    """Le parole con i tempi di un girato finto. `frasi`: testi (stringhe) e pause in secondi (numeri) in fila;
    tra due frasi senza pausa esplicita resta solo lo spazio tra due parole. Rende (parole, tratti, durata)."""
    t, parole, tratti = inizio, [], []
    for f in frasi:
        if isinstance(f, (int, float)):
            t += f
            continue
        t0 = t
        for w in f.split():
            parole.append({"w": w, "t0": round(t, 3), "t1": round(t + parola, 3)})
            t += parola + spazio
        tratti.append([round(t0, 3), round(t - spazio, 3)])
    uniti = []
    for a, b in tratti:                                   # due frasi attaccate sono un tratto di voce solo
        if uniti and a - uniti[-1][1] < .12:
            uniti[-1][1] = b
        else:
            uniti.append([a, b])
    return parole, uniti, round(t + .6, 3)


def clip(cid, frasi, **k):
    parole, tratti, durata = parlato(frasi, **k)
    ril, att = mo.varchi(parole, tratti, durata)
    return {"id": cid, "durata": durata, "parole": parole, "tratti": tratti, "ril": ril, "att": att}


def stato_da(battute, girato):
    trovato = mo.allinea(battute, girato)
    return {b["id"]: {"prese": trovato["prese"].get(b["id"], []), "scelta": mo.scegli(trovato["prese"].get(b["id"], []))}
            for b in battute}, trovato


B = [{"id": "b1", "testo": "Il rinforzo negativo non è una punizione."},
     {"id": "b2", "testo": "Rinforzo vuol dire che il comportamento aumenta."},
     {"id": "b3", "testo": "Negativo significa soltanto che uno stimolo viene tolto."}]


class Sonda(unittest.TestCase):

    def test_video_del_telefono_in_hdr(self):
        s = mo.leggi_sonda(
            "Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'IMG_0001.MOV':\n"
            "  Duration: 00:01:02.53, start: 0.000000, bitrate: 14000 kb/s\n"
            "  Stream #0:0[0x1](und): Video: hevc (Main 10) (hvc1 / 0x31637668), yuv420p10le(tv, bt2020nc/bt2020/arib-std-b67), "
            "1920x1080, 13000 kb/s, 29.98 fps, 29.97 tbr, 600 tbn (default)\n"
            "    Side data:\n      displaymatrix: rotation of -90.00 degrees\n"
            "  Stream #0:1[0x2](und): Audio: aac (LC) (mp4a / 0x6134706D), 44100 Hz, stereo, fltp, 180 kb/s (default)\n")
        self.assertEqual(s["durata"], 62.53)
        self.assertTrue(s["audio"] and s["video"])
        self.assertEqual((s["larghezza"], s["altezza"], s["giro"]), (1080, 1920, 270))      # girato in verticale
        self.assertEqual((s["hdr"], s["bit"], s["matrice"], s["pieno"]), ("hlg", 10, "bt2020", False))
        self.assertEqual(s["codec"], "hevc")
        self.assertAlmostEqual(s["fps"], 29.98)

    def test_video_normale_e_copertina_allegata(self):
        s = mo.leggi_sonda(
            "  Duration: 00:00:08.00, start: 0.000000, bitrate: 900 kb/s\n"
            "  Stream #0:0: Video: mjpeg, yuvj420p(pc), 600x600, 90k tbr (attached pic)\n"
            "  Stream #0:1(und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(tv, bt709, progressive), 1280x720 "
            "[SAR 1:1 DAR 16:9], 800 kb/s, 25 fps, 25 tbr, 12800 tbn (default)\n"
            "  Stream #0:2(und): Audio: aac (LC), 48000 Hz, mono, fltp, 96 kb/s\n")
        self.assertEqual((s["larghezza"], s["altezza"], s["giro"], s["fps"]), (1280, 720, 0, 25.0))
        self.assertEqual((s["hdr"], s["bit"], s["matrice"], s["pieno"]), ("", 8, "bt709", False))

    def test_senza_video_o_senza_audio(self):
        solo_audio = mo.leggi_sonda("  Duration: 00:00:03.00, start: 0\n  Stream #0:0: Audio: mp3, 44100 Hz, stereo\n")
        self.assertTrue(solo_audio["audio"])
        self.assertFalse(solo_audio["video"])
        muto = mo.leggi_sonda("  Duration: 00:00:03.00\n  Stream #0:0: Video: h264, yuvj420p(pc, bt470bg), 640x480, 30 fps\n")
        self.assertFalse(muto["audio"])
        self.assertEqual((muto["matrice"], muto["pieno"]), ("bt601", True))
        self.assertEqual(mo.leggi_sonda("")["durata"], 0.0)


class Voce(unittest.TestCase):

    def test_i_tratti_di_voce_si_leggono_da_un_file(self):
        import struct
        import wave
        sr = 16000
        campioni = []
        for k in range(sr * 3):                                   # un secondo di silenzio, uno di «voce», uno di silenzio
            t = k / sr
            campioni.append(int(9000 * math.sin(2 * math.pi * 180 * t)) if 1.0 <= t < 2.0 else int(30 * math.sin(k)))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "voce.wav"
            with wave.open(str(f), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes(struct.pack(f"<{len(campioni)}h", *campioni))
            tratti = mo.inviluppo(f)
        self.assertEqual(len(tratti), 1)
        self.assertAlmostEqual(tratti[0][0], 1.0, delta=.05)
        self.assertAlmostEqual(tratti[0][1], 2.0, delta=.05)

    def test_i_varchi_stanno_tra_le_parole(self):
        parole, tratti, durata = parlato(["uno due", 1.0, "tre"])
        ril, att = mo.varchi(parole, tratti, durata)
        self.assertEqual(len(ril), len(parole) + 1)
        for i in range(len(parole) + 1):
            self.assertLessEqual(ril[i], att[i])
        # tra «due» e «tre» c'è un secondo di silenzio: il rilascio sta alla fine di «due», l'attacco all'inizio di «tre»
        self.assertAlmostEqual(ril[2], parole[1]["t1"], delta=.1)
        self.assertAlmostEqual(att[2], parole[2]["t0"], delta=.1)
        self.assertGreater(att[2] - ril[2], .8)
        self.assertEqual(att[3], durata)


class Copione(unittest.TestCase):

    def test_le_parole_si_confrontano_senza_accenti_ne_punti(self):
        self.assertEqual(mo.norma("Punizione."), "punizione")
        self.assertEqual(mo.norma("È"), "e")
        self.assertEqual(mo.norma("«perché»"), "perche")
        self.assertEqual(mo.norma("…"), "")
        self.assertGreater(mo.simile("comportamento", "comportamenti"), .8)

    def test_una_falsa_partenza_non_e_la_ripresa_buona(self):
        girato = [clip("c1", ["Il rinforzo negativo non è", 1.2, "Il rinforzo negativo non è una punizione", 1.0,
                              "Rinforzo vuol dire che il comportamento aumenta"])]
        stato, _ = stato_da(B, girato)
        prese = stato["b1"]["prese"]
        self.assertEqual(len(prese), 2)                           # la falsa partenza e la frase intera
        self.assertFalse(prese[0]["completa"])
        self.assertTrue(prese[1]["completa"])
        self.assertEqual(stato["b1"]["scelta"], 1)
        self.assertEqual([p["w"] for p in prese[1]["parole"]], B[0]["testo"].split())

    def test_due_parole_e_poi_si_ricomincia_non_sono_una_ripresa(self):
        girato = [clip("c1", ["Il rinforzo", 1.2, "Il rinforzo negativo non è una punizione"])]
        stato, trovato = stato_da(B, girato)
        self.assertEqual(len(stato["b1"]["prese"]), 1)
        self.assertEqual((stato["b1"]["prese"][0]["da"], stato["b1"]["prese"][0]["a"]), (2, 9))
        self.assertEqual(trovato["avanzi"], [])                   # due parole sole non sono nemmeno una frase da segnalare

    def test_tra_due_riprese_intere_vince_l_ultima(self):
        girato = [clip("c1", ["Rinforzo vuol dire che il comportamento aumenta", 1.5,
                              "Rinforzo vuol dire che il comportamento aumenta"]),
                  clip("c2", ["Rinforzo vuol dire che il comportamento aumenta"])]
        stato, _ = stato_da(B, girato)
        prese = stato["b2"]["prese"]
        self.assertEqual([p["clip"] for p in prese], ["c1", "c1", "c2"])     # nell'ordine del girato
        self.assertEqual(stato["b2"]["scelta"], 2)
        self.assertEqual(stato["b1"]["prese"], [])
        self.assertEqual(stato["b1"]["scelta"], -1)

    def test_una_frase_detta_con_altre_parole_si_ritrova_e_i_sottotitoli_dicono_il_vero(self):
        girato = [clip("c1", ["Rinforzo vuol dire che il comportamento cresce"])]
        stato, _ = stato_da(B, girato)
        presa = stato["b2"]["prese"][0]
        self.assertTrue(presa["completa"])
        self.assertLess(presa["voto"], 1)
        parole = [p["w"] for p in presa["parole"]]
        self.assertEqual(parole[-1], "cresce")                    # quello che è stato detto, non quello che era scritto
        self.assertEqual(parole[:-1], B[1]["testo"].split()[:-1])

    def test_una_parola_sentita_come_due_resta_scritta_come_nel_copione(self):
        b = [{"id": "x1", "testo": "L'intraverbale è un operante verbale."}]
        girato = [clip("c1", ["L'intra verbale è un operante verbale"])]
        stato, _ = stato_da(b, girato)
        presa = stato["x1"]["prese"][0]
        self.assertTrue(presa["completa"])
        self.assertEqual([p["w"] for p in presa["parole"]], b[0]["testo"].split())
        self.assertEqual((presa["da"], presa["parole"][0]["i"], presa["parole"][0]["f"]), (0, 0, 1))   # dura quanto le due dette
        b = [{"id": "x2", "testo": "Un operante verbale è l'intraverbale."}]            # anche in fondo alla frase
        girato = [clip("c1", ["Un operante verbale è l'intra verbale", 1.0, "e poi basta così"])]
        stato, _ = stato_da(b, girato)
        presa = stato["x2"]["prese"][0]
        self.assertEqual([p["w"] for p in presa["parole"]], b[0]["testo"].split())
        self.assertEqual((presa["a"], presa["parole"][-1]["i"], presa["parole"][-1]["f"]), (6, 4, 5))

    def test_due_parole_dette_come_una_si_dividono_il_tempo(self):
        b = [{"id": "x3", "testo": "Rinforzo vuol dire aumento."}]
        girato = [clip("c1", ["Rinforzo vuoldire aumento"])]
        stato, _ = stato_da(b, girato)
        presa = stato["x3"]["prese"][0]
        self.assertEqual([(p["w"], p["i"]) for p in presa["parole"]], [("Rinforzo", 0), ("vuol", 1), ("dire", 1), ("aumento.", 2)])
        parole = mo.piano(b, girato, stato)["battute"][0]["parole"]
        self.assertEqual([w["w"] for w in parole], ["Rinforzo", "vuol", "dire", "aumento."])
        self.assertAlmostEqual(parole[1]["t"] + parole[1]["d"], parole[2]["t"], places=2)
        self.assertAlmostEqual(parole[1]["d"] + parole[2]["d"], .30, delta=.02)       # insieme durano quanto la parola detta

    def test_una_parola_saltata_non_passa_per_detta(self):
        b = [{"id": "x4", "testo": "Il rinforzo non è una punizione."}]
        girato = [clip("c1", ["Il rinforzo non una punizione"])]                       # «è» non è stato detto
        stato, _ = stato_da(b, girato)
        presa = stato["x4"]["prese"][0]
        self.assertEqual([p["w"] for p in presa["parole"]], ["Il", "rinforzo", "non", "una", "punizione."])
        self.assertTrue(presa["completa"])

    def test_le_frasi_fuori_copione_restano_come_avanzi(self):
        girato = [clip("c1", ["Il rinforzo negativo non è una punizione", 1.0, "aspetta che ricomincio da capo", 1.0,
                              "Rinforzo vuol dire che il comportamento aumenta"])]
        stato, trovato = stato_da(B, girato)
        self.assertEqual(len(trovato["avanzi"]), 1)
        a = trovato["avanzi"][0]
        self.assertEqual(" ".join(p["w"] for p in girato[0]["parole"][a["da"]:a["a"]]), "aspetta che ricomincio da capo")
        self.assertTrue(stato["b1"]["prese"] and stato["b2"]["prese"])

    def test_lo_stesso_tratto_non_e_due_battute(self):
        b = [{"id": "y1", "testo": "Il comportamento aumenta."}, {"id": "y2", "testo": "Il comportamento aumenta di frequenza."}]
        girato = [clip("c1", ["Il comportamento aumenta di frequenza"])]
        stato, _ = stato_da(b, girato)
        self.assertEqual(len(stato["y2"]["prese"]), 1)            # alla pari vince la battuta più lunga
        self.assertEqual(stato["y1"]["prese"], [])
        girato = [clip("c1", ["Il comportamento aumenta", 1.0, "Il comportamento aumenta di frequenza"])]
        stato, _ = stato_da(b, girato)                            # dette tutte e due: ognuna trova la sua
        self.assertEqual([(p["da"], p["a"]) for p in stato["y1"]["prese"]], [(0, 3)])
        self.assertEqual([(p["da"], p["a"]) for p in stato["y2"]["prese"]], [(3, 8)])

    def test_senza_ripresa_intera_vince_la_piu_somigliante(self):
        self.assertEqual(mo.scegli([]), -1)
        self.assertEqual(mo.scegli([{"voto": .6, "completa": False}, {"voto": .8, "completa": False}, {"voto": .7}]), 1)
        self.assertEqual(mo.scegli([{"voto": .9, "completa": True}, {"voto": .95, "completa": False}]), 0)


class Piano(unittest.TestCase):

    def setUp(self):
        self.girato = [clip("c1", ["Il rinforzo negativo non è", 1.2, "Il rinforzo negativo non è una punizione", 1.4,
                                   "Rinforzo vuol dire che il comportamento aumenta", 2.0,
                                   "Negativo significa soltanto che uno stimolo viene tolto"])]
        self.stato, _ = stato_da(B, self.girato)

    def piano(self, **k):
        return mo.piano(B, self.girato, self.stato, **k)

    def test_i_conti_dei_fotogrammi_tornano(self):
        p = self.piano()
        self.assertEqual(p["mancanti"], [])
        self.assertEqual(len(p["unita"]), 3)                      # tre battute separate da pause lunghe: tre pezzi
        self.assertEqual(p["fotogrammi"], sum(u["n"] for u in p["unita"]))
        self.assertAlmostEqual(p["durata"], p["fotogrammi"] / mo.FPS, places=3)
        fot = 0
        for u in p["unita"]:                                      # ogni pezzo comincia dove finisce quello prima
            self.assertAlmostEqual(u["o0"], fot / mo.FPS, places=3)
            self.assertEqual(u["n"], round((u["t1"] - u["t0"]) * mo.FPS))
            fot += u["n"]
        # la falsa partenza è fuori: il primo pezzo comincia dove comincia la frase intera
        intera = self.girato[0]["parole"][5]
        self.assertAlmostEqual(p["unita"][0]["t0"], intera["t0"] - mo.TAGLI["prima"], delta=.06)
        # il video è più corto del girato: le pause sono sparite
        self.assertLess(p["durata"], self.girato[0]["durata"] - 4)

    def test_i_sottotitoli_stanno_dentro_la_loro_battuta_e_non_tornano_indietro(self):
        p = self.piano()
        self.assertEqual([b["id"] for b in p["battute"]], ["b1", "b2", "b3"])
        ultimo = 0
        for b in p["battute"]:
            self.assertGreaterEqual(b["o0"], ultimo - .001)
            self.assertGreater(b["o1"], b["o0"])
            t = b["o0"]
            for w in b["parole"]:
                self.assertGreaterEqual(w["t"], t - .001)
                self.assertGreater(w["d"], 0)
                self.assertLessEqual(w["t"], b["o1"] + .001)
                t = w["t"]
            ultimo = b["o1"]
        self.assertEqual(" ".join(w["w"] for w in p["battute"][0]["parole"]), B[0]["testo"])
        self.assertLessEqual(p["battute"][-1]["o1"], p["durata"] + .001)

    def test_a_ogni_stacco_nella_stessa_ripresa_cambia_l_inquadratura(self):
        self.assertEqual([u["zoom"] for u in self.piano()["unita"]], [1.0, mo.TAGLI["stacco"], 1.0])
        due = [clip("c1", ["Il rinforzo negativo non è una punizione"]),
               clip("c2", ["Rinforzo vuol dire che il comportamento aumenta"])]
        stato, _ = stato_da(B, due)
        p = mo.piano(B, due, stato)
        self.assertEqual([u["zoom"] for u in p["unita"]], [1.0, 1.0])       # si cambia video: niente salto da nascondere
        self.assertEqual(p["mancanti"], ["b3"])

    def test_due_battute_dette_di_fila_restano_un_pezzo_solo(self):
        girato = [clip("c1", ["Il rinforzo negativo non è una punizione", .25,
                              "Rinforzo vuol dire che il comportamento aumenta"])]
        stato, _ = stato_da(B, girato)
        p = mo.piano(B, girato, stato)
        self.assertEqual(len(p["unita"]), 1)
        self.assertEqual(len(p["battute"]), 2)
        self.assertAlmostEqual(p["battute"][0]["o1"], p["battute"][1]["o0"], places=2)

    def test_una_pausa_lunga_dentro_la_battuta_si_accorcia(self):
        girato = [clip("c1", ["Negativo significa soltanto", 1.8, "che uno stimolo viene tolto"])]
        stato, _ = stato_da(B, girato)
        self.assertTrue(stato["b3"]["prese"][0]["completa"])
        p = mo.piano(B, girato, stato)
        self.assertEqual(len(p["unita"]), 2)                      # la battuta è una, i pezzi due: in mezzo c'era la pausa
        parole = girato[0]["parole"]
        detta = parole[-1]["t1"] - parole[0]["t0"]
        self.assertLess(p["durata"], detta - 1.2)
        tenuta = p["unita"][1]["o0"] - (p["unita"][0]["o0"] + (parole[2]["t1"] - p["unita"][0]["t0"]))
        self.assertLess(tenuta, mo.TAGLI["pausa"])
        b = p["battute"][0]
        self.assertEqual(len(b["parole"]), 8)
        self.assertGreater(b["parole"][3]["t"], b["parole"][2]["t"])

    def test_una_battuta_tolta_dal_video_e_una_che_manca(self):
        self.stato["b2"]["attiva"] = False
        p = self.piano()
        self.assertEqual([b["id"] for b in p["battute"]], ["b1", "b3"])
        self.assertEqual(p["mancanti"], [])
        self.stato["b3"]["prese"] = []
        p = self.piano()
        self.assertEqual(p["mancanti"], ["b3"])
        self.assertEqual([b["id"] for b in p["battute"]], ["b1"])

    def test_i_ritocchi_a_mano_allungano_e_accorciano(self):
        base = self.piano()
        self.stato["b1"]["inizio"], self.stato["b1"]["fine"] = .3, .2
        lungo = self.piano()
        self.assertEqual(lungo["unita"][0]["n"], base["unita"][0]["n"] + round(.5 * mo.FPS))
        self.assertAlmostEqual(lungo["unita"][0]["t0"], base["unita"][0]["t0"] - .3, places=2)
        self.stato["b1"]["inizio"], self.stato["b1"]["fine"] = -.1, -.1
        corto = self.piano()
        self.assertEqual(corto["unita"][0]["n"], base["unita"][0]["n"] - round(.2 * mo.FPS))
        self.stato["b1"]["inizio"] = -50                           # per quanto si tolga, un pezzo non sparisce
        self.assertGreaterEqual(self.piano()["unita"][0]["n"], 3)

    def test_il_testo_corretto_a_mano_tiene_i_tempi(self):
        prima = self.piano()["battute"][0]
        self.stato["b1"]["detto"] = "Il rinforzo negativo NON è una punizione!"
        dopo = self.piano()["battute"][0]
        self.assertEqual(" ".join(w["w"] for w in dopo["parole"]), "Il rinforzo negativo NON è una punizione!")
        self.assertAlmostEqual(dopo["parole"][0]["t"], prima["parole"][0]["t"], places=2)
        fine = lambda b: b["parole"][-1]["t"] + b["parole"][-1]["d"]
        self.assertAlmostEqual(fine(dopo), fine(prima), places=2)
        self.assertEqual((dopo["o0"], dopo["o1"]), (prima["o0"], prima["o1"]))

    def test_cambiare_ripresa_cambia_il_pezzo(self):
        self.stato["b1"]["scelta"] = 0                             # la falsa partenza, scelta a mano
        p = self.piano()
        self.assertAlmostEqual(p["unita"][0]["t0"], self.girato[0]["parole"][0]["t0"] - mo.TAGLI["prima"], delta=.06)
        self.assertEqual(" ".join(w["w"] for w in p["battute"][0]["parole"]), "Il rinforzo negativo non è")


class Colore(unittest.TestCase):

    def righe(self, aspetto):
        testo = mo.cubo(aspetto)
        self.assertIn(f"LUT_3D_SIZE {mo.LATO_CUBO}", testo)
        r = [tuple(float(x) for x in riga.split()) for riga in testo.splitlines() if re.match(r"^[\d.]+ [\d.]+ [\d.]+$", riga)]
        self.assertEqual(len(r), mo.LATO_CUBO ** 3)
        for v in r:
            for x in v:
                self.assertTrue(0 <= x <= 1)
        return r

    def test_naturale_non_tocca_i_colori(self):
        r = self.righe({"resa": "naturale"})
        n = mo.LATO_CUBO
        self.assertEqual(r[0], (0, 0, 0))
        self.assertEqual(r[-1], (1, 1, 1))
        self.assertAlmostEqual(r[1][0], 1 / (n - 1), places=4)     # il rosso corre per primo, come vuole il formato
        self.assertEqual(r[1][1:], (0, 0))
        self.assertEqual(r, self.righe({"resa": "carta", "forza": 0}))

    def test_la_carta_ha_bianchi_di_carta_e_neri_d_inchiostro(self):
        r = self.righe({"resa": "carta", "forza": 1})
        nero, bianco = r[0], r[-1]
        self.assertTrue(all(0 < x < .08 for x in nero))            # il nero è appena sollevato
        self.assertGreater(nero[2], nero[1])                       # e tende al viola dell'inchiostro
        self.assertTrue(bianco[0] > bianco[1] > bianco[2] > .9)    # il bianco è quello caldo della carta
        n = mo.LATO_CUBO
        rosso = r[n - 1]
        self.assertLess(rosso[0] - rosso[1], 1)                    # i colori accesi sono più tenui
        self.assertGreater(rosso[0], rosso[1])

    def test_le_rese_sono_diverse_tra_loro_e_l_inchiostro_e_senza_colore(self):
        viste = {resa: self.righe({"resa": resa, "forza": 1}) for resa in mo.RESE}
        for a in mo.RESE:
            for b in mo.RESE:
                if a < b:
                    self.assertNotEqual(viste[a], viste[b])
        n = mo.LATO_CUBO
        rosso, verde = viste["inchiostro"][n - 1], viste["inchiostro"][(n - 1) * n]
        for v in (rosso, verde):                                   # ogni colore diventa un grigio tra inchiostro e carta
            self.assertLess(max(v) - min(v), .12)

    def test_la_luce_e_il_calore_spostano_i_mezzi_toni(self):
        n = mo.LATO_CUBO
        mezzo = (n // 2) * (n * n + n + 1)
        base = self.righe({"resa": "naturale"})[mezzo]
        self.assertGreater(self.righe({"resa": "naturale", "ev": .5})[mezzo][1], base[1])
        self.assertLess(self.righe({"resa": "naturale", "ev": -.5})[mezzo][1], base[1])
        caldo = self.righe({"resa": "naturale", "calore": 1})[mezzo]
        self.assertGreater(caldo[0], caldo[2])

    def test_dal_video_hdr_si_torna_a_un_immagine_normale(self):
        for hdr in ("hlg", "pq"):
            r = self.righe({"resa": "naturale", "hdr": hdr})
            self.assertEqual(r[0], (0, 0, 0))
            grigi = [r[k * (mo.LATO_CUBO ** 2 + mo.LATO_CUBO + 1)] for k in range(mo.LATO_CUBO)]
            for a, b in zip(grigi, grigi[1:]):                     # più segnale, più luce: mai al contrario
                self.assertGreaterEqual(b[1], a[1] - 1e-6)
            for g in grigi:                                        # un grigio resta grigio
                self.assertLess(max(g) - min(g), .02)
            self.assertGreater(grigi[-1][1], .9)

    def test_i_valori_strani_tornano_nei_limiti(self):
        a = mo.aspetto_pulito({"resa": "fluo", "forza": 9, "ev": "boh", "calore": float("nan"), "colore": "nero", "hdr": "x"})
        self.assertEqual(a, {"resa": "carta", "forza": 1, "ev": 0, "calore": 0, "colore": "lilla", "hdr": ""})
        self.assertEqual(mo.aspetto_pulito(None)["forza"], .7)

    def test_la_tabella_si_scrive_una_volta_sola(self):
        with tempfile.TemporaryDirectory() as d:
            uno = mo.file_cubo({"resa": "carta"}, Path(d))
            quando = uno.stat().st_mtime_ns
            due = mo.file_cubo({"resa": "carta", "forza": .7}, Path(d))
            self.assertEqual(uno, due)
            self.assertEqual(due.stat().st_mtime_ns, quando)
            self.assertNotEqual(mo.file_cubo({"resa": "pastello"}, Path(d)), uno)

    def test_la_stessa_tabella_chiesta_da_piu_parti_insieme(self):
        import threading
        with tempfile.TemporaryDirectory() as d:
            esiti: list = []

            def chiedi():
                try:
                    esiti.append(mo.file_cubo({"resa": "inchiostro", "forza": .5}, Path(d)))
                except Exception as e:                              # prima: due richieste insieme si rubavano il file
                    esiti.append(e)
            fili = [threading.Thread(target=chiedi) for _ in range(6)]
            for f in fili:
                f.start()
            for f in fili:
                f.join()
            self.assertEqual(len(set(esiti)), 1, esiti)
            self.assertEqual([x.name for x in Path(d).iterdir()], [esiti[0].name])       # nessun file provvisorio rimasto

    def test_una_clip_scura_si_schiarisce_ma_non_troppo(self):
        self.assertEqual(mo.correzione_luce(None), 0.0)
        self.assertEqual(mo.correzione_luce(.44), 0.0)
        self.assertGreater(mo.correzione_luce(.3), 0)
        self.assertLess(mo.correzione_luce(.6), 0)
        self.assertEqual(mo.correzione_luce(.05), .7)
        self.assertEqual(mo.correzione_luce(.95), -.5)


class Inquadratura(unittest.TestCase):

    def test_da_un_video_orizzontale_si_prende_la_fetta_verticale_al_centro(self):
        w, h, x, y = mo.ritaglio({"larghezza": 1920, "altezza": 1080}, None)
        self.assertEqual((h, y), (1080, 0))
        self.assertAlmostEqual(w / h, 9 / 16, delta=.004)
        self.assertAlmostEqual(x + w / 2, 960, delta=1)

    def test_un_video_verticale_resta_intero(self):
        self.assertEqual(mo.ritaglio({"larghezza": 1080, "altezza": 1920}, None), (1080, 1920, 0, 0))

    def test_lo_zoom_stringe_e_il_punto_scelto_non_esce_dai_bordi(self):
        c = {"larghezza": 1080, "altezza": 1920}
        w, h, x, y = mo.ritaglio(c, {"x": 0, "y": 1, "zoom": 2})
        self.assertEqual((w, h, x, y), (540, 960, 0, 960))
        w, h, x, y = mo.ritaglio(c, {"x": .5, "y": .5, "zoom": 1}, zoom=mo.TAGLI["stacco"])
        self.assertTrue(w < 1080 and h < 1920 and w % 2 == 0 and h % 2 == 0)
        self.assertAlmostEqual(x + w / 2, 540, delta=1)
        self.assertAlmostEqual(y + h / 2, 960, delta=1)
        for inq in ({"x": 9, "y": -3, "zoom": 1.5}, {"x": .2, "y": .9, "zoom": 3}):
            w, h, x, y = mo.ritaglio({"larghezza": 1920, "altezza": 1080}, inq)
            self.assertTrue(0 <= x and x + w <= 1920 and 0 <= y and y + h <= 1080)


def calcola(espr: str, t: float) -> float:
    """Il valore di un'espressione scritta per ffmpeg, calcolato qui."""
    return eval(espr, {"__builtins__": {}}, {"t": t, "clip": lambda v, lo, hi: min(hi, max(lo, v)),
                                             "gte": lambda a, b: 1.0 if a >= b else 0.0})


class Composizione(unittest.TestCase):

    PIENO = {"t": 0, "x": 0, "y": 0, "w": 1080, "h": 1920}

    def chiavi(self):
        piccolo = {"x": 240, "y": 1026, "w": 600, "h": 1066}
        return [self.PIENO, {**self.PIENO, "t": 8}, {"t": 8.5, **piccolo}, {"t": 14, **piccolo}, {**self.PIENO, "t": 14.5}]

    def test_il_riquadro_sta_fermo_tra_un_punto_e_l_altro_e_si_muove_morbido(self):
        k = self.chiavi()
        x, w = mo.espressione(k, "x"), mo.espressione(k, "w")
        self.assertEqual(calcola(x, 0), 0)
        self.assertEqual(calcola(x, 7.99), 0)
        self.assertAlmostEqual(calcola(x, 8.25), 120, places=2)    # a metà strada, a metà del movimento
        self.assertLess(calcola(x, 8.1), 240 * .2)                 # parte piano
        self.assertAlmostEqual(calcola(x, 8.5), 240, places=2)
        self.assertAlmostEqual(calcola(x, 12), 240, places=2)
        self.assertAlmostEqual(calcola(x, 14.5), 0, places=2)
        self.assertAlmostEqual(calcola(w, 9), 600, places=2)
        self.assertAlmostEqual(calcola(w, 20), 1080, places=2)

    def test_un_cambio_secco_resta_secco(self):
        k = [self.PIENO, {"t": 3, "x": 100, "y": 0, "w": 1080, "h": 1920}]
        k[1]["t"] = 0.001
        x = mo.espressione(k, "x")
        self.assertIn("gte", x)
        self.assertEqual(calcola(x, 0), 0)
        self.assertEqual(calcola(x, .01), 100)

    def test_la_geometria_che_arriva_dal_browser_viene_controllata(self):
        buoni = self.chiavi()
        sporchi = buoni[:2] + [{"t": 1, "x": 0, "y": 0, "w": 1080, "h": 1920},          # torna indietro nel tempo
                              {"t": 9, "x": 0, "y": 0, "w": 5, "h": 1920},              # troppo stretto
                              {"t": 9, "x": "a", "y": 0, "w": 1080, "h": 1920},         # non è un numero
                              {"t": 9, "x": float("inf"), "y": 0, "w": 1080, "h": 1920},
                              {"t": 9, "y": 0, "w": 1080, "h": 1920}, "ciao", None] + buoni[2:]
        self.assertEqual(mo.geometria_pulita(sporchi), [{k: float(v) for k, v in p.items()} for p in buoni])
        self.assertEqual(mo.geometria_pulita("x"), [])
        self.assertEqual(len(mo.geometria_pulita([{**self.PIENO, "t": i} for i in range(900)])), 400)

    @unittest.skipUnless(mo.ricava.ffmpeg(), "serve ffmpeg")
    def test_il_comando_finale(self):
        fermo = mo.comando_finale(Path("montato.mp4"), Path("reel.mp4"), [self.PIENO, {**self.PIENO, "t": 9}], 300)
        grafo = fermo[fermo.index("-filter_complex") + 1]
        self.assertNotIn("color=c=", grafo)                        # il video non si muove: niente fondo di carta
        self.assertEqual(fermo[fermo.index("-frames:v") + 1], "300")
        self.assertIn("image2pipe", fermo)
        mosso = mo.comando_finale(Path("montato.mp4"), Path("reel.mp4"), self.chiavi(), 450)
        grafo = mosso[mosso.index("-filter_complex") + 1]
        self.assertIn("color=c=0xfffdf8:s=1080x1920:r=30", grafo)
        self.assertEqual(grafo.count("eval=frame"), 2)
        self.assertIn("[0:a?]" if "[0:a?]" in grafo else "0:a?", " ".join(mosso))
        self.assertEqual(mosso[-1], "reel.mp4")


if __name__ == "__main__":
    unittest.main()
