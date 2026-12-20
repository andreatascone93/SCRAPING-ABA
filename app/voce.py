"""La voce di Andrea: come scrive, perché i caroselli sembrino scritti da lui (chiesto il 20/12/2026).

Due parti, entrambe nel prompt di ogni testo della Divulgazione (carosello, revisione, slide, blog):
- il profilo di scrittura (impostazione `divulgazione_voce`), modificabile in Divulgazione → Impostazioni.
  Il testo di partenza è ricavato dai messaggi che Andrea ha scritto nel progetto: parole che usa più spesso,
  come costruisce le frasi, il tono. Più qualche frase sua, ripulita dai refusi, come esempio.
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

PROFILO_PREDEFINITO = """\
Ragiona ad alta voce, in prima persona quando serve, come uno studente avanzato che spiega a colleghi: tecnico ma leggero ("un linguaggio più tecnico, pur mantenendo leggerezza espositiva").
Frasi medio-lunghe tenute insieme da connettivi di ragionamento: «quindi» (il suo connettivo più frequente), «cioè», «ossia», «in realtà», «rispetto a», «in maniera», «ad esempio». Apre i passaggi con «Intanto», «Poi», «Dopodiché», «Altra cosa»; chiude un ragionamento con «Insomma» o «In termini semplici».
Definisce per contrasto e corregge la versione semplificata: «X non è…, X è…». Precisa tra parentesi, senza appesantire.
Parole che usa spesso e suonano sue: effettivamente, proprio, comunque, un po', diciamo, fondamentalmente, contestualmente, nel tempo, pian piano, in particolare, direttamente.
Lessico tecnico preciso dell'analisi del comportamento (variabile indipendente e dipendente, contingenze, selezione, variabilità, rinforzo, punizione, controllo di stimolo, controllo multiplo), sempre motivato: spiega il perché di una scelta, non solo il cosa.
Tono diretto, mai enfatico: niente punti esclamativi, niente slogan, niente aggettivi da pubblicità («incredibile», «potentissimo»). Lo sguardo critico ed etico è concreto: cosa succede se una procedura si applica «in maniera acritica, meccanica».
Nei caroselli niente colloquialismi da chat («senti», «vabbè», intercalari volgari): resta la sua sintassi ragionata, non il suo registro da messaggio."""

ESEMPI_PREDEFINITI = """\
In clinica la variabile dipendente non è semplicemente il comportamento che si misura per capire se un intervento funziona. È quella per cui l'intervento viene pensato, e la cui misura dà informazioni sulla qualità della variabile indipendente, cioè dell'intervento.
Un elemento fondamentale è il senso etico degli interventi e delle procedure che vengono utilizzate, quindi un approccio che vuole essere anche critico rispetto a ciò che può essere implementato in maniera acritica, meccanica.
L'ambiente seleziona i comportamenti tramite rinforzo e punizione; i comportamenti emergono per variabilità, esistono modi per favorire la stessa variabilità, ed è proprio questo che i trattamenti cercano di spingere.
Quello che mi interessa è avere una panoramica dell'argomento: dalle fondamenta teoriche alle diverse concettualizzazioni, fino alle tipologie di implementazione nella clinica e ai confronti tra varie forme di intervento."""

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
