"""Costruisce il sito di distribuzione di ABA Libreria nella cartella `sito/dist/`.

Poi `sito/pubblica.sh` lo manda su Cloudflare. Il sito contiene:

- `index.html`              la pagina con le istruzioni e il comando da incollare nel Terminale
- `installa.sh`             l'installatore (scarica l'app, prepara Python con uv, installa Claude Code se manca)
- `aba-libreria-<versione>.tar.gz`  il programma (solo i file salvati in git: niente articoli né dati personali)
- `versione.json`           l'ultima versione, letta dall'app per gli aggiornamenti
- `versione.txt`            la stessa cosa in una riga, letta dall'installatore

La versione è `AAAA.MM.GG.N`: la data dell'ultimo commit e il numero di commit del ramo, così cresce da sola.

Uso:  uv run --no-project --python 3.12 python sito/costruisci.py --sito https://indirizzo-del-sito
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
from datetime import date
from pathlib import Path

QUI = Path(__file__).resolve().parent
REPO = QUI.parent
# I file del programma (devono coincidere con aggiornamenti.FILE_PROGRAMMA, tranne distribuzione.json che nasce qui)
NEL_PROGRAMMA = ["app", "ABA Libreria.app", "Avvia ABA Libreria.command", "pyproject.toml", "uv.lock",
                 ".python-version", "LEGGIMI.md"]
CARTELLA = "aba-libreria"
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def versione_da_git(rif: str) -> tuple[str, str]:
    data = git("log", "-1", "--format=%cs", rif)            # data del commit, AAAA-MM-GG
    n = git("rev-list", "--count", rif)
    return f"{data.replace('-', '.')}.{n}", data


def novita(rif: str, n: int = 5) -> list[str]:
    """Le ultime novità: i titoli delle richieste di modifica unite su GitHub (scritti per chi usa l'app).

    GitHub scrive il titolo nella seconda riga del commit di unione ("Merge pull request #6 …" + titolo).
    """
    titoli = []
    for voce in git("log", "--first-parent", "--merges", "-50", "--format=%s%x1f%b%x1e", rif).split("\x1e"):
        oggetto, _, corpo = voce.strip().partition("\x1f")
        if re.match(r"Merge pull request #\d+", oggetto) and corpo.strip():
            titoli.append(corpo.strip().splitlines()[0].strip()[:200])
    return titoli[:n]


def modifiche_non_salvate() -> list[str]:
    return [r for r in git("status", "--porcelain", "--", *NEL_PROGRAMMA).splitlines() if r.strip()]


def archivio(rif: str, distribuzione: dict) -> bytes:
    """I file del programma al commit `rif`, più `distribuzione.json`, in un .tar.gz."""
    grezzo = subprocess.run(["git", "archive", "--format=tar", f"--prefix={CARTELLA}/", rif, "--", *NEL_PROGRAMMA],
                            cwd=REPO, capture_output=True, check=True).stdout
    istante = int(git("log", "-1", "--format=%ct", rif))
    uscita = io.BytesIO()
    with gzip.GzipFile(fileobj=uscita, mode="wb", mtime=istante) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as nuovo, \
            tarfile.open(fileobj=io.BytesIO(grezzo), mode="r:") as vecchio:
        for m in vecchio.getmembers():
            nuovo.addfile(m, vecchio.extractfile(m) if m.isfile() else None)
        dati = json.dumps(distribuzione, ensure_ascii=False, indent=2).encode("utf-8")
        info = tarfile.TarInfo(f"{CARTELLA}/distribuzione.json")
        info.size, info.mtime, info.mode = len(dati), istante, 0o644
        nuovo.addfile(info, io.BytesIO(dati))
    return uscita.getvalue()


def data_leggibile(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {MESI[d.month - 1]} {d.year}"


def costruisci(sito: str, uscita: Path, rif: str = "HEAD", versione: str | None = None,
               anche_con_modifiche: bool = False) -> dict:
    sito = sito.rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9.-]+(:[0-9]+)?|http://127\.0\.0\.1:[0-9]+", sito):
        raise SystemExit(f"Indirizzo del sito non valido: {sito!r} (deve iniziare con https://)")
    if not anche_con_modifiche and rif == "HEAD" and modifiche_non_salvate():
        raise SystemExit("Ci sono modifiche al programma non salvate in git: l'archivio userebbe la versione "
                         "dell'ultimo commit. Fai prima il commit (o usa --anche-con-modifiche).")
    v, data = versione_da_git(rif)
    versione = versione or v
    commit = git("rev-parse", "--short", rif)
    distribuzione = {"versione": versione, "data": data, "commit": commit, "sito": sito}
    dati = archivio(rif, distribuzione)
    nome = f"aba-libreria-{versione}.tar.gz"
    sha = hashlib.sha256(dati).hexdigest()

    if uscita.exists():
        shutil.rmtree(uscita)
    uscita.mkdir(parents=True)
    (uscita / nome).write_bytes(dati)
    annuncio = {**distribuzione, "file": nome, "sha256": sha, "dimensione": len(dati), "novita": novita(rif)}
    del annuncio["sito"]
    (uscita / "versione.json").write_text(json.dumps(annuncio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (uscita / "versione.txt").write_text(f"{nome} {sha} {versione}\n", encoding="utf-8")
    sostituzioni = {"__SITO__": sito, "__VERSIONE__": versione, "__DATA__": data_leggibile(data),
                    "__MB__": f"{len(dati) / 1e6:.1f}".replace(".", ",")}
    for modello in ("index.html", "installa.sh"):
        testo = (QUI / modello).read_text(encoding="utf-8")
        for k, val in sostituzioni.items():
            testo = testo.replace(k, val)
        (uscita / modello).write_text(testo, encoding="utf-8")
    (uscita / "installa.sh").chmod(0o755)
    shutil.copy(REPO / "app" / "static" / "icona.png", uscita / "icona.png")
    shutil.copy(QUI / "_headers", uscita / "_headers")
    return annuncio


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--sito", help="indirizzo pubblico del sito (altrimenti quello in sito/indirizzo.txt)")
    a.add_argument("--uscita", type=Path, default=QUI / "dist")
    a.add_argument("--rif", default="HEAD", help="commit da pubblicare (predefinito: l'ultimo)")
    a.add_argument("--versione", help="solo per le prove: forza il numero di versione")
    a.add_argument("--anche-con-modifiche", action="store_true")
    x = a.parse_args()
    sito = x.sito
    if not sito:
        f = QUI / "indirizzo.txt"
        sito = f.read_text(encoding="utf-8").strip() if f.exists() else ""
    if not sito:
        raise SystemExit("Manca l'indirizzo del sito: usa --sito oppure scrivilo in sito/indirizzo.txt")
    annuncio = costruisci(sito, x.uscita, x.rif, x.versione, x.anche_con_modifiche)
    print(f"Sito pronto in {x.uscita}: versione {annuncio['versione']} ({annuncio['dimensione'] / 1e6:.1f} MB), "
          f"per {sito}", file=sys.stderr)


if __name__ == "__main__":
    main()
