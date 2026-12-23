"""Il riconoscimento della voce: scaricare il modello la prima volta e caricarlo dal disco (niente rete, niente modello).

La libreria che scarica e quella che ascolta sono finte: qui si prova quello che Postilla ci mette intorno. Lo
scaricamento dice a che punto è anche quando i dati aspettano in memoria e sul disco non c'è ancora niente; un
modello già scaricato si carica dal disco senza passare dalla rete; uno scaricamento che si interrompe, in
qualunque modo, diventa un errore detto in chiaro; un lavoro che muore non resta «in corso».

Si lancia con:  ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_trascrizione
"""
from __future__ import annotations

import math
import struct
import sys
import tempfile
import time
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_divulgazione as td  # noqa: E402  (mette `app` nel percorso e il motore simulato)

import divulgazione as dv  # noqa: E402
import trascrizione  # noqa: E402

try:                       # va caricato una volta sola, e prima che le prove mettano le librerie finte al posto delle vere
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

DEPOSITO = "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo"
FILE = ("config.json", "model.bin", "tokenizer.json", "vocabulary.json", "preprocessor_config.json")


class Interruzione(BaseException):
    """Quello che `except Exception` non vede: un'interruzione arrivata da una libreria."""


def metti_modello(cartella: Path, nomi=FILE, versione: str = "abc123") -> Path:
    dove = cartella / DEPOSITO / "snapshots" / versione
    dove.mkdir(parents=True)
    for n in nomi:
        (dove / n).write_bytes(b"x" * 10)
    return dove


def fai_wav(file: Path, secondi: float = 1.0, frequenza: int = 16000, canali: int = 1) -> Path:
    """Un tono, come lo scrive ffmpeg (interi a 16 bit). Con due canali il secondo è muto."""
    campioni = [int(12000 * math.sin(2 * math.pi * 220 * i / frequenza)) for i in range(int(secondi * frequenza))]
    with wave.open(str(file), "wb") as w:
        w.setnchannels(canali)
        w.setsampwidth(2)
        w.setframerate(frequenza)
        w.writeframes(b"".join(struct.pack("<" + "h" * canali, c, *([0] * (canali - 1))) for c in campioni))
    return file


class Ascolto:
    """Il riconoscimento finto: ricorda con che cosa è stato chiamato."""
    chiamate: list = []
    ascolti: list = []

    def __init__(self, *args, **kwargs):
        Ascolto.chiamate.append((args, kwargs))

    def transcribe(self, audio, **kwargs):
        Ascolto.ascolti.append((audio, kwargs))
        N = types.SimpleNamespace
        return iter([N(words=[N(word=" Il", start=0.1, end=0.3), N(word=" rinforzo", start=0.3, end=0.25)], end=0.5),
                     N(words=None, end=0.8), N(words=[N(word=" ", start=0.8, end=0.9), N(word=" aumenta.", start=0.85, end=1.0)], end=1.0)]), N()


class ConLeLibrerieFinte(unittest.TestCase):
    """Il modello in una cartella provvisoria, e al posto delle due librerie quelle finte qui sopra."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cartella = Path(self.tmp.name) / "modelli"
        self.scarichi: list = []
        self.come = "bene"
        Ascolto.chiamate, Ascolto.ascolti = [], []
        trascrizione._modello.clear()
        self.patch = [
            mock.patch.object(trascrizione, "cartella_modelli", lambda: self.cartella),
            mock.patch.object(trascrizione, "OGNI", 0.02),
            mock.patch.dict(sys.modules, {"faster_whisper": types.SimpleNamespace(WhisperModel=Ascolto),
                                          "huggingface_hub": types.SimpleNamespace(snapshot_download=self.scarica)}),
        ]
        for p in self.patch:
            p.start()

    def tearDown(self):
        for p in reversed(self.patch):
            p.stop()
        trascrizione._modello.clear()
        self.tmp.cleanup()

    def scarica(self, deposito, cache_dir=None, allow_patterns=None, tqdm_class=None, **altro):
        """Fa quello che fa la libreria vera: due barre in byte (arrivati dalla rete, scritti sul disco), i dati che
        arrivano mentre sul disco non c'è ancora niente, e solo alla fine i file."""
        self.scarichi.append({"deposito": deposito, "cache_dir": cache_dir, "allow_patterns": allow_patterns, **altro})
        arrivati = tqdm_class(desc="Downloading bytes", total=0, initial=0, unit="B", unit_scale=True)
        scritti = tqdm_class(desc="Reconstructing (incomplete total...)", total=0, initial=0, unit="B", unit_scale=True)
        with tqdm_class(desc="Fetching 5 files", total=5) as file:
            scritti.total = arrivati.total = 1_500_000_000
            for _ in range(5):
                arrivati.update(200_000_000)
                file.update(1)
                time.sleep(0.05)
            if self.come == "interrotto":
                raise Interruzione("arrivata da fuori")
            if self.come == "senza rete":
                raise OSError("rete assente")
            scritti.update(1_500_000_000)
        metti_modello(Path(cache_dir), ("model.bin",) if self.come == "a metà" else FILE)
        return "non conta"


