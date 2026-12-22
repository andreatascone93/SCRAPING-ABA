"""Divulgazione: reel e storie ricavati da un post (motore simulato, niente rete; il video lo monta ffmpeg, se c'è).

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_ricava
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (riuso il suo setUp: libreria, report e motore simulato)

import divulgazione as dv  # noqa: E402
import impostazioni  # noqa: E402
import ricava  # noqa: E402
import sistema  # noqa: E402


def post(**altro) -> dict:
    return {"id": "p1", "stato": "bozza", "rubrica": "glossario", "numero": 3, "gancio": "Che cos'è un comportamento?",
            "sottotitolo": "La definizione, con esempi e non-esempi. Poi il resto.", "in_pratica": "Si descrive ciò che si osserva.",
            "didascalia": "Didascalia", "hashtag": ["aba"],
            "articolo": {"titolo": "Strategies", "autori": ["James M. Johnston", "Henry S. Pennypacker"], "anno": 2009},
            "slide": [{"id": "s1aaa", "titolo": "Un'interazione tra organismo e ambiente", "testo": "Tutto ciò che un organismo fa [1]. Seconda frase."},
                      {"id": "s2aaa", "titolo": "Tre non-esempi", "testo": "✗ Non urlare.\n✗ Stare fermi.\n✗ Essere silenziosi."},
                      {"id": "s3aaa", "titolo": "", "testo": ":idea: Un morto non può farlo."}], **altro}


def tipi(reel: dict) -> list[str]:
    return [s["tipo"] for s in reel["scene"]]


class Pulizia(unittest.TestCase):
    """Le funzioni pure: quello che arriva dal browser o da Claude diventa un copione che si può disegnare."""

    def test_evidenziatore_sempre_chiuso(self):
        self.assertEqual(ricava._evidenzia("un [[termine"), "un [[termine]]")
        self.assertEqual(ricava._evidenzia("un ]] termine [[tecnico]]"), "un  termine [[tecnico]]")
        self.assertEqual(ricava._evidenzia("[[uno [[due]] tre]]"), "[[uno due]] tre")

    def test_il_testo_troppo_lungo_si_taglia_a_una_parola(self):
        lungo = ricava._riga("parola " * 60, 30)                    # si accetta fino al doppio del consigliato, almeno 60
        self.assertLessEqual(len(lungo), 60)
        self.assertTrue(lungo.endswith("parola…"), lungo)
        self.assertEqual(ricava._riga("  due   spazi\n e a capo ", 30), "due spazi e a capo")
        self.assertEqual(ricava._righe("uno\n\n due \ntre\nquattro", 80, 3), "uno\ndue\ntre")

    def test_scena_solo_tipi_e_campi_dello_schema(self):
        self.assertIsNone(ricava.pulisci_scena({"tipo": "inventata", "titolo": "x"}))
        self.assertIsNone(ricava.pulisci_scena("non un dizionario"))
        s = ricava.pulisci_scena({"id": "abcd12", "tipo": "apertura", "titolo": "Titolo", "simbolo": "DOMANDA", "conto": "si",
                                  "durata": 7.26, "fuori": "via", "voci": ["non di questo tipo"]})
        self.assertEqual(s, {"id": "abcd12", "tipo": "apertura", "titolo": "Titolo", "simbolo": "domanda", "conto": True, "durata": 7.3})
        self.assertNotIn("durata", ricava.pulisci_scena({"tipo": "apertura", "titolo": "T", "durata": 99}))
        self.assertNotIn("simbolo", ricava.pulisci_scena({"tipo": "apertura", "titolo": "T", "simbolo": "teschio"}))
        e = ricava.pulisci_scena({"tipo": "elenco", "voci": "Uno\n\nDue\nTre\nQuattro\nCinque", "segno": "boh"})
        self.assertEqual((e["voci"], e["segno"]), (["Uno", "Due", "Tre", "Quattro"], "punto"))
        c = ricava.pulisci_scena({"tipo": "confronto", "blocchi": [{"nome": "R+", "testo": "aggiunge", "segno": "piu"}, {"segno": "meno"},
                                                                    "rotto", {"nome": "R−", "testo": "toglie", "segno": "x"}]})
        self.assertEqual(c["blocchi"], [{"nome": "R+", "testo": "aggiunge", "segno": "piu"}, {"nome": "R−", "testo": "toglie"}])

    def test_reel_limiti_e_valori_di_base(self):
        with mock.patch.object(impostazioni, "leggi", lambda: {}):
            r = ricava.pulisci_reel({"formato": "boh", "ritmo": 9, "copertina": 2.345, "pillola": "  Glossario  ABA ", "altro": 1,
                                     "scene": [{"tipo": "testo", "titolo": f"Scena {i}"} for i in range(14)] + [{"tipo": "x"}]})
            self.assertEqual((r["formato"], r["ritmo"], r["copertina"], r["pillola"]), ("libero", ricava.RITMO_MAX, 2.35, "Glossario ABA"))
            self.assertEqual(len(r["scene"]), ricava.MAX_SCENE)
            self.assertEqual(len({s["id"] for s in r["scene"]}), ricava.MAX_SCENE)
            self.assertNotIn("altro", r)
            self.assertEqual(ricava.pulisci_reel({"scene": []})["ritmo"], ricava.RITMO_BASE)
        with mock.patch.object(impostazioni, "leggi", lambda: {ricava.CHIAVE_RITMO: 0.8}):
            self.assertEqual(ricava.pulisci_reel({"scene": []})["ritmo"], 0.8)        # il ritmo scelto l'ultima volta
        with self.assertRaises(dv.NonSiPuo):
            ricava.pulisci_reel(["non", "un", "copione"])

    def test_storie_formati_lati_colori(self):
        st = ricava.pulisci_storie([{"formato": "scheda", "termine": "Rinforzo", "colore": "menta"},
                                    {"formato": "scheda", "lato": "retro", "definizione": "Aumenta la frequenza.", "colore": "fucsia"},
                                    {"formato": "inventato", "titolo": "via"}, "rotta"])
        self.assertEqual([(x["formato"], x["lato"]) for x in st], [("scheda", "fronte"), ("scheda", "retro")])
        self.assertEqual(st[0]["colore"], "menta")
        self.assertNotIn("colore", st[1])
        self.assertEqual(len(ricava.pulisci_storie([{"formato": "nuovo", "testo": "x"}] * 30)), ricava.MAX_STORIE)

    def test_caratteri_senza_evidenziatore_ne_fonti(self):
        reel = {"scene": [{"id": "a", "tipo": "apertura", "titolo": "[[Dieci]] ok", "simbolo": "domanda"},
                          {"id": "b", "tipo": "elenco", "voci": ["uno", "due"], "segno": "vero"},
                          {"id": "c", "tipo": "confronto", "blocchi": [{"nome": "ab", "testo": "cd", "segno": "piu"}]},
                          {"id": "d", "tipo": "chiusura", "titolo": "fine", "fonti": "Autore (2020)"}]}
        self.assertEqual(ricava.caratteri(reel), 8 + 6 + 4 + 4)

    def test_fonti_corte(self):
        self.assertEqual(ricava.fonti_corte(post()), "Johnston e Pennypacker (2009)")
        gruppo = post(tipo="gruppo", articoli=[{"autori": ["Ogden R. Lindsley"], "anno": 1991},
                                               {"autori": ["A Uno", "B Due", "C Tre"], "anno": 2020},
                                               {"autori": ["Ogden R. Lindsley"], "anno": 1991}, {"autori": []}, "rotto"])
        self.assertEqual(ricava.fonti_corte(gruppo), "Lindsley (1991) · Uno et al. (2020)")
        self.assertEqual(ricava.fonti_corte(post(articolo=None)), "")

    def test_i_cognomi_tengono_la_particella(self):
        for nome, cognome in (("F. degli Espinosa", "degli Espinosa"), ("Ron van Houten", "van Houten"), ("J. van der Meer", "van der Meer"),
                              ("Maria del Carmen Lopez", "Lopez"), ("de Souza", "de Souza"), ("Vincent J. Carbone", "Carbone"),
                              ("Rossi, Mario", "Rossi"), ("B. F. Skinner", "Skinner"), ("Brocchin-Swales", "Brocchin-Swales"), ("  ", "")):
            self.assertEqual(dv.cognome_citato(nome), cognome, nome)
        studio = {"autori": ["F. degli Espinosa", "F. Gerosa", "V. Brocchin-Swales"], "anno": 2020, "rivista": "The Analysis of Verbal Behavior"}
        self.assertEqual(dv.citazione_breve(studio), "degli Espinosa et al. (2020), The Analysis of Verbal Behavior")
        self.assertEqual(ricava.fonti_corte(post(tipo="gruppo", articoli=[studio, {"autori": ["D. C. Palmer"], "anno": 2007}])),
                         "degli Espinosa et al. (2020) · Palmer (2007)")

    def test_scheletro_dal_post_senza_claude(self):
        p = post()
        for formato in ricava.FORMATI_REEL:
            r = ricava.scheletro_reel(p, formato)
            self.assertEqual((r["formato"], tipi(r)[0], tipi(r)[-1]), (formato, "apertura", "chiusura"), formato)
            self.assertEqual(r["scene"][0]["titolo"], "Che cos'è un comportamento?")
            self.assertEqual((r["scene"][-1]["titolo"], r["scene"][-1]["fonti"]), (ricava.CHIUSURA_REEL, "Johnston e Pennypacker (2009)"))
            self.assertFalse([s for s in r["scene"][1:] if ricava._vuota(s)], formato)
        r = ricava.scheletro_reel(p)                                 # glossario → «Domanda e risposta»
        self.assertEqual((r["formato"], tipi(r)), ("domanda", ["apertura", "risposta", "elenco", "testo", "chiusura"]))
        self.assertTrue(r["scene"][0]["conto"])
        self.assertEqual(r["scene"][1]["testo"], "Tutto ciò che un organismo fa.")      # senza il rimando [1], una frase sola
        self.assertEqual(r["scene"][2]["voci"], ["Non urlare.", "Stare fermi.", "Essere silenziosi."])   # senza i segni d'elenco
        lunghe = post(slide=[post()["slide"][0], {"id": "s2aaa", "titolo": "Esempi", "testo": "Una frase lunga, che in un elenco "
                             "di un reel non entrerebbe mai tutta intera. Un'altra frase altrettanto lunga, anche lei fuori misura."}])
        self.assertEqual(tipi(ricava.scheletro_reel(lunghe))[2], "testo")              # niente elenco con voci lunghe
        self.assertEqual(tipi(ricava.scheletro_reel(post(slide=[], in_pratica=""))), ["apertura", "chiusura"])

    def test_modelli_delle_storie(self):
        m = ricava.modelli_storie(post(), "bozze")
        self.assertEqual({k: [(x["formato"], x.get("lato", "")) for x in v] for k, v in m.items()},
                         {"nuovo": [("nuovo", "")], "richiamo": [("domanda", ""), ("risposta", "")],
                          "scheda": [("scheda", "fronte"), ("scheda", "retro")], "postilla": [("postilla", "")]})
        self.assertEqual(m["nuovo"][0]["nota"], "Glossario ABA N°3 · 6 slide · 1 fonte")
        self.assertEqual(m["postilla"][0]["fonte"], "Johnston e Pennypacker (2009)")
        self.assertIn("N°3", m["scheda"][0]["etichetta"])
        # la nota sul retro della scheda comincia dal nome della rubrica, senza preposizione davanti («Dal Dalla letteratura»)
        self.assertEqual(m["scheda"][1]["nota"], "Glossario ABA N°3: «Che cos'è un comportamento?».")
        altra = ricava.modelli_storie(post(rubrica="singolo", numero=None), "bozze")
        self.assertEqual(altra["scheda"][1]["nota"], "Dalla letteratura: «Che cos'è un comportamento?».")
        self.assertTrue(all(ricava._da_riempire(x) for k in ("richiamo", "scheda", "postilla") for x in m[k]))
        self.assertFalse(ricava._da_riempire(m["nuovo"][0]))

    def test_la_risposta_di_claude_diventa_un_copione(self):
        testo = ("Prima delle etichette c'è del testo che non conta.\n<risposta>Ho scelto\n il primo esempio.</risposta>\n"
                 '<scena tipo="apertura"><titolo>È un [[comportamento]]?</titolo><simbolo>domanda</simbolo><conto>si</conto></scena>\n'
                 '<SCENA TIPO="confronto"><occhiello>In sintesi</occhiello><blocco segno="su"><nome>Rinforzo</nome><testo>aumenta</testo></blocco>'
                 '<blocco segno="giu"><nome>Punizione</nome><testo>riduce</testo></blocco><testo>La frase che chiude.</testo></scena>\n'
                 '<scena tipo="coppie"><testo>Due parole.</testo><riga segno="piu"><nome>positivo</nome><cosa>si aggiunge</cosa></riga>'
                 '<riga><nome>negativo</nome><cosa>si toglie</cosa></riga></scena>\n'
                 '<scena tipo="elenco"><voce>Primo.</voce><voce> Secondo. </voce><voce></voce><segno>falso</segno></scena>\n'
                 '<scena tipo="grafico"><titolo>Andamento</titolo><grafico>calo</grafico><fase>Base</fase><fase>Intervento</fase><nota>Scende.</nota></scena>\n'
                 '<scena tipo="inventata"><titolo>Da saltare</titolo></scena>\n<scena tipo="testo"></scena>\n'
                 '<scena tipo="chiusura"><titolo>Il resto è sul profilo.</titolo><fonti>Autore (2020)</fonti></scena>')
        risposta, scene = ricava.leggi_copione(testo)
        self.assertEqual(risposta, "Ho scelto il primo esempio.")
        self.assertEqual([s["tipo"] for s in scene], ["apertura", "confronto", "coppie", "elenco", "grafico", "chiusura"])
        self.assertEqual(scene[0], {"id": scene[0]["id"], "tipo": "apertura", "titolo": "È un [[comportamento]]?", "simbolo": "domanda", "conto": True})
        self.assertEqual(scene[1]["blocchi"], [{"nome": "Rinforzo", "testo": "aumenta", "segno": "su"}, {"nome": "Punizione", "testo": "riduce", "segno": "giu"}])
        self.assertEqual(scene[1]["testo"], "La frase che chiude.")                    # non il <testo> di un blocco
        self.assertEqual(scene[2]["coppie"], [{"nome": "positivo", "cosa": "si aggiunge", "segno": "piu"}, {"nome": "negativo", "cosa": "si toglie"}])
        self.assertEqual((scene[3]["voci"], scene[3]["segno"]), (["Primo.", "Secondo."], "falso"))
        self.assertEqual((scene[4]["grafico"], scene[4]["nomi"]), ("calo", ["Base", "Intervento"]))
        self.assertEqual(len({s["id"] for s in scene}), 6)
        self.assertEqual(ricava.leggi_copione("Mi dispiace, non riesco."), ("", []))

    def test_la_risposta_di_claude_diventa_storie(self):
        risposta, storie = ricava.leggi_storie(ricava.risposta_di_prova("FORMATO_DIVULGA_STORIE"))
        self.assertTrue(risposta)
        self.assertEqual([(s["formato"], s.get("lato", "")) for s in storie],
                         [("domanda", ""), ("risposta", ""), ("scheda", "fronte"), ("scheda", "retro")])
        self.assertEqual(storie[1]["voci"], [{"etichetta": "Primo caso", "testo": "Spiegazione di prova."}])
        self.assertEqual(storie[3]["definizione"], "Definizione di [[prova]].")

    def test_impronta_cambia_solo_con_quello_che_si_vede(self):
        r = ricava.pulisci_reel({"ritmo": 1, "scene": [{"id": "abcd", "tipo": "testo", "titolo": "Uno"}]})
        base = ricava.impronta(r)
        self.assertEqual(ricava.impronta({**r, "modificato": "ora", "copertina": 3, "formato": "mito"}), base)
        self.assertNotEqual(ricava.impronta({**r, "ritmo": 0.8}), base)
        self.assertNotEqual(ricava.impronta({**r, "pillola": "Altro"}), base)
        self.assertNotEqual(ricava.impronta({**r, "scene": [{**r["scene"][0], "titolo": "Due"}]}), base)
        self.assertNotEqual(ricava.impronta({**r, "scene": [{**r["scene"][0], "durata": 4}]}), base)

    def test_prompt(self):
        p = post()
        with mock.patch.object(dv, "preferenze", lambda: {"pubblico": "studenti", "profilo": "x"}), mock.patch.object(dv, "regole", lambda: "\nREGOLE\n"):
            uno = ricava.prompt_reel(p, "mito")
            self.assertIn("FORMATO_DIVULGA_REEL", uno)
            self.assertIn("Che cos'è un comportamento?", uno)
            self.assertIn("Johnston e Pennypacker (2009)", uno)
            self.assertIn("IL FORMATO SCELTO: Mito in mezzo minuto", uno)
            self.assertIn("REGOLE", uno)
            self.assertNotIn("<copione>", uno)
            for tipo in ricava.TIPI_SCENA:
                self.assertIn(f'<scena tipo="{tipo}">', uno)
                self.assertIn(f"- {tipo} · ", uno)
            p["reel"] = ricava.scheletro_reel(p)
            self.assertNotIn("<copione>", ricava.prompt_reel(p, ""))           # senza una richiesta si riparte dal carosello
            due = ricava.prompt_reel(p, "", "più corto")
            self.assertIn("<copione>", due)
            self.assertIn("«più corto»", due)
            storie = ricava.prompt_storie(p, ["scheda"], "sul primo termine")
            self.assertIn("FORMATO_DIVULGA_STORIE", storie)
            self.assertIn("STORIE CHIESTE: Scheda (fronte e retro).", storie)
            self.assertIn("«sul primo termine»", storie)


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Pagina(unittest.TestCase):
    """Il giro vero dal browser: pagina, salvataggi, proposte di Claude (simulato), video e immagini."""
    aspetta = td.Divulgazione.aspetta
    prepara = td.Divulgazione.prepara

    def setUp(self):
        td.Divulgazione.setUp(self)
        self.aperte = []
        self.toppa = mock.patch.object(sistema, "apri", lambda x: self.aperte.append(str(x)))
        self.toppa.start()
        ricava.ESPORTAZIONI.clear()
        s = self.prepara()
        self.sid, self.pid = s["id"], s["post"][0]["id"]
        self.base = f"/api/ricava/{self.sid}/{self.pid}"

    def tearDown(self):
        self.toppa.stop()
        td.Divulgazione.tearDown(self)

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def no(self, r, pezzo=""):
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn(pezzo, r.json()["errore"])

    def stato(self):
        return self.ok(self.c.get(self.base))

    def sul_post(self):
        return dv._trova(dv.leggi(self.sid), self.pid)

    def fatto(self, r):
        s = self.aspetta(self.ok(r)["lavoro"])
        self.assertEqual(s["stato"], "fatto", s)
        return s

    def copione(self, n=3, **altro):
        return {"formato": "domanda", "ritmo": 1, "scene": [{"tipo": "apertura", "titolo": "Una domanda?", "conto": True}]
                + [{"tipo": "testo", "titolo": f"Frase {i}"} for i in range(1, n - 1)]
                + [{"tipo": "chiusura", "titolo": ricava.CHIUSURA_REEL}], **altro}

    # ------------------------------------------------------------------ la pagina
    def test_pagina_e_tasti_nel_banco(self):
        banco = self.c.get(f"/divulgazione/post/{self.sid}/{self.pid}")
        self.assertEqual(banco.status_code, 200)
        for pezzo in (f'href="/divulgazione/post/{self.sid}/{self.pid}/reel"', "Ricava reel", "Ricava storie"):
            self.assertTrue(pezzo in banco.text, pezzo)
        r = self.c.get(f"/divulgazione/post/{self.sid}/{self.pid}/reel")
        self.assertEqual(r.status_code, 200, r.text[:300])
        for pezzo in ("Reel e storie", "verticale.js", "ricava.js", "Esporta il video", "Fai scrivere il copione a Claude"):
            self.assertTrue(pezzo in r.text, pezzo)
        self.assertEqual(self.stato(), {"reel": None, "proposta": None, "prima": False, "storie": [], "storie_proposta": None, "video": None})
        # dopo aver salvato qualcosa, il banco lo dice sui tasti
        self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione(4)}))
        self.ok(self.c.post(self.base + "/storie/salva", json={"storie": [{"formato": "nuovo", "testo": "Uno"}, {"formato": "postilla", "citazione": "Due"}]}))
        banco = self.c.get(f"/divulgazione/post/{self.sid}/{self.pid}").text
        for pezzo in ("Ricava reel · 4 scene", "Ricava storie · 2"):
            self.assertTrue(pezzo in banco, pezzo)

    def test_un_post_senza_testo_torna_al_banco(self):
        s = dv.leggi(self.sid)
        dv._trova(s, self.pid)["stato"] = "da_scrivere"
        dv._scrivi(s)
        r = self.c.get(f"/divulgazione/post/{self.sid}/{self.pid}/reel", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (303, f"/divulgazione/post/{self.sid}/{self.pid}"))
        self.no(self.c.get(self.base), "non ha ancora un testo")
        self.no(self.c.post(self.base + "/reel/salva", json={"reel": self.copione()}), "non ha ancora un testo")
        self.no(self.c.get(f"/api/ricava/{self.sid}/nonce"), "")
        self.no(self.c.get(f"/api/ricava/cestino/{self.pid}"), "Post non trovato")

    def test_la_variante_porta_reel_e_storie_ma_non_il_video(self):
        self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione(3)}))
        self.ok(self.c.post(self.base + "/storie/salva", json={"storie": [{"formato": "nuovo", "testo": "Uno"}]}))
        self.fatto(self.c.post(self.base + "/reel/chiedi", json={}))
        s = dv.leggi(self.sid)
        dv._trova(s, self.pid)["reel_video"] = {"file": "reel.mp4", "il": "2026-12-22T10:00:00", "durata": 30, "peso": 1, "copione": "x", "cartella": "/tmp"}
        dv._scrivi(s)
        copia = self.ok(self.c.post("/api/bozze/variante", json={"settimana": self.sid, "post": self.pid}))["post"]
        st = self.ok(self.c.get(f"/api/ricava/bozze/{copia}"))
        self.assertEqual((len(st["reel"]["scene"]), len(st["storie"]), st["proposta"], st["video"]), (3, 1, None, None))
        self.assertNotIn("reel_video", dv._trova(dv.leggi("bozze"), copia))
        self.assertIsNotNone(self.stato()["proposta"])                             # l'originale non cambia

    # ------------------------------------------------------------------ il copione
    def test_salvare_togliere_tornare_indietro(self):
        st = self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione(4, ritmo=0.8, copertina=1.5)}))
        reel = st["reel"]
        self.assertEqual((tipi(reel), reel["ritmo"], reel["copertina"], st["prima"]), (["apertura", "testo", "testo", "chiusura"], 0.8, 1.5, False))
        self.assertTrue(reel["modificato"])
        self.assertEqual(impostazioni.leggi()[ricava.CHIAVE_RITMO], 0.8)           # il prossimo reel parte da questo ritmo
        self.assertEqual(self.sul_post()["reel"]["scene"], reel["scene"])
        # un salvataggio normale non mette da parte niente; ripartire da uno scheletro sì
        reel["scene"][1]["titolo"] = "Corretta a mano"
        self.assertFalse(self.ok(self.c.post(self.base + "/reel/salva", json={"reel": reel}))["prima"])
        sch = self.ok(self.c.post(self.base + "/reel/scheletro", json={"formato": "mito"}))["reel"]
        self.assertEqual((sch["formato"], sch["ritmo"], tipi(sch)[0], tipi(sch)[-1]), ("mito", 0.8, "apertura", "chiusura"))
        self.assertEqual(self.sul_post()["reel"]["scene"][1]["titolo"], "Corretta a mano")     # lo scheletro non si salva da solo
        st = self.ok(self.c.post(self.base + "/reel/salva", json={"reel": sch, "tieni_prima": True}))
        self.assertTrue(st["prima"])
        st = self.ok(self.c.post(self.base + "/reel/annulla"))
        self.assertEqual(st["reel"]["scene"][1]["titolo"], "Corretta a mano")
        self.assertTrue(st["prima"])                                              # e da lì si può tornare allo scheletro
        self.assertEqual(self.ok(self.c.post(self.base + "/reel/annulla"))["reel"]["formato"], "mito")
        # togliere il reel: resta da parte
        st = self.ok(self.c.post(self.base + "/reel/togli"))
        self.assertEqual((st["reel"], st["prima"]), (None, True))
        st = self.ok(self.c.post(self.base + "/reel/annulla"))
        self.assertEqual((st["reel"]["formato"], st["prima"]), ("mito", False))
        self.no(self.c.post(self.base + "/reel/annulla"), "Non c'è un copione precedente")
        self.no(self.c.post(self.base + "/reel/salva", json={"reel": "rotto"}), "Copione non valido")

    def test_claude_propone_e_non_tocca_il_copione(self):
        mio = self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione(3)}))["reel"]
        s = self.fatto(self.c.post(self.base + "/reel/chiedi", json={"formato": "domanda"}))
        self.assertEqual(s["risultato"]["scene"], 5)
        st = self.stato()
        self.assertEqual(st["reel"]["scene"], mio["scene"])                        # il copione resta com'era
        prop = st["proposta"]
        self.assertEqual((prop["formato"], [x["tipo"] for x in prop["scene"]]),
                         ("domanda", ["apertura", "risposta", "confronto", "elenco", "chiusura"]))   # quella di tipo sconosciuto è saltata
        self.assertEqual(prop["risposta"], "Copione di prova in cinque scene.")
        self.assertEqual(prop["scene"][0]["titolo"], self.sul_post()["gancio"])
        # una scena sola: entra prima della chiusura
        st = self.ok(self.c.post(self.base + "/reel/proposta", json={"azione": "aggiungi", "scena": prop["scene"][2]["id"]}))
        self.assertEqual(tipi(st["reel"]), ["apertura", "testo", "confronto", "chiusura"])
        self.assertEqual(len(st["proposta"]["scene"]), 4)
        st = self.ok(self.c.post(self.base + "/reel/proposta", json={"azione": "scarta", "scena": prop["scene"][3]["id"]}))
        self.assertEqual([x["tipo"] for x in st["proposta"]["scene"]], ["apertura", "risposta", "chiusura"])
        self.no(self.c.post(self.base + "/reel/proposta", json={"azione": "aggiungi", "scena": "nonce"}), "non è più tra le proposte")
        self.no(self.c.post(self.base + "/reel/proposta", json={"azione": "boh"}), "Azione non valida")
        # tutto il copione proposto: prende il posto del mio, che resta per tornare indietro
        st = self.ok(self.c.post(self.base + "/reel/proposta", json={"azione": "usa"}))
        self.assertEqual((tipi(st["reel"]), st["proposta"], st["prima"]), (["apertura", "risposta", "chiusura"], None, True))
        self.assertEqual(tipi(self.ok(self.c.post(self.base + "/reel/annulla"))["reel"]), ["apertura", "testo", "confronto", "chiusura"])
        self.no(self.c.post(self.base + "/reel/proposta", json={"azione": "usa"}), "Non c'è una proposta")

    def test_claude_riscrive_su_richiesta_e_si_scarta(self):
        self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione(3)}))
        self.fatto(self.c.post(self.base + "/reel/chiedi", json={"richiesta": "più corto, e parti dall'esempio"}))
        prop = self.stato()["proposta"]
        self.assertEqual((prop["risposta"], prop["richiesta"]), ("Ho riscritto il copione come chiesto.", "più corto, e parti dall'esempio"))
        st = self.ok(self.c.post(self.base + "/reel/proposta", json={"azione": "scarta"}))
        self.assertEqual((st["proposta"], len(st["reel"]["scene"])), (None, 3))
        # senza un copione, la prima scena presa dalla proposta ne comincia uno
        self.ok(self.c.post(self.base + "/reel/togli"))
        self.fatto(self.c.post(self.base + "/reel/chiedi", json={}))
        prop = self.stato()["proposta"]
        st = self.ok(self.c.post(self.base + "/reel/proposta", json={"azione": "aggiungi", "scena": prop["scene"][1]["id"]}))
        self.assertEqual(tipi(st["reel"]), ["risposta"])
        # il registro dell'agente porta alla pagina
        voci = self.ok(self.c.get("/api/ia/attivita?n=5"))["voci"]
        self.assertEqual((voci[0]["messaggio"], voci[0]["link"]),
                         ("Copione del reel proposto, da rivedere", f"/divulgazione/post/{self.sid}/{self.pid}/reel"))

    def test_claude_che_non_risponde_a_etichette(self):
        with mock.patch.object(ricava, "risposta_di_prova", lambda prompt: "Mi dispiace, non riesco."):
            s = self.aspetta(self.ok(self.c.post(self.base + "/reel/chiedi", json={}))["lavoro"])
            self.assertEqual(s["stato"], "errore", s)
            self.assertIn("non in un formato che si legge", s["messaggio"])
            s = self.aspetta(self.ok(self.c.post(self.base + "/storie/chiedi", json={}))["lavoro"])
            self.assertEqual(s["stato"], "errore", s)
        self.assertEqual((self.stato()["proposta"], self.stato()["storie_proposta"]), (None, None))

    # ------------------------------------------------------------------ le storie
    def test_storie_salvate_e_proposte(self):
        modelli = ricava.modelli_storie(self.sul_post(), self.sid)
        tutte = [x for k in ("nuovo", "richiamo", "scheda", "postilla") for x in modelli[k]]
        st = self.ok(self.c.post(self.base + "/storie/salva", json={"storie": tutte}))
        self.assertEqual([(x["formato"], x.get("lato", "")) for x in st["storie"]],
                         [("nuovo", ""), ("domanda", ""), ("risposta", ""), ("scheda", "fronte"), ("scheda", "retro"), ("postilla", "")])
        ids = [x["id"] for x in st["storie"]]
        self.assertEqual(len(set(ids)), 6)
        s = self.fatto(self.c.post(self.base + "/storie/chiedi", json={"quali": ["richiamo", "scheda"], "richiesta": "sul primo termine"}))
        self.assertEqual(s["risultato"]["storie"], 4)
        prop = self.stato()["storie_proposta"]
        self.assertEqual([(x["formato"], x.get("lato", "")) for x in prop["storie"]],
                         [("domanda", ""), ("risposta", ""), ("scheda", "fronte"), ("scheda", "retro")])
        self.assertEqual(prop["storie"][0]["rimando"], "La risposta nella prossima storia.")     # le righe fisse vengono dal post
        self.assertTrue(prop["storie"][2]["etichetta"].startswith("Schede del glossario"))
        # una storia tenuta riempie quella dello stesso tipo ancora vuota: non se ne aggiunge un'altra
        st = self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "tieni", "storia": prop["storie"][0]["id"]}))
        self.assertEqual(([x["id"] for x in st["storie"]], st["storie"][1]["domanda"]), (ids, "È una [[domanda]] di prova?"))
        self.assertEqual(len(st["storie_proposta"]["storie"]), 3)
        st = self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "scarta", "storia": prop["storie"][1]["id"]}))
        self.assertEqual(len(st["storie_proposta"]["storie"]), 2)
        st = self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "tieni_tutte"}))
        self.assertEqual(([x["id"] for x in st["storie"]], st["storie_proposta"]), (ids, None))
        self.assertEqual((st["storie"][3]["termine"], st["storie"][4]["definizione"]), ("Termine", "Definizione di [[prova]]."))
        self.assertNotIn("titolo", st["storie"][2])                                # la risposta scartata è rimasta da scrivere
        # quando non c'è più un posto vuoto, le storie tenute si aggiungono in fondo, fino al tetto
        for attese in (9, 12):
            self.fatto(self.c.post(self.base + "/storie/chiedi", json={}))
            if attese == 9:
                prop = self.stato()["storie_proposta"]
                self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "tieni", "storia": prop["storie"][1]["id"]}))   # riempie la risposta
                self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "tieni_tutte"}))
            else:
                prop = self.stato()["storie_proposta"]
                self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "scarta", "storia": prop["storie"][0]["id"]}))
                self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "tieni_tutte"}))
            self.assertEqual(len(self.stato()["storie"]), attese)
        self.fatto(self.c.post(self.base + "/storie/chiedi", json={}))
        self.no(self.c.post(self.base + "/storie/proposta", json={"azione": "tieni_tutte"}), "al massimo 12 storie")
        self.assertEqual(len(self.stato()["storie_proposta"]["storie"]), 4)       # la proposta resta: se ne può tenere una sola
        st = self.ok(self.c.post(self.base + "/storie/proposta", json={"azione": "scarta_tutte"}))
        self.assertEqual((st["storie_proposta"], len(st["storie"])), (None, 12))
        self.no(self.c.post(self.base + "/storie/proposta", json={"azione": "tieni_tutte"}), "Non c'è una proposta")
        self.assertEqual(self.ok(self.c.post(self.base + "/storie/salva", json={"storie": []}))["storie"], [])
        self.assertNotIn("storie", self.sul_post())
        voci = self.ok(self.c.get("/api/ia/attivita?n=5"))["voci"]
        self.assertEqual(voci[0]["link"], f"/divulgazione/post/{self.sid}/{self.pid}/reel#storie")

    def test_immagini_delle_storie_nella_cartella_del_post(self):
        png = td.PNG
        r = self.ok(self.c.post(self.base + "/storie/immagini", files=[("storia", (f"storia-{i}.png", png, "image/png")) for i in range(3)]))
        dest = Path(r["cartella"])
        self.assertEqual(dest.parent, dv.cartella_immagini() / self.sid)
        self.assertEqual(sorted(x.name for x in dest.iterdir()), ["storia-01.png", "storia-02.png", "storia-03.png"])
        (dest / "slide-01.png").write_bytes(png)                                   # le slide del carosello stanno nella stessa cartella
        self.ok(self.c.post(self.base + "/storie/immagini", files=[("storia", ("storia-1.png", png, "image/png"))]))
        self.assertEqual(sorted(x.name for x in dest.iterdir()), ["slide-01.png", "storia-01.png"])
        self.no(self.c.post(self.base + "/storie/immagini", files=[("storia", ("x.png", b"GIF89a", "image/png"))]), "Immagine non valida")
        self.no(self.c.post(self.base + "/storie/immagini", files=[("altro", ("x.png", png, "image/png"))]), "Nessuna immagine")
        self.ok(self.c.post(self.base + "/apri", json={}))
        self.assertEqual(self.aperte, [str(dest)])

    # ------------------------------------------------------------------ il video
    def fotogrammi(self, colori=("white", "0xFDF6E3")) -> list[bytes]:
        """JPEG veri, fatti con lo stesso ffmpeg che poi li monta (piccoli: qui conta il giro, non il disegno)."""
        out = []
        with tempfile.TemporaryDirectory() as d:
            for i, colore in enumerate(colori):
                f = Path(d) / f"{i}.jpg"
                subprocess.run([ricava.ffmpeg()["exe"], "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={colore}:s=108x192",
                                "-frames:v", "1", str(f)], check=True, timeout=60)
                out.append(f.read_bytes())
        return out

    def manda_fotogrammi(self, eid, immagini, ripeti):
        return self.c.post(f"/api/ricava/video/{eid}/fotogrammi", data={"ripeti": str(list(ripeti))},
                           files=[("f", (f"{i}.jpg", b, "image/jpeg")) for i, b in enumerate(immagini)])

    def test_video_serve_un_copione(self):
        self.no(self.c.post(self.base + "/reel/video/inizia"), "non ha ancora scene")
        self.assertEqual(self.c.get(self.base + "/reel/video").status_code, 404)
        self.no(self.manda_fotogrammi("nonce", [td.PNG], [1]), "non c'è più")
        self.no(self.c.post("/api/ricava/video/nonce/chiudi"), "non c'è più")

    def test_senza_ffmpeg_lo_dice(self):
        self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione()}))
        with mock.patch.object(ricava, "ffmpeg", lambda: {}):
            self.no(self.c.post(self.base + "/reel/video/inizia"), "manca ffmpeg")
            self.assertTrue("manca il programma che monta il video" in self.c.get(f"/divulgazione/post/{self.sid}/{self.pid}/reel").text)

    @unittest.skipUnless(ricava.ffmpeg(), "serve ffmpeg")
    def test_video_montato_e_salvato_accanto_alle_slide(self):
        reel = self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione()}))["reel"]
        bianco, carta = self.fotogrammi()
        eid = self.ok(self.c.post(self.base + "/reel/video/inizia"))["id"]
        # controlli sui fotogrammi: solo JPEG, tanti quanti i «ripeti», non oltre la durata massima
        self.no(self.manda_fotogrammi(eid, [td.PNG], [1]), "Fotogramma non valido")
        self.no(self.manda_fotogrammi(eid, [bianco, carta], [1]), "Fotogrammi non validi")
        self.no(self.manda_fotogrammi(eid, [bianco], [0]), "Fotogramma non valido")
        self.no(self.manda_fotogrammi(eid, [bianco, carta], [ricava.FPS * ricava.MAX_SECONDI, 1]), "supera i 90 secondi")
        self.assertEqual(self.ok(self.manda_fotogrammi(eid, [bianco], [20]))["fotogrammi"], 20)
        self.assertEqual(self.ok(self.manda_fotogrammi(eid, [carta, bianco], [25, 15]))["fotogrammi"], 60)
        temporanea = ricava.ESPORTAZIONI[eid]["cartella"]
        self.assertEqual(len(list(temporanea.iterdir())), 3)                       # tre fotogrammi diversi per due secondi di video
        s = self.fatto(self.c.post(f"/api/ricava/video/{eid}/chiudi", files={"copertina": ("copertina.jpg", carta, "image/jpeg")}))
        video = self.stato()["video"]
        self.assertEqual((video["file"], video["durata"], video["superato"]), ("reel.mp4", 2.0, False))
        self.assertEqual(s["risultato"]["cartella"], video["cartella"])
        dest = Path(video["cartella"])
        self.assertEqual(dest.parent, dv.cartella_immagini() / self.sid)
        self.assertEqual(sorted(x.name for x in dest.iterdir()), ["reel-copertina.jpg", "reel-didascalia.txt", "reel.mp4"])
        self.assertEqual((dest / "reel-copertina.jpg").read_bytes(), carta)
        self.assertEqual((dest / "reel-didascalia.txt").read_text(encoding="utf-8"), dv.testo_da_copiare(self.sul_post()) + "\n")
        self.assertFalse(temporanea.exists())
        self.assertEqual(ricava.ESPORTAZIONI, {})
        self.assertEqual(video["peso"], (dest / "reel.mp4").stat().st_size)
        # è un MP4 vero: 60 fotogrammi a 30 al secondo, H.264 con l'audio muto accanto
        detto = subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(dest / "reel.mp4"), "-map", "0:v:0", "-f", "null", "-"],
                               capture_output=True, text=True, timeout=120).stderr
        self.assertRegex(detto, r"Video: h264.*yuv420p.*108x192")
        self.assertRegex(detto, r"Audio: aac")
        self.assertRegex(detto, r"frame=\s*60\b")
        r = self.c.get(self.base + "/reel/video")
        self.assertEqual((r.status_code, r.headers["content-type"], len(r.content)), (200, "video/mp4", video["peso"]))
        self.assertIn("attachment", self.c.get(self.base + "/reel/video?scarica=1").headers["content-disposition"])
        self.ok(self.c.post(self.base + "/apri", json={"cosa": "video"}))
        self.assertEqual(self.aperte, [str(dest)])
        # il copione cambia: il video salvato è di prima, e la pagina lo sa
        reel["scene"][1]["titolo"] = "Cambiata dopo l'esportazione"
        self.assertTrue(self.ok(self.c.post(self.base + "/reel/salva", json={"reel": reel}))["video"]["superato"])
        reel["copertina"] = 0.5                                                    # la copertina non cambia il video
        reel["scene"][1]["titolo"] = "Frase 1"
        self.assertFalse(self.ok(self.c.post(self.base + "/reel/salva", json={"reel": reel}))["video"]["superato"])
        # un'esportazione ricominciata butta via quella lasciata a metà; il file tolto a mano non si mostra più
        a = self.ok(self.c.post(self.base + "/reel/video/inizia"))["id"]
        self.ok(self.manda_fotogrammi(a, [bianco], [5]))
        b = self.ok(self.c.post(self.base + "/reel/video/inizia"))["id"]
        self.assertEqual(list(ricava.ESPORTAZIONI), [b])
        self.no(self.manda_fotogrammi(a, [bianco], [5]), "non c'è più")
        (dest / "reel.mp4").unlink()
        self.assertIsNone(self.stato()["video"])
        self.assertEqual(self.c.get(self.base + "/reel/video").status_code, 404)

    @unittest.skipUnless(ricava.ffmpeg(), "serve ffmpeg")
    def test_fotogrammi_che_ffmpeg_non_legge(self):
        self.ok(self.c.post(self.base + "/reel/salva", json={"reel": self.copione()}))
        eid = self.ok(self.c.post(self.base + "/reel/video/inizia"))["id"]
        self.ok(self.manda_fotogrammi(eid, [b"\xff\xd8\xff" + b"non sono un'immagine" * 20], [30]))
        s = self.aspetta(self.ok(self.c.post(f"/api/ricava/video/{eid}/chiudi"))["lavoro"])
        self.assertEqual(s["stato"], "errore", s)
        self.assertIn("non si è montato", s["messaggio"])
        self.assertIsNone(self.stato()["video"])
        self.assertFalse(list((dv.cartella_immagini() / self.sid).glob("*/reel*.mp4")))
        self.assertEqual(ricava.ESPORTAZIONI, {})


if __name__ == "__main__":
    unittest.main()
