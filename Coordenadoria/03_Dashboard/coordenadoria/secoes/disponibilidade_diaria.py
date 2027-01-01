"""Página Disponibilidade Diária — situação operacional da frota C-98, a partir
dos relatórios diários (ver 00_Instrucoes/disponibilidade_diaria.md).

A aba "Situação do dia" é o componente components/diaria/ (desde 01/01/2027,
mesmo visual do painel da frota), com os dados de data/diaria.py; clicar num
avião abre a ficha dele no Dashboard.
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from shared import horario
from coordenadoria.components.paleta import (
    AMBER, CATEGORICA, CYAN, STATUS, COR_SITUACAO, NOME_SITUACAO, layout_grafico,
)
from coordenadoria.components.diaria import diaria
from coordenadoria.data.diaria import montar_dia
from coordenadoria.secoes.dashboard_geral import abrir_ficha
from coordenadoria.utils import atualizar_dados_disponibilidade, DISPONIBILIDADE_PASTA_URL

ORDEM_SITUACAO = ["DI", "DO", "II", "IN", "ITR", "IT", "IS", "IP", "AD"]
COLUNAS_SITUACAO_RESUMO = ["di", "do_", "ii", "in_", "itr", "it", "is_", "ip", "ad"]

# Pasta do Cômputo Mensal (Contrato 005) — pedido do Wallace, 2026-08-14:
# jogar as linhas "contratual" e "real VEE ONE" (calculadas lá, ver
# calcular_computo_mensal.py) também no gráfico de evolução daqui. Lê só os
# CSVs prontos por caminho direto — nunca importa scripts do Contrato 005
# neste processo (cada área tem seu próprio common.py; colidem se os 2
# diretórios de scripts entrarem juntos no sys.path — bug real já visto e
# corrigido em 2026-08-14 numa atualização manual).
_RAIZ_PROJETO = Path(__file__).resolve().parents[4]
PASTA_COMPUTO_MENSAL = _RAIZ_PROJETO / "Contrato 005" / "Dashboard" / "02_Dados_Tratados" / "computo_mensal"
MESES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]


def total_indisponiveis(relatorio):
    """Soma os códigos indisponíveis, incluindo AD e tratando históricos antigos."""
    codigos = ["ii", "in_", "itr", "it", "is_", "ip", "ad"]
    total = 0
    for codigo in codigos:
        valor = pd.to_numeric(relatorio.get(codigo, 0), errors="coerce")
        total += 0 if pd.isna(valor) else int(valor)
    return total


def render(dados):
    if st.session_state.get("disp_aeronave_selecionada"):
        _detalhe_aeronave(dados, st.session_state["disp_aeronave_selecionada"])
        return

    relatorios = dados["disp_relatorios"]
    aeronaves = dados["disp_aeronaves"]

    st.title("Disponibilidade Diária")
    st.caption("Situação operacional da frota C-98 — disponibilidade, montagem e pendências do dia a dia.")

    if relatorios.empty:
        st.info(
            "Nenhum relatório carregado ainda. Peça ao Claude para buscar o relatório mais recente "
            "no Drive (pasta \"Atualização de Disponibilidade\")."
        )
        return

    datas = sorted(relatorios["data_referencia"].dt.date.unique(), reverse=True)

    idx = _cabecalho(dados, datas)

    aba_hoje, aba_evolucao = st.tabs(["Situação do dia", "Evolução e histórico"])

    with aba_hoje:
        data_atual = datas[idx]
        data_anterior = datas[idx + 1] if idx + 1 < len(datas) else None
        clicado = diaria(montar_dia(relatorios, aeronaves, data_atual, data_anterior, horario.hoje_br()))
        if clicado:
            abrir_ficha(clicado)
            st.rerun()

    with aba_evolucao:
        _secao_evolucao(relatorios)


def _mudar_relatorio(datas, passo):
    """Roda antes da página, pelo on_click: o seletor de data é quem manda.
    Mexer só num índice à parte não funcionava, porque o seletor guardava a
    data antiga e desfazia o clique (corrigido em 01/01/2027)."""
    atual = datas.index(st.session_state["disp_seletor_data"])
    st.session_state["disp_seletor_data"] = datas[min(max(atual + passo, 0), len(datas) - 1)]


def _cabecalho(dados, datas):
    """Seletor do relatório e botões; devolve a posição do escolhido em `datas`."""
    col1, col2, col3, col4, col5 = st.columns([2, 1, 1, 1, 1])
    if st.session_state.get("disp_seletor_data") not in datas:
        # A chave do seletor some quando se sai da tela; "disp_data" lembra a escolha.
        guardada = st.session_state.get("disp_data")
        st.session_state["disp_seletor_data"] = guardada if guardada in datas else datas[0]
    with col1:
        escolhida = st.selectbox("Relatório de referência", options=datas, format_func=lambda d: d.strftime("%d/%m/%Y"),
                                 key="disp_seletor_data")
    # Quem está no último relatório não fica preso a ele quando chega um novo.
    st.session_state["disp_data"] = None if escolhida == datas[0] else escolhida
    idx = datas.index(escolhida)
    with col2:
        st.button("← Anterior", key="disp_anterior", width="stretch", disabled=idx + 1 >= len(datas),
                  on_click=_mudar_relatorio, args=(datas, 1))
    with col3:
        st.button("Próximo →", key="disp_proximo", width="stretch", disabled=idx == 0,
                  on_click=_mudar_relatorio, args=(datas, -1))
    with col4:
        if st.button("🔄 Atualizar dados", key="disp_atualizar", width="stretch"):
            with st.spinner("Reprocessando relatórios locais..."):
                atualizar_dados_disponibilidade()
            st.rerun()
    with col5:
        st.link_button("🔗 Pasta no Drive", DISPONIBILIDADE_PASTA_URL, width="stretch")

    if dados["disp_atualizado_em"]:
        atualizado = horario.fromtimestamp_br(dados["disp_atualizado_em"]).strftime("%d/%m/%Y %H:%M")
        st.caption(f"Última atualização dos dados: **{atualizado}**")
    return idx


def _semanas_disponiveis(datas):
    """Segundas-feiras de cada semana com pelo menos 1 relatório — "semana"
    é sempre segunda a sexta (mesmo critério já usado em Empréstimos,
    2026-07-23: "semana entenda de segunda a sexta")."""
    return sorted({d - pd.Timedelta(days=d.weekday()) for d in datas})


def _tabela_semana(relatorios, datas):
    st.markdown("##### Histórico da semana (segunda a sexta)")
    semanas = _semanas_disponiveis(datas)
    semana_escolhida = st.selectbox(
        "Semana", semanas, index=len(semanas) - 1,
        format_func=lambda seg: f"Semana de {seg.strftime('%d/%m/%Y')} a {(seg + pd.Timedelta(days=4)).strftime('%d/%m/%Y')}",
        key="disp_semana",
    )
    dias_uteis = [semana_escolhida + pd.Timedelta(days=i) for i in range(5)]
    nomes_dia = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"]

    linhas = []
    for nome, dia in zip(nomes_dia, dias_uteis):
        if dia not in datas:
            linhas.append({"Dia": nome, "Data": dia.strftime("%d/%m"), "D": "—", "M": "—",
                            "% disponibilidade": "—", "Indisponíveis": "—"})
            continue
        rel = relatorios[relatorios["data_referencia"].dt.date == dia].iloc[0]
        d, m = int(rel["disponiveis_hoje"]), int(rel["montadas_hoje"])
        pct = round(100 * d / m) if m else 0
        indisponiveis = total_indisponiveis(rel)
        linhas.append({"Dia": nome, "Data": dia.strftime("%d/%m"), "D": str(d), "M": str(m),
                        "% disponibilidade": f"{pct}%", "Indisponíveis": str(indisponiveis)})

    st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
    st.caption("\"—\" = sem relatório salvo naquele dia (raro num dia útil).")


def _grafico_mensal(relatorios):
    st.markdown("##### Comparação mensal (média de D/M por mês)")
    rel = relatorios.copy()
    rel["mes"] = rel["data_referencia"].dt.to_period("M").astype(str)
    resumo = rel.groupby("mes").agg(
        media_disponiveis=("disponiveis_hoje", "mean"),
        media_montadas=("montadas_hoje", "mean"),
    ).reset_index().sort_values("mes")

    fig = px.line(resumo, x="mes", y=["media_disponiveis", "media_montadas"], markers=True,
                  color_discrete_sequence=[STATUS["good"], CYAN])
    fig.for_each_trace(lambda t: t.update(name={"media_disponiveis": "Disponíveis (D)", "media_montadas": "Montadas (M)"}[t.name]))
    fig.update_layout(xaxis_title="", yaxis_title="Média por dia", legend_title="")
    layout_grafico(fig, altura=260)
    st.plotly_chart(fig, width="stretch")
    st.caption("Média simples dos relatórios daquele mês (não pondera por dias úteis restantes).")


def _grafico_evolucao_mes(relatorios):
    """Evolução dia a dia dentro de um mês escolhido — mesmo padrão do
    gráfico "Evolução da % de aeronaves montadas no mês" do Cômputo Mensal
    (Contrato 005), mas aqui com a quantidade de aeronaves Disponíveis (D =
    DI+DO) e Montadas (M), não %. Pedido do Wallace, 2026-07-31: "coloca um
    grafico igual o da media mensal, que tem um grafico do mes inteiro
    [...] mostrando a evolucao no mes, coloca selecionavel o mes tb [...]
    importante o tanto de aeronave montada e o tanto de aeronave
    disponivel(di+do)" — diferente de `_grafico_mensal` (1 ponto = média do
    mês inteiro, comparando vários meses), este mostra 1 ponto por dia,
    dentro de um único mês por vez."""
    st.markdown("##### Evolução no mês — Disponíveis (D) x Montadas (M)")

    rel = relatorios.copy()
    rel["mes"] = rel["data_referencia"].dt.to_period("M")
    meses = sorted(rel["mes"].unique())
    mes_escolhido = st.selectbox(
        "Mês", meses, index=len(meses) - 1,
        format_func=lambda p: f"{MESES_PT[p.month - 1]}/{p.year}", key="disp_grafico_mes",
    )

    do_mes = rel[rel["mes"] == mes_escolhido].sort_values("data_referencia").copy()
    do_mes["dia"] = do_mes["data_referencia"].dt.day

    fig = px.line(
        do_mes, x="dia", y=["disponiveis_hoje", "montadas_hoje"], markers=True,
        color_discrete_sequence=[STATUS["good"], CYAN],
    )
    fig.for_each_trace(lambda t: t.update(name={"disponiveis_hoje": "Disponíveis (D)", "montadas_hoje": "Montadas (M)"}[t.name]))

    # Linha da média do mês — pedido do Wallace, 2026-07-31: "coloca a
    # linha da media no grafico". Uma linha pontilhada por métrica, na
    # mesma cor da série, com o valor médio no rótulo.
    media_d = do_mes["disponiveis_hoje"].mean()
    media_m = do_mes["montadas_hoje"].mean()
    fig.add_hline(
        y=media_d, line_dash="dash", line_color=STATUS["good"], opacity=0.6,
        annotation_text=f"Média D: {media_d:.1f}", annotation_position="bottom left",
        annotation_font_color=STATUS["good"],
    )
    fig.add_hline(
        y=media_m, line_dash="dash", line_color=CYAN, opacity=0.6,
        annotation_text=f"Média M: {media_m:.1f}", annotation_position="top left",
        annotation_font_color=CYAN,
    )

    ultimo_dia_mes = mes_escolhido.end_time.day
    fig.update_layout(
        xaxis_title="Dia do mês", yaxis_title="Quantidade de aeronaves", legend_title="",
        xaxis_range=[0.5, ultimo_dia_mes + 0.5],
    )
    layout_grafico(fig, altura=260)
    st.plotly_chart(fig, width="stretch")
    st.caption("Sem ponto nos dias sem relatório salvo (fim de semana, ou dia útil sem busca ainda).")

    _grafico_evolucao_percentual(do_mes, mes_escolhido)


def _carregar_percentuais_computo_mensal(ano, mes):
    """Lê os CSVs/resumo que o Cômputo Mensal (Contrato 005) já grava — sem
    importar nenhum script de lá (ver nota em `PASTA_COMPUTO_MENSAL`).
    Devolve (contratual_df, vee_one_df, com_estoque_df, n_aeronaves_pontuadas)
    — os 3 primeiros com colunas dia/montada (%), None se o Cômputo Mensal desse
    mês ainda não foi calculado (precisa clicar "Recalcular" no Fechamento
    Mensal, Contrato 005, primeiro); `n_aeronaves_pontuadas` é o total de
    aeronaves "dentro do contrato" naquele mês (None se não achar o resumo)."""
    mes_ref = f"{ano}-{mes:02d}"
    caminho_matriz = PASTA_COMPUTO_MENSAL / f"{mes_ref}_matriz.csv"
    caminho_vee_one = PASTA_COMPUTO_MENSAL / f"{mes_ref}_vee_one.csv"
    caminho_com_estoque = PASTA_COMPUTO_MENSAL / f"{mes_ref}_com_estoque.csv"
    caminho_resumo = PASTA_COMPUTO_MENSAL / f"{mes_ref}_resumo.json"

    contratual = None
    if caminho_matriz.exists():
        matriz = pd.read_csv(caminho_matriz, dtype={"matricula": str})
        contratual = matriz.dropna(subset=["montada"]).groupby("dia")["montada"].mean().mul(100).reset_index()

    vee_one = pd.read_csv(caminho_vee_one) if caminho_vee_one.exists() else None
    com_estoque = pd.read_csv(caminho_com_estoque) if caminho_com_estoque.exists() else None

    n_pontuadas = None
    if caminho_resumo.exists():
        import json
        with open(caminho_resumo, encoding="utf-8") as f:
            n_pontuadas = len(json.load(f).get("aeronaves_pontuadas", []))

    return contratual, vee_one, com_estoque, n_pontuadas


def _grafico_evolucao_percentual(do_mes, mes_escolhido):
    """4 linhas de % montadas no mesmo mês do gráfico acima — pedido do
    Wallace, 2026-08-14: "a media de montada geral, conta itens fora do
    contrato, a media vee one real e a media contratual [...] no gráfico
    lá dentro da disp diária" (gráfico novo e separado, não misturado com a
    contagem de aeronaves do gráfico D x M acima — escalas diferentes).
    Depois, mais uma: "coloca uma a mais, vai ser a estatística da roxa, só
    que a porcentagem vai ser sob as aeronaves do contrato, ou seja sobre
    23" (2026-08-14) — mesmo numerador da "Geral" (`montadas_hoje`, direto
    do relatório diário), mas dividido pelo total de aeronaves "dentro do
    contrato" (não pelo total do relatório inteiro).

    - **Geral** — direto do próprio relatório diário (Coordenadoria), soma
      dos 7 códigos de situação como total (a mesma regra de consistência
      já usada na extração) e `montadas_hoje` como numerador — cobre
      **todas** as aeronaves do relatório, dentro ou fora do contrato
      (confirmado pelo Wallace: "vai ser a que já puxa da todo dia, já
      puxa da mensagem da disp diária, ela já tá lá" — não é um cálculo
      novo, só uma % em cima do que a Disponibilidade Diária já extrai).
    - **Geral / aeronaves do contrato** — mesmo `montadas_hoje`, mas
      dividido só pelas aeronaves "dentro do contrato" (mesma contagem do
      Cômputo Mensal, ~23) — não filtra quais aeronaves específicas estão
      montadas, só troca o denominador; pode passar de 100% se
      `montadas_hoje` incluir aeronave fora do contrato.
    - **Contratual**, **real VEE ONE** e **com estoque** — vêm prontas do
      Cômputo Mensal (Contrato 005), só aeronaves "dentro do contrato" (ver
      `_carregar_percentuais_computo_mensal`). Em 2026-12-26 o Wallace pediu
      5 linhas: "o contratual é o que ela ganha, ou seja, sem estoque. Aí
      tem o real V1, que é desconsiderando os tempos e movimentos [...] mas
      ainda é sem estoque. E aí a gente pode fazer o com estoque. Tipo
      assim, que é dela, mas eu não conto." Ver
      `calcular_medias_diarias_vee_one` no Cômputo Mensal."""
    st.markdown("##### Evolução no mês — % de aeronaves montadas (contratual x real VEE ONE x com estoque x geral)")

    do_mes = do_mes.copy()
    total_situacao = do_mes[COLUNAS_SITUACAO_RESUMO].sum(axis=1)
    do_mes["pct_geral"] = (100 * do_mes["montadas_hoje"] / total_situacao).where(total_situacao > 0)

    contratual, vee_one, com_estoque, n_pontuadas = _carregar_percentuais_computo_mensal(mes_escolhido.year, mes_escolhido.month)
    if n_pontuadas:
        do_mes["pct_geral_contrato"] = 100 * do_mes["montadas_hoje"] / n_pontuadas

    fig = go.Figure()
    if contratual is not None:
        fig.add_trace(go.Scatter(
            x=contratual["dia"], y=contratual["montada"], mode="lines+markers",
            name="Contratual (o que a VEE ONE recebe)", line=dict(color=AMBER, width=3),
        ))
    if vee_one is not None:
        fig.add_trace(go.Scatter(
            x=vee_one["dia"], y=vee_one["montada"], mode="lines+markers",
            name="Real VEE ONE (sem estoque, desde a abertura)",
            line=dict(color=CYAN, dash="dot"), marker=dict(size=5),
        ))
    if com_estoque is not None:
        fig.add_trace(go.Scatter(
            x=com_estoque["dia"], y=com_estoque["montada"], mode="lines+markers",
            name="Com estoque da FAB (entra na planilha, não negativa)",
            line=dict(color=STATUS["critical"], dash="dashdot"), marker=dict(size=5),
        ))
    if n_pontuadas:
        fig.add_trace(go.Scatter(
            x=do_mes["dia"], y=do_mes["pct_geral_contrato"], mode="lines+markers",
            name=f"Geral / aeronaves do contrato ({n_pontuadas})",
            line=dict(color=CATEGORICA[2], dash="dash"), marker=dict(size=5),
        ))
    fig.add_trace(go.Scatter(
        x=do_mes["dia"], y=do_mes["pct_geral"], mode="lines+markers",
        name="Geral (todas as aeronaves do relatório, com as desmontadas)",
        line=dict(color=CATEGORICA[2]),
    ))

    ultimo_dia_mes = mes_escolhido.end_time.day
    fig.update_layout(
        xaxis_title="Dia do mês", yaxis_title="% montadas", yaxis_range=[0, 105], legend_title="",
        xaxis_range=[0.5, ultimo_dia_mes + 0.5],
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    layout_grafico(fig, altura=300)
    # `layout_grafico` sempre volta a margem de cima pra 10px — insuficiente
    # pra legenda horizontal acima do gráfico, que ficava sobrepondo as
    # linhas (achado pelo Wallace, 2026-08-14: "só a legenda que ficou
    # embora [sobreposta]"). Abre espaço só pra essa figura.
    fig.update_layout(margin=dict(t=55))
    st.plotly_chart(fig, width="stretch")

    if contratual is None or vee_one is None or com_estoque is None or not n_pontuadas:
        st.info(
            "\"Geral / aeronaves do contrato\", \"Contratual\", \"real VEE ONE\" e/ou \"com estoque\" não aparecem — o "
            "Cômputo Mensal desse mês ainda não foi calculado no Fechamento Mensal (Contrato 005). Abra "
            "lá e clique em \"🔄 Recalcular\" pra essas linhas aparecerem aqui também."
        )
    st.caption(
        "🟠 Contratual = Cômputo Mensal oficial, o que a VEE ONE recebe: só emergência sem estoque, "
        "a partir do dia útil seguinte à data da informação. 🔵 Real VEE ONE = também só sem estoque, "
        "mas desde a data de abertura, sem esperar dia útil (tira os tempos e movimentos do registro). "
        "🔴 Com estoque = mesma regra da real, contando também as emergências com estoque da FAB: elas "
        "entram na planilha, a coordenação confere o estoque e marca \"Sim\"; não negativa, mas o "
        "fornecimento continua com a empresa (consumível, reparável ou movimentação de interesse comum). "
        "Essas 3 contam só as aeronaves dentro do contrato. 🟣 Geral / "
        f"aeronaves do contrato = montadas do relatório diário divididas pelas {n_pontuadas or '?'} "
        "aeronaves dentro do contrato (pode passar de 100% se alguma montada estiver fora do contrato). "
        "🟣 Geral = montadas sobre todas as aeronaves do relatório, inclusive as desmontadas."
    )


def _secao_evolucao(relatorios):
    """Evolução diária/semanal/mensal da frota inteira, tudo dentro da
    própria Disponibilidade Diária (2026-07-23, pedido do Wallace:
    "historico de disponibidade, vamos criar tb ... historicos semanais, e
    comparacoes diarias, mensais, tudo ali dentro da disponiblidade diaria
    mesmo"). A comparação diária (com o relatório imediatamente anterior)
    já existia na aba "Situação do dia" — aqui entram semana e mês, que
    faltavam."""
    if relatorios.empty or len(relatorios) < 2:
        st.info("Ainda não há histórico suficiente pra mostrar evolução.")
        return

    datas = sorted(relatorios["data_referencia"].dt.date.unique())

    _tabela_semana(relatorios, datas)
    st.divider()
    _grafico_evolucao_mes(relatorios)
    st.divider()
    _grafico_mensal(relatorios)


def _pendencias_rac_por_dia(dados, matricula):
    """Total de PNs distintos faltantes (RAC) por dia, pra cruzar com a
    situação operacional da mesma aeronave no histórico da Disponibilidade."""
    historico_rac = dados.get("rac_historico")
    if historico_rac is None or historico_rac.empty:
        return None
    hist_aeronave = historico_rac[historico_rac["matricula"] == str(matricula)]
    if hist_aeronave.empty:
        return None
    por_dia = hist_aeronave.groupby("data")["pn"].nunique().reset_index()
    por_dia.columns = ["data_referencia", "total_pendencias_rac"]
    return por_dia


def _detalhe_aeronave(dados, matricula):
    aeronaves = dados["disp_aeronaves"]

    if st.button("← Voltar à lista"):
        st.session_state["disp_aeronave_selecionada"] = None
        st.rerun()

    hist = aeronaves[aeronaves["matricula"] == matricula].sort_values("data_referencia")
    if hist.empty:
        st.warning("Aeronave não encontrada nos relatórios carregados.")
        return
    atual = hist.iloc[-1]

    st.title(f"FAB {matricula}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Situação atual", f"{atual['situacao']} — {NOME_SITUACAO.get(atual['situacao'], '')}")
    c2.metric("Unidade", atual["unidade"] or "—")
    c3.metric("Último relatório", atual["data_referencia"].strftime("%d/%m/%Y"))

    aba_atual, aba_historico = st.tabs(["Situação atual", "Histórico"])

    with aba_atual:
        ocorrencia = atual["ocorrencia"] if pd.notna(atual["ocorrencia"]) else "—"
        dpe = atual["dpe_texto_original"] if pd.notna(atual["dpe_texto_original"]) else "—"
        st.markdown(f"**Ocorrência:** {ocorrencia}")
        st.markdown(f"**DPE:** {dpe}")

    with aba_historico:
        if len(hist) < 2:
            st.info(
                "Só existe 1 relatório com esta aeronave até agora — o histórico vai crescendo "
                "conforme os relatórios diários forem chegando (seg-sex, via atualização automática)."
            )

        st.markdown("##### Linha do tempo — situação por relatório")
        fig = px.scatter(
            hist, x="data_referencia", y="situacao",
            color="situacao", color_discrete_map=COR_SITUACAO,
            category_orders={"situacao": ORDEM_SITUACAO},
        )
        fig.update_traces(marker=dict(size=12))
        fig.update_layout(yaxis_title="", xaxis_title="", showlegend=False)
        layout_grafico(fig, altura=220)
        st.plotly_chart(fig, width="stretch")

        tabela = hist[["data_referencia", "situacao", "ocorrencia", "dpe_texto_original"]].copy()

        pendencias_por_dia = _pendencias_rac_por_dia(dados, matricula)
        if pendencias_por_dia is not None:
            tabela = tabela.merge(pendencias_por_dia, on="data_referencia", how="left")
            tabela["total_pendencias_rac"] = tabela["total_pendencias_rac"].apply(
                lambda v: "—" if pd.isna(v) else f"{int(v)} PN(s)"
            )

        tabela["data_referencia"] = tabela["data_referencia"].dt.strftime("%d/%m/%Y")
        colunas = {
            "data_referencia": "Data", "situacao": "Situação",
            "ocorrencia": "Ocorrência", "dpe_texto_original": "DPE",
            "total_pendencias_rac": "Pendências RAC (mesmo dia)",
        }
        tabela = tabela.rename(columns=colunas).fillna("—").sort_values("Data", ascending=False)
        st.dataframe(tabela, hide_index=True, width="stretch")
        if pendencias_por_dia is not None:
            st.caption(
                "\"Pendências RAC (mesmo dia)\" só aparece nas datas em que o RAC também foi "
                "atualizado (a partir de 2026-07-06) — ver Coordenadoria/00_Instrucoes/rac.md."
            )

        csv = tabela.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Exportar histórico desta aeronave", csv,
                            file_name=f"historico_disponibilidade_{matricula}.csv", mime="text/csv")
