"""Diagonal de Manutenção: as inspeções de cada avião nos próximos doze meses, por base,
com quem para em cada mês. Desde 02/01/2027 usa a mesma conta do Dashboard
(data/frota.linha_do_tempo), então as duas telas dizem sempre a mesma coisa.
O cálculo fica em data/diagonal.py e a tela em components/diagonal/.
Ver 00_Instrucoes/diagonal_manutencao.md.
"""

import pandas as pd
import streamlit as st

from shared import horario
from coordenadoria.components.diagonal import diagonal
from coordenadoria.data.carregar_dados import carregar_datas_fontes, carregar_tratamentos
from coordenadoria.data.diagonal import montar_diagonal, tabela
from coordenadoria.secoes.dashboard_geral import abrir_ficha


def render(dados):
    st.title("Diagonal de Manutenção")
    painel = montar_diagonal(dados, carregar_tratamentos(), horario.hoje_br(), carregar_datas_fontes())
    if painel is None:
        st.info("Nenhum relatório de disponibilidade carregado ainda.")
        return
    clicado = diagonal(painel)
    if clicado:
        abrir_ficha(clicado)
        st.rerun()
    with st.expander("Ver as inspeções em tabela"):
        st.dataframe(pd.DataFrame(tabela(painel)), hide_index=True, width="stretch")
