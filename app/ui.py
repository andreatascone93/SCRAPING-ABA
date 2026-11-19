"""Interfaccia di ABA Libreria (Streamlit). Avvio: `uv run streamlit run app/ui.py`."""

from __future__ import annotations

import logging
import subprocess
import sys
import tempfile
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import importa  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import ricerca  # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)

st.set_page_config(page_title="ABA Libreria", page_icon="📚", layout="wide")

NUOVO_TOPIC = "➕ Nuovo topic…"

cerca_titolo = st.cache_data(ttl=3600, show_spinner=False)(importa.crossref_titolo)
cerca_doi = st.cache_data(ttl=3600, show_spinner=False)(importa.crossref_doi)
TUTTI = "📚 Tutti gli articoli"
VERIFICA = "⚠️ Da verificare"
PROCURARE = "📥 Da procurare"


def apri(percorso: Path, nel_finder: bool = False) -> None:
    if nel_finder:
        subprocess.run(["open", "-R", str(percorso)], check=False)
    else:
        subprocess.run(["open", "-a", "Preview", str(percorso)], check=False)


def autori_testo(autori: list[str], max_n: int = 3) -> str:
    if len(autori) > max_n:
        return ", ".join(autori[:max_n]) + " et al."
    return ", ".join(autori)


# --------------------------------------------------------------------------- #
# Avvio: assicura che il catalogo esista
# --------------------------------------------------------------------------- #
if not lib.DB_PATH.exists():
    lib.ricostruisci_catalogo()

filtri = lib.valori_filtri()
topics = lib.elenco_topic()

# --------------------------------------------------------------------------- #
# Barra laterale
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.title("📚 ABA Libreria")
    st.caption(f"{filtri['totale']} articoli in libreria")

    voci = [TUTTI]
    if filtri["n_verifica"]:
        voci.append(VERIFICA)
    if filtri["n_procurare"]:
        voci.append(PROCURARE)
    voci += topics
    etichette = {
        TUTTI: f"{TUTTI} ({filtri['totale']})",
        VERIFICA: f"{VERIFICA} ({filtri['n_verifica']})",
        PROCURARE: f"{PROCURARE} ({filtri['n_procurare']})",
        **{t: f"📁 {t} ({filtri['conteggi'].get(t, 0)})" for t in topics},
    }
    if st.session_state.get("topic_scelto") not in voci:
        st.session_state.pop("topic_scelto", None)
    scelta = st.radio("Topic", voci, format_func=lambda v: etichette[v], key="topic_scelto")

    with st.expander("➕ Crea un nuovo topic"):
        nuovo = st.text_input("Nome del topic", key="nuovo_topic_sidebar")
        if st.button("Crea topic") and nuovo.strip():
            lib.crea_topic(nuovo)
            st.rerun()

    st.divider()
    testo = st.text_input("🔎 Cerca", placeholder="titolo, autore, abstract, DOI…")
    tag_scelti = st.multiselect("🏷️ Tag (tutti quelli scelti)", filtri["tags"])
    riviste_scelte = st.multiselect("📰 Rivista", filtri["riviste"])
    anni = None
    a_min, a_max = filtri["anni"]
    if a_min and a_max and a_min < a_max:
        anni = st.slider("📅 Anno", int(a_min), int(a_max), (int(a_min), int(a_max)))

    st.divider()
    if st.button("🔄 Ricostruisci catalogo", help="Rilegge tutte le cartelle della libreria e ricrea l'indice"):
        n = lib.ricostruisci_catalogo()
        st.toast(f"Catalogo ricostruito: {n} articoli")
        st.rerun()
    if st.button("📂 Apri la cartella Libreria"):
        subprocess.run(["open", str(lib.LIBRERIA)], check=False)

    with st.expander("⚙️ Impostazioni"):
        imp = impostazioni.leggi()
        email = st.text_input(
            "Email per Unpaywall", value=imp["email_unpaywall"],
            help="Unpaywall trova copie gratuite e legali dei PDF. Il servizio è gratuito ma chiede "
                 "un indirizzo email in ogni richiesta (non invia nulla, serve solo a identificarti). "
                 "Se lasci vuoto, Unpaywall viene saltato.",
        )
        chiave = st.text_input(
            "Chiave API OpenAlex (facoltativa)", value=imp["openalex_api_key"], type="password",
            help="Senza chiave OpenAlex a volte limita le ricerche. Una chiave gratuita si ottiene su "
                 "openalex.org/settings/api.",
        )
        if st.button("Salva impostazioni"):
            impostazioni.salva({"email_unpaywall": email.strip(), "openalex_api_key": chiave.strip()})
            st.toast("Impostazioni salvate ✅")

