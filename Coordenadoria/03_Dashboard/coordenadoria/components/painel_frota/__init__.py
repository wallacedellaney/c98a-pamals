"""Componente do painel da frota por base: os cartões, a diagonal de cada base
e a ficha do avião respondem ao clique no próprio navegador, sem recarregar a
página. Recebe só o dicionário de data/frota.py; todo texto de planilha é
escapado no painel.js antes de ir para a tela."""

from pathlib import Path

import streamlit as st

_PASTA = Path(__file__).parent

_componente = st.components.v2.component(
    "coordenadoria_painel_frota",
    html='<div id="painel"></div>',
    css=(_PASTA / "painel.css").read_text(encoding="utf-8"),
    js="".join((_PASTA / nome).read_text(encoding="utf-8") for nome in ("comum.js", "emergencias.js", "painel.js")),
)


def painel_frota(painel, selecionado=None, key="painel_frota"):
    """Devolve {"pagina", "mat"} quando a pessoa pede para abrir outra tela; senão, None."""
    resultado = _componente(data={"painel": painel, "selecionado": selecionado}, key=key, on_ir_change=lambda: None)
    return resultado.ir
