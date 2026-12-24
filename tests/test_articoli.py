"""Cartella ARTICOLI di iCloud: nomi dei file come quelli di Andrea, copie dei PDF nuovi, import dei PDF trascinati.

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_articoli
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ABA_MOTORE_SIMULATO"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test"))

import articoli  # noqa: E402
import importa  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
from aiuti import fai_pdf  # noqa: E402


def vecchio(p: Path) -> Path:
    """Come se il file fosse lì da un po' (non lo stanno più copiando)."""
    t = time.time() - 120
    os.utime(p, (t, t))
    return p


class Nomi(unittest.TestCase):

    def test_come_nella_cartella_articoli(self):
        casi = {
            "Assessing and treating vocal stereotypy in children with autism":
                "Assessing And Treating Vocal Stereotypy In Children With Autism.pdf",
            "Parent-mediated communication-focused treatment in children with autism (PACT): a randomised controlled trial":
                "Parent Mediated Communication Focused Treatment In Children With Autism PACT A Randomised Controlled Trial.pdf",
            "Doesn’t everybody need fluency?": "Doesn’t Everybody Need Fluency?.pdf",
            "A systematic review of empirical intraverbal research 2015–2020":
                "A Systematic Review Of Empirical Intraverbal Research 2015–2020.pdf",
            "Expanding ABA intervention in intensive programs": "Expanding ABA Intervention In Intensive Programs.pdf",
            "Tact <i>instruction</i>: a review / update.": "Tact Instruction A Review Update.pdf",
            "Using multiple\u2010exemplar training": "Using Multiple Exemplar Training.pdf",
            "": "Senza titolo.pdf",
        }
        for titolo, atteso in casi.items():
            self.assertEqual(articoli.nome_file(titolo), atteso, titolo)

    def test_nomi_lunghi_e_traduzione(self):
        n = articoli.nome_file("parola " * 80)
        self.assertLessEqual(len(n.encode()), articoli.MAX_BYTE)
        self.assertTrue(n.endswith("Parola.pdf"))
        self.assertEqual(articoli.nome_traduzione("Titolo.pdf"), "ITA_Titolo.pdf")
        self.assertTrue(articoli.e_traduzione("ITA_Titolo.pdf"))
        self.assertTrue(articoli.e_traduzione("ita_titolo.pdf"))
        self.assertFalse(articoli.e_traduzione("Italian children.pdf"))


