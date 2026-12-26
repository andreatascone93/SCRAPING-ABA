"""Prova dal vivo di «Ricava reel» e «Ricava storie»: Claude vero e l'ffmpeg di questo computer, su una COPIA delle
bozze (i post veri non vengono toccati) e con una cartella Divulgazione provvisoria (niente finisce accanto alle slide).

    uv run python tests/dal_vivo_ricava.py [id del post] [--senza-claude] [--solo-storie] [--bozze /percorso/di/un/bozze.json]

1. il video: quale ffmpeg e quale codificatore usa l'app qui; monta dieci secondi di fotogrammi di prova 1080×1920
   passando dalle stesse funzioni che usa la pagina, poi legge dal file che cosa è uscito e quanto ci ha messo
   (i fotogrammi di prova si comprimono peggio di quelli veri: tempo e peso sono un tetto);
2. il copione del reel chiesto a Claude: secondi, scene, caratteri; la risposta deve leggersi come copione e
   «Usa questo copione» deve metterla sul post;
3. le storie chieste a Claude: quante e di che tipo; «Tienile tutte» deve metterle sul post. Se il post ha una
   vignetta in copertina tra le storie ci deve essere quella che la mette in grande, con la sua riga sotto.

Non è una prova automatica (il nome non comincia per `test`): costa due richieste del piano Claude, nessuna con
`--senza-claude`, una sola con `--solo-storie` (salta il video e il copione). Con `--bozze` si può dare anche il
file di una settimana (`2026-W52.json`), per provare su un post che è già in calendario.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import impostazioni  # noqa: E402
import ricava  # noqa: E402
import schede  # noqa: E402

SID = "bozze"
SECONDI, DIVERSI = 10, 100          # il video di prova: dieci secondi, cento fotogrammi diversi
# Le parole con cui un testo si rivolge a chi legge: nei contenuti di Andrea non ci devono essere
RIVOLTO = re.compile(r"\b(tu|ti|te|tuo|tua|tuoi|tue|voi|vi|vostr[oaie]|segui|salva|scorri|commenta|guarda|scopri|"
                     r"prova a|pensa a|immagina)\b", re.I)


def post(pid: str) -> dict:
    return dv._trova(bozze.bozze(), pid)


def scrivi(r: dict) -> dict:
    print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)
    return r


def chiudi(r: dict, note: list[str]) -> dict:
    r.update({"esito": "errore" if r.get("errore") else "da guardare" if note else "ok", "note": note})
    return scrivi(r)


def testi(cosa) -> list[str]:
    """Tutte le scritte di una scena o di una storia, per rileggerle."""
    if isinstance(cosa, str):
        return [cosa] if cosa else []
    if isinstance(cosa, list):
        return [t for x in cosa for t in testi(x)]
    if isinstance(cosa, dict):
        return [t for k, v in cosa.items() if k not in ("id", "tipo", "formato", "lato", "simbolo", "segno", "grafico", "colore")
                for t in testi(v)]
    return []


def rivolte(pezzi: list[dict]) -> list[str]:
    trovate = sorted({m.group(0).lower() for t in testi(pezzi) for m in RIVOLTO.finditer(t)})
    return [f"da rileggere, forse si rivolge a chi legge: {', '.join(trovate)}"] if trovate else []


# --------------------------------------------------------------------------- #
# 1. Il video
# --------------------------------------------------------------------------- #

def prova_video(pid: str, lavoro: Path) -> dict:
    r: dict = {"prova": "video montato da ffmpeg"}
    f = ricava.ffmpeg()
    if not f:
        return chiudi({**r, "errore": "ffmpeg non c'è: la pagina non offrirebbe l'esportazione"}, [])
    versione = subprocess.run([f["exe"], "-version"], capture_output=True, text=True, timeout=30).stdout.splitlines()
    r.update(ffmpeg=(versione[0] if versione else "?")[:70], programma=f["exe"], codificatore=f["video"])
    cartella = lavoro / "fotogrammi"
    cartella.mkdir()
    fatti = subprocess.run([f["exe"], "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=10",
                            "-frames:v", str(DIVERSI), "-q:v", "3", str(cartella / "%04d.jpg")],
                           capture_output=True, text=True, timeout=180)
    immagini = [x.read_bytes() for x in sorted(cartella.glob("*.jpg"))]
    if fatti.returncode or len(immagini) != DIVERSI:
        return chiudi({**r, "errore": "ffmpeg non ha fatto i fotogrammi di prova", "dettaglio": fatti.stderr[-600:]}, [])
    if not (post(pid).get("reel") or {}).get("scene"):          # per esportare serve un copione: lo scheletro dal post
        ricava.salva_reel(SID, pid, ricava.scheletro_reel(post(pid)))
    ognuno = SECONDI * ricava.FPS // DIVERSI
    inizio = time.monotonic()
    try:
        eid = ricava.inizia_video(SID, pid)["id"]
        for i in range(0, DIVERSI, 25):                        # a lotti, come li manda la pagina
            lotto = immagini[i:i + 25]
            ricava.aggiungi_fotogrammi(eid, lotto, [ognuno] * len(lotto))
        ricava.monta_video(eid, immagini[0])
    except Exception as e:  # noqa: BLE001  (qui interessa qualunque errore, con il suo dettaglio)
        return chiudi({**r, "errore": f"{type(e).__name__}: {e}", "dettaglio": str(getattr(e, "dettaglio", ""))[:800],
                       "secondi": round(time.monotonic() - inizio, 1)}, [])
    r["secondi_per_montare"] = round(time.monotonic() - inizio, 1)
    file = ricava.file_video(post(pid))
    if not file:
        return chiudi({**r, "errore": "il video non è dove il post dice di averlo salvato"}, [])
    letto = subprocess.run([f["exe"], "-hide_banner", "-i", str(file)], capture_output=True, text=True, timeout=60).stderr
    righe = [x.strip() for x in letto.splitlines() if re.search(r"Duration:|Stream #", x)]
    r.update(peso_kb=round(file.stat().st_size / 1024), nel_file=righe, accanto=sorted(x.name for x in file.parent.iterdir()),
             sul_post=post(pid).get("reel_video"))
    video = next((x for x in righe if "Video:" in x), "")
    note = [cosa for pezzo, cosa in (("h264", "il video non è H.264"), ("1080x1920", "non è 1080×1920"),
                                     ("yuv420p(tv, bt709", "i colori non sono dichiarati (tv, bt709)"),
                                     ("30 fps", "non è a 30 fotogrammi al secondo")) if pezzo not in video]
    if not any("Audio: aac" in x for x in righe):
        note.append("manca la traccia audio AAC")
    durata = re.search(r"Duration: (\d+):(\d+):([\d.]+)", letto)
    secondi = int(durata.group(1)) * 3600 + int(durata.group(2)) * 60 + float(durata.group(3)) if durata else 0
    if abs(secondi - SECONDI) > 0.15:
        note.append(f"dura {secondi} secondi invece di {SECONDI}")
    note += [f"manca {nome}" for nome in ("reel-copertina.jpg", "reel-didascalia.txt") if not (file.parent / nome).exists()]
    return chiudi(r, note)


# --------------------------------------------------------------------------- #
# 2 e 3. Claude
# --------------------------------------------------------------------------- #

def chiedi(funzione, *argomenti) -> dict:
    """Una richiesta a Claude, con i tempi. La proposta resta in attesa sul post (della copia)."""
    inizio = time.monotonic()
    primo: list[float] = []

    def avanzamento(_frazione, messaggio=""):
        if not primo and messaggio and not messaggio.startswith(("Claude legge", "Claude sta ragionando", "Fatto")):
            primo.append(time.monotonic() - inizio)

    try:
        funzione(*argomenti, avanzamento)
    except Exception as e:  # noqa: BLE001
        return {"errore": f"{type(e).__name__}: {e}", "dettaglio": str(getattr(e, "dettaglio", ""))[:1500],
                "secondi": round(time.monotonic() - inizio, 1)}
    return {"secondi": round(time.monotonic() - inizio, 1), "primo_testo_dopo": round(primo[0], 1) if primo else None}


def prova_reel(pid: str) -> dict:
    r = {"prova": "copione del reel scritto da Claude", **chiedi(ricava.chiedi_reel, SID, pid, "", "")}
    note: list[str] = []
    if not r.get("errore"):
        prop = post(pid).get("reel_proposta") or {}
        scene = prop.get("scene") or []
        r.update(formato=prop.get("formato"), risposta=prop.get("risposta"), caratteri=ricava.caratteri({"scene": scene}),
                 scene=[{k: v for k, v in s.items() if k != "id"} for s in scene])
        if not 3 <= len(scene) <= ricava.MAX_SCENE:
            note.append(f"le scene sono {len(scene)}")
        if scene and scene[-1]["tipo"] != "chiusura":
            note.append("l'ultima scena non è la chiusura")
        if r["caratteri"] > ricava.BILANCIO * 1.25:
            note.append(f"{r['caratteri']} caratteri: più del bilancio di {ricava.BILANCIO}, il reel viene lungo")
        note += rivolte(scene)
        try:
            dopo = ricava.decidi_reel(SID, pid, "usa")
        except dv.NonSiPuo as e:
            note.append(f"«Usa questo copione» non è riuscito: {e}")
        else:
            if len((dopo.get("reel") or {}).get("scene") or []) != len(scene) or dopo.get("proposta"):
                note.append("dopo «Usa questo copione» il copione sul post non è quello proposto")
    return chiudi(r, note)


def prova_storie(pid: str) -> dict:
    r = {"prova": "storie scritte da Claude", **chiedi(ricava.chiedi_storie, SID, pid, None, "")}
    note: list[str] = []
    if not r.get("errore"):
        prop = post(pid).get("storie_proposta") or {}
        storie = prop.get("storie") or []
        r.update(risposta=prop.get("risposta"), storie=[{k: v for k, v in s.items() if k != "id"} for s in storie])
        tipi = {(s.get("formato"), s.get("lato", "")) for s in storie}
        attese = [("domanda", ""), ("risposta", ""), ("scheda", "fronte"), ("scheda", "retro")]
        r["vignetta_in_copertina"] = ricava.vignetta_di(post(pid)) or "nessuna"
        if ricava.vignetta_di(post(pid)):              # la storia con la vignetta in grande: Claude scrive la riga sotto
            attese.insert(0, ("vignetta", ""))
            riga = next((s.get("testo") or "" for s in storie if s.get("formato") == "vignetta"), "")
            limite = next(c["max"] for c in ricava.FORMATI_STORIA["vignetta"]["campi"] if c["k"] == "testo")
            if ("vignetta", "") in tipi and not riga:
                note.append("la storia con la vignetta è tornata senza la riga sotto")
            elif len(riga.replace("[[", "").replace("]]", "")) > limite:
                note.append(f"la riga sotto la vignetta supera i {limite} caratteri")
        note += [f"manca la storia «{formato}{' ' + lato if lato else ''}»" for formato, lato in attese if (formato, lato) not in tipi]
        note += rivolte(storie)
        prima = len(post(pid).get("storie") or [])
        try:
            dopo = ricava.decidi_storie(SID, pid, "tieni_tutte")
        except dv.NonSiPuo as e:
            note.append(f"«Tienile tutte» non è riuscito: {e}")
        else:
            if len(dopo.get("storie") or []) != prima + len(storie) or dopo.get("storie_proposta"):
                note.append("dopo «Tienile tutte» le storie sul post non sono quelle proposte")
    return chiudi(r, note)


def main() -> int:
    argomenti = [a for a in sys.argv[1:] if not a.startswith("--")]
    sorgente = Path(sys.argv[sys.argv.index("--bozze") + 1]) if "--bozze" in sys.argv else dv.cartella() / "bozze.json"
    if "--bozze" in sys.argv:
        argomenti = [a for a in argomenti if a != str(sorgente)]
    if not sorgente.exists():
        print(f"Non trovo {sorgente}")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "divulgazione"
        copia.mkdir()
        dati = json.loads(sorgente.read_text(encoding="utf-8"))
        dati["id"] = SID                           # anche il file di una settimana, nella copia, fa da contenitore delle bozze
        (copia / "bozze.json").write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
        with (mock.patch.object(dv, "cartella", lambda: copia),
              mock.patch.object(dv, "cartella_immagini", lambda: Path(tmp) / "Divulgazione"),
              mock.patch.object(impostazioni, "salva", lambda *_a, **_k: None)):       # il ritmo scelto resta com'è
            adatti = [p for p in bozze.bozze()["post"] if p.get("stato") != "idea" and len(p.get("slide") or []) >= 4]
            if not adatti:
                print("Nessun post con almeno quattro schede su cui provare.")
                return 2
            pid = argomenti[0] if argomenti and any(p["id"] == argomenti[0] for p in adatti) else adatti[0]["id"]
            with dv._blocco:                       # le schede prendono il loro id, come quando si apre il banco
                tutte = bozze.bozze()
                trovato = dv._trova(tutte, pid)
                for chiave in ("reel", "reel_prima", "reel_proposta", "reel_video", "storie", "storie_proposta"):
                    trovato.pop(chiave, None)      # si parte da un post senza reel né storie
                schede.assicura_id(trovato["slide"])
                dv._scrivi(tutte)
            p = post(pid)
            claude = shutil.which("claude")
            versione = subprocess.run([claude, "--version"], capture_output=True, text=True, timeout=30).stdout.strip() if claude else "?"
            scrivi({"post": pid, "titolo": p.get("gancio"), "schede": len(p["slide"]), "reel_consigliato": ricava.consigliato(p),
                    "modello": dv.modello_scrittura(), "claude_code": versione, "lavoro_su": str(copia)})
            if "--solo-storie" in sys.argv:        # una sola richiesta del piano: le storie
                esiti = [prova_storie(pid)]
            else:
                esiti = [prova_video(pid, Path(tmp))]
                if "--senza-claude" not in sys.argv:
                    esiti += [prova_reel(pid), prova_storie(pid)]
    buone = sum(e["esito"] == "ok" for e in esiti)
    print(f"\nRIASSUNTO: {buone} prove su {len(esiti)} a posto. "
          + ", ".join(f"{e['prova']}: {e.get('secondi', e.get('secondi_per_montare', '?'))} s" for e in esiti))
    return 0 if buone == len(esiti) else 1


if __name__ == "__main__":
    sys.exit(main())
