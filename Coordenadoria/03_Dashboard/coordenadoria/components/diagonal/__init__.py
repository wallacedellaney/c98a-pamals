"""Componente da Diagonal de Manutenção: quem para em cada mês e a linha do tempo de
cada avião, por base. Usa as peças do painel da frota. Todo texto de planilha é escapado."""

from pathlib import Path

import streamlit as st

_PASTA, _FROTA = Path(__file__).parent, Path(__file__).parents[1] / "painel_frota"


def _ler(caminho):
    return caminho.read_text(encoding="utf-8")


_componente = st.components.v2.component(
    "coordenadoria_diagonal",
    html='<div id="painel"></div>',
    css=_ler(_FROTA / "painel.css") + _ler(_PASTA / "diagonal.css"),
    js=_ler(_FROTA / "comum.js") + _ler(_PASTA / "diagonal.js"),
)


def diagonal(painel, key="diagonal"):
    """Devolve a matrícula quando a pessoa pede a ficha de um avião; senão, None."""
    return _componente(data=painel, key=key, on_ficha_change=lambda: None).ficha
