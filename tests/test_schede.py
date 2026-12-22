"""Divulgazione: le schede del carosello, le operazioni e le proposte di Claude (motore simulato, niente rete).

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_schede
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (riuso il suo setUp: libreria, report e motore simulato)

import divulgazione as dv  # noqa: E402
import motori  # noqa: E402
import schede  # noqa: E402
import strutture  # noqa: E402


def post(n: int = 4, **altro) -> dict:
    return {"id": "p1", "stato": "bozza", "gancio": "Gancio", "sottotitolo": "Sotto", "in_pratica": "Chiusura",
            "didascalia": "Didascalia", "hashtag": ["aba"],
            "slide": [{"id": f"s{i}aaa", "titolo": f"Titolo {i}", "testo": f"Testo {i}"} for i in range(1, n + 1)], **altro}


def ids(p: dict) -> list[str]:
    return [x["id"] for x in p["slide"]]


class Operazioni(unittest.TestCase):
    """Le funzioni pure: leggere la risposta, preparare le proposte, applicarle."""

    def una(self, p, **op):
        ops, fuori = schede.prepara(p, [op])
        self.assertEqual(fuori, [])
        self.assertEqual(len(ops), 1, ops)
        schede.applica(p, ops[0])
        return ops[0]

    def test_id_assegnati_una_volta_e_stabili(self):
        slide = [{"titolo": "a"}, {"titolo": "b", "id": "doppio"}, {"titolo": "c", "id": "doppio"}, {"id": "X!", "titolo": "d"}]
        self.assertTrue(schede.assicura_id(slide))
        self.assertEqual(len({x["id"] for x in slide}), 4)
        self.assertEqual(slide[1]["id"], "doppio")
        prima = [x["id"] for x in slide]
        self.assertFalse(schede.assicura_id(slide))
        self.assertEqual([x["id"] for x in slide], prima)
        # il salvataggio non perde id e nota
        self.assertEqual(dv._slide_pulita({"id": "abc123", "titolo": "T", "testo": "x", "nota": " cosa dire "}),
                         {"id": "abc123", "titolo": "T", "testo": "x", "nota": "cosa dire"})

    def test_testo_lungo_non_viene_piu_tagliato(self):
        lungo = "parola " * 120                                   # 840 caratteri: prima si fermava a 480
        self.assertEqual(len(dv._slide_pulita({"titolo": "T", "testo": lungo})["testo"]), len(lungo.strip()))

    def test_riscrivi_tocca_solo_i_campi_cambiati(self):
        p = post()
        op = self.una(p, tipo="riscrivi", scheda="s2aaa", titolo="Titolo 2", testo="Nuovo\ntesto «citato»", disegno="calo")
        self.assertNotIn("titolo", op)                             # uguale a prima: non è una modifica
        self.assertEqual(p["slide"][1], {"id": "s2aaa", "titolo": "Titolo 2", "testo": "Nuovo\ntesto «citato»", "visivo": "calo"})
        self.assertEqual(p["slide"][0]["testo"], "Testo 1")
        self.una(p, tipo="riscrivi", scheda="s2aaa", disegno="nessuno")            # il disegno si può togliere
        self.assertNotIn("visivo", p["slide"][1])
        self.assertEqual(schede.prepara(p, [{"tipo": "riscrivi", "scheda": "s2aaa", "testo": "Nuovo\ntesto «citato»"}])[0], [])

    def test_aggiungi_nel_punto_giusto_e_id_provvisori(self):
        p = post()
        ops, _ = schede.prepara(p, [
            {"tipo": "aggiungi", "dopo": "s2aaa", "id": "n1", "titolo": "Nuova A", "testo": "a"},
            {"tipo": "aggiungi", "dopo": "n1", "titolo": "Nuova B", "testo": "b"},
            {"tipo": "aggiungi", "dopo": "inizio", "titolo": "Prima di tutte", "nota": "solo una nota"},
            {"tipo": "aggiungi", "dopo": "non-esiste", "titolo": "In fondo", "testo": "z"}])
        for op in ops:
            schede.applica(p, op)
        self.assertEqual([x["titolo"] for x in p["slide"]],
                         ["Prima di tutte", "Titolo 1", "Titolo 2", "Nuova A", "Nuova B", "Titolo 3", "Titolo 4", "In fondo"])
        self.assertEqual(p["slide"][0]["nota"], "solo una nota")
        self.assertEqual(len(set(ids(p))), 8)

    def test_dividi_unisci_sposta_elimina_ordine(self):
        p = post()
        p["slide"][0]["simbolo"] = "lente"
        self.una(p, tipo="dividi", scheda="s1aaa", parti=[{"titolo": "Uno", "testo": "a"}, {"titolo": "Due", "testo": "b"}])
        self.assertEqual([x["titolo"] for x in p["slide"]], ["Uno", "Due", "Titolo 2", "Titolo 3", "Titolo 4"])
        self.assertEqual((p["slide"][0]["id"], p["slide"][0]["simbolo"]), ("s1aaa", "lente"))   # la prima parte resta lei
        self.assertNotIn("simbolo", p["slide"][1])
        self.una(p, tipo="unisci", schede="s2aaa, s3aaa", titolo="Insieme", testo="Unite")
        self.assertEqual([x["titolo"] for x in p["slide"]], ["Uno", "Due", "Insieme", "Titolo 4"])
        self.una(p, tipo="sposta", scheda="s4aaa", dopo="inizio")
        self.assertEqual(ids(p)[0], "s4aaa")
        self.una(p, tipo="elimina", scheda="s4aaa")
        self.assertNotIn("s4aaa", ids(p))
        attuali = ids(p)
        self.una(p, tipo="ordine", schede=",".join(reversed(attuali[:2])))       # la terza non è nominata: resta in coda
        self.assertEqual(ids(p), [attuali[1], attuali[0], attuali[2]])

    def test_copertina_chiusura_didascalia(self):
        p = post()
        self.una(p, tipo="copertina", gancio="Nuovo gancio", sottotitolo="Sotto")
        self.assertEqual((p["gancio"], p["sottotitolo"]), ("Nuovo gancio", "Sotto"))
        self.una(p, tipo="chiusura", titolo="in sintesi", testo="Sintesi")
        self.assertEqual((p["titolo_chiusura"], p["in_pratica"]), ("In sintesi", "Sintesi"))
        self.una(p, tipo="chiusura", titolo="In pratica")
        self.assertNotIn("titolo_chiusura", p)
        self.una(p, tipo="didascalia", testo="Nuova", hashtag="#uno, due uno")
        self.assertEqual((p["didascalia"], p["hashtag"]), ("Nuova", ["uno", "due"]))

    def test_schede_bloccate_e_proposte_impossibili_restano_fuori(self):
        p = post()
        p["slide"][0]["bloccata"] = True
        ops, fuori = schede.prepara(p, [{"tipo": "riscrivi", "scheda": "s1aaa", "testo": "x"},
                                        {"tipo": "elimina", "scheda": "s1aaa"},
                                        {"tipo": "riscrivi", "scheda": "boh", "testo": "x"},
                                        {"tipo": "inventata"}, {"tipo": "dividi", "scheda": "s2aaa", "parti": [{"testo": "una sola"}]},
                                        {"tipo": "sposta", "scheda": "s1aaa", "dopo": "s3aaa"}])
        self.assertEqual([op["tipo"] for op in ops], ["sposta"])          # spostarla si può: il testo non cambia
        self.assertEqual(len(fuori), 2)
        # una proposta vecchia su una scheda che nel frattempo è sparita o è stata bloccata
        ops, _ = schede.prepara(p, [{"tipo": "riscrivi", "scheda": "s2aaa", "testo": "x"}, {"tipo": "riscrivi", "scheda": "s3aaa", "testo": "y"}])
        p["slide"].pop(1)
        p["slide"][1]["bloccata"] = True
        for op in ops:
            with self.assertRaises(dv.NonSiPuo):
                schede.applica(p, op)

    def test_risposta_a_etichette_in_json_e_in_prosa(self):
        testo = ('```\n<risposta>Propongo due cose.</risposta>\n<op tipo="riscrivi" scheda="s1aaa">\n<titolo>T "con" virgolette</titolo>\n'
                 '<testo>Riga uno\n:vero: riga due</testo>\n</op>\n<op tipo="sposta" scheda="s2aaa" dopo="inizio"/>\n'
                 '<op tipo="dividi" scheda="s3aaa"><parte><titolo>A</titolo><testo>a</testo></parte><parte><testo>b</testo></parte></op>\n```')
        risposta, ops = schede.leggi_risposta(testo)
        self.assertEqual(risposta, "Propongo due cose.")
        self.assertEqual(ops[0], {"tipo": "riscrivi", "scheda": "s1aaa", "titolo": 'T "con" virgolette', "testo": "Riga uno\n:vero: riga due"})
        self.assertEqual(ops[1], {"tipo": "sposta", "scheda": "s2aaa", "dopo": "inizio"})
        self.assertEqual(ops[2]["parti"], [{"titolo": "A", "testo": "a"}, {"testo": "b"}])
        risposta, ops = schede.leggi_risposta('{"risposta": "In JSON", "operazioni": [{"tipo": "elimina", "scheda": "s1aaa"}],}')
        self.assertEqual((risposta, ops), ("In JSON", [{"tipo": "elimina", "scheda": "s1aaa"}]))
        self.assertEqual(schede.leggi_risposta("Solo un parere, senza etichette."), ("Solo un parere, senza etichette.", []))
        # mentre arriva
        self.assertEqual(schede.leggi_parziale("<risposta>Sto scriv"), ("Sto scriv", 0))
        self.assertEqual(schede.leggi_parziale('<risposta>Fatto.</risposta><op tipo="riscrivi" scheda="a"><tes'), ("Fatto.", 1))

    def test_json_tollerante(self):
        self.assertEqual(dv._json('Ecco:\n```json\n{"titolo": "T", "testo": "riga uno\nriga due",}\n```\nFine.'),
                         {"titolo": "T", "testo": "riga uno\nriga due"})
        self.assertEqual(dv._json('{"a": 1} e poi altro {testo'), {"a": 1})
        self.assertEqual(dv._json("niente"), {})

    def test_strutture(self):
        for k, o in strutture.OBIETTIVI.items():
            for s in o["strutture"]:
                self.assertIn(s, strutture.STRUTTURE, (k, s))
        self.assertEqual(sorted(s for o in strutture.OBIETTIVI.values() for s in o["strutture"]), sorted(strutture.STRUTTURE))
        self.assertEqual(strutture.trova("Confutazione (mito e fatto)")[0], "mito")     # i post del 20/12 hanno il nome
        sc = strutture.scheletro("esempi")
        self.assertEqual(len(sc), 7)
        self.assertTrue(all(x["nota"] and not x["testo"] for x in sc))
        self.assertIn("Concetto per esempi e non-esempi", strutture.descrizione({"struttura": "esempi"}))
        self.assertEqual(strutture.descrizione({}), "")


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Banco(unittest.TestCase):
    """Dal banco: chiedere a Claude, vedere le proposte, accettarle o scartarle."""
    setUp = td.Divulgazione.setUp
    tearDown = td.Divulgazione.tearDown
    aspetta = td.Divulgazione.aspetta
    prepara = td.Divulgazione.prepara

    def bozza(self) -> tuple[str, dict]:
        s = self.prepara()
        return s["id"], s["post"][0]

    def chiedi(self, sid, pid, richiesta, **altro):
        r = self.c.post(f"/api/banco/{sid}/{pid}/chiedi", json={"richiesta": richiesta, **altro})
        self.assertEqual(r.status_code, 200, r.text)
        s = self.aspetta(r.json()["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        return self.c.get(f"/api/banco/{sid}/{pid}").json()["post"]

    def decidi(self, sid, pid, quali, accetta):
        r = self.c.post(f"/api/banco/{sid}/{pid}/proposte", json={"quali": quali, "accetta": accetta})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_una_scheda_proposta_e_accettata(self):
        sid, p = self.bozza()
        prima = self.c.get(f"/api/banco/{sid}/{p['id']}").json()["post"]
        self.assertTrue(all(x.get("id") for x in prima["slide"]))                  # gli id arrivano aprendo il banco
        seconda = prima["slide"][1]
        q = self.chiedi(sid, p["id"], "Rendila più chiara", ambito=seconda["id"])
        self.assertEqual([x["testo"] for x in q["slide"]], [x["testo"] for x in prima["slide"]])   # niente cambia da solo
        ops = q["proposta"]["operazioni"]
        self.assertEqual([(op["tipo"], op["scheda"], op["stato"]) for op in ops], [("riscrivi", seconda["id"], "attesa")])
        self.assertEqual([t["chi"] for t in q["conversazione"]], ["andrea", "claude"])
        self.assertEqual(q["conversazione"][1]["passo"], "rapido")                  # una scheda sola: passo rapido
        r = self.decidi(sid, p["id"], [ops[0]["n"]], True)
        dopo = r["post"]
        self.assertEqual(dopo["slide"][1]["testo"], "Testo riscritto «più chiaro»,\ncon un a capo.")
        self.assertEqual([x["testo"] for i, x in enumerate(dopo["slide"]) if i != 1],
                         [x["testo"] for i, x in enumerate(prima["slide"]) if i != 1])
        self.assertNotIn("proposta", dopo)
        self.assertEqual(dopo["conversazione"][1]["accettate"], 1)
        self.assertEqual(dopo["versioni"][-1]["testo"]["slide"][1]["testo"], seconda["testo"])   # si torna indietro
        self.assertEqual(self.c.post(f"/api/banco/{sid}/{p['id']}/proposte", json={"quali": "tutte", "accetta": True}).status_code, 400)

    def test_aggiungi_dopo_la_scheda_e_rimandi_inventati_tolti(self):
        sid, p = self.bozza()
        prima = self.c.get(f"/api/banco/{sid}/{p['id']}").json()["post"]
        q = self.chiedi(sid, p["id"], "Aggiungi una slide di esempi di operazionalizzazione", ambito=prima["slide"][0]["id"])
        op = q["proposta"]["operazioni"][0]
        self.assertEqual((op["tipo"], op["dopo"], op["simbolo"]), ("aggiungi", prima["slide"][0]["id"], "lente"))
        dopo = self.decidi(sid, p["id"], "tutte", True)["post"]
        self.assertEqual(len(dopo["slide"]), len(prima["slide"]) + 1)
        self.assertEqual(dopo["slide"][1]["titolo"], "Tre esempi di definizione operazionale")     # subito dopo, non in fondo
        self.assertEqual(dopo["slide"][1]["id"], op["nuova"])

    def test_scartare_e_conversazione_che_continua(self):
        sid, p = self.bozza()
        q = self.chiedi(sid, p["id"], "Riscrivi tutto il post")
        self.assertEqual(q["conversazione"][1]["passo"], "approfondito")
        ops = q["proposta"]["operazioni"]
        self.assertEqual([op["tipo"] for op in ops][0], "copertina")
        self.assertGreaterEqual(len(ops), 4)
        r = self.decidi(sid, p["id"], [ops[0]["n"]], False)
        self.assertEqual(r["post"]["gancio"], q["gancio"])                           # scartata: il gancio resta
        self.assertEqual(r["post"]["proposta"]["operazioni"][0]["stato"], "scartata")
        r = self.decidi(sid, p["id"], "tutte", True)
        self.assertNotIn("proposta", r["post"])
        self.assertEqual(r["post"]["titolo_chiusura"], "In sintesi")
        self.assertEqual(r["post"]["hashtag"], ["ABA", "comportamento"])
        turno = r["post"]["conversazione"][1]
        self.assertEqual((turno["proposte"], turno["accettate"], turno["scartate"]), (len(ops), len(ops) - 1, 1))
        # una domanda: risposta senza proposte, e nel prompt c'è lo scambio di prima
        with mock.patch.object(motori.Simulato, "_risposta", autospec=True, side_effect=motori.Simulato._risposta) as spia:
            q = self.chiedi(sid, p["id"], "Secondo te la seconda scheda è chiara?")
        self.assertNotIn("proposta", q)
        self.assertEqual(len(q["conversazione"]), 4)
        chiesto = spia.call_args[0][1]
        self.assertIn("<conversazione>", chiesto)
        self.assertIn("Andrea: Riscrivi tutto il post", chiesto)
        self.assertIn("scartate: 1", chiesto)
        self.assertEqual(self.c.post(f"/api/banco/{sid}/{p['id']}/conversazione/dimentica").status_code, 200)
        self.assertNotIn("conversazione", self.c.get(f"/api/banco/{sid}/{p['id']}").json()["post"])

    def test_richiesta_lunga_intera_e_risposte_fuori_formato(self):
        sid, p = self.bozza()
        lunga = "Ristruttura così: " + "punto della scaletta, " * 200 + "FINE"        # 4.400 caratteri: prima 800
        with mock.patch.object(motori.Simulato, "_risposta", autospec=True, side_effect=motori.Simulato._risposta) as spia:
            self.chiedi(sid, p["id"], lunga)
        self.assertIn("FINE»", spia.call_args[0][1])
        q = self.chiedi(sid, p["id"], "Dammi una risposta in formato sbagliato")
        self.assertEqual(q["conversazione"][-1]["testo"], "Ecco cosa ne penso, senza etichette e senza operazioni.")
        self.assertNotIn("proposta", q)
        q = self.chiedi(sid, p["id"], "Rispondi in json")                            # JSON con a capo e «»: si legge lo stesso
        self.assertEqual(q["proposta"]["operazioni"][0]["testo"], "Testo «con virgolette»\ne un a capo.")
        self.assertEqual(self.c.post(f"/api/banco/{sid}/{p['id']}/chiedi", json={"richiesta": "  "}).status_code, 400)

    def test_scaletta_proposta_e_schede_vuote_scritte(self):
        sid, p = self.bozza()
        q = self.chiedi(sid, p["id"], "Proponimi una scaletta")
        self.assertEqual([op["tipo"] for op in q["proposta"]["operazioni"]], ["aggiungi"] * 3)
        dopo = self.decidi(sid, p["id"], "tutte", True)["post"]
        self.assertEqual([x["titolo"] for x in dopo["slide"][:3]], ["Il problema", "Cosa dice la ricerca", "Un dubbio"])
        self.assertTrue(all(x["nota"] and not x["testo"] for x in dopo["slide"][:3]))
        q = self.chiedi(sid, p["id"], "Scrivi le schede vuote seguendo le note")
        self.assertEqual(len(q["proposta"]["operazioni"]), 3)
        dopo = self.decidi(sid, p["id"], "tutte", True)["post"]
        self.assertTrue(all(x["testo"].startswith("Testo di prova scritto seguendo la nota") for x in dopo["slide"][:3]))

    def test_salvare_dal_banco_tiene_id_note_e_piu_di_otto_schede(self):
        sid, p = self.bozza()
        slide = [{"id": f"k{i}kkk", "titolo": f"T{i}", "testo": "x" * 700} for i in range(12)] + [{"nota": "solo nota"}]
        r = self.c.post(f"/api/divulgazione/{sid}/{p['id']}", json={"slide": slide})
        self.assertEqual(r.status_code, 200, r.text)
        salvate = dv._trova(dv.leggi(sid), p["id"])["slide"]
        self.assertEqual(len(salvate), 13)
        self.assertEqual([x["id"] for x in salvate[:12]], [f"k{i}kkk" for i in range(12)])
        self.assertEqual(len(salvate[0]["testo"]), 700)
        self.assertEqual((salvate[12]["nota"], salvate[12]["testo"]), ("solo nota", ""))
        self.assertTrue(salvate[12]["id"])


class Percorso(unittest.TestCase):
    """«Scrivo io» con lo scheletro del percorso, gli spunti che seguono un argomento, il modello scelto."""
    setUp = td.Divulgazione.setUp
    tearDown = td.Divulgazione.tearDown
    aspetta = td.Divulgazione.aspetta

    def bozza(self, pid: str) -> dict:
        import bozze
        return dv._trova(bozze.bozze(), pid)

    def articolo(self, titolo: str, tag: list[str], doi: str) -> str:
        import libreria as lib
        c = lib.aggiungi_articolo(None, {"title": titolo, "year": 2025, "journal": "JABA", "authors": ["Ugo Neri"],
                                         "doi": doi, "abstract": "Abstract di prova.", "tags": tag})
        return lib.leggi_meta(c)["id"]

    def test_scrivo_io_parte_dallo_scheletro_del_percorso(self):
        r = self.c.post("/api/redazione/post", json={"argomento": "Il burst da estinzione", "struttura": "mito", "subito": "io"})
        self.assertEqual(r.status_code, 200, r.text)
        pid = r.json()["post"]
        p = self.bozza(pid)
        scheletro = strutture.STRUTTURE["mito"]["schede"]
        self.assertEqual((p["stato"], p["gancio"], p["struttura"], p["obiettivo"]),
                         ("bozza", "Il burst da estinzione", strutture.STRUTTURE["mito"]["nome"], strutture.obiettivo_di("mito")))
        self.assertEqual([x["nota"] for x in p["slide"]], scheletro)
        self.assertTrue(all(x["id"] and not x["testo"] for x in p["slide"]))
        self.assertEqual(p.get("titolo_chiusura"), "In sintesi")
        # il banco si apre, e il post è «in costruzione» finché ha schede vuote
        pagina = self.c.get(f"/divulgazione/post/bozze/{pid}")
        self.assertEqual(pagina.status_code, 200)
        for pezzo in ('id="k-nastro"', 'id="c-filo"', 'id="k-annulla"', "In costruzione", "banco.js"):
            self.assertIn(pezzo, pagina.text)
        elenco = self.c.get("/divulgazione/bozze")
        self.assertEqual(elenco.status_code, 200)
        self.assertIn("In costruzione · 1", elenco.text)
        # non si rifà due volte
        self.assertEqual(self.c.post(f"/api/redazione/{pid}/scrivo-io", json={}).status_code, 400)
        # scritte tutte le schede, torna «da rivedere»
        import bozze
        slide = [{**x, "testo": "Scritta."} for x in p["slide"]]
        self.assertEqual(self.c.post(f"/api/divulgazione/bozze/{pid}", json={"slide": slide}).status_code, 200)
        self.assertFalse(bozze.in_costruzione(self.bozza(pid)))

    def test_senza_percorso_una_scheda_vuota_e_dallo_spunto_la_scaletta(self):
        r = self.c.post("/api/redazione/post", json={"argomento": "Tema libero", "subito": "io"})
        p = self.bozza(r.json()["post"])
        self.assertEqual(len(p["slide"]), 1)
        self.assertTrue(p["slide"][0]["nota"])
        # uno spunto con la scaletta già fatta: le righe diventano schede da scrivere
        pid = self.c.post("/api/redazione/post", json={"argomento": "Rinforzo", "uids": [self.uid]}).json()["post"]
        r = self.c.post(f"/api/redazione/{pid}/scaletta/salva", json={"scaletta": [
            {"titolo": "Primo punto", "punti": "Dire questo"}, {"titolo": "Secondo punto", "punti": "E poi questo"}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.c.get(f"/divulgazione/post/bozze/{pid}").status_code, 200)       # lo spunto si apre
        self.assertEqual(self.c.post(f"/api/redazione/{pid}/scrivo-io", json={"struttura": "esempi"}).status_code, 200)
        q = self.bozza(pid)
        self.assertEqual([(x["titolo"], x["nota"], x["testo"]) for x in q["slide"]],
                         [("Primo punto", "Dire questo", ""), ("Secondo punto", "E poi questo", "")])
        self.assertEqual((q["articolo"]["uid"], q["struttura"]), (self.uid, strutture.STRUTTURE["esempi"]["nome"]))

    def test_lo_spunto_segue_un_argomento_e_raccoglie_bibliografia(self):
        uno = self.articolo("Extinction bursts: a review", ["estinzione"], "10.9/uno")
        pid = self.c.post("/api/redazione/post", json={"argomento": "Estinzione", "segue": ["estinzione", " "]}).json()["post"]
        self.assertEqual(self.bozza(pid)["segue"], ["estinzione"])
        import bozze
        self.assertEqual([a["uid"] for a in bozze.bibliografia_nuova(self.bozza(pid))], [uno])
        self.assertIn("+1 articolo nuovo", self.c.get("/divulgazione/bozze").text)
        # lo aggiungo alle fonti: non è più «nuovo»
        r = self.c.post(f"/api/banco/bozze/{pid}/fonte", json={"uid": uno})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((self.bozza(pid)["uids"], r.json()["post"]["nuovi"]), ([uno], []))
        # ne arriva un altro: «non serve», e non torna più
        due = self.articolo("Extinction without bursts", ["estinzione", "altro"], "10.9/due")
        self.assertEqual([a["uid"] for a in bozze.bibliografia_nuova(self.bozza(pid))], [due])
        r = self.c.post(f"/api/banco/bozze/{pid}/fonte", json={"uid": due, "aggiungi": False})
        self.assertEqual((r.json()["post"]["nuovi"], self.bozza(pid)["uids"]), ([], [uno]))
        # cambio gli argomenti seguiti dal banco
        tre = self.articolo("Operational definitions", ["definizione operazionale"], "10.9/tre")
        r = self.c.post(f"/api/banco/bozze/{pid}/segui", json={"argomenti": ["estinzione", "definizione operazionale"]})
        self.assertEqual([a["uid"] for a in r.json()["nuovi"]], [tre])
        # post già scritto con una fonte sola: la seconda lo fa diventare un post con più fonti, citabili [1] e [2]
        self.assertEqual(self.c.post(f"/api/redazione/{pid}/scrivo-io", json={}).status_code, 200)
        self.assertEqual(self.bozza(pid)["articolo"]["uid"], uno)
        r = self.c.post(f"/api/banco/bozze/{pid}/fonte", json={"uid": tre})
        q = self.bozza(pid)
        self.assertEqual((q["tipo"], [a["uid"] for a in q["articoli"]]), ("gruppo", [uno, tre]))
        self.assertEqual(self.c.post(f"/api/banco/bozze/{pid}/fonte", json={"uid": "non-esiste"}).status_code, 400)

    def test_il_modello_si_sceglie_e_se_manca_si_ripiega_su_opus(self):
        self.assertEqual(dv.modello_scrittura(), "opus")
        r = self.c.post("/api/divulgazione/preferenze", json={"modello": "fable"})
        self.assertEqual((r.json()["modello"], r.json()["profilo"]), ("fable", "aba.semplice"))   # il profilo non si perde
        self.c.post("/api/divulgazione/preferenze", json={"modello": "inventato"})
        self.assertEqual(dv.modello_scrittura(), "fable")
        self.assertIn('value="fable" selected', self.c.get("/divulgazione/impostazioni").text)
        chiesti = []

        class Finto:
            def chiedi(self, prompt, **kw):
                chiesti.append(kw["modello"])
                if kw["modello"] == "fable":
                    raise motori.ErroreMotore("altro", "Claude non ha risposto", "error: unknown model 'fable'")
                return "fatto"

        self.assertEqual(dv.chiedi_testo(Finto(), "ciao", 30, "prova"), "fatto")
        self.assertEqual(chiesti, ["fable", "opus"])
        self.assertEqual(self.c.get("/divulgazione/nuovo").status_code, 200)


class Flusso(unittest.TestCase):
    """Claude Code che scrive la risposta a pezzi: un finto programma `claude` che parla come quello vero."""

    FINTO = r'''#!/usr/bin/env python3
import json, sys
if "--include-partial-messages" in sys.argv and open(__file__).read().rstrip().endswith("VECCHIO"):
    sys.stderr.write("error: unknown option '--include-partial-messages'\n"); sys.exit(1)
sys.stdin.read()
def riga(d): sys.stdout.write(json.dumps(d) + "\n"); sys.stdout.flush()
riga({"type": "system", "subtype": "init"})
if "--include-partial-messages" in sys.argv:
    riga({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "mmm"}}})
    for pezzo in ("<risposta>Ciao", " Andrea</risposta>", "<op tipo=\"elimina\" scheda=\"a\"></op>"):
        riga({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": pezzo}}})
riga({"type": "result", "is_error": False, "result": "<risposta>Ciao Andrea</risposta><op tipo=\"elimina\" scheda=\"a\"></op>",
      "modelUsage": {"claude-opus": {}}, "usage": {"input_tokens": 10, "output_tokens": 5}})
# ---MODO
'''

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        p = mock.patch.object(motori, "LOG", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(setattr, motori.Claude, "_parziali", True)
        motori.Claude._parziali = True

    def finto(self, modo: str) -> str:
        f = self.tmp / "claude"
        f.write_text(self.FINTO.replace("#!/usr/bin/env python3", "#!" + sys.executable).replace("MODO", modo), encoding="utf-8")
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
        return str(f)

    @unittest.skipIf(os.name == "nt", "il finto programma è uno script con #!")
    def test_il_testo_arriva_a_pezzi(self):
        sentiti = []
        with mock.patch.object(motori.Claude, "eseguibile", return_value=self.finto("NUOVO")), \
                mock.patch.object(motori.consumi, "registra", return_value=False):
            risposta = motori.Claude().chiedi("ciao", timeout=30, modello="opus", sforzo="medium", ascolta=sentiti.append)
        self.assertEqual(risposta, "<risposta>Ciao Andrea</risposta><op tipo=\"elimina\" scheda=\"a\"></op>")
        self.assertEqual(sentiti[0], "")                                   # prima ragiona
        self.assertTrue(any(s.startswith("<risposta>Ciao") for s in sentiti), sentiti)
        self.assertTrue(motori.Claude._parziali)

    @unittest.skipIf(os.name == "nt", "il finto programma è uno script con #!")
    def test_versione_vecchia_senza_pezzi_funziona_lo_stesso(self):
        sentiti = []
        with mock.patch.object(motori.Claude, "eseguibile", return_value=self.finto("VECCHIO")), \
                mock.patch.object(motori.consumi, "registra", return_value=False):
            risposta = motori.Claude().chiedi("ciao", timeout=30, modello="opus", sforzo="medium", ascolta=sentiti.append)
            self.assertTrue(risposta.startswith("<risposta>Ciao Andrea"))
            self.assertFalse(motori.Claude._parziali)                          # da qui in poi non ci riprova
            self.assertTrue(motori.Claude().chiedi("ciao", timeout=30, ascolta=sentiti.append).startswith("<risposta>"))
        self.assertEqual(sentiti, [])


if __name__ == "__main__":
    unittest.main()
