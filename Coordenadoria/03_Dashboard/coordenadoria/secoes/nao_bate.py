"""Página "O que não bate" — DPEs, emergências de todos os provedores e a
diária mais recente, cruzados. Só mostra o fato; não altera nenhuma fonte.
Regras em coordenadoria/data/cruzamento.py.
"""

from collections import Counter
from html import escape

import pandas as pd
import streamlit as st

from shared import horario
from coordenadoria.components.paleta import SECONDARY
from coordenadoria.data import cruzamento, faltas
from coordenadoria.data.carregar_dados import carregar_emergencias_completas


def render(dados):
    st.title("O que não bate")
    st.caption("Cruzamento da disponibilidade diária mais recente com a planilha de emergências, de todos os provedores, e com a RAC.")

    relatorios, aeronaves = dados["disp_relatorios"], dados["disp_aeronaves"]
    if relatorios.empty or aeronaves.empty:
        st.info("Nenhum relatório de disponibilidade carregado ainda.")
        return
    tabela, buscada = carregar_emergencias_completas()
    if tabela.empty:
        st.warning("A planilha de emergências não foi carregada; o cruzamento abaixo usa só a diária.")

    hoje = horario.hoje_br()
    emergencias = cruzamento.ler_emergencias(tabela)
    dias = cruzamento.frota_por_dia(aeronaves)
    ultimo = max(d for d in dias if d <= hoje)
    resumo = relatorios[relatorios["data_referencia"].dt.date == ultimo].iloc[-1].to_dict()
    _, achados = cruzamento.cruzar(dias, resumo, emergencias, hoje)
    achados += faltas.achados_rac(dados.get("rac_pendencias"), emergencias, faltas.ler_siloms(dados["montagem"]["siloms"]),
                                  {m: a["unidade"] for m, a in dias[ultimo].items()}, hoje)

    abertas = cruzamento.abertas(emergencias)
    frota = [e for e in abertas if e["aeronave"] not in cruzamento.MONTAGEM]
    vencidas = [e for e in frota if e["prazo"] and e["prazo"] < hoje]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Diferenças", len(achados))
    c2.metric("Aeronaves citadas", len({a["aeronave"] for a in achados if a["aeronave"]}))
    c3.metric("Emergências abertas", len(frota), help="Fora das aeronaves em montagem (2726, 2728, 2730 e 2734).")
    c4.metric("Com prazo vencido", len(vencidas), help="Entre as emergências abertas fora da montagem.")
    st.caption(f"Diária de {ultimo:%d/%m/%Y}" + (
        f" · planilha de emergências buscada em {pd.Timestamp(buscada):%d/%m/%Y %H:%M}" if buscada else ""))

    st.divider()
    titulos = list(dict.fromkeys(a["titulo"] for a in achados))
    c1, c2 = st.columns(2)
    unidade = c1.selectbox("Unidade", ["Todas", *sorted({a["unidade"] for a in achados if a["unidade"]})], key="nb_unidade")
    tipo = c2.selectbox("Tipo", ["Todos", *titulos], key="nb_tipo")
    visiveis = [a for a in achados if unidade in ("Todas", a["unidade"]) and tipo in ("Todos", a["titulo"])]
    if not visiveis:
        st.success("Nada fora do lugar neste filtro.")
    for a in visiveis:
        borda = "borda-critica" if a["regra"] in cruzamento.GRAVES else "borda-atencao"
        quem = f"FAB {a['aeronave']} · {a['unidade']}" if a["aeronave"] else "Geral"
        st.markdown(
            f'<div class="coord-card {borda}"><b>{escape(quem)}</b> '
            f'<span style="color:{SECONDARY};">· {escape(a["titulo"])}</span>'
            f'<div style="margin-top:0.3rem;font-size:0.88rem;">{escape(a["fato"])}</div></div>',
            unsafe_allow_html=True)

    st.divider()
    st.subheader("Emergências abertas por provedor")
    montagem = Counter(e["provedor"] for e in abertas if e["aeronave"] in cruzamento.MONTAGEM)
    fora, atraso = Counter(e["provedor"] for e in frota), Counter(e["provedor"] for e in vencidas)
    st.dataframe(pd.DataFrame([
        {"Provedor": p, "Resto da frota": fora[p], "Prazo vencido": atraso[p], "Em montagem": montagem[p]}
        for p in sorted(set(fora) | set(montagem), key=lambda p: -fora[p])]), hide_index=True, width="stretch")
    with st.expander(f"Ver as {len(frota)} emergências abertas fora da montagem"):
        st.dataframe(pd.DataFrame([
            {"Aeronave": e["aeronave"], "Tipo": e["tipo"], "Emergência": e["numero"], "Item": e["item"],
             "Provedor": e["provedor"], "Prazo": e["prazo"], "DPE": e["dpe"]}
            for e in sorted(frota, key=lambda e: (e["aeronave"], e["numero"]))]),
            hide_index=True, width="stretch",
            column_config={c: st.column_config.DateColumn(format="DD/MM/YYYY") for c in ("Prazo", "DPE")})
