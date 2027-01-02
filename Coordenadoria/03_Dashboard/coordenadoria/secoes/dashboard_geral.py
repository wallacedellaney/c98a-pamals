"""Dashboard da Coordenadoria: a frota agrupada por base, com todos os aviões à
vista, a diagonal de cada base e a ficha completa ao clicar. Pedido do Wallace
em 01/01/2027, para a reunião de análise crítica de segunda e quinta.
O cálculo fica em data/frota.py e a tela em components/painel_frota/.
Ver 00_Instrucoes/painel_frota.md.
"""

import streamlit as st

from shared import horario
from coordenadoria.components.painel_frota import painel_frota
from coordenadoria.data.carregar_dados import (
    carregar_atualizacoes_vee_one, carregar_comentarios_grupos, carregar_datas_fontes, carregar_emergencias_completas,
    carregar_tratamentos,
)
from coordenadoria.data.frota import montar_painel
from coordenadoria.data.vencimentos import por_aviao


def abrir_ficha(matricula):
    """Usada pelas outras telas: volta ao Dashboard com a ficha do avião aberta."""
    st.session_state["coord_ficha"] = str(matricula)
    st.session_state["coord_pagina"] = "Dashboard"


def _ir_para(pagina, matricula, dados):
    st.session_state["coord_pagina"] = pagina
    for chave, tela, tabela in (("disp_aeronave_selecionada", "Disponibilidade Diária", "disp_aeronaves"),
                                ("rac_aeronave_selecionada", "RAC", "rac_aeronaves")):
        if pagina == tela:
            # A matrícula volta com o tipo da própria tabela (número ou texto).
            achada = dados[tabela].loc[dados[tabela]["matricula"].astype(str) == matricula, "matricula"]
            st.session_state[chave] = achada.iloc[0] if len(achada) else None
    st.rerun()


def render(dados):
    tabela, _ = carregar_emergencias_completas()
    hoje, registro = horario.hoje_br(), carregar_tratamentos()
    painel = montar_painel(dados, tabela, registro, hoje, carregar_datas_fontes(), carregar_comentarios_grupos(),
                           carregar_atualizacoes_vee_one(), por_aviao(dados, hoje, registro))
    if painel is None:
        st.info("Nenhum relatório de disponibilidade carregado ainda.")
        return
    if tabela.empty:
        st.warning("A planilha de emergências não foi carregada; as fichas estão sem as emergências.")
    pedido = painel_frota(painel, st.session_state.pop("coord_ficha", None))
    if pedido:
        _ir_para(pedido["pagina"], str(pedido["mat"]), dados)