class Scaricamento(ConLeLibrerieFinte):

    def test_la_prima_volta_scarica_e_dice_a_che_punto_e_poi_carica_dal_disco(self):
        visti: list = []
        self.assertFalse(trascrizione._scaricato("accurata"))
        modello = trascrizione._carica("accurata", lambda f, m: visti.append((f, m)))
        self.assertIsInstance(modello, Ascolto)
        s = self.scarichi[0]
        self.assertEqual((s["deposito"], s["cache_dir"]), ("mobiuslabsgmbh/faster-whisper-large-v3-turbo", str(self.cartella)))
        self.assertIn("model.bin", s["allow_patterns"])
        # mentre arrivano, sul disco non c'è ancora niente: il conto viene dai byte arrivati
        scarico = [(f, m) for f, m in visti if "Scarico il riconoscimento della voce:" in m]
        self.assertTrue(any(0 < f < 0.95 for f, _ in scarico), visti)
        self.assertTrue(any(re_gb(m) > 0 for _, m in scarico), visti)
        self.assertEqual([f for f, _ in scarico], sorted(f for f, _ in scarico))
        self.assertIn("di 1,6 GB (solo la prima volta)", scarico[-1][1])
        self.assertEqual(visti[-1][1], "Preparo il riconoscimento della voce…")
        # il modello si carica dalla sua cartella sul disco, non per nome: niente rete
        args, kwargs = Ascolto.chiamate[0]
        self.assertEqual(Path(args[0]), self.cartella / DEPOSITO / "snapshots" / "abc123")
        self.assertNotIn("download_root", kwargs)
        self.assertEqual((kwargs["device"], kwargs["compute_type"]), ("cpu", "int8"))
        self.assertTrue(trascrizione._scaricato("accurata"))
        # la seconda volta è già in memoria
        self.assertIs(trascrizione._carica("accurata"), modello)
        self.assertEqual((len(self.scarichi), len(Ascolto.chiamate)), (1, 1))

    def test_un_modello_gia_scaricato_non_passa_dalla_rete(self):
        dove = metti_modello(self.cartella)
        visti: list = []
        trascrizione._carica("accurata", lambda f, m: visti.append(m))
        self.assertEqual(self.scarichi, [])
        self.assertEqual(Path(Ascolto.chiamate[0][0][0]), dove)
        self.assertEqual(visti, ["Preparo il riconoscimento della voce…"])

    def test_scaricato_vuol_dire_per_intero(self):
        metti_modello(self.cartella, ("model.bin", "config.json"))          # manca il vocabolario delle parole
        self.assertFalse(trascrizione._scaricato("accurata"))
        self.assertFalse(trascrizione.stato()["modelli"][0]["scaricato"])
        metti_modello(self.cartella, FILE, "def456")
        self.assertTrue(trascrizione._scaricato("accurata"))
        self.assertEqual(trascrizione._dove("accurata").name, "def456")
        self.assertFalse(trascrizione._scaricato("rapida"))

    def test_uno_scaricamento_interrotto_e_un_errore_detto_in_chiaro(self):
        for come, atteso in (("interrotto", "Interruzione"), ("senza rete", "rete assente")):
            self.come = come
            with self.assertLogs(level="ERROR"), self.assertRaises(dv.NonSiPuo) as e:
                trascrizione._carica("accurata", lambda f, m: None)
            self.assertIn("Non sono riuscito a scaricare il riconoscimento della voce", str(e.exception))
            self.assertIn(atteso, str(e.exception))
            self.assertEqual(Ascolto.chiamate, [])
        self.come = "bene"                                   # e dopo si può riprovare: niente resta bloccato
        self.assertIsInstance(trascrizione._carica("accurata"), Ascolto)

    def test_uno_scaricamento_rimasto_a_meta_non_passa_per_buono(self):
        self.come = "a metà"
        with self.assertRaises(dv.NonSiPuo) as e:
            trascrizione._carica("accurata")
        self.assertIn("a metà", str(e.exception))
        self.assertEqual(Ascolto.chiamate, [])

    def test_un_modello_che_non_si_carica_dice_che_cosa_fare(self):
        metti_modello(self.cartella)
        with mock.patch.dict(sys.modules, {"faster_whisper": types.SimpleNamespace(WhisperModel=mock.Mock(side_effect=RuntimeError("file rovinato")))}):
            with self.assertLogs(level="ERROR"), self.assertRaises(dv.NonSiPuo) as e:
                trascrizione._carica("accurata")
        self.assertIn("file rovinato", str(e.exception))
        self.assertIn(f"cancella la cartella {self.cartella}", str(e.exception))

    def test_gli_avanzi_vecchi_di_uno_scaricamento_interrotto_si_tolgono(self):
        import os
        blobs = self.cartella / DEPOSITO / "blobs"
        blobs.mkdir(parents=True)
        vecchio, fresco = blobs / "aaa.11111111.incomplete", blobs / "bbb.22222222.incomplete"
        for f in (vecchio, fresco):
            f.write_bytes(b"x" * 100)
        os.utime(vecchio, (time.time() - 7 * 3600,) * 2)
        trascrizione._carica("accurata")
        self.assertFalse(vecchio.exists())
        self.assertTrue(fresco.exists())                     # potrebbe essere di uno scaricamento in corso


