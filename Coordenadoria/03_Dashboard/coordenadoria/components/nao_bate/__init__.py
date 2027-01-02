"""Componente de "O que não bate": as diferenças juntas por avião, com quem acerta cada
uma. Usa as peças do painel da frota. Todo texto de planilha é escapado."""

from pathlib import Path

import streamlit as st

_PASTA, _FROTA = Path(__file__).parent, Path(__file__).parents[1] / "painel_frota"


def _ler(caminho):
    return caminho.read_text(encoding="utf-8")


_componente = st.components.v2.component(
    "coordenadoria_nao_bate",
    html='<div id="painel"></div>',
    css=_ler(_FROTA / "painel.css") + _ler(_PASTA / "nao_bate.css"),
    js=_ler(_FROTA / "comum.js") + _ler(_PASTA / "nao_bate.js"),
)


def nao_bate(painel, key="nao_bate"):
    """Devolve a matrícula quando a pessoa pede a ficha de um avião; senão, None."""
    return _componente(data=painel, key=key, on_ficha_change=lambda: None).ficha