# --------------------------------------------------------------------------- #
# Schede principali
# --------------------------------------------------------------------------- #
tab_articoli, tab_importa, tab_cerca, tab_sintesi = st.tabs(
    ["📄 Articoli", "📥 Importa PDF", "🌐 Cerca nuovi articoli", "✨ Sintesi con Gemini"]
)

# ---------------------------- Articoli ------------------------------------- #
with tab_articoli:
    articoli = lib.cerca_articoli(
        topic=None if scelta in (TUTTI, VERIFICA, PROCURARE) else scelta,
        tags=tag_scelti,
        anni=anni,
        riviste=riviste_scelte,
        testo=testo,
        solo_da_verificare=(scelta == VERIFICA),
        solo_da_procurare=(scelta == PROCURARE),
    )
    st.subheader(etichette.get(scelta, scelta))

    if not articoli:
        st.info("Nessun articolo con questi filtri.")
    else:
        tabella = [
            {
                "": "⚠️" if a["da_verificare"] else ("📥" if a["da_procurare"] else ""),
                "Anno": str(a["year"] or ""),
                "Autori": autori_testo(a["authors"], 2),
                "Titolo": a["title"],
                "Rivista": a["journal"] or "",
                "Topic": a["topic"],
                "Tag": ", ".join(a["tags"]),
                "Link": f"https://doi.org/{a['doi']}" if a["doi"] else None,
            }
            for a in articoli
        ]
        sel = st.dataframe(
            tabella,
            hide_index=True,
            width="stretch",
            on_select="rerun",
            selection_mode="single-row",
            height=min(38 + 35 * len(tabella), 420),
            column_config={
                "": st.column_config.TextColumn(width=30),
                "Anno": st.column_config.TextColumn(width=60),
                "Link": st.column_config.LinkColumn("DOI", display_text="apri ↗", width=70),
            },
        )
        righe = sel.selection.rows if sel else []
        if not righe:
            st.caption("👆 Clicca su una riga per vedere i dettagli dell'articolo.")
        else:
            art = articoli[righe[0]]
            cartella = lib.LIBRERIA / art["cartella"]
            pdf = lib.trova_pdf(cartella)
            st.divider()

            if art["da_verificare"]:
                st.warning(
                    "**Articolo da verificare**: non sono riuscito a riconoscerlo con sicurezza. "
                    "Scegli la corrispondenza giusta qui sotto oppure completa i dati a mano e conferma."
                )

            st.markdown(f"### {art['title']}")
            st.markdown(f"**{autori_testo(art['authors'], 8)}**")
            info = " · ".join(str(x) for x in (art["year"], art["journal"]) if x)
            if info:
                st.markdown(info)
            if art["doi"]:
                st.markdown(f"DOI: [{art['doi']}](https://doi.org/{art['doi']})")
            pmcid = lib.leggi_meta(cartella).get("pmcid")
            if pmcid:
                st.markdown(f"Gratis su PubMed Central: [{pmcid}](https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/)")

            c1, c2, _ = st.columns([1, 1, 3])
            if pdf and c1.button("📖 Apri PDF in Anteprima", key=f"apri_{art['id']}"):
                apri(pdf)
            if c2.button("📂 Mostra nel Finder", key=f"finder_{art['id']}"):
                apri(pdf or cartella, nel_finder=True)

            if not pdf:
                with st.container(border=True):
                    st.markdown("#### 📥 PDF da procurare")
                    st.write(
                        "Non ho potuto scaricare automaticamente una copia gratuita e legale di questo articolo. "
                        "Puoi scaricarlo dal sito dell'editore (link DOI qui sopra), chiederlo agli autori o a una "
                        "biblioteca, poi trascinarlo qui sotto."
                    )
                    if pmcid:
                        st.info(f"👉 Questo articolo si legge gratis su PubMed Central: apri il link {pmcid} qui sopra, "
                                "scarica il PDF dal sito e trascinalo qui.")
                    caricato = st.file_uploader("Trascina qui il PDF di questo articolo", type=["pdf"],
                                                key=f"allega_{art['id']}")
                    if caricato is not None and st.button("📎 Allega PDF", key=f"allega_btn_{art['id']}", type="primary"):
                        with tempfile.TemporaryDirectory() as tmp:
                            p = Path(tmp) / "allegato.pdf"
                            p.write_bytes(caricato.getbuffer())
                            if not p.read_bytes()[:1024].count(b"%PDF-"):
                                st.error("Il file non sembra un PDF valido.")
                            else:
                                lib.allega_pdf(art["cartella"], p, importa.hash_file(p))
                                st.toast("PDF allegato ✅")
                                st.rerun()

            if art["abstract"]:
                with st.expander("Abstract", expanded=True):
                    st.write(art["abstract"])

            # ---- Verifica: candidati Crossref ----
            if art["da_verificare"]:
                with st.container(border=True):
                    st.markdown("#### 🔍 Riconosci l'articolo")
                    q = st.text_input("Titolo da cercare", value=art["title"] or "", key=f"q_{art['id']}")
                    doi_manuale = st.text_input("…oppure incolla il DOI", key=f"doi_{art['id']}")
                    candidati = []
                    if doi_manuale.strip():
                        item = cerca_doi(doi_manuale.strip().removeprefix("https://doi.org/"))
                        candidati = [item] if item else []
                        if not item:
                            st.error("DOI non trovato su Crossref.")
                    elif q.strip():
                        with st.spinner("Cerco su Crossref…"):
                            candidati = cerca_titolo(q)
                    for i, item in enumerate(candidati[:5]):
                        m = importa.meta_da_crossref(item)
                        s = importa.somiglianza(m["title"], q)
                        cc1, cc2 = st.columns([5, 1])
                        cc1.markdown(
                            f"**{m['title']}** — {autori_testo(lib.nomi_autori(m['authors']), 3)} "
                            f"({m['year'] or 's.d.'}), *{m['journal']}* · somiglianza {s:.0%}"
                        )
                        if cc2.button("✅ È questo", key=f"usa_{art['id']}_{i}"):
                            if dup := lib.esiste_duplicato(m["doi"], None):
                                st.error(f"Questo articolo è già in libreria: {dup}")
                            else:
                                lib.aggiorna_articolo(art["cartella"], {**m, "da_verificare": False,
                                                                        "match": "Confermato manualmente"})
                                st.toast("Articolo riconosciuto e spostato nella libreria ✅")
                                st.rerun()

            # ---- Modifica topic, tag e dati ----
            with st.form(key=f"form_{art['id']}"):
                st.markdown("#### ✏️ Topic e tag")
                opzioni_topic = topics + [NUOVO_TOPIC]
                idx = opzioni_topic.index(art["topic"]) if art["topic"] in opzioni_topic else 0
                f1, f2 = st.columns(2)
                topic_sel = f1.selectbox("Topic (cartella)", opzioni_topic, index=idx)
                topic_nuovo = f2.text_input("Nome del nuovo topic (se scegli “Nuovo topic”)")
                tag_sel = st.multiselect(
                    "Tag (puoi scriverne di nuovi e premere Invio)",
                    options=sorted(set(filtri["tags"]) | set(art["tags"]), key=str.lower),
                    default=art["tags"],
                    accept_new_options=True,
                )
                with st.expander("Modifica dati bibliografici"):
                    titolo = st.text_input("Titolo", value=art["title"] or "")
                    autori = st.text_area(
                        "Autori (uno per riga, es. “Mario Rossi”)", value="\n".join(art["authors"])
                    )
                    g1, g2, g3 = st.columns([1, 2, 2])
                    anno = g1.text_input("Anno", value=str(art["year"] or ""))
                    rivista = g2.text_input("Rivista", value=art["journal"] or "")
                    doi = g3.text_input("DOI", value=art["doi"] or "")
                conferma = False
                if art["da_verificare"]:
                    conferma = st.checkbox("Ho controllato i dati: sposta l'articolo nella libreria")
                if st.form_submit_button("💾 Salva modifiche", type="primary"):
                    topic_finale = topic_nuovo.strip() if topic_sel == NUOVO_TOPIC else topic_sel
                    if not topic_finale:
                        st.error("Scrivi il nome del nuovo topic.")
                    else:
                        modifiche = {
                            "topic": lib.crea_topic(topic_finale),
                            "tags": sorted({t.strip() for t in tag_sel if t.strip()}, key=str.lower),
                            "title": titolo.strip(),
                            "authors": [a.strip() for a in autori.splitlines() if a.strip()],
                            "year": int(anno) if anno.strip().isdigit() else None,
                            "journal": rivista.strip(),
                            "doi": doi.strip().lower() or None,
                        }
                        if conferma:
                            modifiche["da_verificare"] = False
                        lib.aggiorna_articolo(art["cartella"], modifiche)
                        st.toast("Modifiche salvate ✅")
                        st.rerun()

            with st.expander("ℹ️ Dettagli tecnici"):
                meta = lib.leggi_meta(cartella)
                st.write(f"Cartella: `{art['cartella']}`")
                st.write(f"Fonte: {meta.get('source', '')} · importato il {meta.get('imported_at', '')}")
                st.write(f"File originale: {meta.get('original_filename', '')}")
                st.write(f"Riconoscimento: {meta.get('match', '')}")
                if meta.get("search_query"):
                    st.write(f"Trovato cercando: “{meta['search_query']}”")
                if meta.get("oa_url"):
                    st.write(f"PDF scaricato da: {meta['oa_url']}")

