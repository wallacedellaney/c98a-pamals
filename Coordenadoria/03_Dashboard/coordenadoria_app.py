"""
Entrada da área Coordenadoria — páginas navegáveis pelo menu no topo da tela
(ver PAGINAS).

Identidade visual "Torre de Controle" — igual ao Contrato 005, ver
Contrato 005/Dashboard/00_Instrucoes/00_BRAND/identidade_visual.md.

Exposto como função `render()` para poder ser embutido dentro da página
principal "C-98A PAMALS" (ver ../../app.py), com um botão de voltar.
"""

from pathlib import Path

import streamlit as st

from shared import horario
from coordenadoria.components.fontes_dados import secao_fontes_dados
from coordenadoria.data.carregar_dados import carregar_tudo
from coordenadoria.secoes import dashboard_geral, rac, disponibilidade_diaria, diagonal_manutencao, vencimentos, motores, rotina, nao_bate
from coordenadoria.utils import atualizar_dados_rac

PAGINAS = {
    "Dashboard": dashboard_geral,
    "RAC": rac,
    "Disponibilidade Diária": disponibilidade_diaria,
    "O que não bate": nao_bate,
    "Diagonal de Manutenção": diagonal_manutencao,
    "Vencimentos": vencimentos,
    "Motores": motores,
    "Rotina": rotina,
}


# Letra, cores e peças comuns a todas as telas da Coordenadoria.
_ESTILO = (Path(__file__).parent / "coordenadoria" / "components" / "estilo.css").read_text(encoding="utf-8")


def _menu():
    """Menu no topo de todas as telas (pedido do Wallace em 01/01/2027; antes
    ficava no fim da página). Os botões quebram linha conforme a largura, então
    nenhum nome é cortado e no celular eles não viram uma coluna só."""
    with st.container(horizontal=True, key="coord_menu"):
        for nome in PAGINAS:
            ativo = nome == st.session_state["coord_pagina"]
            if st.button(nome, key=f"coord_nav_{nome}", type="primary" if ativo else "secondary"):
                st.session_state["coord_pagina"] = nome
                st.session_state["rac_aeronave_selecionada"] = None
                st.session_state["rac_montagem_selecionada"] = None
                st.session_state["venc_area"] = None
                st.rerun()


def render(ao_voltar=None):
    if st.session_state.get("coord_pagina") not in PAGINAS:
        st.session_state["coord_pagina"] = "Dashboard"

    dados = carregar_tudo()

    st.markdown(
        f"<style>{_ESTILO}</style>"
        f'<div class="c98-header"><div><strong>Coordenadoria</strong><span>C-98A, PAMA-LS</span></div>'
        f"<time>{horario.agora_br().strftime('%d/%m/%Y')}</time></div>",
        unsafe_allow_html=True,
    )

    col_voltar, col_atualizar = st.columns([4, 1])
    with col_voltar:
        if ao_voltar is not None:
            if st.button("← Voltar ao menu"):
                ao_voltar()
                st.rerun()
    with col_atualizar:
        if st.button("🔄 Atualizar dados", width="stretch"):
            with st.spinner("Atualizando..."):
                atualizar_dados_rac()
            st.rerun()

    _menu()
    PAGINAS[st.session_state["coord_pagina"]].render(dados)

    st.divider()
    st.caption(f"Dados atualizados em {horario.fromtimestamp_br(dados['atualizado_em']).strftime('%d/%m/%Y %H:%M')}")

    secao_fontes_dados(dados)