@unittest.skipIf(np is None, "serve numpy")
class Audio(ConLeLibrerieFinte):
    """L'audio lo legge Postilla e lo passa al riconoscimento già pronto: il riconoscimento non apre file da sé."""

    def test_il_riconoscimento_riceve_i_campioni_e_non_il_nome_del_file(self):
        metti_modello(self.cartella)
        wav = fai_wav(Path(self.tmp.name) / "voce.wav", 1.5)
        visti: list = []
        with mock.patch.object(trascrizione, "simulata", lambda: False):
            parole = trascrizione.trascrivi(wav, None, "Il rinforzo aumenta.", lambda f, m: visti.append((round(f, 2), m)))
        audio, come = Ascolto.ascolti[0]
        self.assertIsInstance(audio, np.ndarray)
        self.assertEqual((audio.dtype, audio.ndim, len(audio)), (np.float32, 1, 24000))
        self.assertTrue(0.3 < float(abs(audio).max()) < 0.4)                 # 12000 su 32768
        self.assertEqual((come["language"], come["word_timestamps"], come["vad_filter"], come["initial_prompt"]),
                         ("it", True, True, "Il rinforzo aumenta."))
        # le parole con i tempi in ordine, senza quelle vuote
        self.assertEqual([p["w"] for p in parole], ["Il", "rinforzo", "aumenta."])
        self.assertEqual(parole[1], {"w": "rinforzo", "t0": 0.3, "t1": 0.3})
        self.assertTrue(all(a["t1"] <= b["t0"] or a["t0"] <= b["t0"] for a, b in zip(parole, parole[1:])))
        self.assertEqual(visti[0], (0, "Preparo il riconoscimento della voce…"))
        self.assertEqual(visti[-1], (0.67, "Ascolto la voce…"))
        self.assertEqual(trascrizione._modello["ultimo"]["durata"], 1.5)

    def test_due_canali_o_un_altra_frequenza_diventano_una_voce_a_16000(self):
        tmp = Path(self.tmp.name)
        mono = trascrizione._audio(fai_wav(tmp / "a.wav", 1.0))
        due = trascrizione._audio(fai_wav(tmp / "b.wav", 1.0, canali=2))
        lento = trascrizione._audio(fai_wav(tmp / "c.wav", 1.0, frequenza=8000))
        veloce = trascrizione._audio(fai_wav(tmp / "d.wav", 1.0, frequenza=48000))
        for a in (mono, due, lento, veloce):
            self.assertEqual((a.dtype, a.ndim, len(a)), (np.float32, 1, 16000))
        self.assertTrue(np.allclose(due, mono / 2, atol=1e-4))               # la media con il canale muto
        self.assertTrue(np.allclose(lento[200:15800], mono[200:15800], atol=0.02))
        self.assertTrue(np.allclose(veloce[200:15800], mono[200:15800], atol=0.02))

    def test_un_ascolto_che_si_rompe_lo_dice_e_lo_scrive_nel_registro(self):
        metti_modello(self.cartella)
        wav = fai_wav(Path(self.tmp.name) / "voce.wav", 0.5)
        rotto = types.SimpleNamespace(WhisperModel=lambda *a, **k: types.SimpleNamespace(
            transcribe=mock.Mock(side_effect=TypeError("open() got an unexpected keyword argument 'metadata_errors'"))))
        with mock.patch.object(trascrizione, "simulata", lambda: False), mock.patch.dict(sys.modules, {"faster_whisper": rotto}):
            with self.assertLogs(level="ERROR") as registro, self.assertRaises(dv.NonSiPuo) as e:
                trascrizione.trascrivi(wav)
        self.assertIn("Il riconoscimento della voce si è fermato: open() got an unexpected keyword", str(e.exception))
        self.assertIn("Traceback", "\n".join(registro.output))


