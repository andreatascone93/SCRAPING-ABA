"""Prova dal vivo dei post con le foto di «Con te presente» in un browser vero (di serie il motore di Safari), su dati
provvisori: niente di quello che c'è in Postilla viene toccato.

    uv run --with playwright python tests/dal_vivo_presenza_foto.py [--motore webkit|chromium|firefox] [--scatti cartella]
                                                                   [--eseguibile browser]

La prima volta il motore va scaricato: `uv run --with playwright python -m playwright install webkit`.

Avvia una seconda Postilla su una porta libera (solo le pagine, Claude simulato) e fa quello che si fa a mano: da «Con
te presente» un carosello da zero, la scaletta delle foto, tre foto caricate (figure disegnate, fatte sul momento da
`foto_di_prova.py`), l'inquadratura col dito, le due impaginazioni, le quattro rese, le immagini pronte, l'approvazione,
il Banco e le Bozze, la storia «Nuovo post» del carosello con la foto fatta arrivare tardi (non deve uscire senza, nemmeno
quella che va a Metricool), poi un post singolo e la pagina alle misure dell'iPad. Sul Mac una delle tre foto viene prima
passata in HEIC, il formato dell'iPhone, per provare anche quella strada. Per ogni passo scrive che cosa ha visto; alla
fine gli errori comparsi nella pagina. Schermate e immagini esportate restano in `--scatti`.

Non è una prova automatica (il nome non comincia per `test`) e non fa richieste a Claude.
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))
sys.path.insert(0, str(RADICE / "tests"))

import dal_vivo_presenza_pagina as base_prova  # noqa: E402  (la seconda Postilla e gli attrezzi sono gli stessi del reel)

RESE = ("inchiostro", "pastello", "naturale", "carta")
# la foto è disegnata davvero in quella slide? (lo dice chi la disegna, su una tela a parte)
CON_FOTO = """voce => { const p = window.DIVULGA.post, cv = document.createElement("canvas");
    const slide = voce === "copertina" ? {tipo: "copertina"} : {tipo: "contenuto", s: (p.slide || []).find(s => s.id === voce)};
    return !!window.Carosello.disegna(cv, p, slide, 1, 7, .2).foto; }"""
IMMAGINI = """async () => { const files = await window.Carosello.immagini(window.DIVULGA.post, "image/jpeg"), out = [];
    for (const f of files) { const b = new Uint8Array(await f.arrayBuffer()); let s = "";
      for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
      out.push([f.name, f.type, btoa(s)]); }
    return out; }"""
# Le foto arrivano con ritardo (come dall'iPad con la rete lenta): si rimanda il momento in cui l'immagine prende il suo indirizzo
FOTO_TARDI = """(() => { const d = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src");
  Object.defineProperty(HTMLImageElement.prototype, "src", { configurable: true, enumerable: true, get() { return d.get.call(this); },
    set(v) { if (!String(v).includes("/api/fotopost/foto/")) return d.set.call(this, v);
             window.__fotoChieste = (window.__fotoChieste || 0) + 1;
             setTimeout(() => { window.__fotoArrivata = performance.now(); d.set.call(this, v); }, %d); } }); })()"""
# La storia che «Manda a Metricool» prende dalla pagina, chiesta prima che la foto arrivi e poi di nuovo quando c'è
STORIA_PER_METRICOOL = """async () => {
  const colori = () => { const c = [...document.querySelectorAll(".v-st-canvas")].pop(), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data, v = new Set();
    for (let i = 0; i < d.length; i += 4 * 53) v.add((d[i] >> 3) + "," + (d[i + 1] >> 3) + "," + (d[i + 2] >> 3)); return v.size; };
  const S = window.RicavaStorie, id = S.elenco().pop().id, prima = colori(), gia = window.__fotoArrivata != null;
  const t = performance.now(), subito = (await S.jpeg(id)).size, attesa = Math.round(performance.now() - t);
  await window.Carosello.caricaFoto(window.DIVULGA.post, 20000, "copertina"); await new Promise(ok => setTimeout(ok, 800));
  const dopo = (await S.jpeg(id)).size; await S.salva();
  return { foto_chieste: window.__fotoChieste || 0, foto_gia_arrivata: gia, colori_prima: prima, colori_dopo: colori(), subito, dopo, attesa_ms: attesa }; }"""
# Lo stesso per i file di «Immagini delle storie»
STORIA_ESPORTATA = """async () => {
  const box = document.querySelector("#v-st-esporta-box");
  const peso = async () => { document.querySelector("#v-st-esporta").click();
    for (let i = 0; i < 400 && !box.querySelector("img"); i++) await new Promise(ok => setTimeout(ok, 100));
    const img = [...box.querySelectorAll("img")].pop();
    if (!img) throw new Error("le immagini delle storie non arrivano");
    const b = await (await fetch(img.src)).blob();
    [...box.querySelectorAll("button")].find(x => x.textContent.trim() === "Chiudi").click();
    return b.size; };
  const gia = window.__fotoArrivata != null, t = performance.now(), subito = await peso(), attesa = Math.round(performance.now() - t);
  await window.Carosello.caricaFoto(window.DIVULGA.post, 20000, "copertina"); await new Promise(ok => setTimeout(ok, 800));
  return { foto_gia_arrivata: gia, subito, dopo: await peso(), attesa_ms: attesa }; }"""
SALVATO = """() => document.querySelector("#f-salvato").textContent === "Salvato" """
FOTO_ARRIVATA = """() => document.querySelector("#f-attesa").classList.contains("nascosto")"""


def in_heic(foto: Path) -> Path | None:
    """La stessa foto in HEIC, se il computer lo sa fare (sul Mac sì, con sips)."""
    if not shutil.which("sips"):
        return None
    dove = foto.with_suffix(".heic")
    try:
        subprocess.run(["sips", "-s", "format", "heic", str(foto), "--out", str(dove)], capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    return dove if dove.exists() and dove.stat().st_size > 1000 else None


class Prove:
    def __init__(self, page, base: str, scatti: Path, foto: list[Path]):
        self.page, self.base, self.scatti, self.foto = page, base, scatti, foto
        self.sid = self.pid = ""
        self.esiti: list[dict] = []

    # --- attrezzi
    def scatta(self, nome: str, selettore: str = "") -> str:
        if selettore:
            self.page.locator(selettore).first.screenshot(path=str(self.scatti / f"{nome}.png"))
        else:
            self.page.screenshot(path=str(self.scatti / f"{nome}.png"), full_page=True)
        return f"{nome}.png"

    def testo(self, selettore: str) -> str:
        return " ".join((self.page.text_content(selettore) or "").split())

    def stato(self) -> dict:
        return self.page.evaluate("""async () => (await (await fetch(`/api/fotopost/${window.DIVULGA.sid}/${window.DIVULGA.post.id}`)).json())""")

    def aspetta_salvato(self) -> None:
        self.page.wait_for_function(SALVATO, timeout=15000)

    def aspetta_foto(self) -> None:
        self.page.wait_for_function(FOTO_ARRIVATA, timeout=30000)
        self.page.wait_for_timeout(500)

    def immagini(self, prefisso: str) -> list[dict]:
        fatte = []
        for nome, tipo, dati in self.page.evaluate(IMMAGINI):
            grezzi = base64.b64decode(dati)
            (self.scatti / f"{prefisso}-{nome}").write_bytes(grezzi)
            fatte.append({"nome": nome, "tipo": tipo, "kB": round(len(grezzi) / 1024), "jpeg": grezzi[:3] == b"\xff\xd8\xff"})
        return fatte

    def fai(self, nome: str, prova) -> None:
        r: dict = {"prova": nome}
        note: list[str] = []
        try:
            prova(r, note)
        except Exception as e:  # noqa: BLE001  (qui interessa qualunque errore: il passo successivo si prova lo stesso)
            r["errore"] = f"{type(e).__name__}: {str(e).splitlines()[0][:300]}"
            try:
                r["schermata"] = self.scatta("errore-" + re.sub(r"\W+", "-", nome)[:30])
            except Exception:  # noqa: BLE001
                pass
        self.esiti.append(base_prova.chiudi(r, note))

    # --- i passi
    def carosello(self, r: dict, note: list[str]) -> None:
        self.page.goto(f"{self.base}/divulgazione/presente", wait_until="networkidle")
        self.page.click('#p-tipo [data-tipo="carosello"]')
        self.page.fill("#p-argomento", "Perché il rinforzo negativo non è una punizione")
        self.page.fill("#p-note", "L'esempio della cintura di sicurezza.")
        self.page.select_option("#p-rubrica", "mito")
        self.page.click('#p-colore [data-colore="pesca"]')
        r["schermate"] = [self.scatta("1-che-cosa-e-da-dove")]
        inizio = time.monotonic()
        self.page.click("#p-crea")
        self.page.wait_for_url(re.compile(r"/divulgazione/presente/foto/bozze/[0-9a-f]{8}"), timeout=90000)
        self.page.wait_for_selector(".f-voce", timeout=30000)
        self.sid, self.pid = self.page.evaluate("() => [window.DIVULGA.sid, window.DIVULGA.post.id]")
        r.update(secondi_per_i_testi=round(time.monotonic() - inizio, 1), foto_da_fare=self.page.locator(".f-voce").count(),
                 slide=self.page.locator("#f-striscia button").count(), titolo=self.testo("#f-titolo")[:80] if self.page.locator("#f-titolo").count() else "",
                 claude_dice=self.testo("#f-risposta")[:160], stato=self.testo("#f-stato"))
        if r["foto_da_fare"] < 1:
            note.append("la scaletta delle foto è vuota")
        if r["slide"] < 3:
            note.append("il carosello non ha le sue slide")
        r["schermate"].append(self.scatta("2-la-scaletta"))

    def foto_fatte(self, r: dict, note: list[str]) -> None:
        file = list(self.foto)
        heic = in_heic(file[1])
        r["una_in_heic"] = bool(heic)
        if heic:
            file[1] = heic
        inizio = time.monotonic()
        self.page.set_input_files("#f-carica", [str(f) for f in file])
        self.page.wait_for_function("""() => document.querySelectorAll(".f-foto").length === 3""", timeout=120000)
        self.page.wait_for_function("""() => document.querySelectorAll(".f-foto.usata").length === 2""", timeout=15000)
        self.aspetta_foto()
        s = self.stato()
        r.update(secondi_per_tre_foto=round(time.monotonic() - inizio, 1),
                 rullino=[f"{x['nome']} {x['w']}×{x['h']}" for x in s["rullino"]], posti=sorted(s["post"]["foto"]["posti"]),
                 in_copertina=self.page.evaluate(CON_FOTO, "copertina"), tela=self.page.evaluate(base_prova.TELA, "#f-tela"))
        if "copertina" not in r["posti"] or len(r["posti"]) != 2:
            note.append("le foto non sono andate da sole ai posti della scaletta")
        if not r["in_copertina"]:
            note.append("la foto non è disegnata nella copertina")
        if heic and not any(x["nome"].lower().endswith(".heic") for x in s["rullino"]):
            note.append("la foto in HEIC non è entrata")
        r["schermata"] = self.scatta("3-le-foto-in-pagina")

    def inquadratura(self, r: dict, note: list[str]) -> None:
        prima = self.stato()["post"]["foto"]["posti"]["copertina"]
        t = self.page.locator("#f-tela").bounding_box()
        self.page.mouse.move(t["x"] + t["width"] / 2, t["y"] + t["height"] / 2)
        self.page.mouse.down()
        self.page.mouse.move(t["x"] + t["width"] / 2 + 10, t["y"] + t["height"] / 2 + 60, steps=6)
        self.page.mouse.up()
        self.page.evaluate(base_prova.MUOVI, ["#f-zoom", 1.3])
        self.aspetta_salvato()
        dopo = self.stato()["post"]["foto"]["posti"]["copertina"]
        r["copertina"] = {"prima": {k: prima[k] for k in ("x", "y", "zoom")}, "dopo": {k: dopo[k] for k in ("x", "y", "zoom")}}
        if prima["y"] == dopo["y"]:
            note.append("trascinando sull'anteprima la foto non si sposta")
        if dopo["zoom"] != 1.3:
            note.append("l'ingrandimento non resta")
        # una scheda con la foto: nel riquadro, poi piena con il testo in alto
        scheda = next(k for k in self.stato()["post"]["foto"]["posti"] if k != "copertina")
        numero = self.page.evaluate("""id => 2 + window.DIVULGA.post.slide.findIndex(s => s.id === id)""", scheda)
        self.page.click(f"#f-striscia button:nth-child({numero})")
        self.aspetta_foto()
        r["schermate"] = [self.scatta("4a-scheda-nel-riquadro", ".f-grande")]
        self.page.click('[data-scelta="posa"] [data-v="piena"]')
        self.page.click('[data-scelta="cartellino"] [data-v="alto"]')
        self.aspetta_salvato()
        posto = self.stato()["post"]["foto"]["posti"][scheda]
        r["scheda"] = {"posa": posto["posa"], "testo": posto["cartellino"]}
        if (posto["posa"], posto["cartellino"]) != ("piena", "alto"):
            note.append("l'impaginazione scelta non resta")
        r["schermate"].append(self.scatta("4b-scheda-piena", ".f-grande"))
        self.page.click('[data-scelta="posa"] [data-v="riquadro"]')
        # la foto orizzontale, messa a mano dal rullino in un'altra scheda
        libera = self.page.evaluate("""() => 2 + window.DIVULGA.post.slide.findIndex(s => !(s.id in window.DIVULGA.post.foto.posti))""")
        self.page.click(f"#f-striscia button:nth-child({libera})")
        self.page.click(".f-foto:not(.usata) .f-metti")
        self.page.wait_for_function("""() => document.querySelectorAll(".f-voce").length === 3""", timeout=15000)
        self.aspetta_foto()
        self.aspetta_salvato()
        r["posti"] = len(self.stato()["post"]["foto"]["posti"])
        if r["posti"] != 3:
            note.append("la foto messa a mano dal rullino non resta")
        r["schermate"].append(self.scatta("4c-foto-orizzontale-nel-riquadro", ".f-grande"))

    def resa(self, r: dict, note: list[str]) -> None:
        self.page.click("#f-striscia button:nth-child(1)")
        self.aspetta_foto()
        impronte, r["schermate"] = {}, []
        for nome in RESE:
            self.page.click(f'#f-rese [data-resa="{nome}"]')
            self.page.wait_for_timeout(300)
            self.aspetta_foto()
            impronte[nome] = self.page.evaluate(base_prova.TELA, "#f-tela")["impronta"]
            r["schermate"].append(self.scatta(f"5-resa-{nome}", ".f-grande"))
        r["rese_diverse"] = len(set(impronte.values()))
        if r["rese_diverse"] != len(RESE):
            note.append("due rese danno la stessa immagine")
        self.page.evaluate(base_prova.MUOVI, ["#f-forza", .85])
        self.aspetta_salvato()
        f = self.stato()["post"]["foto"]
        r["salvata"] = {k: f[k] for k in ("resa", "forza", "ev", "calore")}
        if (f["resa"], f["forza"]) != ("carta", .85):
            note.append("la resa scelta non resta")

    def pronto(self, r: dict, note: list[str]) -> None:
        r["immagini"] = self.immagini("carosello")
        if len(r["immagini"]) != self.page.locator("#f-striscia button").count() or not all(x["jpeg"] for x in r["immagini"]):
            note.append("le immagini pronte non sono una per slide, in JPEG")
        self.page.click("#f-immagini")
        self.page.wait_for_selector(".d-esporta-miniature img", timeout=60000)
        r["miniature"] = self.page.locator(".d-esporta-miniature img").count()
        r["tasti"] = [" ".join(t.split()) for t in self.page.locator(".d-esporta-tasti button").all_text_contents()]
        self.page.click('.d-esporta [data-e="chiudi"]')
        self.page.click("#f-approva")
        self.page.wait_for_function("""() => document.querySelector("#f-stato").textContent === "Approvato" """, timeout=15000)
        r["stato"] = self.stato()["stato"]
        if r["stato"] != "approvato":
            note.append("l'approvazione non resta")
        r["schermata"] = self.scatta("6-pronto")

    def banco_e_bozze(self, r: dict, note: list[str]) -> None:
        with self.page.expect_navigation(wait_until="networkidle"):
            self.page.click("#f-banco")
        self.page.wait_for_timeout(1500)
        r["banco"] = self.page.url.replace(self.base, "")
        r["foto_nel_banco"] = self.page.evaluate(CON_FOTO, "copertina")
        r["tasto_le_tue_foto"] = self.page.locator('a[href*="/divulgazione/presente/foto/"]').count() > 0
        if not r["foto_nel_banco"]:
            note.append("nel Banco la copertina non ha la foto")
        if not r["tasto_le_tue_foto"]:
            note.append("nel Banco manca il tasto «Le tue foto»")
        r["schermate"] = [self.scatta("7-il-banco")]
        self.page.goto(f"{self.base}/divulgazione/bozze", wait_until="networkidle")
        self.page.wait_for_timeout(1500)
        r["schermate"].append(self.scatta("8-le-bozze"))
        self.page.goto(f"{self.base}/divulgazione/presente", wait_until="networkidle")
        r["in_lavorazione"] = [" ".join(t.split())[:90] for t in self.page.locator("#p-elenco .p-voce").all_text_contents()][:4]
        if not any("Carosello" in x for x in r["in_lavorazione"]):
            note.append("il carosello non è tra i contenuti in lavorazione di «Con te presente»")

    def storia(self, r: dict, note: list[str]) -> None:
        """La storia «Nuovo post» disegna la copertina del carosello. Se la foto arriva tardi la storia non deve uscire senza:
        né nella pagina, né nei file esportati, né in quella che «Manda a Metricool» prende dalla pagina (che finirebbe su Instagram)."""
        pagina = self.page.context.browser.new_page(viewport={"width": 1440, "height": 900})       # una pagina a sé: il ritardo vale solo qui
        errori: list[str] = []
        pagina.on("pageerror", lambda e: errori.append(str(e)[:200]))
        pagina.add_init_script(FOTO_TARDI % 6000)
        try:
            pagina.goto(f"{self.base}/divulgazione/post/{self.sid}/{self.pid}/reel#storie", wait_until="domcontentloaded")
            pagina.wait_for_selector("#v-st-nuove button", timeout=30000)
            pagina.locator("#v-st-nuove button", has_text="Nuovo post").click()
            pagina.wait_for_selector(".v-st-canvas", timeout=15000)
            r["per_metricool"] = pagina.evaluate(STORIA_PER_METRICOOL)
            pagina.reload(wait_until="domcontentloaded")
            pagina.wait_for_selector("#v-st-esporta:not([disabled])", timeout=30000)
            r["esportata"] = pagina.evaluate(STORIA_ESPORTATA)
            pagina.screenshot(path=str(self.scatti / "8b-la-storia-con-la-foto.png"))
            r["schermata"] = "8b-la-storia-con-la-foto.png"
        finally:
            pagina.close()
        m, e = r["per_metricool"], r["esportata"]
        if not m["foto_chieste"]:
            note.append("la pagina delle storie non ha chiesto la foto della copertina")
        if m["foto_gia_arrivata"] or e["foto_gia_arrivata"]:
            note.append("la prova è arrivata dopo la foto: così non dice niente, va rifatta")
        if m["colori_dopo"] <= m["colori_prima"]:
            note.append("nella pagina la storia non si ridisegna quando la foto della copertina arriva")
        for cosa, v in (("la storia che va a Metricool", m), ("la storia esportata", e)):
            if abs(v["subito"] - v["dopo"]) > 0.01 * v["dopo"]:
                note.append(f"{cosa} esce senza la foto della copertina, se la foto arriva tardi")
        if errori:
            note.append("errori nella pagina delle storie: " + "; ".join(errori[:3]))

    def singolo(self, r: dict, note: list[str]) -> None:
        self.page.goto(f"{self.base}/divulgazione/presente", wait_until="networkidle")
        self.page.click('#p-tipo [data-tipo="singolo"]')
        self.page.fill("#p-argomento", "Negativo vuol dire tolto")
        self.page.click("#p-crea")
        self.page.wait_for_url(re.compile(r"/divulgazione/presente/foto/bozze/[0-9a-f]{8}"), timeout=90000)
        self.page.wait_for_selector(".f-voce", timeout=30000)
        r["foto_da_fare"] = self.page.locator(".f-voce").count()
        self.page.set_input_files("#f-carica", [str(self.foto[0])])
        self.page.wait_for_function("""() => document.querySelectorAll(".f-foto.usata").length === 1""", timeout=120000)
        self.aspetta_foto()
        self.page.fill("#f-gancio", "Tolto, non cattivo: che cosa vuol dire «negativo»")
        self.aspetta_salvato()
        self.page.wait_for_timeout(500)
        s = self.stato()
        r.update(titolo=s["post"]["gancio"], didascalia=(s["post"].get("didascalia") or "")[:120], immagini=self.immagini("singolo"),
                 slide_nella_striscia=self.page.locator("#f-striscia button").count())
        if s["post"]["gancio"] != "Tolto, non cattivo: che cosa vuol dire «negativo»":
            note.append("il titolo corretto a mano non resta")
        if len(r["immagini"]) != 1:
            note.append("il post singolo non dà una sola immagine")
        if not s["post"].get("didascalia"):
            note.append("il post singolo non ha la didascalia, che è il suo contenuto")
        r["schermata"] = self.scatta("9-il-post-singolo")

    def misure(self, r: dict, note: list[str]) -> None:
        r["schermate"] = []
        for nome, (larghezza, altezza) in base_prova.MISURE.items():
            self.page.set_viewport_size({"width": larghezza, "height": altezza})
            self.page.wait_for_timeout(600)
            vista = self.page.evaluate("""() => { const t = document.querySelector("#f-tela").getBoundingClientRect();
                return {pagina: document.documentElement.scrollWidth, finestra: window.innerWidth,
                        tela: Math.round(t.width) + "×" + Math.round(t.height)}; }""")
            r[nome] = vista
            if vista["pagina"] > vista["finestra"] + 1:
                note.append(f"a {larghezza}×{altezza} la pagina esce di lato ({vista['pagina']} punti su {vista['finestra']})")
            r["schermate"].append(self.scatta(f"10-{nome}"))


def main() -> int:
    def opzione(nome: str, altrimenti: str = "") -> str:
        return sys.argv[sys.argv.index(nome) + 1] if nome in sys.argv else altrimenti

    motore = opzione("--motore", "webkit")
    scatti = Path(opzione("--scatti") or tempfile.mkdtemp(prefix="postilla-presente-foto-")).expanduser()
    scatti.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Manca Playwright: lancia la prova con `uv run --with playwright python tests/dal_vivo_presenza_foto.py`.")
        return 2
    import foto_di_prova

    with tempfile.TemporaryDirectory() as tmp:
        radice = Path(tmp).resolve()
        base_prova.prepara(radice, "accurata")
        inizio = time.monotonic()
        foto = foto_di_prova.crea(radice / "foto-di-prova")
        print(f"Foto di prova: {len(foto)} (figure disegnate), fatte in {time.monotonic() - inizio:.0f} s.", flush=True)
        porta = base_prova.porta_libera()
        base = f"http://127.0.0.1:{porta}"
        processo, registro = base_prova.avvia(radice, porta, scatti)
        try:
            if not base_prova.aspetta_server(base, processo):
                print("La seconda Postilla non parte:\n" + base_prova.coda(registro))
                return 1
            errori: list[str] = []
            with sync_playwright() as pw:
                eseguibile = opzione("--eseguibile")
                browser = getattr(pw, motore).launch(**({"executable_path": eseguibile} if eseguibile else {}))
                page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
                page.on("pageerror", lambda e: errori.append(f"errore nella pagina: {str(e)[:300]}"))
                page.on("console", lambda m: errori.append(f"console: {m.text[:300]}") if m.type == "error" else None)
                page.on("dialog", lambda d: d.accept())
                print(f"Browser: {motore} {browser.version}; schermate e immagini in {scatti}", flush=True)
                prove = Prove(page, base, scatti, foto)
                for nome, passo in (("Un carosello da zero: la scaletta delle foto", prove.carosello), ("Le foto fatte", prove.foto_fatte),
                                    ("Inquadratura e impaginazione", prove.inquadratura), ("La resa", prove.resa),
                                    ("Le immagini pronte e l'approvazione", prove.pronto), ("Il Banco e le Bozze", prove.banco_e_bozze),
                                    ("La storia «Nuovo post» con la foto che arriva tardi", prove.storia),
                                    ("Il post singolo", prove.singolo), ("La pagina su Mac e iPad", prove.misure)):
                    prove.fai(nome, passo)
                browser.close()
            print("\nErrori comparsi nella pagina: " + (json.dumps(errori, ensure_ascii=False, indent=1) if errori else "nessuno"))
            riuscite = sum(1 for e in prove.esiti if e["esito"] == "ok")
            if riuscite != len(prove.esiti):
                print(f"\nLe ultime righe scritte dalla seconda Postilla (tutte in {registro}):\n{base_prova.coda(registro)}")
            print(f"\n{riuscite} passi su {len(prove.esiti)} senza note." + ("" if riuscite == len(prove.esiti) else " Gli altri: "
                  + "; ".join(f"{e['prova']} ({e['esito']})" for e in prove.esiti if e["esito"] != "ok")))
            return 0 if riuscite == len(prove.esiti) and not errori else 1
        finally:
            base_prova.ferma(processo)


if __name__ == "__main__":
    raise SystemExit(main())
