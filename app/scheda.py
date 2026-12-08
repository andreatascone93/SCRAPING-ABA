"""La «scheda procedura»: dalla procedura di un articolo a un file che le Misurazioni del gestionale sanno leggere.

Un file markdown per procedura, nella cartella dell'articolo:
    scheda-procedura.md, scheda-procedura-2.md, …   (uno per procedura)
    metadati.json → "scheda_procedura" {creato, motore, schede, fonte, motivo}

In testa al file, fra due righe ---, i dati in YAML (forma `misurazioni-procedura/1`, descritta in
docs/scheda-procedura.md): sono gli stessi valori e gli stessi codici delle Misurazioni. Sotto, le prove:
per ogni dato la frase dell'articolo da cui viene, poi «Da verificare» e «Non importato».

Come si compila: una sola richiesta al motore (lo stesso dei riassunti, senza strumenti), che risponde con
un oggetto JSON. Il programma lo controlla (campi, valori ammessi, limiti) e, se non va, rifà la richiesta
una volta dicendo che cosa non andava; quello che resta fuori posto si svuota e finisce in «Da verificare».
Poi cerca nel testo ogni frase citata: una frase che non c'è lascia il dato ma lo segnala da verificare.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import libreria as lib
import motori
import testo as tx
from motori import ErroreMotore

FORMA = "misurazioni-procedura/1"
VERSIONE_AGENTE = "ABA Libreria, scheda 1"
FILE_BASE = "scheda-procedura"
MAX_TESTO = 90_000
TEMPO_MASSIMO = 900          # secondi per una risposta: la scheda è lunga

# --------------------------------------------------------------------------- #
# I valori ammessi: gli stessi elenchi del gestionale
# (src/raccolta.js, src/procedure.js, src/programmi.js, src/catene.js, src/shaping.js)
# --------------------------------------------------------------------------- #

TIPI_STRUMENTO = ["frequenza", "durata", "latenza", "irt", "parziale", "intero", "momentaneo", "trial", "probe", "catena"]
TIPI_MISURA = ["procedura", "trial", "probe", "catena", "shaping",
               "frequenza", "durata", "latenza", "irt", "parziale", "intero", "momentaneo"]
AREE = ["comunicazione", "sociale", "gioco", "imitazione", "cognitive", "autonomie", "motricita", "riduzione", "altro"]
AVANZA = ["seduta", "criterio"]
CONDIZIONI = ["baseline", "intervento", "mantenimento"]
LIVELLI_PROMPT = ["pp", "pt"]
TIPI_PROMPT = ["verbale", "modello", "fisico", "gestuale", "posizione", "ridondanza"]
SFUMATURE = ["piu-meno", "meno-piu", "graduata", "ritardo-costante", "ritardo-progressivo",
             "simultaneo", "no-no-prompt", "flessibile", "stimolo"]
SFUMATURE_CON_RITARDO = ["ritardo-costante", "ritardo-progressivo"]
RINFORZI = ["continuo", "intermittente", "differenziale", "noncontingente", "estinzione"]
DIFFERENZIALI = ["dra", "dri", "dro", "drl", "drh"]
BASI = ["tempo", "condizione"]
UNITA = ["percento", "volte", "alminuto", "secondi", "minuti", "probe"]
UNITA_PER_TIPO = {
    "frequenza": ["alminuto", "volte"], "durata": ["minuti", "secondi", "percento"],
    "latenza": ["secondi", "minuti"], "irt": ["secondi", "minuti"],
    "parziale": ["percento"], "intero": ["percento"], "momentaneo": ["percento"],
    "trial": ["percento"], "probe": ["percento"], "catena": ["percento"],
}
VERSI = ["almeno", "alpiu"]
DISEGNI = ["ab", "reversal", "multipla", "alternati", "criterio"]
MODI_CATENA = ["avanti", "indietro", "totale"]
MODI_SHAPING = ["topografie", "dimensione"]
DIMENSIONI_SHAPING = ["durata", "latenza", "numero", "altro"]
VERSI_SHAPING = ["sale", "scende"]

MAX_FASI = 8
MAX_PROMPT_FASE = 6
MAX_STRUMENTI_FASE = 6
MAX_TARGET = 20
MAX_PROVE = 100
MAX_RITARDO = 120
MAX_MINUTI = 600
MAX_SEDUTE_CRITERIO = 20
MAX_PASSI = 30
MAX_SCHEDE = 4


def _ora() -> str:
    return datetime.now().isoformat(timespec="seconds")


# --------------------------------------------------------------------------- #
# La richiesta al motore
# --------------------------------------------------------------------------- #

def _elenco(valori: list[str]) -> str:
    return ", ".join(valori)


ISTRUZIONI = f"""FORMATO_JSON_SCHEDA. COMPITO: trascrivi la procedura (o le procedure) di intervento dell'articolo in una
«scheda procedura» per le Misurazioni di un gestionale clinico ABA italiano. Rispondi SOLO con un oggetto JSON
valido, senza testo prima o dopo e senza blocchi di codice.

