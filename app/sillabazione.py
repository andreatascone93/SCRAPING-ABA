"""A capo in italiano per i PDF tradotti con l'impaginato (vedi traduzione_pdf.py).

BabelDOC a volte va a capo in mezzo a una parola, senza trattino e senza rispettare le sillabe
("nella sua for" / "ma più semplice"). Questo programma ripassa il PDF già impaginato e, per ogni
parola spezzata così, sceglie la soluzione migliore che entra nella riga:
1. porta su l'intera parola, se c'entra;
2. oppure la manda tutta alla riga sotto, se lì c'è spazio;
3. altrimenti la divide su una sillaba italiana (dizionario di LibreOffice, tramite pyphen) e mette il trattino.

Gira con il Python del traduttore (`~/ABA Libreria/.traduttore`, dove ci sono PyMuPDF e pyphen),
non con quello dell'app, e non usa nient'altro dell'app:

    python sillabazione.py entrata.pdf uscita.pdf [translate_tracking.json]

Scrive su stdout un riepilogo JSON. Il file translate_tracking.json (lo lascia BabelDOC nella cartella
di lavoro) contiene le frasi tradotte: serve a riconoscere una parola spezzata ("for|ma") da due parole
vere andate a capo senza spazio ("an|intraverbal").
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LETTERA = "A-Za-zÀ-ÖØ-öø-ÿ"
CODA = re.compile(f"[{LETTERA}]+$")
TESTA = re.compile(f"^[{LETTERA}]+")
PAROLA = re.compile(f"[{LETTERA}]+")
ETICHETTA = re.compile(r"<[^>]*>|\{v\d+\}")
# BabelDOC scrive ogni lettera come istruzione a sé:  BT /font corpo Tf 1 0 0 1 x y Tm <glifo> Tj ET
GLIFO = re.compile(rb"BT (/[^\s]+) ([-\d.]+) Tf 1 0 0 1 ([-\d.]+) ([-\d.]+) Tm <([0-9A-Fa-f]+)> Tj ET")
CARTELLA_FONT = Path.home() / ".cache" / "babeldoc" / "fonts"
MEMORIA_BABELDOC = Path.home() / ".cache" / "babeldoc" / "cache.v1.db"   # tutte le frasi già tradotte
TOLLERANZA = 0.6      # punti oltre il margine destro che accetto (le righe di BabelDOC sono già irregolari)
SFORO_MASSIMO = 3.0   # solo se non c'è altro modo: una parola corta può sforare così (mezza lettera)


def _parole_dalla_memoria() -> set[str] | None:
    """Per le traduzioni già fatte (senza translate_tracking.json): le parole di tutte le frasi che BabelDOC ha
    in memoria."""
    import sqlite3
    if not MEMORIA_BABELDOC.is_file():
        return None
    parole: set[str] = set()
    try:
        con = sqlite3.connect(f"file:{MEMORIA_BABELDOC}?mode=ro", uri=True)
        try:
            for (t,) in con.execute("select translation from _translationcache"):
                parole.update(w.lower() for w in PAROLA.findall(ETICHETTA.sub(" ", t or "")))
        finally:
            con.close()
    except sqlite3.Error:
        return None
    return parole or None


def parole_tradotte(tracking) -> set[str] | None:
    """Le parole delle frasi tradotte da Claude (in minuscolo), lette da translate_tracking.json
    o, se manca, dalla memoria di BabelDOC."""
    if not tracking or not Path(tracking).is_file():
        return _parole_dalla_memoria()
    parole: set[str] = set()

    def visita(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "output" and isinstance(v, str):
                    parole.update(w.lower() for w in PAROLA.findall(ETICHETTA.sub(" ", v)))
                elif k != "llm_translate_trackers":
                    visita(v)
        elif isinstance(o, list):
            for v in o:
                visita(v)

    try:
        visita(json.loads(Path(tracking).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
    return parole


class Lettera:
    __slots__ = ("c", "x", "y", "w", "op", "font", "corpo")

    def __init__(self, c, x, y, w, op, font, corpo):
        self.c, self.x, self.y, self.w, self.op, self.font, self.corpo = c, x, y, w, op, font, corpo

    @property
    def fine(self) -> float:
        return self.x + self.w


class Font:
    """Il font di BabelDOC (stesso file nella sua cartella), per misurare e disegnare il trattino."""

    def __init__(self):
        self._cache = {}

    def __call__(self, risorsa: str):
        import pymupdf
        if risorsa not in self._cache:
            file = CARTELLA_FONT / risorsa.lstrip("/")
            try:
                f = pymupdf.Font(fontfile=str(file)) if file.is_file() else None
            except Exception:
                f = None
            if f is None or not f.has_glyph(ord("-")):
                self._cache[risorsa] = (pymupdf.Font("tiro"), None)
            else:
                self._cache[risorsa] = (f, str(file))
        return self._cache[risorsa]


def _testo(riga) -> str:
    return "".join(l.c for l in riga)


def _fine_riga(riga) -> float:
    return max((l.fine for l in riga if not l.c.isspace()), default=riga[0].x)


def _righe(page):
    """Blocchi di righe; ogni lettera sa qual è la sua istruzione nel flusso della pagina."""
    import pymupdf
    doc = page.parent
    indice = {}
    for xref in page.get_contents():
        for m in GLIFO.finditer(doc.xref_stream(xref)):
            indice.setdefault((round(float(m.group(3)), 1), round(float(m.group(4)), 1)), []).append((xref, m))
    if not indice:
        return []
    inv = ~page.transformation_matrix
    blocchi = []
    for b in page.get_text("rawdict")["blocks"]:
        righe = []
        for ln in b.get("lines", []):
            if abs(ln.get("dir", (1, 0))[1]) > 1e-3:
                continue
            lettere = []
            for s in ln["spans"]:
                for ch in s["chars"]:
                    p = pymupdf.Point(ch["origin"]) * inv
                    cand = indice.get((round(p.x, 1), round(p.y, 1))) or []
                    op = cand[0] if len(cand) == 1 else None
                    font = op[1].group(1).decode("latin1") if op else ""
                    lettere.append(Lettera(ch["c"], p.x, p.y, ch["bbox"][2] - ch["bbox"][0], op, font, s["size"]))
            if lettere:
                righe.append(lettere)
        if len(righe) > 1:
            blocchi.append(righe)
    return blocchi


def _ridisponi(sopra, sotto, inizio, quante_sotto, n):
    """La parola spezzata (da `inizio` sopra, `quante_sotto` lettere sotto): le prime n lettere sopra, le altre sotto."""
    parola = sopra[inizio:] + sotto[:quante_sotto]
    resto = sotto[quante_sotto:]
    y_su, y_giu, x_giu = sopra[0].y, sotto[0].y, sotto[0].x
    su, giu = parola[:n], parola[n:]
    if not giu:                        # la parola sale tutta: con lei lo spazio che la seguiva, la riga sotto non rientra
        while resto and resto[0].c.isspace():
            su.append(resto.pop(0))
    x = sopra[inizio].x
    for l in su:
        l.x, l.y = x, y_su
        x += l.w
    x = x_giu
    for l in giu:
        l.x, l.y = x, y_giu
        x += l.w
    if resto:
        spinta = x - resto[0].x
        for l in resto:
            l.x += spinta
    sopra[inizio:] = su
    sotto[:] = giu + resto


def _correggi_blocco(righe, sillabe, parole, font, conta, trattini):
    margine = max(_fine_riga(r) for r in righe) + TOLLERANZA
    for i in range(len(righe) - 1):
        sopra, sotto = righe[i], righe[i + 1]
        if not sopra or not sotto or sotto[0].y >= sopra[0].y - 0.5:      # non è la riga che segue
            continue
        coda, testa = CODA.search(_testo(sopra)), TESTA.match(_testo(sotto))
        if not coda or not testa:
            continue
        inizio, k, quante_sotto = coda.start(), len(coda.group()), testa.end()
        lettere = sopra[inizio:] + sotto[:quante_sotto]
        if any(l.op is None or not l.font.endswith(".ttf") for l in lettere):
            continue      # testo rimasto in originale (non tradotto) o non riconosciuto: non lo tocco
        parola = coda.group() + testa.group()
        if parole is not None and parola.lower() not in parole:
            continue      # erano due parole: l'a capo è giusto
        conta["spezzate"] += 1
        corpo = sopra[-1].corpo
        f, _ = font(sopra[-1].font)
        hw = f.text_length("-", corpo)
        w = [l.w for l in lettere]
        x0 = sopra[inizio].x
        fine_sotto = _fine_riga(sotto)

        def scegli(margine):
            def entra_sopra(n, trattino):
                return x0 + sum(w[:n]) + (hw if trattino else 0) <= margine

            def entra_sotto(n):
                return n >= k or fine_sotto + sum(w[n:k]) <= margine

            if entra_sopra(len(parola), False):
                return len(parola), "su"
            if entra_sotto(0):
                return 0, "giu"
            for p in sorted(sillabe.positions(parola), key=lambda p: (abs(p - k), -p)):
                if entra_sopra(p, True) and entra_sotto(p):
                    return p, "trattino"
            return None, None

        n, tipo = scegli(margine)
        if tipo is None:      # niente entra di misura: accetto di sforare un poco il margine, mai di spezzare male
            n, tipo = scegli(margine + SFORO_MASSIMO)
        if tipo is None:
            conta["lasciate"] += 1
            continue
        conta[tipo] += 1
        if len(conta["esempi"]) < 40:
            conta["esempi"].append(f"{coda.group()}|{testa.group()} -> {parola[:n]}{'-' if tipo == 'trattino' else ''}|{parola[n:]}")
        _ridisponi(sopra, sotto, inizio, quante_sotto, n)
        if tipo == "trattino":
            ultima = sopra[-1]
            trattini.append((ultima.fine, ultima.y, corpo, ultima.font))
            sopra.append(Lettera("-", ultima.fine, ultima.y, hw, None, ultima.font, corpo))


def _riscrivi(page, blocchi):
    """Aggiorna nel flusso della pagina le coordinate delle lettere spostate."""
    nuove = {}
    for righe in blocchi:
        for riga in righe:
            for l in riga:
                if l.op is not None:
                    xref, m = l.op
                    if abs(l.x - float(m.group(3))) > 1e-4 or abs(l.y - float(m.group(4))) > 1e-4:
                        nuove.setdefault(xref, []).append((m, l.x, l.y))
    doc = page.parent
    for xref, cambi in nuove.items():
        dati = doc.xref_stream(xref)
        pezzi, ultimo = [], 0
        for m, x, y in sorted(cambi, key=lambda c: c[0].start()):
            pezzi += [dati[ultimo:m.start()],
                      b"BT %s %s Tf 1 0 0 1 %.6f %.6f Tm <%s> Tj ET" % (m.group(1), m.group(2), x, y, m.group(5))]
            ultimo = m.end()
        pezzi.append(dati[ultimo:])
        doc.update_stream(xref, b"".join(pezzi))


def correggi(entrata, uscita, tracking=None) -> dict:
    import pymupdf
    import pyphen

    sillabe = pyphen.Pyphen(lang="it_IT", left=2, right=2)
    parole = parole_tradotte(tracking)
    font = Font()
    conta = {"spezzate": 0, "su": 0, "giu": 0, "trattino": 0, "lasciate": 0, "esempi": []}
    doc = pymupdf.open(entrata)
    for page in doc:
        blocchi = _righe(page)
        trattini = []
        for righe in blocchi:
            _correggi_blocco(righe, sillabe, parole, font, conta, trattini)
        if conta["spezzate"]:
            _riscrivi(page, blocchi)
        for x, y, corpo, risorsa in trattini:
            f, file = font(risorsa)
            p = pymupdf.Point(x, y) * page.transformation_matrix
            if file:
                page.insert_text(p, "-", fontsize=corpo, fontname="Sill" + re.sub(r"\W", "", Path(file).stem)[:24],
                                 fontfile=file)
            else:
                page.insert_text(p, "-", fontsize=corpo, fontname="tiro")
    if conta["spezzate"]:
        doc.subset_fonts()
        doc.save(uscita, garbage=3, deflate=True)
    elif str(entrata) != str(uscita):
        doc.save(uscita)
    doc.close()
    return conta


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    print(json.dumps(correggi(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)))
