"""Componente de Vencimentos: o que venceu, o que vence logo e o que precisa conferir, por
avião. Usa as peças do painel da frota. Todo texto de planilha é escapado."""

from pathlib import Path

import streamlit as st

_PASTA, _FROTA = Path(__file__).parent, Path(__file__).parents[1] / "painel_frota"


def _ler(caminho):
    return caminho.read_text(encoding="utf-8")


_componente = st.components.v2.component(
    "coordenadoria_vencimentos",
    html='<div id="painel"></div>',
    css=_ler(_FROTA / "painel.css") + _ler(_PASTA / "vencimentos.css"),
    js=_ler(_FROTA / "comum.js") + _ler(_PASTA / "vencimentos.js"),
)


def vencimentos(painel, key="vencimentos"):
    """Devolve a matrícula quando a pessoa pede a ficha de um avião; senão, None."""
    return _componente(data=painel, key=key, on_ficha_change=lambda: None).ficha
