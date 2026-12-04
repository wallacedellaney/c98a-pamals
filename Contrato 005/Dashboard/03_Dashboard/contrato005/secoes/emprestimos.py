"""Tela "Empréstimos" — material emprestado/retirado de estoque e o que
falta devolver, a partir da planilha "Devoluções". Ver
00_Instrucoes/emprestimos.md.
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from shared import horario
from contrato005.components import data_global
from contrato005.components.paleta import AMBER, CATEGORICA, STATUS, layout_grafico
from contrato005.components.utils import ordenar_unicos


def _datas_disponiveis(historico):
    if historico is None or historico.empty:
        return []
    return sorted(pd.to_datetime(historico["data_snapshot"]).dt.date.unique())


def _quantidade_efetiva_historico(df_dia):
    """Mesma regra da tela inteira: linha sem quantidade registrada conta
    como 1. Snapshots de antes de 2026-07-23 nem têm a coluna "quantidade"
    (acrescentada nessa data) — nesse caso todas contam como 1."""
    if "quantidade" not in df_dia.columns:
        return pd.Series(1.0, index=df_dia.index)
    return df_dia["quantidade"].fillna(1)


def _diff_dias(historico, data_anterior, data_atual):
    """Compara o snapshot de `data_anterior` com o de `data_atual` (ambos
    datetime.date), por numero_ordem: pedidos novos (apareceram) e
    devolvidos (status virou "OK" e antes não era). Outras mudanças de
    status (ex.: virou "Desconsiderado") entram num 3º grupo, só pra não
    sumir silenciosamente."""
    hist = historico.copy()
    hist["data_snapshot"] = pd.to_datetime(hist["data_snapshot"]).dt.date

    ant = hist[hist["data_snapshot"] == data_anterior].set_index("numero_ordem")
    atu = hist[hist["data_snapshot"] == data_atual].set_index("numero_ordem")
    chaves_ant, chaves_atu = set(ant.index), set(atu.index)

    novos_chaves = chaves_atu - chaves_ant
    devolvidos_chaves, outras_chaves = [], []
    for chave in chaves_ant & chaves_atu:
        s_ant, s_atu = ant.loc[chave, "status"], atu.loc[chave, "status"]
        if s_ant != s_atu:
            (devolvidos_chaves if s_atu == "OK" else outras_chaves).append(chave)

    def _subset(chaves):
        return atu.loc[sorted(chaves)].reset_index() if chaves else atu.iloc[0:0].reset_index()

    return {"novos": _subset(novos_chaves), "devolvidos": _subset(devolvidos_chaves), "outras": _subset(outras_chaves)}


def _secao_o_que_mudou(historico):
    st.markdown("##### O que mudou de um dia para o outro")
    datas = _datas_disponiveis(historico)
    if len(datas) < 2:
        st.caption("Ainda não há histórico suficiente pra comparar 2 dias.")
        return
    data_atual, data_anterior = datas[-1], datas[-2]
    st.caption(f"Comparando {data_anterior.strftime('%d/%m/%Y')} → {data_atual.strftime('%d/%m/%Y')}")

    diff = _diff_dias(historico, data_anterior, data_atual)
    novos, devolvidos = diff["novos"], diff["devolvidos"]
    qtd_novos = _quantidade_efetiva_historico(novos).sum()
    qtd_devolvidos = _quantidade_efetiva_historico(devolvidos).sum()

    c1, c2 = st.columns(2)
    c1.metric("Novos pedidos", len(novos), f"{qtd_novos:,.0f} unid.".replace(",", "."), delta_color="off")
    c2.metric("Devolvidos", len(devolvidos), f"{qtd_devolvidos:,.0f} unid.".replace(",", "."), delta_color="off")

    if not diff["outras"].empty:
        with st.expander(f"⚠️ {len(diff['outras'])} item(ns) com outra mudança de status (ex.: virou Desconsiderado)"):
            st.dataframe(diff["outras"][["numero_ordem", "part_number", "destino", "status"]],
                         hide_index=True, width="stretch")

    if not novos.empty or not devolvidos.empty:
        with st.expander("Ver os itens que mudaram"):
            if not novos.empty:
                st.caption("Novos pedidos")
                st.dataframe(novos[["numero_ordem", "part_number", "categoria", "destino", "anv"]],
                             hide_index=True, width="stretch")
            if not devolvidos.empty:
                st.caption("Devolvidos")
                st.dataframe(devolvidos[["numero_ordem", "part_number", "categoria", "destino", "anv"]],
                             hide_index=True, width="stretch")


def _semanas_disponiveis(datas):
    """Segundas-feiras de cada semana que tem pelo menos 1 snapshot —
    "semana" pro Wallace é sempre segunda a sexta (2026-07-23: "semana
    entenda de segunda a sexta")."""
    segundas = sorted({d - pd.Timedelta(days=d.weekday()) for d in datas})
    return segundas


def _secao_semana(historico):
    st.markdown("##### Histórico da semana (segunda a sexta)")
    datas = _datas_disponiveis(historico)
    if not datas:
        st.caption("Ainda não há histórico suficiente.")
        return
    semanas = _semanas_disponiveis(datas)

    semana_escolhida = st.selectbox(
        "Semana", semanas, index=len(semanas) - 1,
        format_func=lambda seg: f"Semana de {seg.strftime('%d/%m/%Y')} a {(seg + pd.Timedelta(days=4)).strftime('%d/%m/%Y')}",
        key="emp_semana",
    )

    hist = historico.copy()
    hist["data_snapshot"] = pd.to_datetime(hist["data_snapshot"]).dt.date
    dias_uteis = [semana_escolhida + pd.Timedelta(days=i) for i in range(5)]
    nomes_dia = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"]

    linhas = []
    dia_anterior_com_dado = None
    # Acha o último snapshot antes do início da semana, pra calcular o
    # "novos/devolvidos" do próprio segunda-feira também (comparado com a
    # sexta da semana anterior, não só a partir de terça).
    anteriores = [d for d in datas if d < semana_escolhida]
    if anteriores:
        dia_anterior_com_dado = anteriores[-1]

    for nome, dia in zip(nomes_dia, dias_uteis):
        if dia not in datas:
            linhas.append({"Dia": nome, "Data": dia.strftime("%d/%m"), "Pendentes": "—", "Devolvidos (OK)": "—",
                            "Total": "—", "Novos": "—", "Devolvidos no dia": "—"})
            continue
        df_dia = hist[hist["data_snapshot"] == dia]
        pendentes = int((df_dia["status"] == "Pendente").sum())
        ok = int((df_dia["status"] == "OK").sum())
        total = len(df_dia)
        if dia_anterior_com_dado is not None:
            diff = _diff_dias(historico, dia_anterior_com_dado, dia)
            novos, devolvidos_dia = str(len(diff["novos"])), str(len(diff["devolvidos"]))
        else:
            novos, devolvidos_dia = "—", "—"
        # Colunas viram texto de propósito (mesmo as numéricas) — misturar
        # número e "—" na mesma coluna quebra a conversão pra Arrow do
        # st.dataframe (bug real visto ao testar: ArrowInvalid "Could not
        # convert '—'... to int64").
        linhas.append({"Dia": nome, "Data": dia.strftime("%d/%m"), "Pendentes": str(pendentes),
                        "Devolvidos (OK)": str(ok), "Total": str(total), "Novos": novos,
                        "Devolvidos no dia": devolvidos_dia})
        dia_anterior_com_dado = dia

    st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
    st.caption(
        "\"Novos\"/\"Devolvidos no dia\" comparam com o snapshot anterior disponível (o dia útil de "
        "antes, mesmo que seja da semana passada). \"—\" = sem relatório salvo naquele dia (raro num dia útil)."
    )


def _linha_mensal(df, coluna_data, cor):
    serie = df.dropna(subset=[coluna_data]).copy()
    if serie.empty:
        st.info("Sem datas registradas ainda.")
        return
    serie["mes"] = pd.to_datetime(serie[coluna_data]).dt.to_period("M").astype(str)
    contagem = serie.groupby("mes")["quantidade_efetiva"].sum().reset_index(name="quantidade").sort_values("mes")
    fig = px.line(contagem, x="mes", y="quantidade", markers=True, color_discrete_sequence=[cor])
    fig.update_layout(xaxis_title="", yaxis_title="Quantidade")
    layout_grafico(fig, altura=230)
    st.plotly_chart(fig, width="stretch")



# ---------------------------------------------------------------------------
# Consumíveis × Reparáveis — pedido do Wallace em 04/12/2026: "dividir um
# lado consumível e reparável... os consumíveis, a gente vai fazer a conta
# simples de quantos devolveram e ter uma estatística. Dos reparáveis, a gente
# não abate, a gente vai controlar um fluxo de quantos itens estão sendo
# movimentados, quantos devolveu, quantos pegou."
# Regras (atas de agosto/setembro de 2026 e decisão de 09/11/2026): baixa só
# para consumível (status "OK"); reparável (CAT R/T) só é computado, nunca
# abatido — "Reparável – computado" (ou "OK" antigo) = devolvido;
# "Reparável – pendente" = devolução informada sem comprovação.
# ---------------------------------------------------------------------------
CORTE_REPARAVEIS_ANTIGOS = pd.Timestamp(2026, 7, 1)
VERMELHO = "#e2564f"
CINZA = "#7d8796"
FAIXAS_IDADE = [("até 30 dias", 0, 30), ("31 a 90", 31, 90), ("91 a 180", 91, 180),
                ("181 a 365", 181, 365), ("mais de 365", 366, 100000)]


def _classe_reparavel(linha):
    if linha["status"] in ("Reparável – computado", "OK"):
        return "Devolvido (computado)"
    if linha["status"] == "Reparável – pendente":
        return "Informada, sem comprovação"
    if linha["aguardando_analise"]:
        return "Informada, não analisada"
    return "Sem devolução"


def _fmt(n):
    return f"{n:,.0f}".replace(",", ".")


def _grafico_fluxo(meses, saida, volta, acumulado, nome_saida, nome_volta, nome_acum, cor_saida, cor_volta):
    fig = go.Figure()
    fig.add_bar(x=meses, y=saida, name=nome_saida, marker_color=cor_saida)
    fig.add_bar(x=meses, y=volta, name=nome_volta, marker_color=cor_volta)
    fig.add_scatter(x=meses, y=acumulado, name=nome_acum, yaxis="y2", mode="lines+markers",
                    line=dict(color=VERMELHO, width=3))
    fig.update_layout(
        barmode="group", xaxis_title="", yaxis_title="Unidades no mês",
        yaxis2=dict(overlaying="y", side="right", showgrid=False, title="Em aberto (acum.)",
                    tickfont=dict(color=VERMELHO), title_font=dict(color=VERMELHO)),
        legend=dict(orientation="h", y=-0.25, x=0),
    )
    layout_grafico(fig, altura=300)
    return fig


def _por_mes(serie_datas, pesos):
    base = pd.DataFrame({"mes": serie_datas.dt.to_period("M").astype(str), "q": pesos}).dropna(subset=["mes"])
    base = base[base["mes"] != "NaT"]
    return base.groupby("mes")["q"].sum()


def _secao_consumiveis_reparaveis(df):
    st.markdown("##### Consumíveis × Reparáveis")
    st.caption(
        "Consumível (CAT C) dá baixa: só conta como devolvido o \"OK\" — entrega no PAMA-LS com etiqueta, "
        "conferida pela Fiscalização. Reparável (CAT R/T) não dá baixa: só controle do fluxo "
        "(retirado × devolvido × em aberto). Pedido do Wallace em 04/12/2026."
    )
    hoje = pd.Timestamp(horario.hoje_br())
    cat = df["categoria"].astype(str).str.strip().str.upper()
    cons = df[cat == "C"].copy()
    rep = df[cat.isin(["R", "T"])].copy()

    col_c, col_r = st.columns(2)

    with col_c:
        st.markdown("**Consumíveis — devolução com baixa**")
        total = cons["quantidade_efetiva"].sum()
        ok = cons.loc[cons["status"] == "OK"]
        ok_q = ok["quantidade_efetiva"].sum()
        aberto = cons[cons["status"] != "OK"].copy()
        aberto["dias"] = (hoje - aberto["pedido_envio"]).dt.days
        pct = 100 * ok_q / total if total else 0
        mais180 = aberto[aberto["dias"] > 180]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Retirado (un)", _fmt(total), help=f"{len(cons)} linhas")
        m2.metric("Devolvido c/ baixa", f"{_fmt(ok_q)} un", f"{pct:.1f}%".replace(".", ","), delta_color="off")
        m3.metric("Em aberto (un)", _fmt(aberto["quantidade_efetiva"].sum()), help=f"{len(aberto)} linhas")
        m4.metric("> 180 dias", f"{len(mais180)} lin", help=f"{_fmt(mais180['quantidade_efetiva'].sum())} unidades")

        ultima = ok["data_devolucao"].dropna()
        ultima = ultima[ultima <= hoje]
        if not ultima.empty:
            desde = (ultima.max() + pd.offsets.MonthBegin(1)).normalize()
            saiu = cons.loc[cons["pedido_envio"] >= desde, "quantidade_efetiva"].sum()
            st.error(
                f"🔴 Última devolução de consumível com baixa: **{ultima.max().strftime('%m/%Y')}**. "
                f"Desde {desde.strftime('%m/%Y')} saíram **{_fmt(saiu)} unidades** e nenhuma voltou com baixa."
            )

        saida = _por_mes(cons["pedido_envio"], cons["quantidade_efetiva"])
        volta = _por_mes(ok["data_devolucao"].where(ok["data_devolucao"] <= hoje), ok["quantidade_efetiva"])
        abertos_mes = _por_mes(aberto["pedido_envio"], aberto["quantidade_efetiva"])
        meses = sorted(set(saida.index) | set(volta.index))
        fig = _grafico_fluxo(
            meses, [saida.get(m, 0) for m in meses], [volta.get(m, 0) for m in meses],
            pd.Series([abertos_mes.get(m, 0) for m in meses]).cumsum().tolist(),
            "Retirado do estoque FAB", "Devolvido com baixa", "Em aberto (acumulado, por mês de envio)",
            CINZA, STATUS["good"],
        )
        st.plotly_chart(fig, width="stretch")

        idade = pd.DataFrame([
            {"Tempo desde o envio": nome,
             "Linhas": int(((aberto["dias"] >= a) & (aberto["dias"] <= b)).sum()),
             "Unidades": int(aberto.loc[(aberto["dias"] >= a) & (aberto["dias"] <= b), "quantidade_efetiva"].sum())}
            for nome, a, b in FAIXAS_IDADE
        ])
        st.caption("Consumíveis em aberto por tempo desde o envio")
        st.dataframe(idade, hide_index=True, width="stretch")

    with col_r:
        st.markdown("**Reparáveis — só controle (sem baixa)**")
        rep["classe"] = rep.apply(_classe_reparavel, axis=1)
        q = rep.groupby("classe")["quantidade_efetiva"].sum()
        n1, n2, n3, n4 = st.columns(4)
        n1.metric("Retirado (un)", _fmt(rep["quantidade_efetiva"].sum()), help=f"{len(rep)} linhas")
        n2.metric("Devolvido (computado)", _fmt(q.get("Devolvido (computado)", 0)))
        n3.metric("Informada s/ comprovação", _fmt(q.get("Informada, sem comprovação", 0) + q.get("Informada, não analisada", 0)))
        n4.metric("Sem devolução", _fmt(q.get("Sem devolução", 0)))

        devolvidos = rep[rep["classe"] == "Devolvido (computado)"]
        abertos_r = rep[rep["classe"] != "Devolvido (computado)"].copy()
        ult_r = devolvidos["data_devolucao"].dropna()
        ult_r = ult_r[ult_r <= hoje]
        if not ult_r.empty:
            desde_r = (ult_r.max() + pd.offsets.MonthBegin(1)).normalize()
            saiu_r = rep.loc[rep["pedido_envio"] >= desde_r, "quantidade_efetiva"].sum()
            st.warning(
                f"Última devolução de reparável computada: **{ult_r.max().strftime('%m/%Y')}**. "
                f"Desde {desde_r.strftime('%m/%Y')} saíram **{_fmt(saiu_r)} unidades**."
            )
        saida_r = _por_mes(rep["pedido_envio"], rep["quantidade_efetiva"])
        volta_r = _por_mes(devolvidos["data_devolucao"].where(devolvidos["data_devolucao"] <= hoje),
                           devolvidos["quantidade_efetiva"])
        abertos_mes_r = _por_mes(abertos_r["pedido_envio"], abertos_r["quantidade_efetiva"])
        meses_r = sorted(set(saida_r.index) | set(volta_r.index))
        fig = _grafico_fluxo(
            meses_r, [saida_r.get(m, 0) for m in meses_r], [volta_r.get(m, 0) for m in meses_r],
            pd.Series([abertos_mes_r.get(m, 0) for m in meses_r]).cumsum().tolist(),
            "Retirado do estoque FAB", "Devolvido (computado)", "Sem devolução computada (acumulado)",
            AMBER, CATEGORICA[2],
        )
        st.plotly_chart(fig, width="stretch")

        antigos = abertos_r[abertos_r["pedido_envio"] < CORTE_REPARAVEIS_ANTIGOS].sort_values("pedido_envio")
        with st.expander(f"Reparáveis enviados antes de 01/07/2026 ainda em aberto ({len(antigos)} linhas, "
                         f"{_fmt(antigos['quantidade_efetiva'].sum())} un) — prazo pedido à empresa"):
            tabela = antigos[["numero_ordem", "part_number", "descricao", "categoria", "quantidade_efetiva",
                              "pedido_envio", "anv", "destino", "classe", "numero_rc"]].copy()
            tabela["pedido_envio"] = tabela["pedido_envio"].dt.strftime("%d/%m/%Y")
            st.dataframe(tabela.rename(columns={
                "numero_ordem": "Nº", "part_number": "PN", "descricao": "Descrição", "categoria": "CAT",
                "quantidade_efetiva": "Qtd", "pedido_envio": "Envio", "anv": "ANV", "destino": "Destino",
                "classe": "Situação", "numero_rc": "Recibo informado",
            }), hide_index=True, width="stretch", height=min(35 * (len(tabela) + 1) + 3, 420))


def render(dados):
    if data_global.mostrar_snapshot_se_necessario(dados, "devolucoes"):
        return

    st.title("Empréstimos")
    st.caption(
        "Material retirado do estoque/emprestado e pendente de devolução — fonte: planilha \"Devoluções\". "
        "Ver 00_Instrucoes/emprestimos.md."
    )

    df = dados.get("devolucoes")
    if df is None or df.empty:
        st.info("Ainda não foi carregado — ver 00_Instrucoes/emprestimos.md pra buscar do Drive.")
        return

    atualizado_em = dados.get("devolucoes_atualizado_em")
    if atualizado_em:
        st.caption(f"Última atualização: **{horario.fromtimestamp_br(atualizado_em).strftime('%d/%m/%Y %H:%M')}**")

    # Uma linha de pedido pode ser de mais de 1 unidade (ex.: "10 EA" numa
    # linha só) — pra estatística de quantidade, pesamos pela coluna
    # "quantidade" (não só contamos linhas). Pedido do Wallace em
    # 2026-07-12 e reconfirmado em 2026-07-13 ("tem q multiplicar as
    # linhas pela quantidade, ai a gente consegue ver quantos itens foram
    # emprestados e quantos foram devolvidos"). Linha sem quantidade
    # registrada conta como 1 (mesma unidade mínima de antes).
    df = df.copy()
    df["quantidade_efetiva"] = df["quantidade"].fillna(1)

    # "Aguardando análise" — pedido do Wallace, 2026-08-13: "tem alguns que
    # foram preenchidos mas ainda não foram analisados, eles preencheram lá
    # mas não analisei" — a empresa (VEE ONE) já escreveu detalhe de
    # entrega/recibo/data de devolução na planilha, mas a coluna "Status"
    # continua "Pendente" porque ninguém confirmou ainda (não é a mesma
    # coisa que "Pendente" sem informação nenhuma — aqui já tem o que
    # revisar). Não mexemos no "Status" sozinhos (isso é julgamento do
    # Wallace, não nosso) — só sinalizamos pra facilitar achar.
    CAMPOS_PREENCHIDOS_PELA_EMPRESA = [
        "detalhe_entrega", "numero_rc", "nf_devolucao_vee_one", "data_devolucao", "observacao_empresa",
    ]
    df["aguardando_analise"] = (df["status"] == "Pendente") & df[CAMPOS_PREENCHIDOS_PELA_EMPRESA].notna().any(axis=1)

    total = len(df)
    total_qtd = df["quantidade_efetiva"].sum()
    pendentes = int((df["status"] == "Pendente").sum())
    ok = int((df["status"] == "OK").sum())
    pendentes_qtd = df.loc[df["status"] == "Pendente", "quantidade_efetiva"].sum()
    ok_qtd = df.loc[df["status"] == "OK", "quantidade_efetiva"].sum()
    pct_ok = round(100 * ok / total) if total else 0

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total de itens (linhas)", total)
    c2.metric("Total de quantidade", f"{total_qtd:,.0f}".replace(",", "."))
    c3.metric("Emprestados, pendentes (quantidade)", f"{pendentes_qtd:,.0f}".replace(",", "."), delta_color="inverse")
    c4.metric("Devolvidos, OK (quantidade)", f"{ok_qtd:,.0f}".replace(",", "."))
    c5.metric("% concluído", f"{pct_ok}%")
    st.caption(
        "\"Total de quantidade\" soma a coluna Quantidade de cada linha (não é a mesma unidade de "
        "medida sempre — EA, GM, LB etc. somados juntos), pra dar noção de volume além da contagem de "
        "linhas. \"Pendentes\"/\"OK\" em quantidade mostram quantos itens ainda faltam devolver x quantos "
        "já foram devolvidos, de verdade (não só quantas linhas de pedido)."
    )

    n_aguardando = int(df["aguardando_analise"].sum())
    if n_aguardando:
        st.warning(
            f"⏳ **{n_aguardando} item(ns) com \"Status\" ainda \"Pendente\", mas a empresa já preencheu "
            "detalhe de entrega/recibo/data de devolução na planilha** — não é a mesma coisa que \"Pendente\" "
            "sem informação nenhuma, aqui já tem o que revisar pra fechar como \"OK\"."
        )
        with st.expander(f"⏳ Ver os {n_aguardando} item(ns) aguardando análise"):
            colunas_aguardando = [
                "numero_ordem", "part_number", "descricao", "destino", "detalhe_entrega",
                "numero_rc", "nf_devolucao_vee_one", "data_devolucao", "observacao_empresa",
            ]
            nomes_aguardando = {
                "numero_ordem": "Nº Ordem", "part_number": "Part Number", "descricao": "Descrição",
                "destino": "Destino", "detalhe_entrega": "Detalhe entrega", "numero_rc": "Nº RC",
                "nf_devolucao_vee_one": "NF devolução VEE ONE", "data_devolucao": "Data devolução",
                "observacao_empresa": "Observação Empresa",
            }
            tabela_aguardando = df.loc[df["aguardando_analise"], colunas_aguardando].copy()
            tabela_aguardando["data_devolucao"] = tabela_aguardando["data_devolucao"].astype(str).replace({"NaT": ""})
            st.dataframe(
                tabela_aguardando.rename(columns=nomes_aguardando), hide_index=True, width="stretch",
                height=min(35 * (len(tabela_aguardando) + 1) + 3, 400),
            )

    st.divider()
    _secao_consumiveis_reparaveis(df)

    st.divider()
    historico = dados.get("historico_devolucoes")
    col_mudou, col_semana = st.columns(2)
    with col_mudou:
        _secao_o_que_mudou(historico)
    with col_semana:
        _secao_semana(historico)

    st.divider()
    st.write("")
    col_linha, col_qtd = st.columns(2)
    with col_linha:
        st.caption("Devolvido: por linha (itens/pedidos)")
        contagem_linha = df["status"].value_counts().reset_index()
        contagem_linha.columns = ["status", "linhas"]
        fig = px.pie(
            contagem_linha, names="status", values="linhas", hole=0.55,
            color="status", color_discrete_map={"Pendente": STATUS["critical"], "OK": STATUS["good"]},
        )
        fig.update_traces(textinfo="value+percent", textfont_size=11)
        layout_grafico(fig, altura=230)
        st.plotly_chart(fig, width="stretch")

    with col_qtd:
        st.caption("Devolvido: por quantidade (unidades)")
        contagem_qtd = df.groupby("status")["quantidade_efetiva"].sum().reset_index()
        contagem_qtd.columns = ["status", "quantidade"]
        fig = px.pie(
            contagem_qtd, names="status", values="quantidade", hole=0.55,
            color="status", color_discrete_map={"Pendente": STATUS["critical"], "OK": STATUS["good"]},
        )
        fig.update_traces(textinfo="value+percent", textfont_size=11)
        layout_grafico(fig, altura=230)
        st.plotly_chart(fig, width="stretch")
    st.caption(
        "Os dois gráficos mostram a mesma coisa (Pendente x OK), só que um conta linhas de pedido e o "
        "outro soma a quantidade real de itens — compare os dois pra não se enganar com uma linha de "
        "quantidade grande dando a impressão de mais coisa devolvida do que realmente foi."
    )

    st.write("")
    col1, col2 = st.columns(2)
    with col1:
        st.caption("Por categoria (C/T/R) — por quantidade")
        cat = df.groupby("categoria")["quantidade_efetiva"].sum().reset_index()
        cat.columns = ["categoria", "quantidade"]
        fig = px.bar(cat, x="categoria", y="quantidade", color_discrete_sequence=[CATEGORICA[0]])
        fig.update_layout(xaxis_title="", yaxis_title="")
        layout_grafico(fig, altura=230)
        st.plotly_chart(fig, width="stretch")

    with col2:
        st.caption("Top unidades (destino) — por quantidade")
        destino = df.groupby("destino")["quantidade_efetiva"].sum().sort_values(ascending=False).head(8).reset_index()
        destino.columns = ["destino", "quantidade"]
        fig = px.bar(destino, x="quantidade", y="destino", orientation="h", color_discrete_sequence=[CATEGORICA[1]])
        fig.update_layout(
            xaxis_title="", yaxis_title="",
            yaxis={"categoryorder": "total ascending", "type": "category"},
        )
        layout_grafico(fig, altura=230)
        st.plotly_chart(fig, width="stretch")

    st.divider()
    st.markdown("##### Evolução mensal")
    col_emp, col_dev = st.columns(2)
    with col_emp:
        st.caption("Empréstimos por mês (data do pedido de envio) — por quantidade")
        _linha_mensal(df, "pedido_envio", AMBER)
    with col_dev:
        st.caption("Devoluções por mês (data de devolução) — por quantidade")
        _linha_mensal(df, "data_devolucao", STATUS["good"])

    st.divider()
    st.markdown("##### Todos os itens")

    c1, c2, c3, c4 = st.columns([1, 1, 1, 1.4])
    with c1:
        status_f = st.selectbox(
            "Status", ["Todos", "Pendente", "Pendente — aguardando análise", "OK"], key="emp_f_status",
        )
    with c2:
        categorias_f = st.multiselect("Categoria", ordenar_unicos(df["categoria"]), key="emp_f_categoria")
    with c3:
        destinos_f = st.multiselect("Destino", ordenar_unicos(df["destino"]), key="emp_f_destino")
    with c4:
        busca = st.text_input("🔎 Busca (PN, descrição, aeronave)", key="emp_f_busca")

    filtrado = df.copy()
    if status_f == "Pendente — aguardando análise":
        filtrado = filtrado[filtrado["aguardando_analise"]]
    elif status_f != "Todos":
        filtrado = filtrado[filtrado["status"] == status_f]
    if categorias_f:
        filtrado = filtrado[filtrado["categoria"].isin(categorias_f)]
    if destinos_f:
        filtrado = filtrado[filtrado["destino"].isin(destinos_f)]
    if busca:
        b = busca.strip().lower()
        filtrado = filtrado[
            filtrado["part_number"].astype(str).str.lower().str.contains(b, na=False)
            | filtrado["descricao"].astype(str).str.lower().str.contains(b, na=False)
            | filtrado["anv"].astype(str).str.lower().str.contains(b, na=False)
        ]

    filtrado = filtrado.copy()
    filtrado["status_exibido"] = filtrado["status"].where(
        ~filtrado["aguardando_analise"], "Pendente — aguardando análise",
    )

    colunas_tabela = [
        "numero_ordem", "part_number", "descricao", "categoria", "quantidade_texto",
        "pedido_emg", "motivo", "pedido_envio", "anv", "destino", "numero_rc",
        "nf_devolucao_vee_one", "data_devolucao", "observacao_fiscal", "observacao_empresa", "status_exibido",
    ]
    nomes_colunas = {
        "numero_ordem": "Nº Ordem", "part_number": "Part Number", "descricao": "Descrição",
        "categoria": "CAT", "quantidade_texto": "QTD", "pedido_emg": "Pedido/EMG",
        "motivo": "Motivo", "pedido_envio": "Pedido de envio", "anv": "ANV", "destino": "Destino",
        "numero_rc": "Nº RC", "nf_devolucao_vee_one": "NF devolução VEE ONE",
        "data_devolucao": "Data devolução", "observacao_fiscal": "Observação Fiscal",
        "observacao_empresa": "Observação Empresa", "status_exibido": "Status",
    }
    tabela = filtrado[colunas_tabela].rename(columns=nomes_colunas)
    st.caption(f"{len(tabela)} de {total} itens")
    st.dataframe(tabela, hide_index=True, width="stretch", height=460)

    csv = tabela.to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Exportar (CSV)", csv, file_name="emprestimos.csv", mime="text/csv")
