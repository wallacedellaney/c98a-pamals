"""Componente da RAC: o que falta em cada avião, por VEE ONE e FAB, e as peças que param
mais aviões. Usa as peças do painel da frota. Todo texto de planilha é escapado."""

from pathlib import Path

import streamlit as st

_PASTA, _FROTA = Path(__file__).parent, Path(__file__).parents[1] / "painel_frota"


def _ler(caminho):
    return caminho.read_text(encoding="utf-8")


_componente = st.components.v2.component(
    "coordenadoria_rac",
    html='<div id="painel"></div>',
    css=_ler(_FROTA / "painel.css") + _ler(_PASTA / "rac.css"),
    js=_ler(_FROTA / "comum.js") + _ler(_FROTA / "emergencias.js") + _ler(_PASTA / "rac.js"),
)


def rac(painel, key="rac"):
    """Devolve {"mat", "onde"} ("ficha" ou "historico") no clique; senão, None."""
    return _componente(data=painel, key=key, on_ir_change=lambda: None).ir