class PezziVeri(unittest.TestCase):
    """Quello che dell'ascolto vero si può provare senza il modello: l'audio letto da Postilla passa dal filtro
    della voce e dal calcolo delle caratteristiche della libreria vera. Se un aggiornamento li rompe, si vede qui."""

    def test_l_audio_letto_da_noi_passa_dai_pezzi_veri(self):
        try:
            import ctranslate2
            from faster_whisper.feature_extractor import FeatureExtractor
            from faster_whisper.vad import VadOptions, get_speech_timestamps
        except ImportError:
            self.skipTest("serve faster-whisper")
        with tempfile.TemporaryDirectory() as tmp:
            audio = trascrizione._audio(fai_wav(Path(tmp) / "voce.wav", 3.0))
        self.assertIsInstance(get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=250)), list)
        for bande in (80, 128):                              # «rapida» e «accurata»
            caratteristiche = FeatureExtractor(feature_size=bande)(audio)
            self.assertEqual((caratteristiche.shape[0], caratteristiche.dtype), (bande, np.float32))
            self.assertEqual(ctranslate2.StorageView.from_array(np.ascontiguousarray(caratteristiche[None])).shape[:2], [1, bande])


def re_gb(messaggio: str) -> float:
    """I GB detti nel messaggio («… 0,4 di 1,6 GB …»)."""
    import re
    m = re.search(r"(\d+,\d) di \d+,\d GB", messaggio)
    return float(m.group(1).replace(",", ".")) if m else 0.0