# ---------------------------- Importa -------------------------------------- #
with tab_importa:
    st.subheader("📥 Importa nuovi PDF")
    st.write(
        "Trascina qui i PDF. Li riconosco tramite DOI o titolo (Crossref), li copio nella libreria "
        "e li rinomino. I file originali non vengono mai modificati né cancellati."
    )
    f1, f2 = st.columns(2)
    dest_topic = f1.selectbox("Metti gli articoli nel topic", topics, key="imp_topic")
    dest_tags = f2.multiselect("Tag da aggiungere", filtri["tags"], accept_new_options=True, key="imp_tags")
    files = st.file_uploader("PDF da importare", type=["pdf"], accept_multiple_files=True)
    if files and st.button("Importa", type="primary"):
        barra = st.progress(0.0)
        esiti = []
        with tempfile.TemporaryDirectory() as tmp:
            for i, f in enumerate(files, 1):
                barra.progress(i / len(files), text=f"Analizzo {f.name}…")
                p = Path(tmp) / f"upload_{i}.pdf"
                p.write_bytes(f.getbuffer())
                esiti.append(importa.importa_pdf(p, topic=dest_topic, tags=dest_tags,
                                                 fonte="Caricato dall'app", nome_originale=f.name))
        barra.empty()
        icone = {"importato": "✅", "da verificare": "⚠️", "duplicato": "♻️", "errore": "❌"}
        for e in esiti:
            st.write(f"{icone.get(e.stato, '')} **{e.file}** — {e.stato}: {e.dettaglio}")
        st.info("Gli articoli “da verificare” li trovi nella barra laterale, sotto “⚠️ Da verificare”.")

