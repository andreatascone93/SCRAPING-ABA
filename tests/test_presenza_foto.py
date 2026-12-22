"""«Con te presente»: il post singolo e il carosello con le foto (motore simulato, niente rete).

Le foto di prova si disegnano qui con Pillow (rettangoli e sfumature: mai persone vere). Si prova il giro intero
dal lato del server: portare dentro le foto, la resa di colore, la scaletta scritta da Claude (simulato), i posti
delle foto nel post, e che il resto di Postilla (banco, bozze, Metricool, immagini salvate) continui a tornare.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_presenza_foto
"""
from __future__ import annotations

import io
import struct
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (riuso il suo setUp: libreria, report e motore simulato)

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import metricool  # noqa: E402
import presenza  # noqa: E402
import presenza_foto as pf  # noqa: E402


def foto(larg=1200, alt=1600, colore=(200, 120, 90), formato="JPEG", verso=0, **altro) -> bytes:
    """Una foto finta: un fondo con una fascia chiara in alto e una scura in basso, per riconoscere il verso."""
    im = Image.new("RGB", (larg, alt), colore)
    im.paste((250, 250, 250), (0, 0, larg, alt // 10))
    im.paste((5, 5, 5), (0, alt - alt // 10, larg, alt))
    buf = io.BytesIO()
    if verso:
        exif = Image.Exif()
        exif[0x0112] = verso
        altro["exif"] = exif
    im.save(buf, formato, **altro)
    return buf.getvalue()


def profilo_p3() -> bytes:
    """Un profilo colore fatto a mano con i primari del Display P3, quello delle foto dell'iPhone (gamma 2,2)."""
    fisso = lambda v: struct.pack(">i", round(v * 65536))
    xyz = lambda x, y, z: b"XYZ \0\0\0\0" + fisso(x) + fisso(y) + fisso(z)
    curva = b"curv\0\0\0\0" + struct.pack(">IH", 1, round(2.2 * 256)) + b"\0\0"
    nome = b"P3 di prova"
    voci = [(b"desc", b"desc\0\0\0\0" + struct.pack(">I", len(nome) + 1) + nome + b"\0" * 79),
            (b"cprt", b"text\0\0\0\0" + b"nessuno\0"),
            (b"wtpt", xyz(.9642, 1, .8249)),
            (b"rXYZ", xyz(.51512, .24120, -.00105)), (b"gXYZ", xyz(.29198, .69225, .04189)), (b"bXYZ", xyz(.15710, .06657, .78407)),
            (b"rTRC", curva), (b"gTRC", curva), (b"bTRC", curva)]
    indice, corpo, inizio = b"", b"", 128 + 4 + 12 * len(voci)
    for sigla, dati in voci:
        dati += b"\0" * (-len(dati) % 4)
        indice += sigla + struct.pack(">II", inizio + len(corpo), len(dati))
        corpo += dati
    testa = struct.pack(">I4sI4s4s4s6H", inizio + len(corpo), b"lcms", 0x02100000, b"mntr", b"RGB ", b"XYZ ", 2026, 1, 1, 0, 0, 0)
    testa += b"acspAPPL" + b"\0" * 24 + fisso(.9642) + fisso(1) + fisso(.8249) + b"lcms" + b"\0" * 44
    assert len(testa) == 128
    return testa + struct.pack(">I", len(voci)) + indice + corpo


def aperta(file: Path) -> Image.Image:
    with Image.open(file) as im:
        return im.convert("RGB")


def com_e(file: Path) -> tuple[str, tuple[int, int]]:
    """Formato e misure di un file immagine, senza lasciarlo aperto."""
    with Image.open(file) as im:
        return im.format, im.size


class Base(unittest.TestCase):
    prepara = td.Divulgazione.prepara
    aspetta = td.Divulgazione.aspetta

    def setUp(self):
        td.Divulgazione.setUp(self)

    def tearDown(self):
        td.Divulgazione.tearDown(self)

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def no(self, r, pezzo="", stato=400):
        self.assertEqual(r.status_code, stato, r.text)
        self.assertIn(pezzo, r.json()["errore"])

    def file(self, nome="a.jpg", **k) -> Path:
        f = self.radice / nome
        f.write_bytes(foto(**k))
        return f

    def crea(self, cosa, /, scrivi=True, **origine):
        origine = origine or {"tipo": "nuovo", "argomento": "Rinforzo negativo e punizione"}
        r = self.ok(self.c.post("/api/presente/crea", json={"tipo": cosa, "origine": origine, "scrivi": scrivi}))
        if scrivi:
            s = self.aspetta(r["lavoro"])
            self.assertEqual(s["stato"], "fatto", s)
        else:
            self.assertNotIn("lavoro", r)
        self.assertTrue(r["vai"].startswith("/divulgazione/presente/foto/"))
        return r["vai"].split("/")[-2:]

    def post(self, sid, pid) -> dict:
        return dv._trova(dv.leggi(sid), pid)

    def carica(self, sid, pid, nome="a.jpg", **k):
        return self.c.put(f"/api/fotopost/{sid}/{pid}/carica?nome={nome}", content=foto(**k))


class Foto(Base):
    """Le foto: come entrano, come si colorano."""

    def test_entra_dritta_ridotta_e_una_volta_sola(self):
        v = pf.importa(self.file("larga.jpg", larg=4000, alt=3000), "larga.jpg")
        self.assertEqual((v["w"], v["h"]), (2600, 1950))                 # ridotta al lato lungo, proporzioni tenute
        self.assertTrue(pf.file_foto(v["id"]).exists())
        self.assertEqual(pf.importa(self.file("copia.jpg", larg=4000, alt=3000), "copia.jpg")["id"], v["id"])   # stessa foto, stesso id
        # una foto scattata col telefono in verticale: i punti sono sdraiati e l'EXIF dice di girarla
        g = pf.importa(self.file("girata.jpg", larg=1600, alt=1200, verso=6), "girata.jpg")
        self.assertEqual((g["w"], g["h"]), (1200, 1600))
        im = aperta(pf.file_foto(g["id"]))
        self.assertGreater(im.getpixel((1150, 800))[0], 200)             # la fascia chiara, che era in alto, ora è a destra
        self.assertLess(im.getpixel((50, 800))[0], 60)

    def test_formati_e_rifiuti(self):
        v = pf.importa(self.file("carta.png", formato="PNG", larg=900, alt=1200), "carta.png")
        self.assertEqual(com_e(pf.file_foto(v["id"]))[0], "JPEG")
        trasparente = self.radice / "t.png"
        Image.new("RGBA", (800, 1000), (0, 0, 0, 0)).save(trasparente)
        t = pf.importa(trasparente, "t.png")
        for a, b in zip(aperta(pf.file_foto(t["id"])).getpixel((400, 500)), (255, 253, 248)):     # il vuoto diventa carta
            self.assertLess(abs(a - b), 3)
        with self.assertRaises(dv.NonSiPuo) as e:
            pf.importa(self.file("mini.jpg", larg=300, alt=400), "mini.jpg")
        self.assertIn("troppo piccola", str(e.exception))
        rotta = self.radice / "rotta.jpg"
        rotta.write_bytes(b"non sono una foto")
        with self.assertRaises(dv.NonSiPuo) as e:
            pf.importa(rotta, "rotta.jpg")
        self.assertIn("non si apre", str(e.exception))
        with self.assertRaises(dv.NonSiPuo):
            pf.file_foto("../../etc")

    def test_i_colori_del_telefono_non_si_spengono(self):
        # le foto dell'iPhone sono in Display P3: lette come se fossero sRGB perderebbero colore
        f = self.radice / "p3.jpg"
        Image.new("RGB", (900, 1200), (200, 60, 60)).save(f, "JPEG", quality=95, icc_profile=profilo_p3())
        v = pf.importa(f, "p3.jpg")
        r, g, b = aperta(pf.file_foto(v["id"])).getpixel((450, 600))
        self.assertGreater(r, 210)                                       # in sRGB lo stesso rosso è (219, 37, 49)
        self.assertLess(g, 48)
        self.assertLess(abs(b - 49), 10)
        with Image.open(pf.file_foto(v["id"])) as im:
            self.assertNotIn("icc_profile", im.info)                     # da qui in poi è sRGB e basta
        # un profilo rotto non ferma niente: la foto entra com'è
        rotta = self.radice / "rotto.jpg"
        Image.new("RGB", (900, 1200), (200, 60, 60)).save(rotta, "JPEG", quality=95, icc_profile=b"non sono un profilo")
        w = pf.importa(rotta, "rotto.jpg")
        self.assertLess(abs(aperta(pf.file_foto(w["id"])).getpixel((450, 600))[1] - 60), 4)

    def test_la_resa_e_quella_dei_video(self):
        v = pf.importa(self.file(colore=(200, 40, 40)), "a.jpg")
        self.assertEqual(pf.file_resa(v["id"], {"resa": "naturale"}), pf.file_foto(v["id"]))      # niente da fare: è il file com'è
        carta = aperta(pf.file_resa(v["id"], {"resa": "carta", "forza": 1}))
        originale = aperta(pf.file_foto(v["id"]))
        r0, g0, b0 = originale.getpixel((600, 800))
        r1, g1, b1 = carta.getpixel((600, 800))
        self.assertLess(r1 - g1, r0 - g0)                                # colori più tenui
        self.assertGreater(min(carta.getpixel((600, 1550))), min(originale.getpixel((600, 1550))))   # neri sollevati
        attesi = [round(x * 255) for x in pf.mo._resa(r0 / 255, g0 / 255, b0 / 255, pf.aspetto_foto({"resa": "carta", "forza": 1}))]
        for a, b in zip(attesi, (r1, g1, b1)):
            self.assertLess(abs(a - b), 6)                               # la stessa funzione che colora i video
        china = aperta(pf.file_resa(v["id"], {"resa": "inchiostro", "forza": 1})).getpixel((600, 800))
        self.assertLess(max(china) - min(china), 40)                     # quasi senza colore
        self.assertEqual(max(com_e(pf.file_resa(v["id"], {"resa": "carta"}, 640))[1]), 640)
        self.assertEqual(max(com_e(pf.file_resa(v["id"], {"resa": "naturale"}, 640))[1]), 640)
        self.assertEqual(pf.aspetto_foto({"resa": "boh", "forza": 0.72, "ev": 9}), {"resa": "carta", "forza": .7, "ev": 1.5, "calore": 0, "colore": "lilla"})

    def test_le_rese_vecchie_si_buttano(self):
        v = pf.importa(self.file(), "a.jpg")
        with mock.patch.object(pf, "RESE_TENUTE", 3):
            for k in range(6):
                pf.file_resa(v["id"], {"resa": "carta", "forza": k / 10 + .1})
                time.sleep(0.02)
        self.assertEqual(len(list((pf.cartella_foto() / "rese").glob("*.jpg"))), 3)
        self.assertTrue(pf.file_resa(v["id"], {"resa": "carta", "forza": .1}).exists())           # si rifà quando serve

    def test_la_risposta_di_claude(self):
        letto = pf.leggi_risposta(pf.risposta_di_prova("FORMATO_PRESENZA_FOTO carosello."))
        self.assertEqual(letto["gancio"], "Il rinforzo negativo non è una punizione")           # non il titolo di una scheda
        self.assertEqual(len(letto["slide"]), 4)
        self.assertEqual([p for p, _ in letto["foto"]], ["copertina", "3"])
        self.assertIn("aba", letto["hashtag"])
        self.assertTrue(letto["in_pratica"] and letto["didascalia"] and letto["risposta"])
        solo = pf.leggi_risposta(pf.risposta_di_prova("FORMATO_PRESENZA_FOTO singolo."))
        self.assertEqual((solo["slide"], len(solo["foto"])), ([], 1))
        self.assertEqual(pf.leggi_risposta("testo senza etichette")["foto"], [])
        self.assertEqual(pf.leggi_risposta('<foto posto="copertina">  </foto><foto>Mezzo busto</foto>')["foto"], [("copertina", "Mezzo busto")])


class Pagine(Base):
    """Dal browser: creare, far scrivere a Claude (simulato), portare dentro le foto, metterle nelle slide."""

    def test_carosello_da_una_bozza_resta_quello(self):
        s = self.prepara()
        sid, p0 = s["id"], s["post"][0]
        self.no(self.c.post("/api/presente/crea", json={"tipo": "carosello", "origine": {"tipo": "post", "sid": sid, "pid": "nessuno"}}))
        dove = self.crea("carosello", tipo="post", sid=sid, pid=p0["id"])
        self.assertEqual(dove, [sid, p0["id"]])                          # nessuna copia: le foto entrano in quella bozza
        p = self.post(sid, p0["id"])
        self.assertEqual((p["gancio"], [x["testo"] for x in p["slide"]]), (p0["gancio"], [x["testo"] for x in p0["slide"]]))   # il testo non si tocca
        ids = [x["id"] for x in p["slide"]]
        scaletta = p["presente"]["scaletta"]
        self.assertEqual([v["posto"] for v in scaletta], ["copertina", ids[1]])
        self.assertTrue(all(v["cosa"] for v in scaletta))
        self.assertNotIn("foto", p)                                      # finché non ci sono foto il post esce com'era
        pagina = self.c.get(f"/divulgazione/presente/foto/{sid}/{p0['id']}")
        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Le foto da fare", pagina.text)
        self.assertIn("presenza_foto.js", pagina.text)
        elenco = {x["id"]: x for x in pf.elenco()}
        self.assertEqual((elenco[p0["id"]]["tipo"], elenco[p0["id"]]["tempo"]), ("carosello", "girato"))
        self.assertIn(p["gancio"][:20], self.c.get("/divulgazione/presente").text)
        # il banco lo apre come sempre
        self.assertEqual(self.c.get(f"/divulgazione/post/{sid}/{p0['id']}").status_code, 200)

    def test_carosello_da_un_pubblicato_e_una_copia(self):
        s = self.prepara()
        sid, p0 = s["id"], s["post"][0]
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{p0['id']}", json={"stato": "pubblicato"}))
        nsid, npid = self.crea("carosello", scrivi=False, tipo="post", sid=sid, pid=p0["id"])
        self.assertEqual(nsid, dv.BOZZE)
        self.assertNotEqual(npid, p0["id"])
        self.assertNotIn("presente", self.post(sid, p0["id"]))            # l'originale non si tocca
        copia = self.post(dv.BOZZE, npid)
        self.assertEqual((copia["stato"], copia["gancio"], copia["presente"]["origine"]["pid"]), ("bozza", p0["gancio"], p0["id"]))

    def test_carosello_da_zero_lo_scrive_claude(self):
        self.no(self.c.post("/api/presente/crea", json={"tipo": "carosello", "origine": {"tipo": "nuovo", "argomento": "x"}}), "argomento")
        sid, pid = self.crea("carosello", tipo="nuovo", argomento="Rinforzo negativo e punizione", note="L'esempio della cintura",
                             colore="menta", rubrica="mito")
        p = self.post(sid, pid)
        self.assertEqual((sid, p["stato"], p["colore"], p["rubrica"]), (dv.BOZZE, "bozza", "menta", "mito"))
        self.assertEqual((p["gancio"], len(p["slide"])), ("Il rinforzo negativo non è una punizione", 4))
        self.assertTrue(p["in_pratica"] and p["didascalia"] and p["hashtag"])
        self.assertEqual([v["posto"] for v in p["presente"]["scaletta"]], ["copertina", p["slide"][2]["id"]])     # «scheda 3» è diventata il suo id
        self.assertEqual(p["presente"]["origine"]["note"], "L'esempio della cintura")
        prompt = pf.prompt_foto({**p, "stato": "idea"}, "carosello")
        for pezzo in ("FORMATO_PRESENZA_FOTO carosello", "Rinforzo negativo e punizione", "L'esempio della cintura", "Mito o evidenza?",
                      "nessun bambino", "<scheda>"):
            self.assertIn(pezzo, prompt)
        # senza Claude resta uno spunto, che si può scrivere anche nel banco
        sid2, pid2 = self.crea("carosello", scrivi=False, tipo="nuovo", argomento="Estinzione")
        self.assertEqual(self.post(sid2, pid2)["stato"], "idea")
        self.assertIn("ancora da scrivere", self.c.get(f"/divulgazione/presente/foto/{sid2}/{pid2}").text)

    def test_post_singolo(self):
        sid, pid = self.crea("singolo", tipo="nuovo", argomento="Rinforzo negativo e punizione")
        p = self.post(sid, pid)
        self.assertTrue(p["solo_copertina"])
        self.assertEqual((p["stato"], p["slide"], p["gancio"]), ("bozza", [], "Il rinforzo negativo non è una punizione"))
        self.assertIn("cintura", p["didascalia"])
        self.assertEqual([v["posto"] for v in p["presente"]["scaletta"]], ["copertina"])
        # non ha schede: il banco manda alla sua pagina, e si può correggere e approvare senza l'errore delle schede
        r = self.c.get(f"/divulgazione/post/{sid}/{pid}", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (303, f"/divulgazione/presente/foto/{sid}/{pid}"))
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{pid}", json={"gancio": "Negativo vuol dire tolto", "stato": "approvato"}))
        self.assertEqual(self.post(sid, pid)["stato"], "approvato")
        self.assertEqual(self.c.get("/divulgazione/bozze").status_code, 200)
        # Claude riscrive i testi su richiesta, e si può tornare a quelli di prima
        s = self.aspetta(self.ok(self.c.post(f"/api/fotopost/{sid}/{pid}/chiedi", json={"richiesta": "più corta"}))["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        self.assertEqual(self.post(sid, pid)["gancio"], "Il rinforzo negativo non è una punizione")
        d = self.ok(self.c.post(f"/api/fotopost/{sid}/{pid}/testi-di-prima"))
        self.assertEqual((d["post"]["gancio"], d["con_prima"]), ("Negativo vuol dire tolto", False))
        # senza richiesta, su un post già scritto, Claude rifà solo la scaletta
        self.assertEqual(pf.modo_di(self.post(sid, pid)), "scaletta")
        self.assertIn("serve una foto sola", pf.prompt_foto(self.post(sid, pid), "scaletta"))

    def test_post_singolo_da_un_carosello_tiene_le_fonti(self):
        s = self.prepara()
        sid, p0 = s["id"], s["post"][0]
        nsid, npid = self.crea("singolo", tipo="post", sid=sid, pid=p0["id"])
        p = self.post(nsid, npid)
        self.assertTrue(p["solo_copertina"])
        self.assertEqual((nsid, p["articolo"], p["stato"]), (dv.BOZZE, p0["articolo"], "bozza"))
        self.assertIn("<carosello>", pf.prompt_foto({**p, "stato": "idea"}, "singolo"))
        self.no(self.c.post("/api/presente/crea", json={"tipo": "carosello", "origine": {"tipo": "post", "sid": nsid, "pid": npid}}),
                "post singolo")

    def test_le_foto_vanno_al_loro_posto(self):
        s = self.prepara()
        sid, p0 = s["id"], s["post"][0]
        self.crea("carosello", tipo="post", sid=sid, pid=p0["id"])
        base = f"/api/fotopost/{sid}/{p0['id']}"
        ids = [x["id"] for x in self.post(sid, p0["id"])["slide"]]
        self.no(self.c.put(f"{base}/carica?nome=appunti.pdf", content=b"x"), "non è una foto")
        self.no(self.c.put(f"{base}/carica?nome=rotta.jpg", content=b"non sono una foto"), "non si apre")
        self.no(self.c.put("/api/fotopost/bozze/nessuno/carica?nome=a.jpg", content=foto()), "non trovato")
        d = self.ok(self.carica(sid, p0["id"], "uno.jpg", colore=(200, 120, 90)))
        uno = d["rullino"][0]["id"]
        self.assertEqual(d["post"]["foto"]["posti"], {"copertina": {"id": uno, "x": .5, "y": .35, "zoom": 1, "posa": "piena", "cartellino": "basso"}})
        d = self.ok(self.carica(sid, p0["id"], "due.jpg", colore=(90, 120, 200)))
        due = d["rullino"][1]["id"]
        self.assertEqual(d["post"]["foto"]["posti"][ids[1]], {"id": due, "x": .5, "y": .35, "zoom": 1, "posa": "riquadro", "cartellino": "basso"})
        d = self.ok(self.carica(sid, p0["id"], "tre.jpg", colore=(90, 200, 120)))                 # la scaletta è piena: resta nel rullino
        tre = d["rullino"][2]["id"]
        self.assertEqual((len(d["rullino"]), sorted(d["post"]["foto"]["posti"])), (3, sorted(["copertina", ids[1]])))
        self.assertEqual(len(self.ok(self.carica(sid, p0["id"], "uno-bis.jpg", colore=(200, 120, 90)))["rullino"]), 3)   # la stessa foto non raddoppia
        self.assertFalse(list((pf.cartella_foto() / "arrivo").glob("*")))                         # niente resti del caricamento
        # le scelte della pagina: quello che non torna si scarta
        d = self.ok(self.c.post(f"{base}/salva", json={
            "posti": {"copertina": {"id": tre, "x": 9, "y": -1, "zoom": 7, "posa": "boh", "cartellino": "alto"},
                      ids[0]: {"id": uno, "posa": "piena"}, ids[2]: {"id": "000000000000"}, "inventato": {"id": uno}},
            "resa": "pastello", "forza": .33, "ev": .26, "scaletta": [{"posto": ids[0], "cosa": "  Alla   lavagna  "}, {"posto": "boh", "cosa": "x"}]}))
        f = d["post"]["foto"]
        self.assertEqual(f["posti"], {"copertina": {"id": tre, "x": 1, "y": 0, "zoom": 3, "posa": "piena", "cartellino": "alto"},
                                      ids[0]: {"id": uno, "x": .5, "y": .35, "zoom": 1, "posa": "piena", "cartellino": "basso"}})
        self.assertEqual((f["resa"], f["forza"], f["ev"], f["calore"]), ("pastello", .35, .3, 0))
        self.assertEqual(d["scaletta"], [{"posto": ids[0], "cosa": "Alla lavagna"}])
        # la foto arriva al browser già colorata
        r = self.c.get(f"/api/fotopost/foto/{uno}.jpg?resa=carta&forza=0.7")
        self.assertEqual((r.status_code, r.headers["content-type"]), (200, "image/jpeg"))
        self.assertIn("immutable", r.headers["cache-control"])
        self.assertEqual(max(Image.open(io.BytesIO(self.c.get(f"/api/fotopost/foto/{uno}.jpg?lato=640").content)).size), 640)
        self.assertEqual(self.c.get("/api/fotopost/foto/000000000000.jpg").status_code, 404)
        self.assertEqual(self.c.get("/api/fotopost/foto/..%2F..%2Fx.jpg").status_code, 404)
        # togliere una foto: via dal rullino e dalle slide; il file resta solo se serve a un altro post
        variante = bozze.variante(sid, p0["id"])["post"]
        d = self.ok(self.c.post(f"{base}/foto/{tre}/togli"))
        self.assertEqual((len(d["rullino"]), sorted(d["post"]["foto"]["posti"])), (2, [ids[0]]))
        self.assertTrue(pf.file_foto(tre).exists())                       # la copia nelle bozze la usa ancora
        self.ok(self.c.post(f"/api/fotopost/bozze/{variante}/foto/{tre}/togli"))
        self.assertFalse(pf.file_foto(tre).exists())
        self.assertEqual(pf.elenco()[0]["tempo"], "montato")

    def test_dal_mac_si_indicano(self):
        sid, pid = self.crea("singolo", scrivi=False, tipo="nuovo", argomento="Estinzione")
        buona, strana = self.file("buona.jpg"), self.radice / "nota.txt"
        strana.write_text("x")
        d = pf.aggiungi_percorsi(sid, pid, [str(buona), str(strana), str(self.radice / "manca.jpg")])
        self.assertEqual(len(d["rullino"]), 1)
        self.assertEqual(len(d["avvisi"]), 2)
        self.assertEqual(list(d["post"]["foto"]["posti"]), ["copertina"])   # senza scaletta la prima foto va in copertina
        self.assertTrue(buona.exists())                                    # l'originale resta dov'è
        with mock.patch.object(pf, "MAX_FOTO", 1):
            with self.assertRaises(dv.NonSiPuo):
                pf.aggiungi(sid, pid, self.file("altra.jpg", colore=(1, 2, 3)), "altra.jpg")

    def test_il_post_si_ritrova_se_cambia_posto(self):
        sid, pid = self.crea("carosello", tipo="nuovo", argomento="Rinforzo negativo e punizione")
        self.ok(self.carica(sid, pid))
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{pid}", json={"stato": "approvato"}))
        self.ok(self.c.post("/api/bozze/programma", json={"post": pid, "settimana": dv.settimana_di(), "giorno": 4}))
        r = self.c.get(f"/divulgazione/presente/foto/{sid}/{pid}", follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        nuovo_sid = r.headers["location"].split("/")[-2]
        self.assertNotEqual(nuovo_sid, dv.BOZZE)
        d = self.ok(self.c.get(f"/api/fotopost/{sid}/{pid}"))               # anche con l'indirizzo vecchio
        self.assertEqual((d["sid"], list(d["post"]["foto"]["posti"])), (nuovo_sid, ["copertina"]))
        self.assertEqual(pf.elenco()[0]["tempo"], "pronto")

    def test_il_resto_di_postilla_non_cambia(self):
        s = self.prepara()
        sid, p0 = s["id"], s["post"][0]
        self.crea("carosello", scrivi=False, tipo="post", sid=sid, pid=p0["id"])
        prima = metricool.impronta(self.post(sid, p0["id"]))
        s2 = self.aspetta(self.ok(self.c.post(f"/api/fotopost/{sid}/{p0['id']}/chiedi", json={}))["lavoro"])
        self.assertEqual(s2["stato"], "fatto", s2)
        self.assertEqual(len(self.post(sid, p0["id"])["presente"]["scaletta"]), 2)
        self.assertEqual(metricool.impronta(self.post(sid, p0["id"])), prima)      # la scaletta non cambia le immagini
        self.ok(self.carica(sid, p0["id"]))
        con_foto = metricool.impronta(self.post(sid, p0["id"]))
        self.assertNotEqual(con_foto, prima)                                        # una foto sì
        self.ok(self.c.post(f"/api/fotopost/{sid}/{p0['id']}/salva", json={"posti": {}}))
        self.assertEqual(metricool.impronta(self.post(sid, p0["id"])), prima)      # tolta la foto, torna com'era
        # le immagini di un post con le foto si salvano in JPEG
        dest = dv.salva_immagini(sid, p0["id"], [foto(larg=1080, alt=1350)] * 2)
        self.assertEqual(sorted(x.name for x in dest.glob("slide-*")), ["slide-01.jpg", "slide-02.jpg"])
        with self.assertRaises(dv.NonSiPuo):
            dv.salva_immagini(sid, p0["id"], [b"GIF89a"])
        # un post già approvato su cui si lavora dal banco: la scheda cancellata porta via la sua foto senza errori
        p = self.post(sid, p0["id"])
        ids = [x["id"] for x in p["slide"]]
        self.ok(self.c.post(f"/api/fotopost/{sid}/{p0['id']}/salva", json={"posti": {ids[0]: {"id": p["presente"]["rullino"][0]["id"]}}}))
        self.ok(self.c.post(f"/api/divulgazione/{sid}/{p0['id']}", json={"slide": p["slide"][1:]}))
        d = self.ok(self.c.get(f"/api/fotopost/{sid}/{p0['id']}"))
        self.assertEqual(d["post"]["foto"]["posti"], {})
        self.assertEqual(presenza.contenuti()["bozze"][0]["singolo"], False)


if __name__ == "__main__":
    unittest.main()
