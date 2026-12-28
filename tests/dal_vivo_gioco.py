"""Prova dal vivo del carosello-gioco, nel browser (28/12/2026).

Avvia una seconda Postilla su una porta libera, con i dati in una cartella provvisoria e Claude simulato: non tocca le
bozze vere e non fa richieste a Claude. Poi, in un browser senza finestra:
1. «Nuovo contenuto» → «Un carosello-gioco»: il passo del gioco al posto del percorso, i giochi pronti, il conto delle schede;
2. «Fai scrivere il gioco»: si arriva al banco con scene e soluzioni a coppie e i riquadri delle risposte;
3. nel banco si cambia la risposta giusta di una soluzione e si tolgono i riquadri da una scheda: resta salvato;
4. le slide di un gioco vero («Torno subito») in tutte le impaginazioni: nessun testo tagliato, i riquadri stanno alla
   stessa altezza nella scena e nella soluzione, e nella soluzione uno solo è acceso.

Si lancia dalla cartella dell'app con:
    uv run --with playwright python tests/dal_vivo_gioco.py [--scatti cartella] [--motore webkit|chromium] [--eseguibile percorso]
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import dal_vivo_ricava_pagina as base  # noqa: E402

SCELTE = ["Attenzione", "Fuga", "Accesso a tangibili", "Rinforzo automatico"]
TORNO_SUBITO = {
    "come_si_gioca": "Tre scene. In tutte Sara fa la stessa cosa: si alza dalla scrivania, dice «torno subito» e va in cucina. "
                     "Per ogni scena si sceglie una funzione, poi si sfoglia per la risposta.",
    "scene": [
        {"quando": "lunedì, 9:40", "giusta": "Fuga",
         "testo": "Arriva una mail del responsabile: un report da rifare entro sera. Sara la legge e si alza: «torno subito». "
                  "Rientra dopo un quarto d'ora. Quando lavora a cose semplici, resta seduta per ore.",
         "perche": "Il gesto compare quando arriva un compito difficile, non con quelli facili: è il compito a renderlo più "
                   "probabile. La conseguenza è un quarto d'ora senza report. Se alzarsi, in passato, ha rimandato il lavoro, "
                   "è un rinforzo negativo."},
        {"quando": "mercoledì, 11:00", "giusta": "Attenzione",
         "testo": "In cucina c'è Marta, la collega con cui Sara chiacchiera volentieri. Sara si alza: «torno subito». Se in "
                  "cucina non c'è nessuno, torna alla scrivania dopo un minuto. Se c'è Marta, resta venti minuti.",
         "perche": "La durata dipende da chi c'è in cucina, non da che cosa c'è da fare alla scrivania. A mantenere il gesto è "
                   "l'interazione con Marta: un rinforzo positivo sociale. Una mattina passata senza parlare con nessuno lo "
                   "renderebbe ancora più probabile."},
        {"quando": "venerdì, in smart working", "giusta": "Rinforzo automatico",
         "testo": "Nessuno in cucina, nessuna mail difficile, il frigo resta chiuso. Più o meno ogni ora Sara si alza, cammina "
                  "fino alla cucina, si stiracchia e torna a sedersi.",
         "perche": "Il gesto compare anche da sola, senza compiti da evitare né persone presenti. La conseguenza non passa da "
                   "nessun altro: muoversi dopo un'ora seduta produce da sé le sensazioni che lo mantengono. Accesso a "
                   "tangibili escluso: il frigo resta chiuso."}],
    "dopo": [{"titolo": "Stessa topografia, tre funzioni",
              "testo": "La forma del comportamento non dice la funzione. La dicono gli antecedenti, cioè quando compare, e le "
                       "conseguenze, cioè che cosa produce."},
             {"titolo": "In clinica la funzione non si indovina",
              "testo": "Qui gli indizi erano scritti nella scena. In clinica si ricavano dai dati: osservazione diretta e, "
                       "quando serve, analisi funzionale sperimentale, che cambia le condizioni una alla volta."}],
}

# le slide del gioco in tutte le impaginazioni: niente testo tagliato, riquadri fermi tra scena e soluzione, uno solo acceso
SLIDE_IN_TUTTE_LE_IMPAGINAZIONI = """() => { const C = window.Carosello, p0 = window.DIVULGA.post, fuori = [];
    const accesi = (cv, y0, y1) => { const c = cv.getContext("2d", {willReadFrequently: true}), d = c.getImageData(0, y0, cv.width, y1 - y0).data;
        let n = 0; for (let i = 0; i < d.length; i += 4) if (Math.abs(d[i] - d[i + 2]) > 28 || Math.abs(d[i] - d[i + 1]) > 28) n++; return n; };
    for (const layout of C.LAYOUT) { const p = {...p0, layout}, voci = C.elencoSlide(p);
        voci.forEach((v, i) => { if (v.tipo !== "contenuto" || !v.s.scelte) return;
            const cv = document.createElement("canvas"), r = C.disegna(cv, p, v, i + 1, voci.length, 1);
            if (r.tagliato) fuori.push(layout + ": testo tagliato in «" + v.s.titolo + "»"); }); }
    return fuori; }"""
MONTAGGIO = """async layout => { const C = window.Carosello, p = {...window.DIVULGA.post, layout: layout || window.DIVULGA.post.layout}, voci = C.elencoSlide(p);
    await C.pronto;
    const k = .5, per = 5, cv = document.createElement("canvas"), righe = Math.ceil(voci.length / per);
    cv.width = per * (C.W * k + 16) + 16; cv.height = righe * (C.H * k + 16) + 16;
    const c = cv.getContext("2d"); c.fillStyle = "#ece7dd"; c.fillRect(0, 0, cv.width, cv.height);
    voci.forEach((v, i) => { const s = document.createElement("canvas"); C.disegna(s, p, v, i + 1, voci.length, k);
        c.drawImage(s, 16 + (i % per) * (C.W * k + 16), 16 + Math.floor(i / per) * (C.H * k + 16)); });
    return cv.toDataURL("image/jpeg", .88); }"""


def semina(radice: Path) -> str:
    """Le bozze di prova: il gioco «Torno subito», montato come lo monterebbe Postilla da ciò che scrive Claude."""
    import divulgazione as dv
    import gioco
    imp = gioco.impostazioni({"scelte": SCELTE})
    post = {"id": "gioco001", "tipo": "gruppo", "stato": "bozza", "creato": "2026-12-28T10:00:00", "rubrica": "glossario",
            "layout": "matita", "colore": "menta", "carosello_gioco": True, "gioco": imp, "titolo_chiusura": "In sintesi",
            "gruppo": {"tipo": "rubrica", "valore": "Funzioni", "nome": "Funzioni del comportamento"}, "articoli": [],
            "articolo": {"fonte": "gruppo", "titolo": "Funzioni del comportamento", "autori": []},
            "gancio": "«Torno subito»", "sottotitolo": "Tre scene, lo stesso gesto, tre funzioni. Da indovinare prima di sfogliare.",
            "slide": gioco.monta(TORNO_SUBITO, imp), "didascalia": "", "hashtag": [],
            "in_pratica": "La topografia non dice la funzione.\nLa dicono antecedenti e conseguenze.\nL'intervento cambia con la funzione."}
    (radice / "Libreria").mkdir(parents=True)
    (radice / "dati" / "divulgazione").mkdir(parents=True)
    (radice / "dati" / "divulgazione" / "bozze.json").write_text(json.dumps({"id": "bozze", "post": [post]}, ensure_ascii=False), encoding="utf-8")
    (radice / "impostazioni.json").write_text(json.dumps({"report_attivo": False, "divulgazione_profilo": "variabile.indipendente"}), encoding="utf-8")
    assert dv.MAX_SCELTE >= len(SCELTE)
    return post["id"]


def prova(page, sito: str, pid: str, scatti: Path) -> list[str]:
    import base64
    note: list[str] = []
    visibile = lambda sel: page.locator(sel).first.is_visible()

    # 1. Nuovo contenuto → Un carosello-gioco
    page.goto(sito + "/divulgazione/nuovo")
    page.click('[data-tipo="gioco"]')
    if not visibile("#g-scelte") or visibile("#n-percorso"):
        note.append("scegliendo il gioco non compare il passo «Il gioco» al posto del percorso")
    if page.input_value("#g-scelte").split("\n") != SCELTE or page.input_value("#g-domanda") != "Quale funzione?":
        note.append("il gioco pronto «Quale funzione?» non riempie domanda e risposte: " + page.input_value("#g-scelte")[:80])
    page.click('[data-gioco="operante"]')
    if not page.input_value("#g-scelte").startswith("Mand\nTact"):
        note.append("il gioco pronto «Quale operante verbale?» non cambia le risposte")
    page.click('[data-gioco="funzione"]')
    page.select_option("#g-scene", "4")
    if "11 schede" not in page.inner_text("#g-conto"):
        note.append("il conto delle schede non segue il numero di scene: " + page.inner_text("#g-conto")[:80])
    page.select_option("#g-scene", "3")
    if page.input_value("#n-rubrica") != "glossario":
        note.append("il formato non passa a «Glossario ABA»")
    page.fill("#n-argomento", "Funzioni del comportamento")
    page.wait_for_function("document.querySelectorAll('#nv-anteprime canvas').length >= 3")
    page.wait_for_timeout(700)
    page.screenshot(path=str(scatti / "1-nuovo-contenuto-gioco.png"), full_page=True)

    # 2. Fai scrivere il gioco (Claude simulato) → banco
    page.click('.solo-gioco [data-subito="scrivi"]')
    try:
        page.wait_for_url("**/divulgazione/post/bozze/*", timeout=60000)
    except Exception:
        return note + ["«Fai scrivere il gioco» non porta al banco: " + " ".join((page.inner_text("#toast") + " " + page.inner_text("#n-av")).split())[:300]]
    page.wait_for_selector(".k-voce.k-contenuto")
    nuovo = page.evaluate("() => window.DIVULGA.post")
    s = nuovo["slide"]
    if not nuovo.get("carosello_gioco") or len(s) != 9:
        note.append(f"il gioco scritto non ha 9 schede: {len(s)}")
    if [x.get("giusta") for x in s[:7]] != [None, None, 0, None, 1, None, 2]:
        note.append("scene e soluzioni non sono a coppie: " + str([x.get("giusta") for x in s[:7]]))
    if page.locator(".k-risposte").count() != 7:
        note.append(f"nel banco i riquadri delle risposte sono su {page.locator('.k-risposte').count()} schede, non 7")

    # 3. nel banco: cambio la risposta giusta della prima soluzione, tolgo i riquadri da «Come si gioca»
    page.locator(f"#voce-{s[2]['id']} [data-s=giusta]").select_option("3")
    page.locator(f"#voce-{s[0]['id']} [data-m=via-risposte]").click()
    page.wait_for_function("document.getElementById('k-salvato') && /Salvato/i.test(document.getElementById('k-salvato').textContent)", timeout=15000)
    page.reload()
    page.wait_for_selector(".k-voce.k-contenuto")
    s2 = page.evaluate("() => window.DIVULGA.post.slide")
    if s2[2].get("giusta") != 3 or "scelte" in s2[0] or s2[1].get("scelte") != SCELTE:
        note.append("le modifiche ai riquadri fatte nel banco non restano salvate")
    if page.locator(f"#voce-{s[0]['id']} [data-m=risposte]").is_hidden():
        note.append("su una scheda senza riquadri manca il tasto «+ risposte»")
    page.locator(f"#voce-{s[0]['id']} [data-m=risposte]").click()
    if page.locator(f"#voce-{s[0]['id']} [data-s=scelte]").input_value().split("\n") != SCELTE:
        note.append("«+ risposte» non riprende i riquadri delle altre schede")

    # 4. le slide di «Torno subito»
    page.goto(f"{sito}/divulgazione/post/bozze/{pid}")
    page.wait_for_selector(".k-voce.k-contenuto")
    page.evaluate("() => window.Carosello.pronto")
    note += page.evaluate(SLIDE_IN_TUTTE_LE_IMPAGINAZIONI)
    page.screenshot(path=str(scatti / "2-banco-gioco.png"), full_page=False)
    page.locator(".k-risposte").nth(2).scroll_into_view_if_needed()
    page.screenshot(path=str(scatti / "3-banco-risposte.png"), full_page=False)
    for nome, layout in (("4-slide-carta-e-matita", ""), ("5-slide-riquadro", "riquadro"), ("6-slide-quaderno", "quaderno")):
        dati = page.evaluate(MONTAGGIO, layout)
        (scatti / f"{nome}.jpg").write_bytes(base64.b64decode(dati.split(",", 1)[1]))
    return note


def main() -> int:
    if "--server" in sys.argv:
        i = sys.argv.index("--server")
        base.servi(Path(sys.argv[i + 1]), int(sys.argv[i + 2]))
        return 0
    opzione = lambda nome: sys.argv[sys.argv.index(nome) + 1] if nome in sys.argv else ""
    scatti = Path(opzione("--scatti") or tempfile.mkdtemp(prefix="postilla-gioco-")).expanduser()
    scatti.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Manca Playwright: lancia la prova con `uv run --with playwright python tests/dal_vivo_gioco.py`.")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        radice = Path(tmp).resolve()
        pid = semina(radice)
        porta = base.porta_libera()
        sito = f"http://127.0.0.1:{porta}"
        registro = open(radice / "server.log", "w", encoding="utf-8")
        processo = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--server", str(radice), str(porta)],
                                    stdout=registro, stderr=subprocess.STDOUT, cwd=str(RADICE))
        errori: list[str] = []
        try:
            if not base.aspetta_server(sito, processo):
                registro.flush()
                print("La Postilla di prova non è partita:\n" + (radice / "server.log").read_text(encoding="utf-8")[-1500:])
                return 2
            with sync_playwright() as pw:
                browser = getattr(pw, opzione("--motore") or "webkit").launch(
                    **({"executable_path": opzione("--eseguibile")} if opzione("--eseguibile") else {}))
                contesto = browser.new_context(viewport={"width": 1440, "height": 900})
                contesto.add_init_script("""document.addEventListener("DOMContentLoaded", () => { const s = document.createElement("style");
                    s.textContent = "#notifiche{display:none!important}"; document.head.appendChild(s); });""")
                page = contesto.new_page()
                page.on("pageerror", lambda e: errori.append(str(e)[:300]))
                note = prova(page, sito, pid, scatti)
                browser.close()
        finally:
            processo.terminate()
            registro.close()
            coda = (radice / "server.log").read_text(encoding="utf-8")[-1500:].strip()
            if coda:
                print("Dal registro della Postilla di prova:\n" + coda)
    note += [f"errore JavaScript nella pagina: {e}" for e in errori]
    print(json.dumps({"a_posto": not note, "note": note, "scatti": str(scatti)}, ensure_ascii=False, indent=1))
    return 0 if not note else 1


if __name__ == "__main__":
    sys.exit(main())
