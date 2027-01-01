"""Componente da Disponibilidade Diária: os aviões agrupados pela situação do
relatório, o que mudou e uma linha por avião em cada unidade. Usa a letra, as
cores e as peças do painel da frota. Todo texto de planilha é escapado."""

from pathlib import Path

import streamlit as st

_PASTA, _FROTA = Path(__file__).parent, Path(__file__).parents[1] / "painel_frota"


def _ler(caminho):
    return caminho.read_text(encoding="utf-8")


_componente = st.components.v2.component(
    "coordenadoria_diaria",
    html='<div id="painel"></div>',
    css=_ler(_FROTA / "painel.css") + _ler(_PASTA / "diaria.css"),
    js=_ler(_FROTA / "comum.js") + _ler(_PASTA / "diaria.js"),
)


def diaria(dia, key="diaria"):
    """Devolve a matrícula quando a pessoa clica num avião; senão, None."""
    return _componente(data=dia, key=key, on_ficha_change=lambda: None).ficha