class BarraVera(unittest.TestCase):
    """La barra che conta, fatta passare per le mani della libreria vera (senza rete)."""

    def test_la_barra_regge_quello_che_le_fa_la_libreria(self):
        try:
            from huggingface_hub.utils import _xet_progress_reporting as xet
            from huggingface_hub.utils.tqdm import _create_progress_bar, hf_thread_map
        except ImportError:
            self.skipTest("serve huggingface_hub con le barre nuove")
        barre: list = []
        Barra = trascrizione._barra_che_conta(barre)
        arrivati = _create_progress_bar(cls=Barra, log_level=20, name="x", desc="Downloading bytes", total=0, initial=0,
                                        unit="B", unit_scale=True, bar_format="{desc}")
        scritti = _create_progress_bar(cls=Barra, log_level=20, name="y", desc="Reconstructing (incomplete total...)",
                                       total=0, initial=0, unit="B", unit_scale=True, bar_format="{desc}")
        scritti.total = (scritti.total or 0) + 1000
        arrivati.total = (arrivati.total or 0) + 1000
        scritti.refresh()

        def pezzo(n: int) -> int:
            xet._update_transfer_bar(arrivati, n)
            xet._set_aggregate_rate_postfix(arrivati)
            return n

        self.assertEqual(hf_thread_map(pezzo, [100] * 6, desc="Fetching 6 files", max_workers=3, tqdm_class=Barra), [100] * 6)
        mille = 1000 / 1e9                                   # un «modello» da mille byte, in GB
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(trascrizione._a_che_punto(barre, Path(tmp), mille), (600.0, 1000.0))
            scritti.update(1000)
            xet._set_aggregate_rate_postfix(scritti)
            xet._finish_transfer_bar(arrivati)
            arrivati.set_description_str("Download complete")
            scritti.set_description("Reconstruction complete")
            self.assertEqual(trascrizione._a_che_punto(barre, Path(tmp), mille), (1000.0, 1000.0))
            self.assertEqual(trascrizione._a_che_punto([], Path(tmp), 1.6), (0.0, 1.6e9))
        self.assertEqual(len(barre), 2)                      # quella dei file non conta i byte

    def test_il_totale_ancora_incompleto_non_fa_saltare_la_barra_in_fondo(self):
        """La libreria aggiunge i file al totale man mano che li scopre. Con i file piccoli già arrivati e il modello
        non ancora contato il conto non deve dire «quasi finito»: vale il peso che si conosce."""
        from types import SimpleNamespace as Finta
        piccoli = [Finta(n=3_500_000, total=3_500_000, scritti=False), Finta(n=3_500_000, total=3_500_000, scritti=True)]
        tutto = [Finta(n=400_000_000, total=1_618_000_000, scritti=False), Finta(n=0, total=1_618_000_000, scritti=True)]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(trascrizione._a_che_punto(piccoli, Path(tmp), 1.6), (3_500_000.0, 1.6e9))
            self.assertEqual(trascrizione._a_che_punto(tutto, Path(tmp), 1.6), (400_000_000.0, 1_618_000_000.0))


@unittest.skipIf(td.TestClient is None, "serve httpx")
class Lavori(unittest.TestCase):
    """Un lavoro in background non resta mai «in corso» dopo che il suo thread è finito."""

    def aspetta(self, jid: str) -> dict:
        import server
        for _ in range(200):
            if "fine" in server.LAVORI[jid]:
                return server.LAVORI[jid]
            time.sleep(0.01)
        self.fail("il lavoro non finisce")

    def test_un_lavoro_interrotto_finisce_in_errore(self):
        import server

        def muore(avanzamento=None):
            avanzamento(.3, "A metà…")
            raise Interruzione("arrivata da fuori")

        with self.assertLogs(level="ERROR"):
            s = self.aspetta(server.lavoro(muore))
        self.assertEqual(s["stato"], "errore")
        self.assertIn("si è interrotto prima di finire (Interruzione)", s["messaggio"])
        self.assertIn("arrivata da fuori", s["dettaglio"])

    def test_gli_altri_esiti_restano_quelli_di_prima(self):
        import server

        def spiegato(avanzamento=None):
            raise dv.NonSiPuo("Prima indica i video girati.")

        def rotto(avanzamento=None):
            raise ValueError("boh")

        self.assertEqual(self.aspetta(server.lavoro(lambda avanzamento=None: {"ok": 1}))["stato"], "fatto")
        s = self.aspetta(server.lavoro(spiegato))
        self.assertEqual((s["stato"], s["messaggio"]), ("errore", "Prima indica i video girati."))
        with self.assertLogs(level="ERROR"):
            s = self.aspetta(server.lavoro(rotto))
        self.assertEqual((s["stato"], s["messaggio"]), ("errore", "Qualcosa non ha funzionato: boh"))


if __name__ == "__main__":
    unittest.main()
