"""
Página RAC: o que falta em cada avião, por VEE ONE e FAB (refeita em 02/01/2027).

Regras (ver 00_Instrucoes/rac.md):
* A faixa "Montagem de aeronaves" (secoes/montagem.py, 2026-12-11) fica no topo e tem
  percentual próprio, com base no histórico; ver 00_Instrucoes/montagem_aeronaves.md.
* "O que falta" usa a mesma conta da ficha do avião (data/faltas.py): cálculo em
  data/rac.py e tela em components/rac/.
* Sem "% de completude" fora da montagem: não há base de cálculo confiável.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from shared import horario
from coordenadoria.components.paleta import STATUS, AMBER, CYAN, ICONE_SITUACAO, NOME_SITUACAO, layout_grafico
from coordenadoria.components.rac import rac
from coordenadoria.data.carregar_dados import (
    carregar_atualizacoes_vee_one, carregar_datas_fontes, carregar_emergencias_completas, carregar_tratamentos,
)
from coordenadoria.data.rac import montar
from coordenadoria.secoes import montagem
from coordenadoria.secoes.dashboard_geral import abrir_ficha
from coordenadoria.utils import RAC_PLANILHA_URL


def render(dados):
    if st.session_state.get(montagem.CHAVE_SELECIONADA):
        montagem.detalhe(dados, st.session_state[montagem.CHAVE_SELECIONADA])
        return
    if st.session_state.get("rac_aeronave_selecionada"):
        _detalhe_aeronave(dados, st.session_state["rac_aeronave_selecionada"])
        return

    st.title("RAC: o que falta em cada avião")
    # Montagem de aeronaves (2026-12-11, pedido do Wallace: "um lugar ali bem
    # evidente"). Ver 00_Instrucoes/montagem_aeronaves.md.
    montagem.painel(dados)
    aba_falta, aba_matriz, aba_evolucao = st.tabs(["O que falta", "Matriz por PN", "Evolução"])
    with aba_falta:
        _o_que_falta(dados)
    with aba_matriz:
        _matriz(dados["rac_aeronaves"], dados["rac_pendencias"])
    with aba_evolucao:
        _secao_evolucao(dados)


def _o_que_falta(dados):
    tabela, _ = carregar_emergencias_completas()
    painel = montar(dados, tabela, carregar_tratamentos(), horario.hoje_br(), carregar_datas_fontes().get("datas", {}).get("rac", ""), carregar_atualizacoes_vee_one())
    if painel is None:
        st.info("Nenhum relatório de disponibilidade carregado ainda.")
        return
    if tabela.empty:
        st.warning("A planilha de emergências não foi carregada; não dá para dizer quem entrega cada peça.")
    clicado = rac(painel)
    if clicado and clicado["onde"] == "ficha":
        abrir_ficha(clicado["mat"])
        st.rerun()
    elif clicado:
        # A matrícula volta com o tipo da própria tabela (número ou texto).
        achada = dados["rac_aeronaves"].loc[dados["rac_aeronaves"]["matricula"].astype(str) == clicado["mat"], "matricula"]
        if len(achada):
            st.session_state["rac_aeronave_selecionada"] = achada.iloc[0]
            st.rerun()
        st.info(f"O FAB {clicado['mat']} não está na RAC.")
    c1, c2, _ = st.columns([1, 1, 3])
    c1.download_button("Baixar a lista em CSV", dados["rac_pendencias"].to_csv(index=False).encode("utf-8"), file_name="rac_pendencias.csv", mime="text/csv", width="stretch")
    c2.link_button("Abrir a planilha da RAC", RAC_PLANILHA_URL, width="stretch")


def _matriz(aeronaves, pendencias):
    st.markdown("###### Matriz de pendências")
    col1, col2 = st.columns(2)
    with col1:
        ocultar_sem_pendencia = st.checkbox("Ocultar aeronaves sem pendência", value=True, key="rac_matriz_ocultar")
    with col2:
        somente_contrato = st.checkbox("Mostrar somente aeronaves do contrato", key="rac_matriz_contrato")

    aer = aeronaves.copy()
    if ocultar_sem_pendencia:
        aer = aer[aer["total_pendencias"] > 0]
    if somente_contrato:
        aer = aer[aer["contrato"] == "Dentro do contrato"]

    pend = pendencias[pendencias["matricula"].isin(aer["matricula"])]
    if pend.empty:
        st.caption("Nenhum dado para exibir com os filtros atuais.")
        return

    pivot = pend.pivot_table(index=["pn", "nomenclatura"], columns="matricula",
                              values="quantidade_faltante", fill_value=0)
    ordem_colunas = [c for c in aer["matricula"] if c in pivot.columns]
    pivot = pivot[ordem_colunas]
    st.caption("Cabeçalho fica visível ao rolar (padrão do componente de tabela).")
    st.dataframe(pivot, width="stretch", height=520)


def _resumo_diario_rac(historico):
    """Totais da frota inteira por dia — não é por aeronave (isso já existe
    em _historico_aeronave_rac, dentro do detalhe de cada aeronave)."""
    return (
        historico.groupby("data")
        .agg(
            pns_distintos=("pn", "nunique"),
            aeronaves_afetadas=("matricula", "nunique"),
            unidades_faltantes=("quantidade_faltante", "sum"),
        )
        .reset_index()
        .sort_values("data")
    )


def _filtrar_por_chaves(df_dia, chaves):
    """`chaves` = conjunto de tuplas (matricula, pn). Filtra as linhas de
    `df_dia` cuja combinação matricula+pn está em `chaves`."""
    if not chaves:
        return df_dia.iloc[0:0]
    indice = pd.MultiIndex.from_tuples(sorted(chaves), names=["matricula", "pn"])
    mi = pd.MultiIndex.from_arrays([df_dia["matricula"], df_dia["pn"]])
    return df_dia[mi.isin(indice)]


def _diff_dias_rac(historico, data_anterior, data_atual):
    """Compara 2 snapshots (chave = matrícula + PN) achando pendências novas
    (apareceram) e resolvidas (sumiram — item chegou ou aeronave saiu de
    pendência) entre um dia e o outro."""
    ant = historico[historico["data"] == data_anterior]
    atu = historico[historico["data"] == data_atual]
    chave_ant = set(zip(ant["matricula"], ant["pn"]))
    chave_atu = set(zip(atu["matricula"], atu["pn"]))
    return chave_atu - chave_ant, chave_ant - chave_atu


def _secao_evolucao(dados):
    """Evolução diária + histórico da frota inteira (2026-07-23, pedido do
    Wallace: "coloca uma evolucao diaria e historico na RAC tb") — mesmo
    princípio já usado em Disponibilidade Diária/Empréstimos, mas aqui pra
    todas as aeronaves juntas, não uma por vez (o histórico por aeronave já
    existia, dentro de "Aeronaves" → clicar num card → aba "Histórico")."""
    historico = dados.get("rac_historico")
    if historico is None or historico.empty:
        st.info(
            "Ainda não há histórico suficiente pra mostrar evolução — o registro começou em "
            "2026-07-06 e acumula um snapshot por dia útil, a partir da atualização automática do RAC."
        )
        return

    hist = historico.copy()
    hist["data"] = hist["data"].dt.date
    resumo = _resumo_diario_rac(hist)

    st.markdown("##### Evolução diária (frota inteira)")
    fig = px.line(resumo, x="data", y="pns_distintos", markers=True, color_discrete_sequence=[AMBER])
    fig.update_layout(yaxis_title="PNs distintos faltantes", xaxis_title="")
    layout_grafico(fig, altura=240)
    st.plotly_chart(fig, width="stretch")

    col1, col2 = st.columns(2)
    with col1:
        st.caption("Aeronaves afetadas por dia")
        fig2 = px.line(resumo, x="data", y="aeronaves_afetadas", markers=True, color_discrete_sequence=[CYAN])
        fig2.update_layout(yaxis_title="", xaxis_title="")
        layout_grafico(fig2, altura=200)
        st.plotly_chart(fig2, width="stretch")
    with col2:
        st.caption("Unidades faltantes por dia")
        fig3 = px.line(resumo, x="data", y="unidades_faltantes", markers=True, color_discrete_sequence=[STATUS["critical"]])
        fig3.update_layout(yaxis_title="", xaxis_title="")
        layout_grafico(fig3, altura=200)
        st.plotly_chart(fig3, width="stretch")

    st.divider()
    st.markdown("##### O que mudou de um dia para o outro")
    datas = sorted(hist["data"].unique())
    if len(datas) < 2:
        st.caption("Ainda não há 2 dias pra comparar.")
    else:
        data_atual, data_anterior = datas[-1], datas[-2]
        st.caption(f"Comparando {data_anterior.strftime('%d/%m/%Y')} → {data_atual.strftime('%d/%m/%Y')}")
        novas, resolvidas = _diff_dias_rac(hist, data_anterior, data_atual)

        c1, c2 = st.columns(2)
        c1.metric("Pendências novas (matrícula + PN)", len(novas), delta_color="off")
        c2.metric("Pendências resolvidas (matrícula + PN)", len(resolvidas), delta_color="off")

        if novas or resolvidas:
            with st.expander("Ver detalhes"):
                colunas = ["matricula", "unidade", "pn", "nomenclatura", "quantidade_faltante"]
                if novas:
                    st.caption("Novas")
                    df_dia_atual = hist[hist["data"] == data_atual]
                    st.dataframe(_filtrar_por_chaves(df_dia_atual, novas)[colunas], hide_index=True, width="stretch")
                if resolvidas:
                    st.caption("Resolvidas (item chegou, ou a pendência foi encerrada)")
                    df_dia_anterior = hist[hist["data"] == data_anterior]
                    st.dataframe(_filtrar_por_chaves(df_dia_anterior, resolvidas)[colunas], hide_index=True, width="stretch")

    st.divider()
    st.markdown("##### Histórico diário (resumo)")
    tabela = resumo.rename(columns={
        "data": "Data", "pns_distintos": "PNs distintos faltantes",
        "aeronaves_afetadas": "Aeronaves afetadas", "unidades_faltantes": "Unidades faltantes",
    }).sort_values("Data", ascending=False)
    tabela["Data"] = tabela["Data"].apply(lambda d: d.strftime("%d/%m/%Y"))
    st.dataframe(tabela, hide_index=True, width="stretch")

    csv = tabela.to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Exportar histórico diário", csv, file_name="rac_evolucao_diaria.csv", mime="text/csv")


def _detalhe_aeronave(dados, matricula):
    aeronaves = dados["rac_aeronaves"]
    pendencias = dados["rac_pendencias"]

    if st.button("← Voltar à lista"):
        st.session_state["rac_aeronave_selecionada"] = None
        st.rerun()

    linha = aeronaves[aeronaves["matricula"] == matricula]
    if linha.empty:
        st.warning("Aeronave não encontrada nos dados atuais.")
        return
    row = linha.iloc[0]

    st.title(f"FAB {matricula}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Unidade", row["unidade"] or "—")
    c2.metric("Situação", row["disponibilidade"])
    c3.metric("Contrato", row["contrato"])
    c4.metric("PNs distintos faltantes", int(row["total_pendencias"]))
    st.metric("Quantidade total faltante", f"{int(row['soma_unidades_faltantes'])} unidades")

    if row["contrato"] == "Fora do contrato":
        st.info("Aeronave fora do contrato — itens abaixo são só pra referência, não fazem parte do escopo do contrato.")

    aba_pendencias, aba_historico = st.tabs(["Pendências atuais", "Histórico"])

    with aba_pendencias:
        pend_aeronave = pendencias[pendencias["matricula"] == matricula].sort_values(
            "quantidade_faltante", ascending=False
        )

        busca = st.text_input("Buscar nas pendências (PN ou nomenclatura)", key="busca_detalhe")
        if busca:
            b = busca.strip().lower()
            pend_aeronave = pend_aeronave[
                pend_aeronave["pn"].astype(str).str.lower().str.contains(b)
                | pend_aeronave["nomenclatura"].astype(str).str.lower().str.contains(b, na=False)
            ]

        st.markdown("##### Materiais faltantes")
        st.dataframe(pend_aeronave[["pn", "nomenclatura", "quantidade_faltante"]],
                     hide_index=True, width="stretch")

        csv = pend_aeronave.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Exportar esta aeronave", csv, file_name=f"pendencias_{matricula}.csv", mime="text/csv")

    with aba_historico:
        _historico_aeronave_rac(dados, matricula)


def _historico_aeronave_rac(dados, matricula):
    historico = dados.get("rac_historico")
    if historico is None or historico.empty:
        st.info(
            "Ainda não há histórico registrado — o registro começou em 2026-07-06 "
            "e acumula um snapshot por dia útil, a partir da atualização automática do RAC (seg-sex 12h)."
        )
        return

    hist_aeronave = historico[historico["matricula"] == str(matricula)].copy()
    if hist_aeronave.empty:
        st.info("Nenhum snapshot registrado ainda para esta aeronave.")
        return

    por_dia = (
        hist_aeronave.groupby("data")
        .agg(total_pendencias=("pn", "nunique"), soma_unidades_faltantes=("quantidade_faltante", "sum"))
        .reset_index()
        .sort_values("data")
    )

    st.markdown("##### Evolução das pendências ao longo do tempo")
    fig = px.line(por_dia, x="data", y="total_pendencias", markers=True, color_discrete_sequence=[AMBER])
    fig.update_layout(yaxis_title="PNs distintos faltantes", xaxis_title="")
    layout_grafico(fig, altura=220)
    st.plotly_chart(fig, width="stretch")

    situacao_por_dia = _situacao_disponibilidade_por_dia(dados, matricula)
    if situacao_por_dia is not None:
        tabela_resumo = por_dia.merge(situacao_por_dia, on="data", how="left")
        tabela_resumo["situacao_disp"] = tabela_resumo["situacao"].apply(
            lambda s: "—" if pd.isna(s) else f"{ICONE_SITUACAO.get(s, '•')} {s} — {NOME_SITUACAO.get(s, s)}"
        )
        tabela_resumo = tabela_resumo.drop(columns=["situacao"]).rename(columns={
            "data": "Data", "total_pendencias": "PNs faltantes (RAC)",
            "soma_unidades_faltantes": "Unidades faltantes", "situacao_disp": "Situação (Disponibilidade)",
        }).sort_values("Data", ascending=False)
        tabela_resumo["Data"] = tabela_resumo["Data"].dt.strftime("%d/%m/%Y")
        st.markdown("##### Pendências x situação operacional, por dia")
        st.dataframe(tabela_resumo, hide_index=True, width="stretch")
        st.caption(
            "\"Situação (Disponibilidade)\" só aparece nas datas em que a Disponibilidade "
            "Diária também tem relatório — não sai relatório de fim de semana."
        )

    dia_escolhido = st.selectbox(
        "Ver detalhe de um dia",
        options=sorted(hist_aeronave["data"].dt.date.unique(), reverse=True),
        format_func=lambda d: d.strftime("%d/%m/%Y"),
        key="rac_hist_dia",
    )
    detalhe_dia = hist_aeronave[hist_aeronave["data"].dt.date == dia_escolhido][
        ["pn", "nomenclatura", "quantidade_faltante"]
    ].sort_values("quantidade_faltante", ascending=False)
    st.dataframe(detalhe_dia, hide_index=True, width="stretch")

    csv = hist_aeronave[["data", "pn", "nomenclatura", "quantidade_faltante"]].to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Exportar histórico completo desta aeronave", csv,
                        file_name=f"historico_rac_{matricula}.csv", mime="text/csv")


def _situacao_disponibilidade_por_dia(dados, matricula):
    """Situação operacional (Disponibilidade Diária) da mesma aeronave, por
    dia, pra cruzar com a evolução das pendências do RAC."""
    disp = dados.get("disp_aeronaves")
    if disp is None or disp.empty:
        return None
    aer = disp[disp["matricula"] == int(matricula)]
    if aer.empty:
        return None
    tab = aer[["data_referencia", "situacao"]].copy()
    tab["data"] = tab["data_referencia"].dt.normalize()
    return tab[["data", "situacao"]]