REGOLE
1. Leggi il Metodo: partecipanti, materiali, misure, disegno, procedura, criteri. Risultati e discussione solo
   per sapere che cosa è stato cambiato in corsa.
2. Non inventare niente. Un numero, un tempo, un criterio che l'articolo non scrive resta vuoto ("" o null o 0),
   e la mancanza va in "da_verificare".
3. Ogni dato ha la sua prova in "prove": la frase ESATTA dell'articolo, copiata parola per parola in lingua
   originale (al massimo 40 parole; per saltare una parte usa "..."), la pagina segnata nel testo come [p. N]
   e la sezione. Il programma controlla che ogni frase ci sia davvero.
4. Solo i valori ammessi qui sotto. Quando un concetto non entra in un elenco (per esempio un prompt di
   appaiamento all'identico), lascia il campo vuoto, scrivilo in parole nella descrizione e segnalalo in
   "da_verificare".
5. Una procedura per scheda. Un articolo con più procedure a confronto (per esempio due ritardi del prompt in
   trattamenti alternati) dà più schede, al massimo {MAX_SCHEDE}. Un articolo senza una procedura di intervento
   trascrivibile (una rassegna, un articolo teorico) dà "schede": [] e il perché in "motivo".
6. I target dell'articolo sono esempi: "esempio": true, a meno che la procedura non abbia target fissi (i passi
   di una task analysis).
7. Le parole sono quelle del Cooper, in italiano come le usa un analista italiano; i nomi e le note sono per chi
   lavora col bambino. Testi brevi: una riga per nome e nota (al massimo 120 caratteri), poche righe per le
   definizioni.
8. Niente dati dei partecipanti: nomi, età, diagnosi dei singoli, ore di terapia non entrano nella scheda.
9. Le fasi si scrivono per intero, anche quando sono uguali salvo un numero (per esempio cinque gradini del
   ritardo = cinque fasi). Al massimo {MAX_FASI} fasi; se l'articolo ne ha di più, raggruppa e segnalalo.

