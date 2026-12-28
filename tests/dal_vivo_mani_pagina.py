"""Prova dal vivo di «Mani e voce» in un browser vero, su dati provvisori: niente di quello che c'è in Postilla
viene toccato.

    uv run --with playwright python tests/dal_vivo_mani_pagina.py [--motore webkit|chromium] [--scatti cartella]
                                                               [--girato cartella] [--animata] [--voce]

Avvia una seconda Postilla (Claude e ascolto simulati) e fa quello che si fa a mano: da «Con te presente» sceglie
«Mani e voce», fa scrivere script e disegno, apre la Guida al disegno, indica la registrazione della voce e i video
delle mani (finti, fatti da `mani_di_prova.py`; con `--girato` quelli di una cartella che ha `voce.wav`, il suo
`voce.parole.json` e i `mani-*.mp4`; con `--animata` solo la voce, e la mano la disegna Postilla), monta, rivede, esporta il reel e lo ritrova nella scheda «Reel».
Non è una prova automatica e non fa richieste a Claude.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))
sys.path.insert(0, str(RADICE / "tests"))

import dal_vivo_presenza_pagina as dv  # noqa: E402


class Prove(dv.Prove):
    def __init__(self, page, base, radice, scatti, file):
        super().__init__(page, base, radice, scatti, [], False)
        self.file = file

    def scelta(self, r, note):
        self.page.goto(f"{self.base}/divulgazione/presente", wait_until="networkidle")
        r["che_cosa"] = [" ".join(t.split()) for t in self.page.locator("#p-tipo [data-tipo] b").all_text_contents()]
        if "Mani e voce" not in r["che_cosa"]:
            note.append("tra le scelte manca «Mani e voce»")
        self.page.click('#p-tipo [data-tipo="mani"]')
        r["tasto"] = self.testo("#p-crea-dice")
        r["nota"] = self.testo("#p-crea-nota")[:120]
        if "disegno" not in r["tasto"]:
            note.append("il tasto non dice che Claude scrive anche il disegno")
        self.page.fill("#p-argomento", "Perché il rinforzo negativo non è una punizione")
        r["schermata"] = self.scatta("1-scelta-mani-e-voce")

    def script(self, r, note):
        self.page.click("#p-crea")
        self.page.wait_for_url(re.compile(r"/divulgazione/presente/[0-9a-f]{8}"), timeout=90000)
        self.page.wait_for_selector("#p-scene [data-scena]", timeout=30000)
        self.page.wait_for_timeout(900)
        self.pid = re.search(r"presente/([0-9a-f]{8})", self.page.url).group(1)
        r.update(misura=self.testo("#p-misura"), scene=self.page.locator("#p-scene [data-scena]").count(),
                 tipi=[" ".join(t.split()) for t in self.page.locator("#p-scene .v-tipo option:checked").all_text_contents()],
                 mani=[x[:60] for x in self.page.locator('#p-scene input[data-campo="mano"]').evaluate_all("els => els.map(e => e.value)")])
        if len(r["mani"]) != r["scene"] or not all(r["mani"]):
            note.append("non tutte le scene hanno «Che cosa fanno le mani»")
        self.vai(1.2)
        r["tela"] = self.page.evaluate(dv.TELA, "#p-tela")
        if r["tela"]["colori"] < 8:
            note.append("la tela dell'anteprima sembra vuota")
        r["schermata"] = self.scatta("2-script")
        # l'indicazione per le mani corretta a mano resta
        campo = self.page.locator('#p-scene input[data-campo="mano"]').first
        testo = campo.input_value()
        campo.fill(testo + " Con calma.")
        self.page.wait_for_timeout(1800)
        r["correzione_salvata"] = (self.stato()["copione"]["scene"][0].get("mano") or "").endswith("Con calma.")
        if not r["correzione_salvata"]:
            note.append("l'indicazione per le mani corretta a mano non è stata salvata")
        campo.fill(testo)
        self.page.wait_for_timeout(1800)

    def guida(self, r, note):
        self.page.click("#p-guida")
        self.page.wait_for_selector("#p-guida-velo:not(.nascosto)", timeout=5000)
        self.page.wait_for_timeout(600)
        r["scene"] = self.page.locator(".p-guida-scena").count()
        r["indicazioni"] = [x[:70] for x in self.page.locator(".p-guida-mano").all_text_contents()]
        r["modelli"] = self.page.evaluate("""() => [...document.querySelectorAll(".p-guida-modello canvas")].map(c => {
            const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data, visti = new Set();
            for (let i = 0; i < d.length; i += 4 * 53) visti.add((d[i] >> 3) + "," + (d[i + 1] >> 3) + "," + (d[i + 2] >> 3));
            return {misure: c.width + "×" + c.height, colori: visti.size}; })""")
        r["consigli"] = self.page.locator(".p-guida-consigli li").count()
        if not r["modelli"] or any(m["colori"] < 4 for m in r["modelli"]):
            note.append("il modello dello schema nella guida è vuoto o manca")
        if r["consigli"] < 10:
            note.append("mancano i consigli per voce, foglio e ripresa")
        r["schermata"] = self.scatta("3-guida-al-disegno")
        self.page.evaluate("document.querySelector('.p-guida-consigli').open = false")
        self.page.wait_for_timeout(300)
        r["schermata_scene"] = self.scatta("3b-guida-le-scene")
        self.page.click("#p-guida-chiudi")
        # il gobbo: solo la voce
        self.page.click("#p-gobbo")
        self.page.wait_for_selector("#p-gobbo-velo:not(.nascosto)", timeout=5000)
        r["gobbo"] = self.testo("#p-gobbo-testo")[:80]
        self.page.click("#p-gobbo-chiudi")

    def girato(self, r, note):
        self.page.click("#p-registrato")
        self.page.wait_for_selector('.p-vista[data-vista="girato"]:not(.nascosto)', timeout=5000)
        r["prima"] = self.testo("#p-monta-nota")
        # solo la voce: il tasto resta spento e dice che cosa manca
        risposta = self.api(f"/api/presente/{self.pid}/clip/percorsi", {"percorsi": [str(self.file["voce"])]})
        self.page.reload(wait_until="networkidle")
        self.page.wait_for_selector('.p-vista[data-vista="girato"]:not(.nascosto)', timeout=8000)
        r["solo_voce"] = {"stato": risposta["stato"], "nota": self.testo("#p-monta-nota"), "spento": self.page.is_disabled("#p-monta")}
        if "Basta la voce" not in r["solo_voce"]["nota"] or r["solo_voce"]["spento"]:
            note.append("con la sola voce la pagina non dice che la mano la disegna Postilla, o non lascia montare")
        if self.file["mani"]:
            self.api(f"/api/presente/{self.pid}/clip/percorsi", {"percorsi": [str(x) for x in self.file["mani"]]})
            self.page.reload(wait_until="networkidle")
            self.page.wait_for_selector(".p-clip-mani", timeout=8000)
        r["voce"] = [" ".join(t.split())[:60] for t in self.page.locator(".p-clip-voce").all_text_contents()]
        r["video"] = self.page.locator(".p-clip-mani").count()
        self.page.wait_for_timeout(1500)
        r["schermata_girato"] = self.scatta("4-voce-e-video")
        inizio = time.monotonic()
        self.page.click("#p-monta")
        guasto = self.aspetta_il_montaggio(self.attesa)
        r["secondi_per_montare"] = round(time.monotonic() - inizio, 1)
        if guasto:
            r["esito_scritto"] = self.testo("#p-esito-girato")[:300]
            raise RuntimeError(guasto)
        self.page.wait_for_timeout(1500)
        r["dice"] = self.testo("#p-mani-fatto")[:200]
        piano = self.api(f"/api/presente/{self.pid}/piano")["corpo"]
        r["tratti"] = [{"scene": len(g["scene"]), "passo": g["passo"], "fermo": g["fermo"]} for g in piano.get("mani") or []]
        r["durata"] = piano["durata"]
        r["animata"] = piano.get("animata")
        if self.file["mani"] and not r["tratti"]:
            note.append("nel piano non ci sono i tratti dei video delle mani")
        if not self.file["mani"] and not r["animata"]:
            note.append("senza video delle mani il piano non dice che la mano è animata")
        self.vai(1.0)
        r["schermata"] = self.scatta("5-montaggio")
        # nel Girato ogni video dice per quali scene è usato e quanto scorre veloce
        self.page.click('.k-viste [data-vista="girato"]')
        self.page.wait_for_timeout(700)
        r["usi"] = [" ".join(t.split())[:80] for t in self.page.locator(".p-mani-uso").all_text_contents()]
        if len(r["usi"]) != r["video"]:
            note.append("nel Girato non tutti i video dicono per quali scene sono usati")
        r["schermata_usi"] = self.scatta("5b-girato-dopo-il-montaggio")
        self.page.click('.k-viste [data-vista="montaggio"]')
        self.page.wait_for_timeout(700)

    def revisione(self, r, note):
        video = self.page.evaluate("""async () => { const v = document.querySelector("#p-video");
            if (v.readyState < 2) await new Promise(ok => v.addEventListener("loadeddata", ok, {once: true}));
            return {misure: v.videoWidth + "×" + v.videoHeight, durata: Math.round(v.duration * 100) / 100}; }""")
        r["video"] = video
        if video["misure"] != "1080×1920":
            note.append("il montato non è 1080×1920")
        prima = self.testo("#p-orologio")
        self.page.click("#p-play")
        self.page.wait_for_timeout(1800)
        self.page.click("#p-play")
        r["anteprima_gira"] = f"{prima} → {self.testo('#p-orologio')}"
        # il segno «veloce» si vede dove il video scorre accelerato, e si spegne
        veloci = (self.api(f"/api/presente/{self.pid}/piano")["corpo"] or {}).get("veloci") or []
        r["tratti_veloci"] = len(veloci)
        if veloci:
            self.vai((veloci[0]["o0"] + veloci[0]["o1"]) / 2)
            con = self.page.evaluate(dv.TELA, "#p-tela")["impronta"]
            r["schermata_veloce"] = self.scatta("6-segno-veloce")
            self.page.click('[data-pannello="grafiche"]')
            self.page.uncheck("#p-segno-veloce")
            self.page.wait_for_timeout(900)
            senza = self.page.evaluate(dv.TELA, "#p-tela")["impronta"]
            r["segno_veloce"] = {"con": con, "senza": senza}
            if con == senza:
                note.append("spegnere il segno «veloce» non cambia l'anteprima")
            self.page.check("#p-segno-veloce")
            self.page.wait_for_timeout(900)
            r["fuoco_nascosto"] = self.page.locator("#p-fuoco").is_hidden()
            r["schermata_grafiche"] = self.scatta("6b-grafiche")
        # l'inquadratura intera chiede di rimontare; rimessa com'era non c'è niente da rifare
        self.page.click('[data-pannello="colore"]')
        self.page.wait_for_timeout(900)
        r["schermata_colore"] = self.scatta("7-colore")
        if self.file["mani"]:
            self.page.check("#p-intera")
            self.page.wait_for_selector("#p-rimonta:not(.nascosto)", timeout=8000)
            self.page.uncheck("#p-intera")
            self.page.wait_for_selector("#p-rimonta", state="hidden", timeout=8000)
            r["intera"] = "chiede di rimontare, e rimessa com'era no"
        else:                                                      # con la mano animata non c'è un'inquadratura da tenere
            r["intera_nascosta"] = self.page.locator("#p-intera").is_hidden()
            if not r["intera_nascosta"]:
                note.append("con la mano animata resta in vista «Tieni l'inquadratura intera»")
        self.page.click('[data-pannello="tagli"]')
        self.page.wait_for_timeout(500)
        r["tagli"] = self.page.locator(".p-taglio").count()

    def esporta(self, r, note):
        self.page.click('[data-pannello="esporta"]')
        self.page.wait_for_timeout(400)
        inizio = time.monotonic()
        self.page.click("#p-esporta")
        self.page.wait_for_selector("#p-finito:not(.nascosto) video", timeout=600000)
        r["secondi_per_esportare"] = round(time.monotonic() - inizio, 1)
        s = self.stato()
        r["reel"] = {"durata": s["video"]["durata"], "MB": round((s["video"]["peso"] or 0) / 1e6, 1), "cartella": s["video"]["cartella"]}
        r["tempo"] = s["tempo"]
        if s["tempo"] != "pronto":
            note.append("dopo l'esportazione il reel non risulta pronto")
        r["schermata"] = self.scatta("8-reel-pronto")
        self.page.goto(f"{self.base}/divulgazione/presente", wait_until="networkidle")
        r["in_elenco"] = [" ".join(t.split())[:60] for t in self.page.locator(".p-voce .p-voce-tipo").all_text_contents()]
        if not any("Mani e voce" in x for x in r["in_elenco"]):
            note.append("nell'elenco il reel non è segnato come «Mani e voce»")
        self.page.goto(f"{self.base}/divulgazione/reel", wait_until="networkidle")
        r["nella_scheda_reel"] = self.page.locator(f'[data-voce="presente:{self.pid}"], [data-id="{self.pid}"]').count() or self.page.locator(".rc-voce").count()
        r["schermata_reel"] = self.scatta("9-scheda-reel")


def main() -> int:
    if "--server" in sys.argv:
        return dv.main()

    def opzione(nome, altrimenti=""):
        return sys.argv[sys.argv.index(nome) + 1] if nome in sys.argv else altrimenti

    motore = opzione("--motore", "webkit")
    scatti = Path(opzione("--scatti") or tempfile.mkdtemp(prefix="postilla-mani-")).expanduser()
    scatti.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    import mani_di_prova

    with tempfile.TemporaryDirectory() as tmp:
        radice = Path(tmp).resolve()
        dv.prepara(radice, "accurata")
        if opzione("--girato"):
            g = Path(opzione("--girato")).expanduser()
            file = {"voce": g / "voce.wav", "mani": sorted(g.glob("mani-[0-9]*.mp4"))}
        elif "--animata" in sys.argv:                              # solo la voce: la mano la disegna Postilla
            file = {"voce": mani_di_prova.crea(radice / "girato", voce="--voce" in sys.argv)["voce"], "mani": []}
        else:
            file = mani_di_prova.crea(radice / "girato")
        porta = dv.porta_libera()
        base = f"http://127.0.0.1:{porta}"
        registro = scatti / "seconda-postilla.txt"
        import os
        import subprocess
        with open(registro, "w", encoding="utf-8") as f:
            processo = subprocess.Popen([sys.executable, str(Path(dv.__file__).resolve()), "--server", str(radice), str(porta), ""],
                                        stdout=f, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUNBUFFERED": "1"})
        try:
            if not dv.aspetta_server(base, processo):
                print("La seconda Postilla non parte:\n" + dv.coda(registro))
                return 1
            errori = []
            with sync_playwright() as pw:
                eseguibile = opzione("--eseguibile")
                browser = getattr(pw, motore).launch(**({"executable_path": eseguibile} if eseguibile else {}))
                page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
                page.on("pageerror", lambda e: errori.append(f"errore nella pagina: {str(e)[:300]}"))
                page.on("console", lambda m: errori.append(f"console: {m.text[:300]}") if m.type == "error" else None)
                page.on("dialog", lambda d: d.accept())
                page.add_init_script(dv.SENZA_VOCE)
                print(f"Browser: {motore} {browser.version}; schermate in {scatti}", flush=True)
                prove = Prove(page, base, radice, scatti, file)
                prove.processo = processo
                for nome, passo in (("La scelta «Mani e voce»", prove.scelta), ("Lo script con le indicazioni per le mani", prove.script),
                                    ("La guida al disegno", prove.guida), ("Voce, video delle mani e montaggio", prove.girato),
                                    ("La revisione", prove.revisione), ("Il reel", prove.esporta)):
                    prove.fai(nome, passo)
                if opzione("--tieni"):
                    import shutil
                    s = prove.stato()
                    if s.get("video"):
                        shutil.copytree(s["video"]["cartella"], Path(opzione("--tieni")).expanduser(), dirs_exist_ok=True)
                browser.close()
            print("\nErrori comparsi nella pagina: " + (json.dumps(errori, ensure_ascii=False, indent=1) if errori else "nessuno"))
            riuscite = sum(1 for e in prove.esiti if e["esito"] == "ok")
            if riuscite != len(prove.esiti):
                print(f"\nLe ultime righe scritte dalla seconda Postilla:\n{dv.coda(registro, 60)}")
            print(f"\n{riuscite} passi su {len(prove.esiti)} senza note.")
            return 0 if riuscite == len(prove.esiti) and not errori else 1
        finally:
            dv.ferma(processo)


if __name__ == "__main__":
    raise SystemExit(main())