class Cartella(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        (self.radice / "Libreria").mkdir()
        self.A = self.radice / "iCloud" / "ARTICOLI"
        self.A.mkdir(parents=True)
        self.patch = [
            mock.patch.object(impostazioni, "FILE", self.radice / "impostazioni.json"),
            mock.patch.object(lib, "LIBRERIA", self.radice / "Libreria"),
            mock.patch.object(lib, "DB_PATH", self.radice / "dati" / "catalogo.db"),
            mock.patch.object(articoli, "VISTI", self.radice / "dati" / "articoli_visti.json"),
            mock.patch.object(articoli, "PREDEFINITA", self.A),
            mock.patch.object(importa, "riconosci", self.riconosci_finto),
        ]
        for p in self.patch:
            p.start()
        impostazioni.salva({"report_attivo": False, "cartella_articoli": str(self.A)})
        lib.allinea_catalogo()
        self.n = 0

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    @staticmethod
    def riconosci_finto(path):
        """Al posto di Crossref: il titolo vero è scritto nella prima riga del PDF."""
        testo, _ = importa.testo_prime_pagine(path)
        if "SCONOSCIUTO" in testo:
            return None, "Nessuna corrispondenza"
        titolo = testo.strip().splitlines()[0]
        return {"doi": "10.1/" + str(abs(hash(titolo)) % 10**8), "title": titolo, "authors": [{"family": "Rossi"}],
                "year": 2020, "journal": "JABA", "abstract": ""}, "Trovato per titolo (prova)"

    def pdf(self, titolo, nome=None, dove=None):
        self.n += 1
        p = (dove or self.radice) / (nome or f"file{self.n}.pdf")
        p.write_bytes(fai_pdf([titolo, "Method"] + [f"testo {self.n} " * 20] * 5, pad=12000 + self.n))
        return p

    def nomi(self):
        return sorted(p.name for p in self.A.iterdir() if not p.name.startswith("."))

    # ---- dall'app verso ARTICOLI -----------------------------------------------------------------------------

    def test_pdf_scaricato_dall_app_va_in_articoli_col_titolo(self):
        c = lib.aggiungi_articolo(self.pdf("x"), {"title": "Vocal stereotypy: a review", "year": 2020, "authors": ["Rossi"]})
        self.assertEqual(self.nomi(), ["Vocal Stereotypy A Review.pdf"])
        self.assertEqual(lib.leggi_meta(c)["articoli_file"], "Vocal Stereotypy A Review.pdf")
        self.assertEqual((self.A / "Vocal Stereotypy A Review.pdf").read_bytes(), lib.trova_pdf(c).read_bytes())
        # un articolo senza PDF non mette niente; quando il PDF arriva, sì
        c2 = lib.aggiungi_articolo(None, {"title": "Mand training", "year": 2021})
        self.assertEqual(len(self.nomi()), 1)
        lib.allega_pdf(str(c2.relative_to(lib.LIBRERIA)), self.pdf("Mand training"))
        self.assertIn("Mand Training.pdf", self.nomi())

    def test_una_volta_sola_e_mai_rimesso_se_cancellato(self):
        c = lib.aggiungi_articolo(self.pdf("x"), {"title": "Tact training", "year": 2020})
        (self.A / "Tact Training.pdf").unlink()
        self.assertEqual(articoli.allinea()["copiati"], 0)
        self.assertEqual(self.nomi(), [])
        self.assertEqual(articoli.pubblica(c), "Tact Training.pdf")      # ricorda il nome, non ricopia

    def test_stesso_titolo_file_diverso_non_sovrascrive(self):
        self.pdf("altro", nome="Tact Training.pdf", dove=self.A)
        lib.aggiungi_articolo(self.pdf("x"), {"title": "Tact training", "year": 2020})
        self.assertEqual(self.nomi(), ["Tact Training (2).pdf", "Tact Training.pdf"])

    def test_allinea_non_duplica_i_file_importati_da_articoli(self):
        # come i 47 di Andrea: importati da ARTICOLI col loro nome (anche se poi lui li ha rinominati)
        orig = self.pdf("Echoic chaining", nome="Echoic Chaining.pdf", dove=self.A)
        with mock.patch.object(articoli, "cartella", lambda: None):          # importati quando la funzione non c'era
            importa.importa_pdf(orig, fonte="Cartella ARTICOLI")
            p2 = self.pdf("Intraverbal review", nome="Intraverbal Review Vecchio.pdf", dove=self.A)
            importa.importa_pdf(p2, fonte="Cartella ARTICOLI")
            p2.rename(self.A / "Rinominato da Andrea.pdf")
            # e uno scaricato dall'app, che in ARTICOLI non c'è
            lib.aggiungi_articolo(self.pdf("x"), {"title": "Matched stimulation", "year": 2019})
        r = articoli.allinea()
        self.assertEqual(r, {"copiati": 1, "gia": 2})
        # regola del 24/12: anche i file collegati prendono il nome col titolo
        self.assertEqual(self.nomi(), ["Echoic Chaining.pdf", "Intraverbal Review.pdf", "Matched Stimulation.pdf"])
        self.assertEqual(articoli.allinea(), {"copiati": 0, "gia": 3})

    def test_file_solo_in_icloud_non_viene_aperto(self):
        p = self.pdf("Echoic chaining", nome="Echoic Chaining.pdf", dove=self.A)
        with mock.patch.object(articoli, "cartella", lambda: None):
            importa.importa_pdf(p, fonte="Cartella ARTICOLI")
        p.rename(self.A / "Altro nome.pdf")
        with mock.patch.object(articoli, "non_scaricato", lambda f: True), \
             mock.patch.object(importa, "hash_file", side_effect=AssertionError("ha aperto un file di iCloud")):
            self.assertEqual(articoli.allinea(), {"copiati": 0, "gia": 1})

    def test_durante_le_prove_mai_la_vera_cartella(self):
        # senza impostazione vale quella di iCloud... ma non nelle prove automatiche (motore simulato o libreria temporanea)
        impostazioni.salva({"cartella_articoli": None})
        self.assertIsNone(articoli.cartella())
        with mock.patch.dict(os.environ, {"ABA_MOTORE_SIMULATO": ""}):
            self.assertIsNone(articoli.cartella())                 # libreria in una cartella temporanea
            with mock.patch.object(lib, "LIBRERIA", Path.home() / "ABA Libreria" / "Libreria"):
                self.assertEqual(articoli.cartella(), self.A)      # come sul Mac di Andrea
        lib.aggiungi_articolo(self.pdf("x"), {"title": "Tact training", "year": 2020})
        self.assertEqual(self.nomi(), [])

    def test_durante_le_prove_mai_una_cartella_vera_impostata(self):
        vera = Path.home() / "ARTICOLI-prova-non-usare"
        with mock.patch.object(Path, "is_dir", lambda self: True):
            impostazioni.salva({"cartella_articoli": str(vera)})
            self.assertIsNone(articoli.cartella())
            impostazioni.salva({"cartella_articoli": str(self.A)})
            self.assertEqual(articoli.cartella(), self.A)

    def test_spenta(self):
        impostazioni.salva({"cartella_articoli": ""})
        lib.aggiungi_articolo(self.pdf("x"), {"title": "Tact training", "year": 2020})
        self.assertEqual(self.nomi(), [])
        self.assertTrue(articoli.stato()["spenta"])

    # ---- da ARTICOLI verso l'app -----------------------------------------------------------------------------

    def test_pdf_trascinato_in_articoli_viene_importato_e_rinominato(self):
        vecchio(self.pdf("Teaching mands with establishing operations", nome="download (3).pdf", dove=self.A))
        fatti = articoli.controlla()
        self.assertEqual([f["stato"] for f in fatti], ["importato"])
        self.assertEqual(self.nomi(), ["Teaching Mands With Establishing Operations.pdf"])
        uid = lib.cerca_articoli()[0]["uid"] if isinstance(lib.cerca_articoli(), list) else None
        metas = [lib.leggi_meta(m.parent) for m in lib.LIBRERIA.rglob("metadati.json")]
        self.assertEqual(len(metas), 1, uid)
        self.assertEqual(metas[0]["articoli_file"], "Teaching Mands With Establishing Operations.pdf")
        # niente doppioni: al giro dopo non succede niente
        self.assertEqual(articoli.controlla(), [])
        self.assertEqual(len(list(lib.LIBRERIA.rglob("metadati.json"))), 1)

    def test_non_tocca_traduzioni_file_in_copia_e_sconosciuti(self):
        vecchio(self.pdf("x", nome="ITA_Qualcosa.pdf", dove=self.A))
        self.pdf("Appena arrivato", nome="nuovo.pdf", dove=self.A)            # lo stanno ancora copiando
        vecchio(self.pdf("SCONOSCIUTO", nome="Appunti miei.pdf", dove=self.A))
        fatti = articoli.controlla()
        self.assertEqual([(f["file"], f["stato"]) for f in fatti], [("Appunti miei.pdf", "da verificare")])
        self.assertEqual(self.nomi(), ["Appunti miei.pdf", "ITA_Qualcosa.pdf", "nuovo.pdf"])     # nessun nome cambiato
        self.assertEqual(articoli.controlla(), [])                              # ricordato: non lo rianalizza
        vecchio(self.A / "nuovo.pdf")
        self.assertEqual([f["rinominato"] for f in articoli.controlla()], ["Appena Arrivato.pdf"])

    def test_duplicato_trascinato_non_crea_un_altro_articolo(self):
        p = self.pdf("Tact training")
        lib.aggiungi_articolo(p, {"title": "Tact training", "year": 2020, "file_hash": importa.hash_file(p)})
        copia = self.A / "copia mia.pdf"
        copia.write_bytes(p.read_bytes())
        vecchio(copia)
        fatti = articoli.controlla()
        self.assertEqual([f["stato"] for f in fatti], ["duplicato"])
        self.assertEqual(len(list(lib.LIBRERIA.rglob("metadati.json"))), 1)
        self.assertIn("copia mia.pdf", self.nomi())                              # i suoi file non li cancello

    # ---- articoli "da verificare" confermati a mano -----------------------------------------------------------

    def conferma(self, c, titolo):
        rel = str(c.relative_to(lib.LIBRERIA))
        return lib.aggiorna_articolo(rel, {"title": titolo, "year": 2019, "authors": ["Bianchi"], "doi": "10.9/x",
                                           "da_verificare": False, "match": "Confermato manualmente"})

    def test_trascinato_da_verificare_rinominato_quando_lo_confermo(self):
        vecchio(self.pdf("SCONOSCIUTO", nome="scansione 12.pdf", dove=self.A))
        self.assertEqual([f["stato"] for f in articoli.controlla()], ["da verificare"])
        self.assertEqual(self.nomi(), ["scansione 12.pdf"])                     # finché non è confermato, resta così
        c = next(m.parent for m in lib.LIBRERIA.rglob("metadati.json"))
        (self.A / "ITA_scansione 12.pdf").write_bytes(b"%PDF-1.4 tradotto")
        nuova = self.conferma(c, "Teaching tacts: a parent-mediated review")
        self.assertEqual(self.nomi(), ["ITA_Teaching Tacts A Parent Mediated Review.pdf",
                                       "Teaching Tacts A Parent Mediated Review.pdf"])
        meta = lib.leggi_meta(nuova)
        self.assertEqual(meta["articoli_file"], "Teaching Tacts A Parent Mediated Review.pdf")
        self.assertFalse(meta["da_verificare"])
        self.assertEqual(articoli.controlla(), [])                              # non lo reimporta col nome nuovo
        self.assertEqual(len(list(lib.LIBRERIA.rglob("metadati.json"))), 1)

    def test_caricato_nell_app_da_verificare_rinominato_quando_lo_confermo(self):
        p = self.pdf("SCONOSCIUTO", nome="download (7).pdf")
        e = importa.importa_pdf(p)
        self.assertEqual(e.stato, "da verificare")
        self.assertEqual(len(self.nomi()), 1)
        self.conferma(lib.LIBRERIA / e.cartella, "Echoic training")
        self.assertEqual(self.nomi(), ["Echoic Training.pdf"])

    def test_conferma_non_sovrascrive_e_non_rimette(self):
        vecchio(self.pdf("SCONOSCIUTO", nome="a.pdf", dove=self.A))
        vecchio(self.pdf("SCONOSCIUTO", nome="b.pdf", dove=self.A))
        articoli.controlla()
        ca, cb = sorted((m.parent for m in lib.LIBRERIA.rglob("metadati.json")),
                        key=lambda c: lib.leggi_meta(c)["articoli_file"])
        self.pdf("altro", nome="Mand Training.pdf", dove=self.A)                # un suo file con lo stesso nome
        self.conferma(ca, "Mand training")
        (self.A / "b.pdf").unlink()                                             # cancellato da Andrea
        self.conferma(cb, "Tact training")
        self.assertEqual(self.nomi(), ["Mand Training.pdf", "a.pdf"])

    def test_all_avvio_tutti_i_file_prendono_il_titolo(self):
        # come i suoi file di prima (sigle), importati quando la rinomina non c'era
        with mock.patch.object(articoli, "cartella", lambda: None):
            for t, n in [("Echoic chaining", "axe2008.pdf"), ("Tact training", "Tact Training.pdf"),
                         ("SCONOSCIUTO", "michael2011.pdf")]:
                importa.importa_pdf(self.pdf(t, nome=n, dove=self.A), fonte="Cartella ARTICOLI")
        for c in (m.parent for m in lib.LIBRERIA.rglob("metadati.json")):
            meta = lib.leggi_meta(c)
            meta["articoli_file"] = meta["original_filename"]
            lib.scrivi_meta(c, meta)
        (self.A / "ITA_axe2008.pdf").write_bytes(b"%PDF-1.4 tradotto")
        self.assertEqual(articoli.rinomina_tutti(), 1)
        # il "da verificare" aspetta la conferma, quello già giusto resta
        self.assertEqual(self.nomi(), ["Echoic Chaining.pdf", "ITA_Echoic Chaining.pdf", "Tact Training.pdf",
                                       "michael2011.pdf"])
        self.assertEqual(articoli.rinomina_tutti(), 0)
        self.assertEqual(articoli.controlla(), [])                              # niente reimportato

    def test_solo_maiuscole_diverse(self):
        c = lib.aggiungi_articolo(self.pdf("x"), {"title": "Tact training", "year": 2020})
        (self.A / "Tact Training.pdf").rename(self.A / "tact training.pdf")
        meta = lib.leggi_meta(c)
        meta["articoli_file"] = "tact training.pdf"
        lib.scrivi_meta(c, meta)
        self.assertEqual(articoli.rinomina_col_titolo(c), "Tact Training.pdf")
        self.assertEqual(self.nomi(), ["Tact Training.pdf"])

    def test_solo_maiuscole_tiene_le_sigle(self):
        self.assertEqual(articoli._sigle_dal_vecchio("Expanding Aba In Programs.pdf", "Expanding ABA in programs.pdf"),
                         "Expanding ABA In Programs.pdf")
        self.assertEqual(articoli._sigle_dal_vecchio("Music In The NICU.pdf", "Music In The Nicu.pdf"),
                         "Music In The NICU.pdf")
        self.assertEqual(articoli._sigle_dal_vecchio("Altro Titolo.pdf", "ABA.pdf"), "Altro Titolo.pdf")

    def test_cambiare_il_titolo_rinomina_il_file(self):
        c = lib.aggiungi_articolo(self.pdf("x"), {"title": "Tact training", "year": 2020})
        lib.aggiorna_articolo(str(c.relative_to(lib.LIBRERIA)), {"title": "Tact training revisited"})
        self.assertEqual(self.nomi(), ["Tact Training Revisited.pdf"])

    def test_pdf_trascinato_si_unisce_all_articolo_senza_pdf(self):
        titolo = "Teaching mands with establishing operations"
        doi = "10.1/" + str(abs(hash(titolo)) % 10**8)                         # quello di riconosci_finto
        c = lib.aggiungi_articolo(None, {"title": titolo, "year": 2020, "doi": doi})
        vecchio(self.pdf(titolo, nome="sundberg2011.pdf", dove=self.A))
        fatti = articoli.controlla()
        self.assertEqual([(f["stato"], f.get("rinominato")) for f in fatti],
                         [("importato", "Teaching Mands With Establishing Operations.pdf")])
        self.assertEqual(len(list(lib.LIBRERIA.rglob("metadati.json"))), 1)     # nessun doppione
        meta = lib.leggi_meta(c)
        self.assertFalse(meta["da_procurare"])
        self.assertEqual(meta["articoli_file"], "Teaching Mands With Establishing Operations.pdf")
        self.assertIsNotNone(lib.trova_pdf(c))
        self.assertEqual(self.nomi(), ["Teaching Mands With Establishing Operations.pdf"])

    def test_traduzione_accanto_con_ita(self):
        c = lib.aggiungi_articolo(self.pdf("x"), {"title": "Vocal stereotypy", "year": 2020})
        it = self.pdf("tradotto")
        self.assertEqual(articoli.pubblica_traduzione(c, it), "ITA_Vocal Stereotypy.pdf")
        self.assertEqual((self.A / "ITA_Vocal Stereotypy.pdf").read_bytes(), it.read_bytes())
        self.assertEqual(articoli.controlla(), [])                               # la traduzione non diventa un articolo


if __name__ == "__main__":
    unittest.main()
