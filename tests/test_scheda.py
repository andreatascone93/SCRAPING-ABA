"""Prove della scheda procedura. Si lanciano con:

    ABA_MOTORE_SIMULATO=1 uv run python -m unittest discover -s tests

Usano una libreria temporanea e il motore simulato: niente rete, niente abbonamenti.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import libreria as lib  # noqa: E402
import motori  # noqa: E402
import scheda  # noqa: E402
import testo as tx  # noqa: E402

PAGINE = [
    {"n": 1, "testo": "Method\nParticipants and Setting\nThree children with autism participated in the study."},
    {"n": 2, "testo": "Procedure\nThe therapist presented an identity-\nmatch prompt after a 2-s delay. "
                      "Sessions consisted of nine trials, and each session lasted about 5 min. The ﬁrst "
                      "“correct” response was praised."},
    {"n": 3, "testo": "Mastery was defined as eight out of nine correct trials for two consecutive sessions."},
]


def scheda_valida(**cambi) -> dict:
    s = {
        "titolo": "Discriminazioni condizionali con ritardo del prompt", "area": "comunicazione",
        "definizione": "Tocca l'immagine detta prima del prompt.", "tipo": "procedura", "avanza": "criterio",
        "target": {"esempio": True, "elenco": ["Fischietto", "Pianta"]},
        "fasi": [
            {"nome": "Baseline", "condizione": "baseline",
             "strumenti": [{"tipo": "trial", "nome": "Indica l'immagine", "prove": 3}], "prompt": [], "criterio": None},
            {"nome": "Ritardo 2 s", "condizione": "intervento",
             "strumenti": [{"tipo": "trial", "nome": "Indica l'immagine", "prove": 3}],
             "prompt": [{"livello": "pp", "tipo": "", "descrizione": "immagine uguale"},
                        {"livello": "pt", "tipo": "fisico", "descrizione": "guido la mano"}],
             "sfuma": "ritardo-progressivo", "ritardo": 2,
             "rinforzo": {"tipo": "continuo", "rinforzatore": "lode"},
             "criterio": {"strumento": "Indica l'immagine", "soglia": 89, "unita": "percento", "verso": "almeno",
                          "sedute": 2, "prompt": "tutti"}},
        ],
        "criterio_padronanza": {"soglia": 89, "unita": "percento", "verso": "almeno", "sedute": 2,
                                "testo": "8 su 9 per due sedute"},
        "disegno": "multipla",
        "prove": [
            {"campo": "fasi[2].ritardo", "frase": "presented an identity-match prompt after a 2-s delay",
             "pagina": 2, "sezione": "Procedure"},
            {"campo": "criterio_padronanza", "frase": "eight out of nine correct trials for two consecutive sessions",
             "pagina": 3, "sezione": "Procedure"},
        ],
        "da_verificare": ["Il prompt di appaiamento all'identico non è fra i tipi."],
        "non_importato": ["Accordo fra osservatori"],
    }
    s.update(cambi)
    return s


class Controllo(unittest.TestCase):
    def test_una_scheda_giusta_passa_senza_problemi(self):
        schede, motivo, problemi = scheda.controlla({"schede": [scheda_valida()], "motivo": ""})
        self.assertEqual(problemi, [])
        self.assertEqual(len(schede), 1)
        s = schede[0]
        self.assertEqual(s["fasi"][1]["ritardo"], 2)
        self.assertEqual(s["fasi"][1]["criterio"]["strumento"], "Indica l'immagine")
        self.assertEqual(s["fasi"][0]["minuti"], 0)

    def test_valori_fuori_elenco_si_svuotano_e_si_segnalano(self):
        s = scheda_valida(area="linguaggio")
        s["fasi"][1]["sfuma"] = "ritardo-a-gradini"
        s["fasi"][1]["prompt"][0]["tipo"] = "identity-match"
        s["fasi"][1]["criterio"]["strumento"] = "Uno che non c'è"
        schede, _, problemi = scheda.controlla({"schede": [s]})
        f = schede[0]["fasi"][1]
        self.assertEqual(schede[0]["area"], "altro")
        self.assertEqual(f["sfuma"], "")
        self.assertEqual(f["ritardo"], 0)            # senza sfumatura col ritardo il ritardo non vale
        self.assertEqual(f["prompt"][0]["tipo"], "")
        self.assertEqual(f["criterio"]["strumento"], "")
        self.assertEqual(len(problemi), 4)
        self.assertTrue(any("area" in p for p in problemi))

    def test_limiti_del_gestionale(self):
        s = scheda_valida(fasi=[scheda_valida()["fasi"][0]] * 9)
        _, _, problemi = scheda.controlla({"schede": [s]})
        self.assertTrue(any("al massimo 8" in p for p in problemi))
        s = scheda_valida()
        s["fasi"][1]["ritardo"] = 500
        _, _, problemi = scheda.controlla({"schede": [s]})
        self.assertTrue(any("ritardo" in p for p in problemi))

    def test_unita_del_criterio_secondo_il_tipo(self):
        s = scheda_valida(tipo="frequenza", fasi=None, criterio_padronanza={"soglia": 80, "unita": "percento"})
        schede, _, problemi = scheda.controlla({"schede": [s]})
        self.assertEqual(schede[0]["criterio_padronanza"]["unita"], "")
        self.assertTrue(any("alminuto" in p for p in problemi))
        self.assertIn("misura", schede[0])
        self.assertNotIn("fasi", schede[0])

    def test_una_procedura_senza_fasi_non_va(self):
        _, _, problemi = scheda.controlla({"schede": [scheda_valida(fasi=[])]})
        self.assertTrue(any("almeno una fase" in p for p in problemi))

    def test_senza_tipo_la_scheda_cade(self):
        schede, _, problemi = scheda.controlla({"schede": [scheda_valida(tipo="programma")]})
        self.assertEqual(schede, [])
        self.assertTrue(problemi)

    def test_nessuna_procedura_col_motivo(self):
        schede, motivo, problemi = scheda.controlla({"schede": [], "motivo": "È una rassegna."})
        self.assertEqual((schede, motivo, problemi), ([], "È una rassegna.", []))

    def test_risposta_non_json(self):
        self.assertIsNone(scheda.leggi_json("Ecco la scheda: niente"))
        self.assertEqual(scheda.leggi_json('```json\n{"schede": []}\n```'), {"schede": []})
        _, _, problemi = scheda.controlla(None)
        self.assertTrue(problemi)


class Frasi(unittest.TestCase):
    def test_trattini_a_capo_legature_e_virgolette(self):
        self.assertEqual(scheda.trova("presented an identity-match prompt after a 2-s delay", PAGINE), 2)
        self.assertEqual(scheda.trova('The first "correct" response was praised', PAGINE), 2)

    def test_puntini_saltano_una_parte(self):
        self.assertEqual(scheda.trova("Sessions consisted of nine trials ... lasted about 5 min", PAGINE), 2)
        self.assertIsNone(scheda.trova("lasted about 5 min ... Sessions consisted of nine trials", PAGINE))

    def test_frase_inventata(self):
        self.assertIsNone(scheda.trova("Sessions consisted of twelve trials", PAGINE))

    def test_pagina_sbagliata_si_corregge(self):
        self.assertEqual(scheda.trova("eight out of nine correct trials", PAGINE, pagina=1), 3)

    def test_a_cavallo_fra_due_pagine(self):
        self.assertEqual(scheda.trova("was praised. Mastery was defined", PAGINE), 2)

    def test_le_frasi_assenti_finiscono_da_verificare(self):
        schede, _, _ = scheda.controlla({"schede": [scheda_valida()]})
        s = schede[0]
        s["prove"].append({"campo": "fasi[1].prompt", "frase": "a sentence that is not there", "pagina": 2, "sezione": ""})
        self.assertEqual(scheda.controlla_frasi(s, PAGINE), 1)
        self.assertEqual([p["trovata"] for p in s["prove"]], [True, True, False])
        self.assertIn("fasi[1].prompt", s["da_verificare"][-1])


class Markdown(unittest.TestCase):
    def setUp(self):
        schede, _, _ = scheda.controlla({"schede": [scheda_valida(titolo='Titolo con "virgolette": e due punti')]})
        self.s = schede[0]
        scheda.controlla_frasi(self.s, PAGINE)
        self.fonte = {"autori": "Fisher WW, Retzlaff BJ", "anno": 2019, "titolo": "Un titolo", "rivista": "JABA",
                      "doi": "10.1002/jaba.586", "url": "https://doi.org/10.1002/jaba.586"}
        self.estrazione = {"agente": scheda.VERSIONE_AGENTE, "motore": "Claude", "modello": "predefinito",
                           "il": "2026-12-08", "rivista_da": ""}
        self.md = scheda.in_markdown(self.s, self.fonte, self.estrazione)

    def test_forma_del_file(self):
        dati, corpo = scheda.leggi_file(self.md)
        self.assertTrue(dati.startswith(f"scheda: \"{scheda.FORMA}\""))
        self.assertIn("## Prove dall'articolo", corpo)
        self.assertIn("## Da verificare", corpo)
        self.assertIn("## Non importato", corpo)
        self.assertIn('titolo: "Titolo con \\"virgolette\\": e due punti"', dati)
        self.assertIn('rivista_da: ""', dati)
        self.assertNotIn("_problemi", dati)
        self.assertNotRegex(dati, r"(?m)^prove:")    # le prove stanno sotto, non nei dati

    def test_il_yaml_si_rilegge_uguale(self):
        try:
            import yaml as pyyaml  # solo se c'è: l'app non ne ha bisogno
        except ImportError:
            self.skipTest("PyYAML non installato")
        dati, _ = scheda.leggi_file(self.md)
        letto = pyyaml.safe_load(dati)
        self.assertEqual(letto["fasi"], self.s["fasi"])
        self.assertEqual(letto["target"], self.s["target"])
        self.assertEqual(letto["fonte"], self.fonte)
        self.assertEqual(letto["titolo"], self.s["titolo"])

    def test_tabella_delle_prove(self):
        self.assertIn('| fasi[2].ritardo | "presented an identity-match prompt after a 2-s delay" | p. 2 · Procedure | sì |',
                      self.md)


class Compila(unittest.TestCase):
    """Il lavoro intero, su una libreria temporanea."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        radice = Path(self.tmp.name)
        (radice / "Libreria").mkdir()   # la libreria deve esistere (se manca l'app si ferma e lo dice)
        self.patch = [mock.patch.object(lib, "LIBRERIA", radice / "Libreria"),
                      mock.patch.object(lib, "DB_PATH", radice / "Libreria" / "catalogo.db"),
                      mock.patch.object(tx, "estrai", lambda cartella, forza=False: {"pagine": PAGINE, "scansionato": False})]
        for p in self.patch:
            p.start()
        pdf = radice / "articolo.pdf"
        pdf.write_bytes(b"%PDF-1.4 finto")
        self.cartella = lib.aggiungi_articolo(pdf, {"title": "Delay prompting", "authors": ["Fisher WW"],
                                                    "year": 2019, "journal": "JABA", "doi": "10.1002/jaba.586"})
        self.uid = lib.leggi_meta(self.cartella)["id"]

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def test_col_motore_simulato(self):
        r = scheda.compila(self.uid)
        self.assertEqual(r["schede"], 1)
        self.assertEqual(r["frasi_assenti"], 0)
        f = self.cartella / "scheda-procedura.md"
        self.assertTrue(f.exists())
        meta = lib.leggi_meta(self.cartella)
        self.assertEqual(meta["scheda_procedura"]["schede"], 1)
        self.assertEqual(meta["scheda_procedura"]["motore"], "Simulato")
        testo_md = f.read_text(encoding="utf-8")
        self.assertIn('doi: "10.1002/jaba.586"', testo_md)
        self.assertIn('url: "https://doi.org/10.1002/jaba.586"', testo_md)

    def test_corregge_una_volta_e_rifà_i_file(self):
        (self.cartella / "scheda-procedura-2.md").write_text("vecchia", encoding="utf-8")
        (self.cartella / "appunti.md").write_text("di Andrea", encoding="utf-8")
        sbagliata = scheda_valida(area="linguaggio")
        risposte = [json.dumps({"schede": [sbagliata]}), json.dumps({"schede": [scheda_valida()]})]
        prompt_ricevuti = []

        def chiedi(prompt, timeout=300, pdf=None, **_):
            prompt_ricevuti.append(prompt)
            return risposte.pop(0)

        with mock.patch.object(motori.Simulato, "chiedi", side_effect=chiedi):
            r = scheda.compila(self.uid)
        self.assertEqual(len(prompt_ricevuti), 2)
        self.assertIn("«linguaggio» non è fra i valori ammessi", prompt_ricevuti[1])
        self.assertEqual(r["schede"], 1)
        self.assertFalse((self.cartella / "scheda-procedura-2.md").exists())
        self.assertTrue((self.cartella / "appunti.md").exists())     # solo i file della scheda si rifanno

    def test_ancora_sbagliata_al_secondo_giro(self):
        s = scheda_valida()
        s["fasi"][1]["sfuma"] = "ritardo-a-gradini"
        with mock.patch.object(motori.Simulato, "chiedi", return_value=json.dumps({"schede": [s]})):
            r = scheda.compila(self.uid)
        self.assertEqual(r["schede"], 1)
        testo_md = (self.cartella / "scheda-procedura.md").read_text(encoding="utf-8")
        self.assertIn("Valore tolto perché fuori dalla forma della scheda: fasi[2].sfuma", testo_md)

    def test_più_schede_più_file(self):
        due = json.dumps({"schede": [scheda_valida(), scheda_valida(titolo="Seconda")]})
        with mock.patch.object(motori.Simulato, "chiedi", return_value=due):
            r = scheda.compila(self.uid)
        self.assertEqual(r["file"], ["scheda-procedura.md", "scheda-procedura-2.md"])
        self.assertEqual([p.name for p in scheda.file_schede(self.cartella)], r["file"])

    def test_nessuna_procedura(self):
        with mock.patch.object(motori.Simulato, "chiedi", return_value=json.dumps({"schede": [], "motivo": "Rassegna."})):
            r = scheda.compila(self.uid)
        self.assertEqual((r["schede"], r["motivo"]), (0, "Rassegna."))
        self.assertEqual(lib.leggi_meta(self.cartella)["scheda_procedura"]["motivo"], "Rassegna.")

    def test_risposta_illeggibile_due_volte(self):
        with mock.patch.object(motori.Simulato, "chiedi", return_value="Non so."):
            with self.assertRaises(motori.ErroreMotore):
                scheda.compila(self.uid)

    def test_senza_pdf(self):
        cartella = lib.aggiungi_articolo(None, {"title": "Senza PDF", "authors": [], "year": 2020})
        with self.assertRaises(motori.ErroreMotore) as e:
            scheda.compila(lib.leggi_meta(cartella)["id"])
        self.assertIn("serve il PDF", e.exception.messaggio)

    def test_pdf_scansionato(self):
        with mock.patch.object(tx, "estrai", return_value={"pagine": PAGINE, "scansionato": True}):
            with self.assertRaises(motori.ErroreMotore):
                scheda.compila(self.uid)


if __name__ == "__main__":
    unittest.main()