# ---------------------------- Segnaposto ----------------------------------- #
with tab_cerca:
    st.subheader("🌐 Cerca nuovi articoli")
    st.caption(
        "Cerco su PubMed, OpenAlex, ERIC e Crossref. Scarico solo i PDF disponibili gratuitamente e "
        "legalmente (open access); gli altri vengono salvati come schede “da procurare”."
    )
    with st.form("form_ricerca"):
        q = st.text_input("Cosa cerchi (meglio in inglese)", placeholder="es. vocal stereotypy, intraverbal, PFA")
        r1, r2 = st.columns(2)
        dest = r1.selectbox("Salva nel topic", topics + [NUOVO_TOPIC])
        dest_nuovo = r2.text_input("Nome del nuovo topic (se scegli “Nuovo topic”)")
        r3, r4 = st.columns([3, 1])
        anni_r = r3.slider("Anni di pubblicazione", 1960, 2026, (2000, 2026))
        n_max = r4.number_input("Risultati per fonte", 5, 200, 50, step=5)
        fonti_scelte = st.multiselect("Fonti", ricerca.FONTI, default=ricerca.FONTI)
        solo_aba = st.checkbox(
            "Solo riviste ABA",
            help="JABA, JEAB, Behavior Analysis in Practice, The Analysis of Verbal Behavior, Behavioral "
                 "Interventions, Perspectives on Behavior Science / The Behavior Analyst, Behavior "
                 "Modification, Education and Treatment of Children",
        )
        filtro = st.checkbox("Solo risultati pertinenti (tutte le parole nel titolo o nell'abstract)", value=True)
        avvia = st.form_submit_button("🔎 Cerca", type="primary")

    if avvia:
        topic_dest = dest_nuovo.strip() if dest == NUOVO_TOPIC else dest
        if not q.strip():
            st.error("Scrivi cosa cercare.")
        elif not topic_dest:
            st.error("Scrivi il nome del nuovo topic.")
        elif not fonti_scelte:
            st.error("Scegli almeno una fonte.")
        else:
            barra = st.progress(0.0, text="Inizio la ricerca…")
            risultati, errori = ricerca.cerca(q.strip(), anni_r, int(n_max), fonti_scelte, solo_aba,
                                              avanzamento=lambda f, m: barra.progress(f, text=m),
                                              filtro_pertinenza=filtro)
            barra.empty()
            st.session_state["ricerca"] = {"q": q.strip(), "topic": topic_dest, "risultati": risultati,
                                           "errori": errori}
            st.session_state.pop("esiti_ricerca", None)

    stato = st.session_state.get("ricerca")
    if stato:
        if n_filtrati := stato["errori"].get("_filtrati"):
            st.caption(f"Ho escluso {n_filtrati} risultati non pertinenti (le parole cercate non compaiono nel titolo né nell'abstract).")
        for fonte, err in stato["errori"].items():
            if fonte.startswith("_"):
                continue
            st.warning(f"**{fonte}** non ha risposto: {err}")
        risultati = stato["risultati"]
        n_oa = sum(r.is_oa for r in risultati)
        n_lib = sum(bool(r.in_libreria) for r in risultati)
        st.markdown(
            f"**{len(risultati)} articoli trovati** per “{stato['q']}” · 🟢 {n_oa} con PDF libero · "
            f"📚 {n_lib} già in libreria · destinazione: 📁 **{stato['topic']}**"
        )
        if risultati:
            righe = [
                {
                    "Aggiungi": r.is_oa and not r.in_libreria,
                    "PDF": "🟢 libero" if r.is_oa else ("🟡 PMC, a mano" if r.pmcid else "🔒"),
                    "In libreria": "📚 sì" if r.in_libreria else "",
                    "Anno": str(r.year or ""),
                    "Titolo": r.title,
                    "Autori": autori_testo(lib.nomi_autori(r.authors), 2),
                    "Rivista": r.journal,
                    "Fonti": ", ".join(r.fonti),
                    "DOI": f"https://doi.org/{r.doi}" if r.doi else None,
                }
                for r in risultati
            ]
            modificata = st.data_editor(
                righe, hide_index=True, width="stretch", height=min(38 + 35 * len(righe), 460),
                disabled=["PDF", "In libreria", "Anno", "Titolo", "Autori", "Rivista", "Fonti", "DOI"],
                column_config={
                    "Aggiungi": st.column_config.CheckboxColumn(width=70),
                    "DOI": st.column_config.LinkColumn(display_text="apri ↗", width=70),
                    "Anno": st.column_config.TextColumn(width=55),
                },
                key=f"editor_{stato['q']}_{len(risultati)}",
            )
            scelti = [r for r, riga in zip(risultati, modificata) if riga["Aggiungi"]]

            with st.expander("📖 Leggi un abstract"):
                idx = st.selectbox("Articolo", range(len(risultati)),
                                   format_func=lambda i: f"{risultati[i].year or ''} · {risultati[i].title[:110]}")
                st.write(risultati[idx].abstract or "_Abstract non disponibile._")

            tag_ric = st.multiselect("Tag da assegnare", sorted(set(filtri["tags"]) | {stato["q"]}),
                                     default=[stato["q"]], accept_new_options=True, key="tag_ricerca")
            n_chiusi = sum(not r.is_oa for r in scelti)
            st.caption(
                "🟢 libero = scarico io il PDF · 🟡 PMC, a mano = gratis su PubMed Central ma va scaricato dal "
                "sito (salvo la scheda col link) · 🔒 = a pagamento, salvo solo la scheda"
            )
            st.caption(
                f"Selezionati: {len(scelti)}"
                + (f" (di cui {n_chiusi} senza PDF libero: verranno salvati come “da procurare”)" if n_chiusi else "")
            )
            if st.button(f"📚 Aggiungi alla libreria ({len(scelti)})", type="primary", disabled=not scelti):
                lib.crea_topic(stato["topic"])
                barra = st.progress(0.0, text="Scarico i PDF…")
                st.session_state["esiti_ricerca"] = ricerca.aggiungi_risultati(
                    scelti, lib.pulisci_nome(stato["topic"]), tag_ric, stato["q"],
                    avanzamento=lambda f, m: barra.progress(f, text=m),
                )
                barra.empty()
                # aggiorna "in libreria" nei risultati mostrati
                titoli = ricerca.titoli_libreria()
                for r in risultati:
                    r.in_libreria = lib.esiste_duplicato(r.doi, None) or titoli.get(importa.normalizza(r.title), "")
                st.rerun()

        esiti = st.session_state.get("esiti_ricerca")
        if esiti:
            from collections import Counter
            conta = Counter(e["stato"] for e in esiti)
            st.success(
                f"Fatto: 🟢 {conta.get('scaricato', 0)} PDF scaricati · 📥 {conta.get('da procurare', 0)} da procurare"
                f" · 📚 {conta.get('già in libreria', 0)} già presenti · ❌ {conta.get('errore', 0)} errori"
            )
            icone = {"scaricato": "🟢", "da procurare": "📥", "già in libreria": "📚", "errore": "❌"}
            with st.expander("Dettaglio"):
                for e in esiti:
                    st.write(f"{icone.get(e['stato'], '')} **{e['titolo']}** — {e['stato']}")

with tab_sintesi:
    st.subheader("✨ Sintesi con Gemini")
    st.info("In arrivo (passo 3): sintesi degli articoli con il modello che preferisci.")
    st.button("Genera sintesi", disabled=True)
