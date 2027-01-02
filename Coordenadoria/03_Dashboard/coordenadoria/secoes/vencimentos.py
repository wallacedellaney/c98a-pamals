"""Página Vencimentos: o que venceu, o que vence logo e o que precisa conferir, por base
e avião, juntando a lista de cada base e a planilha do TMOT (refeita em 02/01/2027). O
cálculo fica em data/vencimentos.py e a tela em components/vencimentos/. Ver
00_Instrucoes/vencimentos.md.
"""

import streamlit as st

from shared import horario
from coordenadoria.components.vencimentos import vencimentos
from coordenadoria.data.carregar_dados import carregar_tratamentos
from coordenadoria.data.vencimentos import montar, situacao
from coordenadoria.secoes.dashboard_geral import abrir_ficha
from coordenadoria.utils import VENCIMENTOS_PLANILHA_URL

COLUNAS = {"matricula": "Avião", "operador": "Operador", "nomenclatura": "Item", "inspecao": "Inspeção", "pn": "PN", "sn": "SN",
           "tipo_vencimento": "Tipo", "disponibilidade_valor": "Falta (h, pousos ou dias)", "data_vencimento": "Data prevista", "situacao": "Situação"}


def render(dados):
    st.title("Vencimentos")
    hoje = horario.hoje_br()
    painel = montar(dados, hoje, carregar_tratamentos())
    if painel is None:
        st.info("Nenhum relatório de disponibilidade carregado ainda.")
        return
    clicado = vencimentos(painel)
    if clicado:
        abrir_ficha(clicado)
        st.rerun()
    for titulo, chave, lida in (("Lista completa das bases", "venc_operadores", "venc_operadores_atualizado_em"), ("Lista completa do TMOT", "venc_tmot", "venc_atualizado_em")):
        tabela = dados[chave]
        if tabela.empty:
            continue
        with st.expander(f"{titulo} ({len(tabela)} itens)"):
            if chave == "venc_tmot":
                st.link_button("Abrir a planilha do TMOT", VENCIMENTOS_PLANILHA_URL)
            if dados[lida]:
                st.caption(f"Lida em {horario.fromtimestamp_br(dados[lida]):%d/%m/%Y %H:%M}.")
            tabela = tabela.assign(situacao=[situacao(r, hoje) for r in tabela.to_dict("records")])
            tabela = tabela[[c for c in COLUNAS if c in tabela]].rename(columns=COLUNAS).sort_values(["Avião", "Data prevista"])
            st.dataframe(tabela, hide_index=True, width="stretch", column_config={"Data prevista": st.column_config.DateColumn(format="DD/MM/YYYY")})
