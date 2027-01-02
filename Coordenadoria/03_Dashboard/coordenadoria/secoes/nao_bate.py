"""Página "O que não bate": diária, emergências de todos os provedores, RAC e diagonal
cruzadas, com as diferenças juntas por avião e quem acerta cada uma (refeita em
02/01/2027). Só mostra o fato; não altera nenhuma fonte. O cálculo fica em
data/nao_bate.py e a tela em components/nao_bate/.
"""

from collections import Counter

import pandas as pd
import streamlit as st

from shared import horario
from coordenadoria.components.nao_bate import nao_bate
from coordenadoria.data import cruzamento
from coordenadoria.data.carregar_dados import carregar_emergencias_completas, carregar_tratamentos
from coordenadoria.data.diagonal import montar_diagonal
from coordenadoria.data.nao_bate import montar
from coordenadoria.secoes.dashboard_geral import abrir_ficha


def render(dados):
    st.title("O que não bate")
    hoje = horario.hoje_br()
    tabela, buscada = carregar_emergencias_completas()
    painel = montar(dados, tabela, hoje, montar_diagonal(dados, carregar_tratamentos(), hoje))
    if painel is None:
        st.info("Nenhum relatório de disponibilidade carregado ainda.")
        return
    if tabela.empty:
        st.warning("A planilha de emergências não foi carregada; o cruzamento abaixo usa só a diária.")
    clicado = nao_bate(painel)
    if clicado:
        abrir_ficha(clicado)
        st.rerun()
    _emergencias_abertas(cruzamento.abertas(cruzamento.ler_emergencias(tabela)), hoje)
    if buscada:
        st.caption(f"Planilha de emergências buscada em {pd.Timestamp(buscada):%d/%m/%Y %H:%M}.")


def _emergencias_abertas(abertas, hoje):
    frota = [e for e in abertas if e["aeronave"] not in cruzamento.MONTAGEM]
    with st.expander(f"Emergências abertas por provedor ({len(frota)}, fora a montagem)"):
        montagem = Counter(e["provedor"] for e in abertas if e["aeronave"] in cruzamento.MONTAGEM)
        fora, atraso = Counter(e["provedor"] for e in frota), Counter(e["provedor"] for e in frota if e["prazo"] and e["prazo"] < hoje)
        st.dataframe(pd.DataFrame([
            {"Provedor": p, "Resto da frota": fora[p], "Prazo vencido": atraso[p], "Em montagem": montagem[p]}
            for p in sorted(set(fora) | set(montagem), key=lambda p: -fora[p])]), hide_index=True, width="stretch")
        st.dataframe(pd.DataFrame([
            {"Aeronave": e["aeronave"], "Tipo": e["tipo"], "Emergência": e["numero"], "Item": e["item"],
             "Provedor": e["provedor"], "Prazo": e["prazo"], "DPE": e["dpe"]}
            for e in sorted(frota, key=lambda e: (e["aeronave"], e["numero"]))]),
            hide_index=True, width="stretch",
            column_config={c: st.column_config.DateColumn(format="DD/MM/YYYY") for c in ("Prazo", "DPE")})
