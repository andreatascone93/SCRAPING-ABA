"""La voce di Andrea: come scrive, perché i caroselli sembrino scritti da lui (chiesto il 20/12/2026).

Due parti, entrambe nel prompt di ogni testo della Divulgazione (carosello, revisione, slide, blog):
- il profilo di scrittura (impostazione `divulgazione_voce`), modificabile in Divulgazione → Impostazioni.
  Il testo di partenza è la guida ricavata dalle note e dalle correzioni di Andrea: come ragiona e come lega le
  frasi, non il suo parlato. Più qualche frase sua come esempio.
- le correzioni a mano (dati/divulgazione/voce.json): quando Andrea cambia nel banco un testo scritto da Claude,
  la coppia prima/dopo si salva qui (le ultime MAX_CORREZIONI) e le più recenti vanno nel prompt come esempi.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path

import impostazioni
import libreria as lib

MAX_PROFILO = 4000
MAX_CORREZIONI = 40
NEL_PROMPT = 8                 # correzioni recenti mostrate a Claude
MIN_DIFFERENZA = 0.12          # sotto questa quota di parole cambiate non è una correzione di stile (refuso)

# Profilo ed esempi rifatti il 30-31/12/2026 sulla guida approvata da Andrea («Far scrivere Claude come Andrea»): il
# profilo di prima chiedeva frasi medio-lunghe e gli intercalari del parlato, e i testi uscivano macchinosi.
PROFILO_PREDEFINITO = """\
Di Andrea va imitato il modo di ragionare, non il parlato.
- Apri con la definizione: «X è un meccanismo (stimolo, comportamento) per il quale…». Poi ricavane la conseguenza con «quindi».
- Scrivi frasi complete: chi fa che cosa, che cosa cambia, quale comportamento viene selezionato. Una frase, un passaggio.
- Usa una sola scena quotidiana per tutto il post, in forma impersonale, e metti il termine tecnico tra parentesi accanto al pezzo che nomina.
- Passa da un punto all'altro con una domanda vera («ma che cosa comporta?») o con un legame logico: quindi, però, invece, ad esempio, rispetto a, in primo luogo. Se due frasi non si legano, una delle due è di troppo.
- Di ogni variabile indipendente racconta che cosa viene manipolato, poi perché dovrebbe funzionare: quale principio (operazione motivante, value altering effect, uditorio…) e per chi la conseguenza ha valore. Tieni distinto il principio, che è un'interpretazione, dal risultato dello studio.
- Nel testo di una slide metti al massimo un numero, solo se il ragionamento ne ha bisogno. Campione, durata e importi vanno in didascalia.
- Usa i termini tecnici senza semplificarli, in inglese se si usano così (modeling, shaping). Il verbo dice la relazione: controlla, seleziona, mantiene, stabilisce, acquisisce, produce, modifica. Niente metafore al posto del verbo («lo stimolo decide»).
- Scrivi «può» o «potrebbe» dove il dato non basta per dire «è».
- Al massimo un'immagine, semplice («una sorta di contratto»). Niente frasi evocative che poi vanno spiegate.
- Fermati quando il ragionamento è finito: togli la frase che commenta, ripete o chiude a effetto.
- Le pratiche si confrontano con i dati, non si condannano.
- Mai le parole di passaggio del parlato: insomma, diciamo, comunque, effettivamente, fondamentalmente, un po', in realtà. «Cioè» al massimo una volta per slide.
- Citazioni nel testo in stile APA: «Patel et al. (2016)», due autori con «e», oppure tra parentesi «(Patel et al., 2016)». Mai «e colleghi».
- Niente battute, slogan, punti esclamativi, imperativi o pronomi rivolti a chi legge.
Prova finale: se per capire una frase serve ricostruire un verbo o un collegamento, riscrivila."""

ESEMPI_PREDEFINITI = """\
Il contatto oculare è il prodotto di un comportamento, del guardare il volto finché non si stabilisce un contatto con gli occhi di un'altra persona. Il contatto può acquisire sia funzioni discriminative che rinforzanti.
Essendo uno stimolo e non un comportamento, non può essere insegnato. Ciò che può essere stabilito è il comportamento in relazione a questo stimolo.
La topografia non è dunque sufficiente, servono gli antecedenti e le conseguenze per definire la funzione.
La variabile dipendente è quella per la quale l'intervento viene pensato e la cui misura dà informazioni circa la qualità della variabile indipendente (l'intervento).
«Da gennaio, palestra» è un impegno. Ma che cosa comporta? Con l'iscrizione cambia una contingenza: ogni mese c'è un addebito, quindi meno soldi a disposizione. L'addebito però arriva sia andando in palestra sia restando a casa, quindi non seleziona l'andare in palestra."""

_blocco = threading.Lock()


def _file() -> Path:
    return lib.DB_PATH.parent / "divulgazione" / "voce.json"


def profilo() -> dict:
    s = impostazioni.leggi()
    return {"profilo": str(s.get("divulgazione_voce") or "").strip() or PROFILO_PREDEFINITO,
            "esempi": str(s.get("divulgazione_voce_esempi") or "").strip() or ESEMPI_PREDEFINITI,
            "attiva": s.get("divulgazione_voce_attiva", True) is not False,
            "predefinito": not str(s.get("divulgazione_voce") or "").strip()}


def salva_profilo(d: dict) -> dict:
    valori = {}
    if "profilo" in d:
        t = str(d.get("profilo") or "").strip()[:MAX_PROFILO]
        valori["divulgazione_voce"] = "" if t == PROFILO_PREDEFINITO else t
    if "esempi" in d:
        t = str(d.get("esempi") or "").strip()[:MAX_PROFILO]
        valori["divulgazione_voce_esempi"] = "" if t == ESEMPI_PREDEFINITI else t
    if "attiva" in d:
        valori["divulgazione_voce_attiva"] = bool(d["attiva"])
    impostazioni.salva(valori)
    return profilo()


def correzioni() -> list[dict]:
    try:
        return json.loads(_file().read_text(encoding="utf-8")).get("correzioni") or []
    except (OSError, ValueError):
        return []


def _parole(t: str) -> list[str]:
    return re.findall(r"\w+", (t or "").lower())


def _quanto_cambia(a: str, b: str) -> float:
    pa, pb = _parole(a), _parole(b)
    if not pa or not pb:
        return 1.0
    sa, sb = set(pa), set(pb)
    return 1 - len(sa & sb) / max(len(sa | sb), 1)


def registra(campo: str, prima: str, dopo: str) -> bool:
    """Una correzione a mano di un testo di Claude. Ignora i ritocchi minimi (refusi, una virgola)."""
    prima, dopo = re.sub(r"\s+", " ", str(prima or "")).strip(), re.sub(r"\s+", " ", str(dopo or "")).strip()
    if not prima or not dopo or prima == dopo or len(dopo) < 12:
        return False
    if _quanto_cambia(prima, dopo) < MIN_DIFFERENZA:
        return False
    with _blocco:
        voci = [x for x in correzioni() if x.get("prima") != prima]
        voci.append({"campo": campo, "prima": prima[:600], "dopo": dopo[:600],
                     "il": datetime.now().isoformat(timespec="seconds")})
        _file().parent.mkdir(parents=True, exist_ok=True)
        tmp = _file().with_suffix(".tmp")
        tmp.write_text(json.dumps({"correzioni": voci[-MAX_CORREZIONI:]}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(_file())
    return True


def togli_correzione(i: int) -> None:
    with _blocco:
        voci = correzioni()
        if 0 <= i < len(voci):
            voci.pop(i)
            tmp = _file().with_suffix(".tmp")
            tmp.write_text(json.dumps({"correzioni": voci}, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(_file())


def registra_post(prima: dict, dopo: dict) -> int:
    """Confronta i testi di un post prima e dopo una correzione a mano: gancio, sottotitolo, slide, in pratica,
    didascalia. Solo se prima li aveva scritti Claude (non le idee vuote)."""
    n = 0
    for campo in ("gancio", "sottotitolo", "in_pratica", "didascalia"):
        if campo in dopo and prima.get(campo) and registra(campo, prima.get(campo), dopo.get(campo)):
            n += 1
    vecchie, nuove = prima.get("slide") or [], dopo.get("slide") or []
    if isinstance(nuove, list) and len(vecchie) == len(nuove):
        for a, b in zip(vecchie, nuove):
            if isinstance(b, dict):
                n += registra("titolo di slide", a.get("titolo"), b.get("titolo"))
                n += registra("testo di slide", a.get("testo"), b.get("testo"))
    return n


def blocco_prompt() -> str:
    """Il blocco «LA VOCE DI ANDREA» per i prompt di scrittura (vuoto se Andrea l'ha spento)."""
    p = profilo()
    if not p["attiva"]:
        return ""
    out = ("\nLA VOCE DI ANDREA (il testo deve sembrare scritto da lui)\n" + p["profilo"].strip() + "\n"
           + "Frasi sue, come esempio di ritmo e lessico (non copiarle, non citarle):\n"
           + "\n".join(f"«{r.strip()}»" for r in p["esempi"].splitlines() if r.strip()) + "\n")
    recenti = correzioni()[-NEL_PROMPT:]
    if recenti:
        out += ("Correzioni che Andrea ha fatto a mano ai testi di Claude: imparane il gusto (cosa toglie, cosa "
                "aggiunge, come riformula) e applicalo, senza ripetere quei contenuti.\n"
                + "\n".join(f"- {x['campo']}: «{x['prima'][:260]}» → «{x['dopo'][:260]}»" for x in reversed(recenti)) + "\n")
    out += ("Le regole di registro qui sotto (niente «tu»/«voi», niente imperativi al lettore, niente invenzioni) "
            "valgono comunque: la voce è il modo di ragionare e scegliere le parole, non il registro da chat.\n")
    return out