LA FORMA
{{"schede": [{{
  "titolo": "nome della procedura in italiano",
  "area": uno fra {_elenco(AREE)},
  "obiettivo_lungo": "", "obiettivo_breve": "",
  "definizione": "definizione operativa della risposta corretta e dell'errore",
  "materiali": ["cose da preparare"],
  "tipo": uno fra {_elenco(TIPI_MISURA)} ("procedura" = una procedura a fasi; "catena" = una task analysis
          insegnata col chaining; gli altri = una misura semplice),
  "avanza": solo per procedura: "criterio" (ogni fase dura più sedute, fino al suo criterio) o "seduta" (le fasi
            si fanno una dopo l'altra nella stessa seduta),
  "target": {{"esempio": true, "elenco": ["al massimo {MAX_TARGET}"]}},
  "fasi": [solo per procedura, al massimo {MAX_FASI}: {{
      "nome": "", "condizione": uno fra {_elenco(CONDIZIONI)},
      "minuti": 0 (0 = finché non si passa alla dopo),
      "strumenti": [{{"tipo": uno fra {_elenco(TIPI_STRUMENTO)}, "nome": "", "definizione": "",
                      "minuti": 0, "intervallo": 0 (secondi), "pausa": 0 (secondi), "prove": 0 (per target)}}],
      "prompt": [dal più al meno invasivo, al massimo {MAX_PROMPT_FASE}: {{"livello": "pp" (parziale) o "pt" (totale),
                 "tipo": uno fra {_elenco(TIPI_PROMPT)} o "", "descrizione": ""}}],
      "sfuma": uno fra {_elenco(SFUMATURE)} o "",
      "ritardo": secondi (solo per ritardo-costante e ritardo-progressivo, al massimo {MAX_RITARDO}),
      "rinforzo": {{"tipo": uno fra {_elenco(RINFORZI)} o "", "quale": solo per differenziale, uno fra
                   {_elenco(DIFFERENZIALI)}, "base": uno fra {_elenco(BASI)} o "", "variabile": false,
                   "numero": 0 (ogni quante risposte), "secondi": 0, "condizione": "", "rinforzatore": ""}},
      "criterio": null, oppure {{"strumento": "nome di uno strumento della fase", "soglia": 0,
                  "unita": uno fra {_elenco(UNITA)}, "verso": "almeno" o "alpiu", "sedute": 1-{MAX_SEDUTE_CRITERIO},
                  "prompt": "" (solo risposte da sole) o "tutti" o il numero del prompt fino a cui contano}},
                  oppure {{"tipo": "sedute", "sedute": N}} (la fase dura N sedute),
      "nota": "una riga per chi fa la fase"}}],
  "misura": solo per i tipi semplici e per catena: {{"minuti": 0, "intervallo": 0, "pausa": 0, "prove": 0}},
  "criterio_padronanza": null oppure {{"soglia": 0, "unita": uno fra {_elenco(UNITA)}, "verso": "almeno" o "alpiu",
                          "sedute": 0, "testo": "il criterio in parole"}},
  "correzione": "", "mantenimento": "", "generalizzazione": "",
  "disegno": uno fra {_elenco(DISEGNI)} o "" (ab, reversal = ABAB, multipla = baseline multiple,
             alternati = trattamenti alternati, criterio = criterio che cambia),
  "catena": solo per catena: {{"modo": uno fra {_elenco(MODI_CATENA)}, "risposte": 0 (risposte corrette di fila
            per passare al passo dopo), "passi": ["i passi della task analysis, in ordine"]}},
  "shaping": solo per shaping: {{"modo": uno fra {_elenco(MODI_SHAPING)}, "dimensione": uno fra
             {_elenco(DIMENSIONI_SHAPING)}, "verso": "sale" o "scende", "passi": [{{"nome": "", "valore": ""}}]}},
  "prove": [{{"campo": "il campo che giustifica, per esempio fasi[2].ritardo", "frase": "…", "pagina": 0,
              "sezione": "Procedure"}}],
  "da_verificare": ["ciò che manca o non entra nei valori ammessi, una cosa per riga"],
  "non_importato": ["ciò che l'articolo descrive ma la scheda non porta: accordo fra osservatori,
                    integrità, risultati, …"]
}}], "motivo": ""}}
"""


def _prompt(a: dict, materiale: str) -> str:
    autori = ", ".join(a["authors"][:8]) or "non indicati"
    contesto = (f"Titolo: {a['title']}\nAutori: {autori}\nAnno: {a.get('year') or 'non indicato'}\n"
                f"Rivista: {a.get('journal') or 'non indicata'}")
    return f"{contesto}\n\n<documento>\n{materiale}\n</documento>\n\n{ISTRUZIONI}"


def _prompt_correzione(prompt: str, risposta: str, problemi: list[str]) -> str:
    return (f"{prompt}\n\nLa tua risposta precedente era:\n<risposta>\n{risposta[:40_000]}\n</risposta>\n\n"
            "Non va bene per questi motivi:\n- " + "\n- ".join(problemi[:30]) +
            "\n\nRiscrivi tutto l'oggetto JSON corretto, con le stesse regole. FORMATO_JSON_SCHEDA.")


def leggi_json(risposta: str) -> dict | None:
    """L'oggetto JSON della risposta (anche dentro un blocco di codice o con testo attorno)."""
    m = re.search(r"\{.*\}", risposta or "", re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return d if isinstance(d, dict) else None


# --------------------------------------------------------------------------- #
# Il controllo della forma
# --------------------------------------------------------------------------- #

class _Controllo:
    """Pulisce una scheda e tiene l'elenco di che cosa non andava."""

    def __init__(self):
        self.problemi: list[str] = []

    def testo(self, v, dove: str, massimo: int = 1000) -> str:
        if v is None:
            return ""
        if not isinstance(v, (str, int, float)) or isinstance(v, bool):
            self.problemi.append(f"{dove}: deve essere un testo")
            return ""
        s = re.sub(r"\s+", " ", str(v)).strip()
        if len(s) > massimo:
            self.problemi.append(f"{dove}: troppo lungo (al massimo {massimo} caratteri)")
            s = s[:massimo].rstrip() + "…"
        return s

    def scelta(self, v, ammessi: list[str], dove: str, vuoto: bool = True) -> str:
        if v in (None, "") and vuoto:
            return ""
        if isinstance(v, str) and v.strip().lower() in ammessi:
            return v.strip().lower()
        self.problemi.append(f"{dove}: «{v}» non è fra i valori ammessi ({_elenco(ammessi)})")
        return ""

    def numero(self, v, dove: str, massimo: float, intero: bool = True) -> int | float:
        if v in (None, ""):
            return 0
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            try:
                v = float(str(v).replace(",", "."))
            except ValueError:
                self.problemi.append(f"{dove}: deve essere un numero")
                return 0
        if v < 0 or v > massimo:
            self.problemi.append(f"{dove}: {v} è fuori dai limiti (da 0 a {massimo})")
            return 0
        return int(round(v)) if intero else (int(v) if float(v).is_integer() else round(float(v), 2))

    def elenco(self, v, dove: str, massimo: int) -> list:
        if v in (None, ""):
            return []
        if not isinstance(v, list):
            self.problemi.append(f"{dove}: deve essere un elenco")
            return []
        if len(v) > massimo:
            self.problemi.append(f"{dove}: al massimo {massimo} elementi, ne ha {len(v)}")
            return v[:massimo]
        return v

    def oggetto(self, v, dove: str) -> dict | None:
        if v in (None, "", {}):
            return None
        if not isinstance(v, dict):
            self.problemi.append(f"{dove}: deve essere un oggetto")
            return None
        return v

    # --- i pezzi ---

    def criterio(self, c, dove: str, strumenti: list[str] | None = None) -> dict | None:
        c = self.oggetto(c, dove)
        if c is None:
            return None
        if c.get("tipo") == "sedute":
            return {"tipo": "sedute", "sedute": self.numero(c.get("sedute"), f"{dove}.sedute", 60) or 1}
        out = {
            "soglia": self.numero(c.get("soglia"), f"{dove}.soglia", 100_000, intero=False),
            "unita": self.scelta(c.get("unita"), UNITA, f"{dove}.unita"),
            "verso": self.scelta(c.get("verso"), VERSI, f"{dove}.verso") or "almeno",
            "sedute": self.numero(c.get("sedute"), f"{dove}.sedute", MAX_SEDUTE_CRITERIO),
        }
        if out["unita"] == "percento" and out["soglia"] > 100:
            self.problemi.append(f"{dove}.soglia: una percentuale non supera 100")
            out["soglia"] = 0
        if strumenti is not None:
            nome = self.testo(c.get("strumento"), f"{dove}.strumento", 120)
            if nome and nome not in strumenti:
                self.problemi.append(f"{dove}.strumento: «{nome}» non è uno strumento della fase")
                nome = ""
            prompt = c.get("prompt", "")
            if prompt not in ("", None, "tutti") and not (isinstance(prompt, int) and 1 <= prompt <= MAX_PROMPT_FASE):
                self.problemi.append(f"{dove}.prompt: vuoto, «tutti» o il numero di un prompt della fase")
                prompt = ""
            out = {"strumento": nome, **out, "prompt": prompt or ""}
        else:
            out["testo"] = self.testo(c.get("testo"), f"{dove}.testo", 300)
        return out

    def strumento(self, s, dove: str) -> dict:
        s = self.oggetto(s, dove) or {}
        tipo = self.scelta(s.get("tipo"), TIPI_STRUMENTO, f"{dove}.tipo", vuoto=False)
        return {
            "tipo": tipo,
            "nome": self.testo(s.get("nome"), f"{dove}.nome", 120),
            "definizione": self.testo(s.get("definizione"), f"{dove}.definizione", 1000),
            **self.numeri(s, dove),
        }

    def numeri(self, s: dict, dove: str) -> dict:
        return {
            "minuti": self.numero(s.get("minuti"), f"{dove}.minuti", MAX_MINUTI),
            "intervallo": self.numero(s.get("intervallo"), f"{dove}.intervallo", 3600),
            "pausa": self.numero(s.get("pausa"), f"{dove}.pausa", 120),
            "prove": self.numero(s.get("prove"), f"{dove}.prove", MAX_PROVE),
        }

    def rinforzo(self, r, dove: str) -> dict | None:
        r = self.oggetto(r, dove)
        if r is None:
            return None
        tipo = self.scelta(r.get("tipo"), RINFORZI, f"{dove}.tipo")
        quale = self.scelta(r.get("quale"), DIFFERENZIALI, f"{dove}.quale") if tipo == "differenziale" else ""
        return {
            "tipo": tipo,
            "quale": quale,
            "base": self.scelta(r.get("base"), BASI, f"{dove}.base"),
            "variabile": bool(r.get("variabile")),
            "numero": self.numero(r.get("numero"), f"{dove}.numero", 999),
            "secondi": self.numero(r.get("secondi"), f"{dove}.secondi", 3600),
            "condizione": self.testo(r.get("condizione"), f"{dove}.condizione", 300),
            "rinforzatore": self.testo(r.get("rinforzatore"), f"{dove}.rinforzatore", 160),
        }

    def fase(self, f, n: int) -> dict:
        dove = f"fasi[{n}]"
        f = self.oggetto(f, dove) or {}
        strumenti = [self.strumento(s, f"{dove}.strumenti[{i}]")
                     for i, s in enumerate(self.elenco(f.get("strumenti"), f"{dove}.strumenti", MAX_STRUMENTI_FASE), 1)]
        strumenti = [s for s in strumenti if s["tipo"]]
        prompt = []
        for i, p in enumerate(self.elenco(f.get("prompt"), f"{dove}.prompt", MAX_PROMPT_FASE), 1):
            p = self.oggetto(p, f"{dove}.prompt[{i}]") or {}
            prompt.append({
                "livello": self.scelta(p.get("livello"), LIVELLI_PROMPT, f"{dove}.prompt[{i}].livello") or "pp",
                "tipo": self.scelta(p.get("tipo"), TIPI_PROMPT, f"{dove}.prompt[{i}].tipo"),
                "descrizione": self.testo(p.get("descrizione"), f"{dove}.prompt[{i}].descrizione", 160),
            })
        sfuma = self.scelta(f.get("sfuma"), SFUMATURE, f"{dove}.sfuma")
        ritardo = self.numero(f.get("ritardo"), f"{dove}.ritardo", MAX_RITARDO) if sfuma in SFUMATURE_CON_RITARDO else 0
        nome = self.testo(f.get("nome"), f"{dove}.nome", 120)
        if not nome:
            self.problemi.append(f"{dove}.nome: manca")
        return {
            "nome": nome or f"Fase {n}",
            "condizione": self.scelta(f.get("condizione"), CONDIZIONI, f"{dove}.condizione"),
            "minuti": self.numero(f.get("minuti"), f"{dove}.minuti", MAX_MINUTI),
            "strumenti": strumenti,
            "prompt": prompt,
            "sfuma": sfuma,
            "ritardo": ritardo,
            "rinforzo": self.rinforzo(f.get("rinforzo"), f"{dove}.rinforzo"),
            "criterio": self.criterio(f.get("criterio"), f"{dove}.criterio", [s["nome"] for s in strumenti]),
            "nota": self.testo(f.get("nota"), f"{dove}.nota", 160),
        }

    def scheda(self, s) -> dict:
        s = self.oggetto(s, "scheda") or {}
        tipo = self.scelta(s.get("tipo"), TIPI_MISURA, "tipo", vuoto=False)
        titolo = self.testo(s.get("titolo"), "titolo", 160)
        if not titolo:
            self.problemi.append("titolo: manca")
        target = self.oggetto(s.get("target"), "target") or {}
        out = {
            "titolo": titolo,
            "area": self.scelta(s.get("area"), AREE, "area") or "altro",
            "obiettivo_lungo": self.testo(s.get("obiettivo_lungo"), "obiettivo_lungo", 500),
            "obiettivo_breve": self.testo(s.get("obiettivo_breve"), "obiettivo_breve", 500),
            "definizione": self.testo(s.get("definizione"), "definizione", 1000),
            "materiali": [self.testo(m, "materiali", 160) for m in self.elenco(s.get("materiali"), "materiali", 20)],
            "tipo": tipo,
        }
        if tipo == "procedura":
            out["avanza"] = self.scelta(s.get("avanza"), AVANZA, "avanza") or "criterio"
        out["target"] = {
            "esempio": target.get("esempio", True) is not False,
            "elenco": [self.testo(t, "target.elenco", 120) for t in self.elenco(target.get("elenco"), "target.elenco", MAX_TARGET)],
        }
        if tipo == "procedura":
            fasi = self.elenco(s.get("fasi"), "fasi", MAX_FASI)
            if not fasi:
                self.problemi.append("fasi: una procedura ha almeno una fase")
            out["fasi"] = [self.fase(f, n) for n, f in enumerate(fasi, 1)]
            if out["avanza"] == "criterio":
                for f in out["fasi"]:
                    f["minuti"] = 0
        else:
            out["misura"] = self.numeri(self.oggetto(s.get("misura"), "misura") or {}, "misura")
        out["criterio_padronanza"] = self.criterio(s.get("criterio_padronanza"), "criterio_padronanza")
        if out["criterio_padronanza"] and out["criterio_padronanza"].get("unita") and tipo in UNITA_PER_TIPO \
                and out["criterio_padronanza"]["unita"] not in UNITA_PER_TIPO[tipo]:
            self.problemi.append(f"criterio_padronanza.unita: per una misura «{tipo}» va bene "
                                 f"{_elenco(UNITA_PER_TIPO[tipo])}")
            out["criterio_padronanza"]["unita"] = ""
        for campo in ("correzione", "mantenimento", "generalizzazione"):
            out[campo] = self.testo(s.get(campo), campo, 600)
        out["disegno"] = self.scelta(s.get("disegno"), DISEGNI, "disegno")
        if tipo == "catena":
            c = self.oggetto(s.get("catena"), "catena") or {}
            out["catena"] = {
                "modo": self.scelta(c.get("modo"), MODI_CATENA, "catena.modo") or "avanti",
                "risposte": self.numero(c.get("risposte"), "catena.risposte", MAX_SEDUTE_CRITERIO),
                "passi": [self.testo(p, "catena.passi", 120) for p in self.elenco(c.get("passi"), "catena.passi", MAX_TARGET)],
            }
        if tipo == "shaping":
            c = self.oggetto(s.get("shaping"), "shaping") or {}
            passi = []
            for i, p in enumerate(self.elenco(c.get("passi"), "shaping.passi", MAX_PASSI), 1):
                p = p if isinstance(p, dict) else {"nome": p}
                passi.append({"nome": self.testo(p.get("nome"), f"shaping.passi[{i}].nome", 120),
                              "valore": self.testo(p.get("valore"), f"shaping.passi[{i}].valore", 60)})
            out["shaping"] = {
                "modo": self.scelta(c.get("modo"), MODI_SHAPING, "shaping.modo") or "topografie",
                "dimensione": self.scelta(c.get("dimensione"), DIMENSIONI_SHAPING, "shaping.dimensione"),
                "verso": self.scelta(c.get("verso"), VERSI_SHAPING, "shaping.verso"),
                "passi": passi,
            }
        prove = []
        for i, p in enumerate(self.elenco(s.get("prove"), "prove", 80), 1):
            p = self.oggetto(p, f"prove[{i}]") or {}
            frase = self.testo(p.get("frase"), f"prove[{i}].frase", 600)
            if not frase:
                continue
            prove.append({"campo": self.testo(p.get("campo"), f"prove[{i}].campo", 120),
                          "frase": frase,
                          "pagina": self.numero(p.get("pagina"), f"prove[{i}].pagina", 2000),
                          "sezione": self.testo(p.get("sezione"), f"prove[{i}].sezione", 80)})
        if not prove:
            self.problemi.append("prove: ogni dato ha bisogno della frase dell'articolo da cui viene")
        out["prove"] = prove
        out["da_verificare"] = [x for x in (self.testo(v, "da_verificare", 400)
                                            for v in self.elenco(s.get("da_verificare"), "da_verificare", 40)) if x]
        out["non_importato"] = [x for x in (self.testo(v, "non_importato", 400)
                                            for v in self.elenco(s.get("non_importato"), "non_importato", 40)) if x]
        return out


def controlla(dati: dict | None) -> tuple[list[dict], str, list[str]]:
    """(schede pulite, motivo se non ce ne sono, problemi trovati). Le schede senza tipo o senza titolo cadono."""
    if not isinstance(dati, dict):
        return [], "", ["la risposta non è un oggetto JSON valido"]
    c = _Controllo()
    grezze = c.elenco(dati.get("schede"), "schede", MAX_SCHEDE)
    schede = []
    for n, s in enumerate(grezze, 1):
        prima = len(c.problemi)
        pulita = c.scheda(s)
        if len(grezze) > 1:  # dice di quale scheda è il problema
            c.problemi[prima:] = [f"scheda {n}, {p}" for p in c.problemi[prima:]]
        pulita["_problemi"] = c.problemi[prima:]
        if pulita["tipo"] and pulita["titolo"]:
            schede.append(pulita)
    motivo = c.testo(dati.get("motivo"), "motivo", 400)
    if not grezze and not motivo:
        c.problemi.append("schede è vuoto ma manca il motivo")
    return schede, motivo, c.problemi


# --------------------------------------------------------------------------- #
# Il controllo delle frasi
# --------------------------------------------------------------------------- #

_SOSTITUZIONI = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "′": "'", "`": "'", "´": "'",
    "“": '"', "”": '"', "„": '"', "″": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "‐": "-", "‑": "-", "−": "-",
    " ": " ", " ": " ", " ": " ",
})


def normalizza(s: str) -> str:
    """Il testo come si confronta: legature sciolte, virgolette e trattini semplici, spazi unici, minuscolo."""
    s = unicodedata.normalize("NFKC", s or "").translate(_SOSTITUZIONI).replace("\u00ad", "")
    s = re.sub(r"(\w)-\s+(\w)", r"\1\2", s)       # parole spezzate a capo rimaste
    s = s.replace("-", "")                           # «identity-match» = «identitymatch» (a capo l'estrazione lo unisce)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s*([/(),.;:])\s*", r"\1", s)     # «8 / 9» e «8/9», «( p» e «(p»
    return s.lower().strip()


def _pezzi(frase: str) -> list[str]:
    return [p for p in (normalizza(x).strip(" .,;:") for x in re.split(r"\.\.\.|…|\[\s*\.\.\.\s*\]", frase)) if p]


def trova(frase: str, pagine: list[dict], pagina: int = 0) -> int | None:
    """La pagina in cui c'è la frase (i pezzi separati da «...» in ordine), prima quella indicata; None se non c'è."""
    pezzi = _pezzi(frase)
    if not pezzi:
        return None
    norm = [(p["n"], normalizza(p["testo"])) for p in pagine]
    ordine = sorted(range(len(norm)), key=lambda i: (norm[i][0] != pagina, i))
    for i in ordine:
        # anche a cavallo con la pagina dopo
        testo = normalizza(pagine[i]["testo"] + "\n" + pagine[i + 1]["testo"]) if i + 1 < len(pagine) else norm[i][1]
        pos = 0
        for pezzo in pezzi:
            k = testo.find(pezzo, pos)
            if k < 0:
                break
            pos = k + len(pezzo)
        else:
            if testo.find(pezzi[0]) < len(norm[i][1]):
                return norm[i][0]
    return None


def controlla_frasi(scheda: dict, pagine: list[dict]) -> int:
    """Segna ogni prova trovata o no; per le frasi assenti aggiunge una riga a «Da verificare». Ritorna le assenti."""
    assenti = 0
    for p in scheda["prove"]:
        n = trova(p["frase"], pagine, p.get("pagina") or 0)
        p["trovata"] = n is not None
        if n is not None:
            p["pagina"] = n
        else:
            assenti += 1
            scheda["da_verificare"].append(
                f"La frase citata per «{p['campo'] or 'un dato'}» non è nel testo dell'articolo: controlla quel dato sull'originale.")
    return assenti


# --------------------------------------------------------------------------- #
# Il file markdown
# --------------------------------------------------------------------------- #

def _stringa(s: str) -> str:
    """Una stringa YAML sempre fra virgolette doppie (la forma JSON è YAML valido)."""
    return json.dumps(s, ensure_ascii=False)


def _scalare(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return _stringa(str(v))


def yaml(v, rientro: int = 0) -> list[str]:
    """Le righe YAML di un dizionario o di un elenco, con chiavi semplici e stringhe tra virgolette."""
    sp = "  " * rientro
    righe: list[str] = []
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(x, dict) and x:
                righe.append(f"{sp}{k}:")
                righe += yaml(x, rientro + 1)
            elif isinstance(x, list) and x:
                righe.append(f"{sp}{k}:")
                righe += yaml(x, rientro + 1)
            else:
                righe.append(f"{sp}{k}: {'{}' if x == {} else '[]' if x == [] else _scalare(x)}")
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, (dict, list)) and x:
                sotto = yaml(x, rientro + 1)
                righe.append(f"{sp}- {sotto[0].lstrip()}")
                righe += sotto[1:]
            else:
                righe.append(f"{sp}- {'{}' if x == {} else '[]' if x == [] else _scalare(x)}")
    return righe


def _dati(scheda: dict, fonte: dict, estrazione: dict) -> dict:
    d = {"scheda": FORMA}
    for k, v in scheda.items():
        if k in ("prove", "da_verificare", "non_importato") or k.startswith("_"):
            continue
        d[k] = v
    d["fonte"] = fonte
    d["estrazione"] = estrazione
    return d


def _cella(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def in_markdown(scheda: dict, fonte: dict, estrazione: dict) -> str:
    righe = ["---", *yaml(_dati(scheda, fonte, estrazione)), "---", "",
             f"# {scheda['titolo']}", "",
             f"*{fonte.get('autori') or 'Autori non indicati'} ({fonte.get('anno') or 's.d.'}). {fonte.get('titolo') or ''}"
             f"{'. ' + fonte['rivista'] if fonte.get('rivista') else ''}.*", "",
             f"> Scheda compilata da {estrazione['motore']} il {estrazione['il'][8:10]}/{estrazione['il'][5:7]}/"
             f"{estrazione['il'][:4]}: è una bozza da rileggere sull'originale prima di usarla.", "",
             "## Prove dall'articolo", "",
             "| Campo | Frase dell'articolo | Dove | Trovata |", "| --- | --- | --- | --- |"]
    for p in scheda["prove"]:
        dove = " · ".join(x for x in (f"p. {p['pagina']}" if p.get("pagina") else "", p.get("sezione") or "") if x)
        righe.append(f"| {_cella(p['campo'])} | \"{_cella(p['frase'])}\" | {_cella(dove)} | "
                     f"{'sì' if p.get('trovata') else '**no**'} |")
    righe += ["", "## Da verificare", ""]
    righe += [f"{i}. {v}" for i, v in enumerate(scheda["da_verificare"], 1)] or ["Niente da segnalare."]
    righe += ["", "## Non importato", ""]
    righe += [f"- {v}" for v in scheda["non_importato"]] or ["Niente."]
    return "\n".join(righe) + "\n"


def _fonte(a: dict) -> dict:
    autori = ", ".join(a["authors"][:12]) + (" et al." if len(a["authors"]) > 12 else "")
    doi = (a.get("doi") or "").strip()
    return {
        "autori": autori,
        "anno": a.get("year") or "",
        "titolo": a.get("title") or "",
        "rivista": a.get("journal") or "",
        "doi": doi,
        "url": f"https://doi.org/{doi}" if doi else (a.get("url") or ""),
    }


# --------------------------------------------------------------------------- #
# Il lavoro
# --------------------------------------------------------------------------- #

def file_schede(cartella: Path) -> list[Path]:
    """I file delle schede di un articolo, in ordine (scheda-procedura.md, -2, -3, …)."""
    def numero(p: Path) -> int:
        m = re.fullmatch(rf"{FILE_BASE}(?:-(\d+))?\.md", p.name)
        return int(m.group(1) or 1) if m else 0
    return sorted((p for p in cartella.glob(f"{FILE_BASE}*.md") if numero(p)), key=numero)


def _nome_file(n: int) -> str:
    return f"{FILE_BASE}.md" if n == 1 else f"{FILE_BASE}-{n}.md"


def compila(uid: str, avanzamento=None) -> dict:
    """Compila le schede di un articolo e le scrive nella sua cartella. Ritorna {"schede": n, "motivo", "file"}."""
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    if avanzamento:
        avanzamento(0.05, "Leggo l'articolo…")
    if not lib.trova_pdf(cartella):
        raise ErroreMotore("altro", "Per la scheda serve il PDF: la procedura sta nel Metodo, non nell'abstract.")
    d = tx.estrai(cartella)
    if d.get("scansionato") or not d.get("pagine"):
        raise ErroreMotore("altro", "Questo PDF è una scansione senza testo: la scheda ha bisogno del testo "
                                    "per controllare le frasi citate.")
    pagine = tx.senza_bibliografia(d["pagine"])
    prompt = _prompt(a, tx.con_pagine(pagine, MAX_TESTO))
    motore = motori.attivo()
    if avanzamento:
        avanzamento(0.15, f"{motore.nome} sta leggendo il Metodo e compila la scheda…")
    risposta = motore.chiedi(prompt, timeout=TEMPO_MASSIMO, etichetta=f"scheda procedura · {a['title'][:70]}")
    schede, motivo, problemi = controlla(leggi_json(risposta))
    if problemi:
        if avanzamento:
            avanzamento(0.55, f"Qualcosa non torna ({len(problemi)} punti): chiedo di correggere…")
        risposta = motore.chiedi(_prompt_correzione(prompt, risposta, problemi), timeout=TEMPO_MASSIMO,
                                 etichetta=f"scheda procedura, correzione · {a['title'][:60]}")
        nuove, nuovo_motivo, problemi = controlla(leggi_json(risposta))
        if nuove or nuovo_motivo or not schede:
            schede, motivo = nuove, nuovo_motivo
    if not schede and not motivo:
        raise ErroreMotore("altro", "La risposta non aveva la forma della scheda nemmeno al secondo tentativo. "
                                    "Riprova, o prova un altro articolo.")
    if avanzamento:
        avanzamento(0.85, "Controllo le frasi citate nel testo…")
    adesso = _ora()
    modello = motori.scelta_claude()[0] if motore.nome == "Claude" else ""
    estrazione = {"agente": VERSIONE_AGENTE, "motore": motore.nome, "modello": modello or "predefinito",
                  "il": adesso[:10], "rivista_da": ""}
    fonte = _fonte(a)
    for vecchio in file_schede(cartella):  # sono file nostri, rifatti da capo
        vecchio.unlink()
    nomi, assenti = [], 0
    for n, s in enumerate(schede, 1):
        for p in s.pop("_problemi", []):
            s["da_verificare"].append(f"Valore tolto perché fuori dalla forma della scheda: {p}.")
        assenti += controlla_frasi(s, pagine)
        (cartella / _nome_file(n)).write_text(in_markdown(s, fonte, estrazione), encoding="utf-8")
        nomi.append(_nome_file(n))
    meta = lib.leggi_meta(cartella)
    meta["scheda_procedura"] = {"creato": adesso, "motore": motore.nome, "schede": len(schede),
                                "frasi_assenti": assenti, "motivo": motivo if not schede else ""}
    lib.scrivi_meta(cartella, meta)
    lib.registra(cartella, meta)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"schede": len(schede), "motivo": motivo if not schede else "", "file": nomi, "frasi_assenti": assenti}


def leggi_file(testo_md: str) -> tuple[str, str]:
    """(dati YAML, resto del file) di una scheda."""
    m = re.match(r"---\n(.*?)\n---\n?(.*)", testo_md, re.DOTALL)
    return (m.group(1), m.group(2)) if m else ("", testo_md)
