"""Página Fechamento Mensal — seletor de mês + 2 subseções: "Cômputo
Mensal" (ver 00_Instrucoes/computo_mensal.md) e "Atrasos" (ver
00_Instrucoes/atrasos.md — regras dadas pelo Wallace em 2026-07-10).
"""

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from shared import horario
from contrato005.components.paleta import AMBER, CYAN, LINE, PANEL, SECONDARY, STATUS, layout_grafico
from contrato005.components.utils import AVISO_MMAM_PREVIA, ordenar_unicos, formatar_moeda, formatar_numero

ABREV_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

SCRIPTS_PYTHON = Path(__file__).resolve().parents[3] / "05_Scripts" / "python"
if str(SCRIPTS_PYTHON) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PYTHON))

# Lê o tratado da Coordenadoria (Disponibilidade Diária) só como leitura de
# arquivo — nunca importar script/pacote de lá no mesmo processo (mesma
# regra documentada em disponibilidade_diaria.py::PASTA_COMPUTO_MENSAL, pro
# sentido inverso: colisão de módulo `common.py` entre áreas).
_RAIZ_PROJETO = Path(__file__).resolve().parents[5]
CAMINHO_DISPONIBILIDADE_DIARIA = _RAIZ_PROJETO / "Coordenadoria" / "02_Dados_Tratados" / "base_disponibilidade_diaria.xlsx"

from contrato005.data.carregar_dados import carregar_computo_mensal, carregar_reajuste, carregar_disponibilidade_historico
from contrato005.data.justificativas import carregar_justificativas, sincronizar_mes, STATUS_PENDENTE
from contrato005.components.exportar import gerar_pdf_bytes, gerar_xlsx_bytes
from calcular_computo_mensal import (
    _tem_comentario_cancelamento, calcular_medias_diarias_vee_one,
    calcular_mes_retroativo, carregar_mes_retroativo,
)


# Previsão até o fim do mês: leitura local do CSV gravado por
# calcular_computo_mensal.calcular_mes. Não importa uma função nova daquele
# módulo de propósito — no Streamlit Cloud o módulo antigo fica em memória
# depois do deploy e a importação nova quebrou a página (ImportError em
# 27/11/2026, site 005). Sem o arquivo, a previsão simplesmente não aparece.
_PASTA_COMPUTO = Path(__file__).resolve().parents[3] / "02_Dados_Tratados" / "computo_mensal"


def carregar_projecao(ano, mes):
    caminho = _PASTA_COMPUTO / f"{ano}-{mes:02d}_matriz_projecao.csv"
    if not caminho.exists():
        return None
    try:
        return pd.read_csv(caminho, dtype={"matricula": str})
    except Exception:
        return None

MESES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]


def _opcoes_mes(dados):
    """Todos os meses (ano-mês) presentes no histórico de emergências — o
    padrão selecionado é sempre o MÊS ATUAL (pedido do Wallace em
    2026-07-14: "é para sempre aparecer no mes atual"), não um mês fixo; se
    não houver dado ainda, usa só o mês atual."""
    df = dados.get("emergencias_totais")
    padrao = pd.Timestamp(horario.hoje_br()).to_period("M")
    if df is None or df.empty or "data_abertura" not in df.columns:
        return [padrao]
    periodos = pd.to_datetime(df["data_abertura"].dropna()).dt.to_period("M").unique()
    meses = sorted(set(periodos) | {padrao})
    return meses


def _formatar_mes(periodo):
    return f"{MESES_PT[periodo.month - 1]}/{periodo.year}"


def render(dados):
    st.title("Fechamento Mensal")
    st.caption("Fechamento mensal do Contrato 005 — cômputo do mês e atrasos.")

    opcoes = _opcoes_mes(dados)
    padrao = pd.Timestamp(horario.hoje_br()).to_period("M")
    indice_padrao = opcoes.index(padrao) if padrao in opcoes else len(opcoes) - 1

    mes_escolhido = st.selectbox(
        "Mês de referência",
        options=opcoes,
        index=indice_padrao,
        format_func=_formatar_mes,
        key="fecham_mes",
    )

    st.divider()

    # "Apresentação (RMA)" e "Ata de Reunião" ficam de fora no deploy da
    # empresa (005CELOG2025) — pedido do Wallace em 2026-07-18: "volta ele
    # [Fechamento Mensal], so nao quero apresentacao rma e ata de
    # reuniao(no site do contrato), no outro c98 geral tudo". Cômputo
    # Mensal, Atrasos e Financeiro (RMA) continuam visíveis nos 2 sites —
    # "Financeiro" só mostra os valores oficiais já apurados (aba 4.1),
    # mesmo princípio de transparência de "Atrasos".
    if dados.get("modo_externo"):
        aba_computo, aba_previsao, aba_atrasos, aba_financeiro, aba_historico = st.tabs(
            ["Cômputo Mensal", "Previsão (fim do mês)", "Atrasos", "Financeiro (RMA)", "Histórico Mensal"]
        )
    else:
        aba_computo, aba_previsao, aba_atrasos, aba_financeiro, aba_apresentacao, aba_ata, aba_historico = st.tabs(
            ["Cômputo Mensal", "Previsão (fim do mês)", "Atrasos", "Financeiro (RMA)", "Apresentação (RMA)", "Ata de Reunião", "Histórico Mensal"]
        )
        with aba_apresentacao:
            _apresentacao_rma(mes_escolhido)
        with aba_ata:
            _ata_reuniao(mes_escolhido)

    with aba_computo:
        _computo_mensal(mes_escolhido)

    with aba_previsao:
        _computo_mensal(mes_escolhido, previsao=True)

    with aba_financeiro:
        _financeiro_rma(mes_escolhido)

    with aba_atrasos:
        _atrasos(dados, mes_escolhido)

    with aba_historico:
        _historico_mensal_disponibilidade()



def _historico_mensal_disponibilidade():
    """% montada / % disponível por mês, desde o início do contrato
    (17/02/2025) — calculado direto dos relatórios diários de
    disponibilidade da Coordenadoria, SEM passar pelo Cômputo Mensal
    oficial (esse só existe a partir de meados de 2026, quando a coluna
    "Estoque" das emergências começou a ser preenchida — antes disso não
    dava pra saber se uma emergência tinha estoque ou não, então a regra
    de negativação atual não pode ser aplicada retroativamente). Pedido do
    Wallace em 2026-09-23: "queria ter desde o início do contrato... antes
    não tinha a parte de estoques". Ver 00_Instrucoes/disponibilidade_historico.md.

    % montada de um dia = montadas_hoje / (di+do+ii+in+itr+it+is+ip) — o
    denominador é a soma dos códigos de situação do resumo, que é o total
    de aeronaves do relatório daquele dia (evita ter que manter uma lista
    separada do tamanho da frota ao longo do tempo, que mudou)."""
    st.subheader("Histórico Mensal — % Montada e % Disponível")
    st.caption(
        "Desde 17/02/2025 (relatório mais antigo achado no Drive), calculado direto dos "
        "relatórios diários de disponibilidade — método diferente do Cômputo Mensal oficial "
        "(que só existe a partir de meados de 2026, quando passou a ter a coluna \"Estoque\" "
        "nas emergências). Os 2 números não são diretamente comparáveis mês a mês."
    )

    df, _ = carregar_disponibilidade_historico()
    if df.empty:
        st.info("Sem dados de disponibilidade histórica carregados.")
        return

    df = df.copy()
    df["data_referencia"] = pd.to_datetime(df["data_referencia"])
    df["total_frota"] = df["di"] + df["do_"] + df["ii"] + df["in_"] + df["itr"] + df["it"] + df["is_"] + df["ip"]
    df = df[df["total_frota"] > 0]
    df["pct_montada"] = df["montadas_hoje"] / df["total_frota"] * 100
    df["pct_disponivel"] = df["disponiveis_hoje"] / df["total_frota"] * 100
    df["mes"] = df["data_referencia"].dt.to_period("M")

    mensal = (
        df.groupby("mes")
        .agg(pct_montada=("pct_montada", "mean"), pct_disponivel=("pct_disponivel", "mean"),
             dias_com_relatorio=("pct_montada", "count"))
        .reset_index()
        .sort_values("mes")
    )
    mensal["mes_label"] = mensal["mes"].astype(str)

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=mensal["mes_label"], y=mensal["pct_montada"], name="% Montada",
                              mode="lines+markers", line=dict(color=CYAN, width=3)))
    fig.add_trace(go.Scatter(x=mensal["mes_label"], y=mensal["pct_disponivel"], name="% Disponível",
                              mode="lines+markers", line=dict(color=AMBER, width=3)))
    layout_grafico(fig, altura=420)
    fig.update_yaxes(title_text="%", rangemode="tozero")
    st.plotly_chart(fig, width="stretch")

    with st.expander("Tabela mensal"):
        tabela = mensal[["mes_label", "pct_montada", "pct_disponivel", "dias_com_relatorio"]].rename(columns={
            "mes_label": "Mês", "pct_montada": "% Montada", "pct_disponivel": "% Disponível",
            "dias_com_relatorio": "Dias com relatório",
        })
        tabela["% Montada"] = tabela["% Montada"].round(2)
        tabela["% Disponível"] = tabela["% Disponível"].round(2)
        st.dataframe(tabela, width="stretch", hide_index=True)


def _computo_mensal_retroativo(mes_escolhido):
    """Matriz aeronave x dia pra fev-nov/2025, ANTES do Cômputo Mensal
    oficial existir (sem campo Estoque ainda). Cálculo próprio, separado do
    oficial — ver calcular_computo_mensal.calcular_mes_retroativo."""
    st.subheader(f"Cômputo Mensal (retroativo) — {_formatar_mes(mes_escolhido)}")
    st.warning(
        "📜 Período anterior ao Cômputo Mensal oficial (que só existe a partir de dez/2025, quando o "
        "campo \"Estoque\" das emergências passou a ser preenchido). Esta é uma reconstrução "
        "**retroativa e não oficial**: usa a MESMA regra do Cômputo Mensal oficial (início = próximo "
        "dia útil após a data da informação, libera no dia seguinte ao atendimento), só SEM checar "
        "Estoque (todo AIFP/IPLR sempre negativa) — validada em 2026-09-25/26 contra as apresentações "
        "reais (\"RMA <mês>.pptx\") que o Wallace monta todo mês, com 27 de 29 combinações "
        "aeronave/mês batendo exato. Usa também o roster de aeronaves \"dentro do contrato\" daquele "
        "mês específico, reconstruído com o Wallace a partir da aba \"1.2\" de cada RMA mensal no "
        "Drive. Não substitui nem altera o Cômputo Mensal oficial."
    )

    col_calc, _ = st.columns([1, 3])
    with col_calc:
        if st.button("🔄 Recalcular", key="computo_retroativo_recalcular", width="stretch"):
            with st.spinner("Recalculando (retroativo)..."):
                calcular_mes_retroativo(mes_escolhido.year, mes_escolhido.month)
            st.rerun()

    df_matriz, df_motivos, resumo = carregar_mes_retroativo(mes_escolhido.year, mes_escolhido.month)
    if df_matriz is None:
        st.info("Ainda não foi calculado pra este mês — clique em \"Recalcular\".")
        return

    if resumo.get("adaptacao"):
        st.info(
            "Período de adaptação do contrato (fev/mar/abr de 2025, regra TR item 16.10.7): índice de "
            "montagem forçado em 1 — sem negativação, independente de emergências abertas."
        )

    c1, c2, c3 = st.columns(3)
    c1.metric("MMAM (retroativo)", f"{resumo['mmam_previa']}%" if resumo["mmam_previa"] is not None else "—")
    c2.metric("Aeronaves dentro do contrato", len(resumo["aeronaves_pontuadas"]))
    c3.metric("Dias no mês", resumo["ultimo_dia_mes"])

    st.markdown("##### Matriz aeronave x dia (1 = montada, 0 = desmontada)")
    pivot = df_matriz.pivot(index="matricula", columns="dia", values="montada")

    mapa_rotulo = {}
    fins_de_semana = set()
    for dia in pivot.columns:
        wd = date(mes_escolhido.year, mes_escolhido.month, int(dia)).weekday()
        rotulo = f"{dia} {ABREV_SEMANA[wd]}"
        mapa_rotulo[dia] = rotulo
        if wd >= 5:
            fins_de_semana.add(rotulo)

    percentual_dia = df_matriz.groupby("dia")["montada"].mean().mul(100)
    pivot.loc["% Montadas"] = percentual_dia
    pivot = pivot.rename(columns=mapa_rotulo)

    def _formatar_valor(matricula, v):
        if matricula == "% Montadas":
            return "" if pd.isna(v) else f"{v:.0f}%"
        if pd.isna(v):
            return ""
        return f"{v:.0f}"

    pivot_num = pivot
    pivot_texto = pivot_num.apply(lambda row: row.map(lambda v: _formatar_valor(row.name, v)), axis=1)

    def _cor_linha(row):
        matricula = row.name
        estilos = []
        for coluna in row.index:
            v = pivot_num.loc[matricula, coluna]
            if matricula == "% Montadas":
                estilos.append("font-weight: 700; border-top: 2px solid " + LINE + ";")
            elif pd.isna(v):
                estilos.append(f"background-color: {LINE}" if coluna in fins_de_semana else "")
            else:
                cor = STATUS["good"] if v == 1 else STATUS["critical"]
                estilos.append(f"background-color: {cor}55")
        return estilos

    styler = pivot_texto.style.apply(_cor_linha, axis=1)
    altura_tabela = 35 * (len(pivot) + 1) + 3
    st.dataframe(styler, width="stretch", height=altura_tabela)

    if not df_motivos.empty:
        with st.expander(f"📋 {len(df_motivos)} negativação(ões) no mês — motivo"):
            tabela = df_motivos[[
                "matricula", "numero_emergencia", "tipo", "nomenclatura",
                "data_info", "data_cancelamento", "periodo_no_mes_inicio", "periodo_no_mes_fim",
            ]].rename(columns={
                "matricula": "FAB", "numero_emergencia": "Emergência", "tipo": "Tipo",
                "nomenclatura": "Item", "data_info": "Informação", "data_cancelamento": "Cancelada/Atendida",
                "periodo_no_mes_inicio": "Negativa desde", "periodo_no_mes_fim": "Negativa até",
            })
            st.dataframe(tabela, width="stretch", hide_index=True)

def _mostrar_motivo_celula(matricula, dia, valor, df_motivos):
    if pd.isna(valor):
        st.info(f"FAB {matricula}, dia {dia}: ainda não decorrido — sem dado calculado.")
        return

    if valor == 1:
        st.markdown(
            f'<div style="background:{PANEL};border:1px solid {LINE};border-left:3px solid {STATUS["good"]};'
            f'border-radius:8px;padding:0.7rem 1rem;">'
            f'<strong>FAB {matricula}, dia {dia}:</strong> montada — sem negativação nesse dia.</div>',
            unsafe_allow_html=True,
        )
        return

    if df_motivos.empty:
        st.warning(f"FAB {matricula}, dia {dia}: desmontada, mas não achei o motivo (inesperado).")
        return

    motivos_aeronave = df_motivos[df_motivos["matricula"] == matricula].copy()
    motivos_aeronave["inicio_dia"] = pd.to_datetime(motivos_aeronave["periodo_no_mes_inicio"]).dt.day
    motivos_aeronave["fim_dia"] = pd.to_datetime(motivos_aeronave["periodo_no_mes_fim"]).dt.day
    encontrados = motivos_aeronave[(motivos_aeronave["inicio_dia"] <= dia) & (motivos_aeronave["fim_dia"] >= dia)]

    if encontrados.empty:
        st.warning(f"FAB {matricula}, dia {dia}: desmontada, mas não achei o motivo (inesperado).")
        return

    linhas_html = ""
    for _, m in encontrados.iterrows():
        cancelamento = m["data_cancelamento"] if pd.notna(m["data_cancelamento"]) else "ainda aberta"
        pn = m["pn"] if pd.notna(m.get("pn")) else "não informado"
        nomenclatura = m["nomenclatura"] if pd.notna(m.get("nomenclatura")) else "não informada"
        linhas_html += (
            f'<div style="margin-top:0.4rem;">'
            f'Emergência <strong>{m["numero_emergencia"]}</strong> ({m["tipo"]}) — '
            f'PN <strong>{pn}</strong> — {nomenclatura}<br>'
            f'aberta em {m["data_abertura"]}, informada em {m["data_info"]}, sem estoque.<br>'
            f'Negativado de {m["periodo_no_mes_inicio"]} até {m["periodo_no_mes_fim"]} · '
            f'cancelamento/conclusão: {cancelamento}</div>'
        )

    st.markdown(
        f'<div style="background:{PANEL};border:1px solid {LINE};border-left:3px solid {STATUS["critical"]};'
        f'border-radius:8px;padding:0.7rem 1rem;">'
        f'<strong>FAB {matricula}, dia {dia}: desmontada</strong>{linhas_html}</div>',
        unsafe_allow_html=True,
    )


def _detalhe_emergencia(registro):
    campos = {
        "numero_emergencia": "Emergência", "pn": "PN", "nomenclatura": "Nomenclatura",
        "matricula_aeronave": "Aeronave", "tpemg": "Tipo",
        "situacao": "Situação", "data_abertura": "Abertura", "data_info": "Informação",
        "prazo_entrega": "Prazo", "atendido_cancelado_fmt": "Cancelamento/conclusão",
        "dias_atraso": "Dias de atraso", "estoque": "Estoque",
    }
    linhas = []
    for campo, rotulo in campos.items():
        valor = registro.get(campo)
        if valor is None or (isinstance(valor, float) and pd.isna(valor)):
            texto = "Não informado"
        else:
            texto = str(valor)
        linhas.append(f'<div style="margin-top:0.3rem;"><strong>{rotulo}:</strong> {texto}</div>')
    st.markdown(
        f'<div style="background:{PANEL};border:1px solid {LINE};border-left:3px solid {AMBER};'
        f'border-radius:8px;padding:0.8rem 1rem;">{"".join(linhas)}</div>',
        unsafe_allow_html=True,
    )


def _botoes_download(df, nome_arquivo_base, titulo_pdf, subtitulo_pdf, key_prefix):
    """3 botões lado a lado — CSV, Excel e PDF — pedido do Wallace,
    2026-08-03: "os dados de atrasos e justificativas de emergencia ter
    opcao de download em pdf e xlsx", além do CSV que já existia."""
    c1, c2, c3 = st.columns(3)
    csv = df.to_csv(index=False).encode("utf-8")
    c1.download_button(
        "⬇️ CSV", csv, file_name=f"{nome_arquivo_base}.csv", mime="text/csv",
        key=f"{key_prefix}_csv", width="stretch",
    )
    xlsx = gerar_xlsx_bytes(df, nome_aba=titulo_pdf)
    c2.download_button(
        "⬇️ Excel (.xlsx)", xlsx, file_name=f"{nome_arquivo_base}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=f"{key_prefix}_xlsx", width="stretch",
    )
    pdf = gerar_pdf_bytes(df, titulo_pdf, subtitulo_pdf)
    c3.download_button(
        "⬇️ PDF", pdf, file_name=f"{nome_arquivo_base}.pdf", mime="application/pdf",
        key=f"{key_prefix}_pdf", width="stretch",
    )


def _atrasos(dados, mes_escolhido):
    st.subheader(f"Atrasos — {_formatar_mes(mes_escolhido)}")
    st.caption(
        "Só emergências do provedor VEE ONE (histórico completo já é filtrado assim). "
        "Ver 00_Instrucoes/atrasos.md."
    )

    df_totais = dados.get("emergencias_totais")
    if df_totais is None or df_totais.empty:
        st.info("Sem dados de emergências carregados ainda — ver aba \"Emergências Totais\".")
        return

    trabalho = df_totais.copy()
    trabalho["atendido_cancelado_dt"] = pd.to_datetime(trabalho["atendido_cancelado"], errors="coerce")
    n_invalidos = int((trabalho["atendido_cancelado"].notna() & trabalho["atendido_cancelado_dt"].isna()).sum())
    trabalho["atendido_cancelado_fmt"] = trabalho["atendido_cancelado_dt"].dt.strftime("%d/%m/%Y")

    # --- 1) Situação atual: o que está em aberto agora, não importa o mês ---
    st.markdown("##### Situação atual (em aberto agora)")
    abertas = trabalho[trabalho["em_aberto"]].copy()
    # Observação da Coordenadoria já indica cancelamento/"não é mais
    # necessário", só falta a baixa formal (Atd/cancelada) — pedido do
    # Wallace (2026-07-17): nem aparecer visualmente aqui, mesma regra do
    # Cômputo Mensal (ver computo_mensal.md).
    abertas = abertas[~abertas["obs_coordenadoria_fiscal"].apply(_tem_comentario_cancelamento)]
    total_abertas = len(abertas)
    atrasadas_agora = int((abertas["dias_atraso"] > 0).sum())
    no_prazo_agora = total_abertas - atrasadas_agora

    c1, c2, c3 = st.columns(3)
    c1.metric("Em aberto (VEE ONE)", total_abertas)
    c2.metric("Dentro do prazo", no_prazo_agora)
    c3.metric("Atrasadas", atrasadas_agora, delta_color="inverse")

    if total_abertas:
        tabela_abertas = abertas[[
            "numero_emergencia", "pn", "nomenclatura", "matricula_aeronave", "tpemg", "situacao",
            "data_abertura", "prazo_entrega", "dias_atraso", "obs_coordenadoria_fiscal", "obs_vee_one",
        ]].rename(columns={
            "numero_emergencia": "Emergência", "pn": "PN", "nomenclatura": "Nomenclatura",
            "matricula_aeronave": "Aeronave", "tpemg": "Tipo",
            "situacao": "Situação", "data_abertura": "Abertura", "prazo_entrega": "Prazo",
            "dias_atraso": "Dias de atraso", "obs_coordenadoria_fiscal": "Obs. Coordenadoria",
            "obs_vee_one": "Obs. VEE ONE",
        }).sort_values("Dias de atraso", ascending=False)
        st.dataframe(tabela_abertas, hide_index=True, width="stretch", height=min(35 * (len(tabela_abertas) + 1) + 3, 320))
        _botoes_download(
            tabela_abertas, f"situacao_atual_{mes_escolhido}", "Situação atual (em aberto agora)",
            _formatar_mes(mes_escolhido), "atrasos_situacao_atual",
        )
    else:
        st.success("Nenhuma emergência em aberto no momento.")

    st.divider()

    # --- 2) Entregas concluídas/canceladas dentro do mês de referência,
    # não importa quando abriu, aeronave ou tipo (regra do Wallace, 2026-07-10) ---
    st.markdown("##### Entregas no mês de referência (concluídas ou canceladas)")
    st.caption(
        "Todo item VEE ONE cancelado ou concluído dentro do mês — não importa quando abriu, "
        "a aeronave ou o tipo de emergência."
    )

    inicio_mes = mes_escolhido.start_time
    fim_mes = mes_escolhido.end_time
    concluidas_mes = trabalho[
        (~trabalho["em_aberto"])
        & (trabalho["atendido_cancelado_dt"] >= inicio_mes)
        & (trabalho["atendido_cancelado_dt"] <= fim_mes)
    ].copy()

    total_previstas = len(concluidas_mes)
    no_prazo = int((concluidas_mes["dias_atraso"] <= 0).sum())
    atrasadas = total_previstas - no_prazo
    pct = (100 * no_prazo / total_previstas) if total_previstas else 0.0

    resumo_df = pd.DataFrame([{
        "Período de apuração": f"{inicio_mes.strftime('%d/%m')} - {fim_mes.strftime('%d/%m')}",
        "Total de entregas previstas": total_previstas,
        "Entregas no Prazo": no_prazo,
        "QTD Mensal (%)": f"{pct:.2f}".replace(".", ",") + "%",
    }])
    st.dataframe(resumo_df, hide_index=True, width="stretch")

    if n_invalidos:
        st.caption(
            f"⚠️ {n_invalidos} registro(s) com data de cancelamento/conclusão inválida "
            "(texto em vez de data, ex.: \"verificar data\") — não entraram em nenhuma contagem por mês."
        )

    if total_previstas == 0:
        st.info("Nenhuma emergência concluída/cancelada nesse mês.")
        return

    col1, col2 = st.columns([1, 2])
    with col1:
        contagem = pd.DataFrame({
            "situação": ["No prazo", "Atrasado"],
            "quantidade": [no_prazo, atrasadas],
        })
        fig = px.pie(
            contagem, names="situação", values="quantidade", hole=0.55,
            color="situação", color_discrete_map={"No prazo": STATUS["good"], "Atrasado": STATUS["critical"]},
        )
        fig.update_traces(textinfo="value+percent", textfont_size=12)
        layout_grafico(fig, altura=230)
        st.plotly_chart(fig, width="stretch")

    concluidas_mes["situacao_prazo"] = concluidas_mes["dias_atraso"].apply(lambda d: "No prazo" if d <= 0 else "Atrasado")

    with col2:
        c1, c2, c3 = st.columns(3)
        situacao_f = c1.selectbox("Situação", ["Todas", "No prazo", "Atrasado"], key="atrasos_f_situacao")
        tipo_f = c2.multiselect("Tipo", ordenar_unicos(concluidas_mes["tpemg"]), key="atrasos_f_tipo")
        busca = c3.text_input("🔎 Busca (emergência, aeronave)", key="atrasos_f_busca")

    filtrado = concluidas_mes.copy()
    if situacao_f != "Todas":
        filtrado = filtrado[filtrado["situacao_prazo"] == situacao_f]
    if tipo_f:
        filtrado = filtrado[filtrado["tpemg"].isin(tipo_f)]
    if busca:
        b = busca.strip().lower()
        filtrado = filtrado[
            filtrado["numero_emergencia"].astype(str).str.lower().str.contains(b, na=False)
            | filtrado["matricula_aeronave"].astype(str).str.lower().str.contains(b, na=False)
        ]

    st.caption(f"Exibindo {len(filtrado)} de {total_previstas} entregas do mês")
    tabela = filtrado[[
        "numero_emergencia", "pn", "nomenclatura", "matricula_aeronave", "tpemg", "data_abertura",
        "prazo_entrega", "atendido_cancelado_fmt", "dias_atraso", "situacao_prazo",
        "obs_coordenadoria_fiscal", "obs_vee_one",
    ]].rename(columns={
        "numero_emergencia": "Emergência", "pn": "PN", "nomenclatura": "Nomenclatura",
        "matricula_aeronave": "Aeronave", "tpemg": "Tipo",
        "data_abertura": "Abertura", "prazo_entrega": "Prazo",
        "atendido_cancelado_fmt": "Cancelamento/conclusão", "dias_atraso": "Dias de atraso",
        "situacao_prazo": "Situação", "obs_coordenadoria_fiscal": "Obs. Coordenadoria",
        "obs_vee_one": "Obs. VEE ONE",
    })
    evento = st.dataframe(
        tabela, hide_index=True, width="stretch", height=min(35 * (len(tabela) + 1) + 3, 420),
        on_select="rerun", selection_mode="single-row", key="atrasos_tabela_mes",
    )
    linhas_sel = evento.selection.get("rows", []) if evento else []
    if linhas_sel:
        _detalhe_emergencia(filtrado.iloc[linhas_sel[0]].to_dict())

    st.divider()
    exibir = _justificativas_mes(mes_escolhido, tabela)

    _botoes_download(
        exibir, f"atrasos_justificativas_{mes_escolhido}", "Atrasos e justificativas",
        _formatar_mes(mes_escolhido), "atrasos_justificativas",
    )


def _justificativas_mes(mes_escolhido, tabela_entregas):
    """Espelha TODAS as colunas de "entregas" do mês no Drive, igual ao
    site (pedido do Wallace, 2026-07-31), com um campo editável pra empresa
    (VEE ONE) escrever a justificativa de cada atraso e um "check" de
    Status — editável o mês inteiro, desde a primeira entrega (Wallace,
    2026-07-31: "muda para poder ir justificando durante todo mes";
    antes disso só liberava depois do mês fechar, decisão revertida).
    Devolve a tabela exibida (com Justificativa/Status), usada também na
    exportação CSV."""
    st.markdown("##### 📝 Justificativas da empresa (VEE ONE)")

    mes_ref_str = str(mes_escolhido)

    tabela_entregas = tabela_entregas.copy()
    tabela_entregas["Emergência"] = tabela_entregas["Emergência"].astype(str)

    justificativas_todas = carregar_justificativas()
    salvas_mes = justificativas_todas[justificativas_todas["Mês de referência"] == mes_ref_str]
    ja_espelhadas = set(salvas_mes["Emergência"])
    faltando = set(tabela_entregas["Emergência"]) - ja_espelhadas
    if faltando:
        try:
            sincronizar_mes(mes_ref_str, tabela_entregas)
            justificativas_todas = carregar_justificativas()
            salvas_mes = justificativas_todas[justificativas_todas["Mês de referência"] == mes_ref_str]
        except Exception as e:
            st.caption(f"⚠️ Não deu pra espelhar as entregas novas no Drive agora ({e}).")

    mapa_justificativa = dict(zip(salvas_mes["Emergência"], salvas_mes["Justificativa (empresa)"]))
    mapa_status = dict(zip(salvas_mes["Emergência"], salvas_mes["Status"]))
    exibir = tabela_entregas.copy()
    exibir["Justificativa"] = exibir["Emergência"].map(mapa_justificativa).fillna("")
    exibir["Status"] = exibir["Emergência"].map(mapa_status).fillna(STATUS_PENDENTE)
    colunas_ordem = ["Status"] + [c for c in tabela_entregas.columns] + ["Justificativa"]
    exibir = exibir[colunas_ordem]

    st.caption("A empresa pode escrever/editar a justificativa de cada atraso abaixo, a qualquer momento do mês.")
    editada = st.data_editor(
        exibir, hide_index=True, width="stretch", height=min(35 * (len(exibir) + 1) + 3, 380),
        disabled=[c for c in colunas_ordem if c != "Justificativa"],
        key=f"justificativas_editor_{mes_ref_str}",
    )
    if st.button("💾 Salvar justificativas", key=f"justificativas_salvar_{mes_ref_str}"):
        try:
            justificativas_editadas = dict(zip(editada["Emergência"], editada["Justificativa"]))
            sincronizar_mes(mes_ref_str, tabela_entregas, justificativas_por_emergencia=justificativas_editadas)
            st.success("Justificativas salvas no Drive.")
            st.rerun()
        except Exception as e:
            st.error(f"Falha ao salvar no Drive: {e}")
    return editada


def _financeiro_rma(mes_escolhido):
    """Valores financeiros oficiais do mês (aba "4.1" da planilha "Pré RMA
    C-98 {Mês}-26.xlsx", Drive) — pedido do Wallace, 2026-08-06: "a aba 4.1
    tem uns valores financeiros com base nas horas voadas, cria uma aba no
    fechamento mensal com a descricao dos valores". Mesma fonte oficial já
    usada pela Ata de Reunião (`extrair_indicadores_rma`, em
    gerar_ata_reuniao.py) — não recalculado por nós, só exibido com
    descrição de cada valor. Cacheado por mês em session_state (troca de
    mês não reaproveita o resultado de outro)."""
    st.subheader(f"Financeiro (RMA) — {_formatar_mes(mes_escolhido)}")
    st.caption(
        "Valores oficiais da aba \"4.1\" da planilha \"Pré RMA C-98\" do mês (Drive) — horas de voo e o "
        "valor a faturar do Módulo 1 (Hora de Voo), já com o IFD (Índice Final de Desempenho) aplicado. "
        "Fonte oficial, não recalculada por nós — mesma planilha usada na Ata de Reunião."
    )

    mes_ref_str = str(mes_escolhido)
    ano, mes = mes_escolhido.year, mes_escolhido.month
    chave_cache = f"financeiro_rma_{mes_ref_str}"

    if st.button("💰 Buscar valores financeiros no Drive", key="financeiro_rma_buscar"):
        with st.spinner("Buscando a planilha oficial no Drive..."):
            try:
                from shared import drive_sync
                drive_sync.garantir_credencial_arquivo()
                import gerar_ata_reuniao
                arquivos_pasta = gerar_ata_reuniao._localizar_pasta_mes(ano, mes)
                conteudo_rma, nome_rma = gerar_ata_reuniao._baixar_rma_em_andamento(arquivos_pasta)
                indicadores = gerar_ata_reuniao.extrair_indicadores_rma(conteudo_rma, ano, mes)
                st.session_state[chave_cache] = {"indicadores": indicadores, "arquivo": nome_rma}
            except Exception as e:
                st.error(f"Falha ao buscar os valores financeiros: {e}")

    resultado = st.session_state.get(chave_cache)
    if not resultado:
        st.info("Clique em \"Buscar valores financeiros no Drive\" pra carregar os números oficiais deste mês.")
        return

    ind = resultado["indicadores"]
    import gerar_ata_reuniao
    fmt_horas = gerar_ata_reuniao._fmt_horas_timedelta
    st.caption(f"Fonte: {resultado['arquivo']}")

    st.markdown("##### Horas de voo")
    c1, c2 = st.columns(2)
    c1.metric("Horas voadas", fmt_horas(ind["horas_voadas"]))
    c2.metric("Horas faturadas", fmt_horas(ind["horas_faturadas"]))

    st.markdown("##### Desempenho (MMAM / IFD)")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("MMAM", f"{formatar_numero(ind['mmam'] * 100)}%")
    c2.metric("Pontuação obtida", formatar_numero(ind["pontuacao_obtida"]))
    c3.metric("Pontuação máxima", formatar_numero(ind["pont_max"]))
    c4.metric("IFD", formatar_numero(ind["ifd"], casas=3))

    st.markdown("##### Valores a faturar — Módulo 1 (Hora de Voo)")
    st.markdown(
        f"O valor unitário da hora de voo ({formatar_moeda(ind['valor_unitario_hora'])}) é calculado com base "
        f"nas horas efetivamente realizadas no período ({fmt_horas(ind['horas_voadas'])}), totalizando um "
        f"subtotal (antes do IFD) de {formatar_moeda(ind['valor_total_antes_ifd'])}. Aplicado o Índice Final "
        f"de Desempenho (IFD) de {formatar_numero(ind['ifd'], casas=3)}, o valor final do Módulo 1 é de "
        f"{formatar_moeda(ind['valor_total_modulo1'])}, com multa sobre itens entregues em atraso de "
        f"{formatar_moeda(ind['multa'])}."
    )
    tabela = pd.DataFrame([
        {"Descrição": "Valor unitário da hora de voo", "Valor": formatar_moeda(ind["valor_unitario_hora"])},
        {"Descrição": "Subtotal Módulo 1 (antes do IFD)", "Valor": formatar_moeda(ind["valor_total_antes_ifd"])},
        {"Descrição": "Total Módulo 1 (após IFD)", "Valor": formatar_moeda(ind["valor_total_modulo1"])},
        {"Descrição": "Multa sobre itens entregues em atraso", "Valor": formatar_moeda(ind["multa"])},
        {"Descrição": "VALOR TOTAL A SER FATURADO NO MÊS", "Valor": formatar_moeda(ind["valor_total_mes"])},
    ])
    st.dataframe(tabela, hide_index=True, width="stretch")


def _apresentacao_rma(mes_escolhido):
    st.subheader(f"Apresentação (RMA) — {_formatar_mes(mes_escolhido)}")
    st.caption(
        "Slides da RMA do mês no padrão da cronologia ilustrada (aprovado pelo Wallace em 30/12/2026): capa e pauta, "
        "Tabela 1.2 por base, negativação por base e por avião (ficha, emergências e peso de cada uma na MMAM), "
        "trocas de peça, pagamentos, empréstimos e devoluções, reparáveis, atrasos e orçamentos. Sai em PowerPoint "
        "(uma imagem por lâmina) e em PDF. Ver 00_Instrucoes/apresentacao_rma.md. Só o download: não sobe pro Drive."
    )

    ano, mes = mes_escolhido.year, mes_escolhido.month
    if st.button("📊 Gerar Apresentação (RMA)", key="apresentacao_gerar", width="stretch"):
        with st.spinner("Montando a apresentação (leva cerca de meio minuto)..."):
            try:
                from shared import drive_sync
                drive_sync.garantir_credencial_arquivo()
                import importlib
                import slides_editorial
                import cronologia_rma
                import gerar_apresentacao_rma
                # No Streamlit Cloud o módulo antigo pode ficar em memória
                # depois do deploy (ver nota de 27/11/2026 em carregar_projecao):
                # recarrega na ordem das dependências.
                for modulo in (slides_editorial, cronologia_rma, gerar_apresentacao_rma):
                    importlib.reload(modulo)
                nome_arquivo = f"RMA_{MESES_PT[mes - 1]}_{ano}.pptx"
                caminho_saida = gerar_apresentacao_rma.DADOS_TRATADOS / "atas" / nome_arquivo
                res = gerar_apresentacao_rma.gerar_apresentacao_completa(ano, mes, caminho_saida)
                ind = res["indicadores_oficiais"]
                st.session_state["apresentacao_gerada"] = {
                    "pptx": str(res["pptx"]), "pdf": str(res["pdf"]), "nome": nome_arquivo, "slides": res["slides"],
                    "avisos": res["avisos"],
                    "fonte": (f"MMAM, P, PMAX e IFD da planilha oficial: {ind['arquivo']}" if ind
                              else f"Planilha oficial do mês indisponível; números do cômputo do site ({res['motivo_sem_indicadores']})"),
                }
            except Exception as e:
                st.error(f"Falha ao gerar a apresentação: {e}")

    gerada = st.session_state.get("apresentacao_gerada")
    if gerada and Path(gerada["pptx"]).exists():
        st.success(f"Apresentação gerada: {gerada['slides']} lâminas.")
        st.caption(gerada["fonte"])
        for aviso in gerada["avisos"]:
            st.warning(f"Conferir: {aviso}")
        c1, c2 = st.columns(2)
        with open(gerada["pptx"], "rb") as f:
            c1.download_button(
                "⬇️ Baixar PowerPoint (.pptx)", f.read(), file_name=gerada["nome"],
                mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                key="apresentacao_baixar_pptx", width="stretch",
            )
        if Path(gerada["pdf"]).exists():
            with open(gerada["pdf"], "rb") as f:
                c2.download_button(
                    "⬇️ Baixar PDF", f.read(), file_name=gerada["nome"].replace(".pptx", ".pdf"),
                    mime="application/pdf", key="apresentacao_baixar_pdf", width="stretch",
                )


def _ata_reuniao(mes_escolhido):
    st.subheader(f"Ata de Reunião — {_formatar_mes(mes_escolhido)}")
    st.caption(
        "Gera automaticamente um rascunho editável (.docx) da Ata de Reunião mensal, buscando sempre no Drive: "
        "o áudio da reunião (transcrito localmente, ~10 min na primeira vez do mês) e a planilha oficial "
        "'RMA em andamento' (horas de voo, MMAM/Pontuação/IFD, valores já com o Índice de Desempenho aplicado). "
        "Reparáveis, Empréstimos, Pagamentos e a apuração de entregas vêm da nossa própria base tratada. "
        "Ver 00_Instrucoes/ata_reuniao.md."
    )
    st.warning(
        "⚠️ Seções que dependem de julgamento humano (abertura/objetivo, discussão dos Módulos 2/3, MAPEM, "
        "encerramento e a tabela de Pendências) ficam marcadas '[revisar a partir da transcrição]' — a transcrição "
        "completa vai anexada ao final do documento. Revisar e assinar somente depois de completar essas seções."
    )

    ano, mes = mes_escolhido.year, mes_escolhido.month
    if st.button("📝 Gerar Ata de Reunião", key="ata_gerar", width="stretch"):
        with st.spinner("Buscando áudio e planilha no Drive, transcrevendo (pode levar ~10 min na primeira vez deste mês) e montando o documento..."):
            try:
                from shared import drive_sync
                drive_sync.garantir_credencial_arquivo()
                import gerar_ata_reuniao
                nome_arquivo = f"Ata_RMA_{MESES_PT[mes - 1]}_{ano}_rascunho.docx"
                caminho_saida = gerar_ata_reuniao.DADOS_TRATADOS / "atas" / nome_arquivo
                gerar_ata_reuniao.gerar_ata(ano, mes, caminho_saida)
                st.session_state["ata_gerada_caminho"] = str(caminho_saida)
                st.session_state["ata_gerada_nome"] = nome_arquivo
            except Exception as e:
                st.error(f"Falha ao gerar a Ata: {e}")

    if st.session_state.get("ata_gerada_caminho"):
        caminho = Path(st.session_state["ata_gerada_caminho"])
        if caminho.exists():
            st.success("Ata gerada — revisar as seções marcadas antes de assinar.")
            with open(caminho, "rb") as f:
                st.download_button(
                    "⬇️ Baixar Ata (.docx)", f.read(),
                    file_name=st.session_state["ata_gerada_nome"],
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )


def _parse_esforco_hhmm(texto):
    """'5825:50' (HH:MM, esforço anual acumulado da Disponibilidade Diária)
    -> horas decimais. `None`/vazio/formato não reconhecido -> None (não
    inventa valor)."""
    if texto is None:
        return None
    texto = str(texto).strip()
    if not texto or ":" not in texto:
        return None
    try:
        h, m = texto.split(":")
        return int(h) + int(m) / 60
    except ValueError:
        return None


@st.cache_data(ttl=300)
def _carregar_horas_voadas_por_intervalo():
    """`esforco_anual_realizado` (Disponibilidade Diária) é um acumulado do
    ano — cada relatório novo é um total maior que o anterior, não um valor
    diário isolado. Pedido do Wallace, 2026-08-20: "vai somando as horas por
    dia ... sempre subtraindo o dia com o anterior" — pra achar quanto se
    voou NUM intervalo, subtrai o acumulado de hoje pelo acumulado do
    relatório anterior (que pode ser o dia anterior, ou vários dias atrás,
    se algum dia não teve relatório — ex.: fim de semana). Cada linha do
    retorno é um intervalo (data_inicio exclusive, data_fim inclusive),
    horas voadas nesse intervalo — não "por dia" no sentido estrito, porque
    a fonte só dá o acumulado no dia em que o relatório chegou.
    Reinício do acumulado (virada de ano) trataria como negativo — nesse
    caso o intervalo fica de fora (não inventa), registrado como None."""
    if not CAMINHO_DISPONIBILIDADE_DIARIA.exists():
        return pd.DataFrame(columns=["data_inicio", "data_fim", "horas"])

    df = pd.read_excel(CAMINHO_DISPONIBILIDADE_DIARIA)
    df["data_referencia"] = pd.to_datetime(df["data_referencia"]).dt.date
    df["esforco_horas"] = df["esforco_anual_realizado"].apply(_parse_esforco_hhmm)
    df = df.dropna(subset=["esforco_horas"]).sort_values("data_referencia").reset_index(drop=True)

    linhas = []
    for i in range(1, len(df)):
        anterior, hoje = df.iloc[i - 1], df.iloc[i]
        delta = hoje["esforco_horas"] - anterior["esforco_horas"]
        linhas.append({
            "data_inicio": anterior["data_referencia"],
            "data_fim": hoje["data_referencia"],
            "horas": round(delta, 2) if delta >= 0 else None,
        })
    return pd.DataFrame(linhas)


def _horas_voadas_no_mes(mes_escolhido):
    """Soma os intervalos cujo fim cai dentro do mês escolhido — mesma
    convenção usada pro resto do Cômputo Mensal (atribui ao mês do dia em
    que o relatório chegou)."""
    try:
        df = _carregar_horas_voadas_por_intervalo()
    except Exception:
        return None, pd.DataFrame()
    if df.empty:
        return None, df
    do_mes = df[
        (pd.to_datetime(df["data_fim"]).dt.year == mes_escolhido.year)
        & (pd.to_datetime(df["data_fim"]).dt.month == mes_escolhido.month)
    ].copy()
    if do_mes.empty:
        return None, do_mes
    total = do_mes["horas"].sum(skipna=True)
    return round(total, 2), do_mes


def _valor_hora_voo_atual():
    """Valor da hora de voo mais recente (depois do último reajuste
    registrado) — usado pra estimar o valor que a empresa está recebendo a
    partir das horas voadas. Fonte: Reajuste (00_Instrucoes/reajuste.md).
    Pega dinamicamente a linha "Valor da hora de voo após Nº Reajuste" de
    maior número de linha (mais recente), em vez de fixar "2°" — se um 3º
    reajuste entrar na planilha, pega ele sozinho."""
    try:
        indicadores, *_ = carregar_reajuste()
    except Exception:
        return None
    if indicadores.empty:
        return None
    candidatos = indicadores[
        indicadores["indicador"].str.contains("Valor da hora de voo após", na=False)
    ]
    if candidatos.empty:
        return None
    return float(candidatos.sort_values("linha").iloc[-1]["valor"])


def _projecao_pelos_motivos(df_matriz, df_motivos, resumo, ano, mes):
    """Previsão montada só com os CSVs do cômputo oficial (sem depender do
    arquivo de previsão): dias já decorridos = oficial; dias seguintes =
    aeronave negativa se alguma negativação dela está "ainda aberta" ou só
    termina depois daquele dia. Não pega emergência que ainda vai começar a
    negativar (essas entram quando o cálculo grava a previsão completa)."""
    ult = resumo["ultimo_dia_calculado"]
    abertas = {}
    if df_motivos is not None and not df_motivos.empty:
        for _, p in df_motivos.iterrows():
            canc = pd.to_datetime(p.get("data_cancelamento"), errors="coerce")
            fim = (canc - pd.Timedelta(days=1)).date() if pd.notna(canc) else date(ano, mes, resumo["ultimo_dia_mes"])
            abertas.setdefault(str(p["matricula"]), []).append(fim)
    linhas = []
    for _, r in df_matriz.iterrows():
        dia = int(r["dia"])
        montada = r["montada"]
        if dia > ult:
            ultimo_valor = df_matriz[(df_matriz["matricula"] == r["matricula"]) & (df_matriz["dia"] == ult)]["montada"]
            if ultimo_valor.empty or pd.isna(ultimo_valor.iloc[0]):
                montada = None
            else:
                data_dia = date(ano, mes, dia)
                montada = 0 if any(f >= data_dia for f in abertas.get(str(r["matricula"]), [])) else 1
        linhas.append({"matricula": r["matricula"], "dia": dia, "fim_de_semana": r.get("fim_de_semana"), "montada": montada})
    return pd.DataFrame(linhas)


def _computo_mensal(mes_escolhido, previsao=False):
    # Meses antes de dez/2025 não têm o campo "Estoque" preenchido nas
    # emergências (só passou a existir em meados de 2026), então o cálculo
    # oficial `calcular_mes()` não funciona pra eles — desvia pra uma versão
    # retroativa separada, com sua própria regra (ver
    # calcular_computo_mensal.calcular_mes_retroativo) e seu próprio roster
    # histórico de aeronaves, SEM tocar em nada do caminho oficial abaixo.
    # Pedido do Wallace, 2026-09-25: "queria ter desde o início do
    # contrato... é para ter igual o fechamento mensal, montar aquele jogo
    # de montadas 0 e 1 desde fevereiro de 2025" + "nao muda a geral
    # principal nossa de pontuação, isso é só para trabalho retroativo".
    if (mes_escolhido.year, mes_escolhido.month) < (2025, 12):
        _computo_mensal_retroativo(mes_escolhido)
        return

    sufixo_key = "_prev" if previsao else ""
    st.subheader(
        f"{'Previsão até o fim do mês' if previsao else 'Cômputo Mensal'} — {_formatar_mes(mes_escolhido)}"
    )
    st.caption(
        "Prévia calculada automaticamente a partir dos registros de emergências AIFP/IPLR sem estoque "
        "(ver 00_Instrucoes/computo_mensal.md) — não substitui a Pré-RMA oficial, é uma conferência."
    )

    col_calc, _ = st.columns([1, 3])
    with col_calc:
        if st.button("🔄 Recalcular", key=f"computo_recalcular{sufixo_key}", width="stretch"):
            with st.spinner("Recalculando a partir das emergências..."):
                import calcular_computo_mensal
                calcular_computo_mensal.calcular_mes(mes_escolhido.year, mes_escolhido.month)
            st.rerun()

    df_matriz, df_motivos, resumo = carregar_computo_mensal(mes_escolhido.year, mes_escolhido.month)
    if df_matriz is None:
        st.info("Ainda não foi calculado pra este mês — clique em \"Recalcular\".")
        return

    # Previsão até o fim do mês (Wallace, 27/11/2026): "no fechamento deixa o
    # do dia e cria um com a previsão, no site delas e no meu". Os dias já
    # decorridos são os mesmos do oficial; os seguintes repetem as emergências
    # como estão na última atualização da planilha de emergências (dias
    # úteis). Entrega ou ajuste que ainda não foi lançado não entra.
    mes_em_andamento = resumo["ultimo_dia_calculado"] < resumo.get("ultimo_dia_mes", resumo["ultimo_dia_calculado"])
    em_previsao = previsao and mes_em_andamento
    tem_previsao = False
    df_matriz_vis = df_matriz
    if previsao and not mes_em_andamento:
        st.info("Mês já encerrado — a previsão é igual ao cômputo oficial (aba Cômputo Mensal).")
    if em_previsao:
        df_projecao = carregar_projecao(mes_escolhido.year, mes_escolhido.month)
        if df_projecao is None or df_projecao.empty:
            df_projecao = _projecao_pelos_motivos(
                df_matriz, df_motivos, resumo, mes_escolhido.year, mes_escolhido.month
            )
        df_matriz_vis = df_projecao[["matricula", "dia", "fim_de_semana", "montada"]]
        medias = df_matriz_vis.dropna(subset=["montada"]).groupby("dia")["montada"].mean() * 100
        resumo = dict(resumo, mmam_projetada=round(medias.mean(), 2) if len(medias) else None)
        tem_previsao = resumo["mmam_projetada"] is not None

    # Calculado aqui em cima (não só lá embaixo no gráfico) pra alimentar
    # também o card pequeno "Média real VEE ONE" — pedido do Wallace,
    # 2026-08-14: "deixa pequeno lá nas informações a média montada do mês
    # tb nesse padrão pra saber".
    #
    # Essa conta lê o Excel de emergências AO VIVO (diferente do resto desta
    # função, que só lê os CSVs já persistidos por `calcular_mes`) — roda
    # em TODA renderização da página, não só ao clicar "Recalcular". Um
    # `FileNotFoundError` ao vivo apareceu em produção em 2026-08-17
    # (Streamlit Cloud, no meio de um redeploy) e derrubou a página inteira
    # porque essa leitura não tinha proteção nenhuma. Envolvido em
    # try/except pra nunca mais quebrar a página por isso — na falha, cai
    # pro DataFrame vazio (mesmas colunas), que o resto do código já sabe
    # tratar como "sem dado", e mostra um aviso discreto em vez de crashar.
    try:
        media_vee_one, media_com_estoque = calcular_medias_diarias_vee_one(mes_escolhido.year, mes_escolhido.month)
    except Exception:
        media_vee_one = pd.DataFrame(columns=["dia", "montada"])
        media_com_estoque = pd.DataFrame(columns=["dia", "montada"])
        st.caption(
            "⚠️ Não deu pra recalcular a linha 'real VEE ONE' agora (fonte "
            "temporariamente indisponível) — o resto do Cômputo Mensal "
            "segue normal. Recarregue a página em instantes."
        )
    mmam_vee_one = round(media_vee_one["montada"].mean(), 2) if not media_vee_one.empty else None

    # Horas voadas no mês — pedido do Wallace, 2026-08-20: "vai somando as
    # horas por dia no fechamento mensal sempre subtraindo o dia com o
    # anterior". Fonte: `esforco_anual_realizado` da Disponibilidade Diária
    # (Coordenadoria), acumulado do ano — subtrai o acumulado de cada
    # relatório novo pelo anterior pra achar quanto se voou naquele
    # intervalo, soma os intervalos que caem dentro do mês escolhido.
    # Protegido: é leitura de um arquivo tratado de outra área, nunca deve
    # derrubar a página (mesma lógica do try/except da linha VEE ONE acima).
    horas_no_mes, horas_intervalos = _horas_voadas_no_mes(mes_escolhido)

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.metric("MMAM prévia (oficial)", f"{resumo['mmam_previa']}%" if resumo["mmam_previa"] is not None else "—")
        if tem_previsao:
            st.markdown(
                f'<div style="font-size:11px;color:{SECONDARY};margin-top:-8px;">'
                f"Previsão até o fim do mês: {resumo['mmam_projetada']}%</div>",
                unsafe_allow_html=True,
            )
    with c2:
        st.metric("Média real VEE ONE", f"{mmam_vee_one}%" if mmam_vee_one is not None else "—")
        # Pedido do Wallace, 2026-08-14: "escreve entre parênteses ... e
        # deixa menor (não oficial, apenas estatístico) de outra cor" — pra
        # não parecer que é um número contratual igual o MMAM prévia.
        st.markdown(
            f'<div style="font-size:11px;color:{SECONDARY};margin-top:-8px;">'
            "(não oficial, apenas estatístico)</div>",
            unsafe_allow_html=True,
        )
    c3.metric("Aeronaves pontuadas", len(resumo["aeronaves_pontuadas"]))
    c4.metric("Dias já decorridos", f"{resumo['ultimo_dia_calculado']} de {resumo.get('ultimo_dia_mes', resumo['ultimo_dia_calculado'])}")
    with c5:
        st.metric("Horas voadas no mês", f"{horas_no_mes:.2f}".replace(".", ",") if horas_no_mes is not None else "—")
        st.markdown(
            f'<div style="font-size:11px;color:{SECONDARY};margin-top:-8px;">'
            "(Disponibilidade Diária, acumulado)</div>",
            unsafe_allow_html=True,
        )
    st.info(AVISO_MMAM_PREVIA)
    if em_previsao:
        st.warning(
            f"📈 **Previsão até o fim do mês: MMAM {resumo['mmam_projetada']}%.** Os dias 1 a "
            f"{resumo['ultimo_dia_calculado']} são os do cômputo oficial; os dias seguintes (marcados com *) "
            "repetem as emergências como estão na última atualização da planilha de emergências, que é "
            "atualizada nos dias úteis. Entregas ou ajustes ainda não lançados não entram — é só uma "
            "estimativa, refeita a cada atualização."
        )

    if not horas_intervalos.empty:
        with st.expander("✈️ Horas voadas por intervalo (dia atual − relatório anterior)"):
            tabela = horas_intervalos.copy()
            tabela["horas"] = tabela["horas"].round(2)
            tabela = tabela.rename(columns={
                "data_inicio": "Desde (relatório anterior)", "data_fim": "Até (este relatório)", "horas": "Horas voadas",
            })
            st.dataframe(tabela, width="stretch", hide_index=True, key=f"computo_horas{sufixo_key}")

    # Valor recebido (Módulo I = horas de voo) + projeção do mês — pedido
    # do Wallace, 2026-08-20: "coloca o valor que a empresa ta recebendo
    # multiplicando pela hora de voo e a projecao mantendo a media e o
    # tanto de aeronave montada". Valor da hora de voo = R$ 1.699,33 (após
    # o último reajuste, ver _valor_hora_voo_atual). Projeção = média
    # diária de horas já voadas × dias do mês inteiro — assume que o ritmo
    # de voo e a quantidade de aeronaves montadas se mantêm como estão até
    # o fim do mês (não é garantido, é só uma estimativa).
    valor_hora_voo = _valor_hora_voo_atual()
    dias_decorridos = resumo["ultimo_dia_calculado"]
    dias_mes = resumo.get("ultimo_dia_mes", dias_decorridos)
    media_diaria_horas = (
        horas_no_mes / dias_decorridos if horas_no_mes is not None and dias_decorridos else None
    )
    horas_projetadas_mes = media_diaria_horas * dias_mes if media_diaria_horas is not None else None
    valor_recebido = (
        horas_no_mes * valor_hora_voo if horas_no_mes is not None and valor_hora_voo is not None else None
    )
    valor_projetado = (
        horas_projetadas_mes * valor_hora_voo
        if horas_projetadas_mes is not None and valor_hora_voo is not None
        else None
    )

    st.markdown("##### 💰 Valor recebido (Módulo I — hora de voo) e projeção do mês")
    st.caption(
        f"Valor da hora de voo: {formatar_moeda(valor_hora_voo)} (após o último reajuste). "
        "Projeção assume que a média diária de horas voadas e a quantidade de aeronaves montadas "
        "se mantêm como estão até o fim do mês — não é garantido, é só uma estimativa."
    )
    # "Aeronaves montadas hoje" não vem pronto no resumo — conta na própria
    # matriz, no último dia já calculado.
    dia_hoje_matriz = df_matriz[df_matriz["dia"] == dias_decorridos]
    montadas_hoje = int(dia_hoje_matriz["montada"].sum()) if not dia_hoje_matriz.empty else None

    cv1, cv2, cv3, cv4 = st.columns(4)
    cv1.metric("Valor recebido até agora", formatar_moeda(valor_recebido))
    cv2.metric("Horas projetadas pro mês", f"{horas_projetadas_mes:.1f}h".replace(".", ",") if horas_projetadas_mes is not None else "—")
    cv3.metric("Valor projetado pro mês", formatar_moeda(valor_projetado))
    cv4.metric(
        "Aeronaves montadas (hoje)",
        f"{montadas_hoje} de {len(resumo['aeronaves_pontuadas'])}" if montadas_hoje is not None else "—",
    )

    excecoes_fiscal = resumo.get("excecoes_fiscal") or []
    if excecoes_fiscal:
        titulo = (
            "**Exceção por decisão do Fiscal neste mês**"
            if len(excecoes_fiscal) == 1 else "**Exceções por decisão do Fiscal neste mês, uma linha por aeronave**"
        )
        st.info(
            titulo + " (registradas na observação da planilha de emergências; as demais emergências seguem a regra geral):\n\n"
            + "\n".join(f"- {e}" for e in excecoes_fiscal)
        )

    if resumo["inconsistencias"]:
        with st.expander(f"⚠️ {len(resumo['inconsistencias'])} inconsistência(s) — revisar manualmente", expanded=True):
            for i in resumo["inconsistencias"]:
                st.markdown(f"- {i}")

    st.markdown("##### Evolução da % de aeronaves montadas no mês")
    media_diaria = df_matriz_vis.dropna(subset=["montada"]).groupby("dia")["montada"].mean().mul(100).reset_index()
    # `media_vee_one` e `media_com_estoque` já foram calculados lá em cima
    # (card "Média real VEE ONE") — reaproveita. Real VEE ONE = só sem
    # estoque, desde a abertura, sem dia útil; com estoque = mesma regra,
    # contando também as emergências com estoque da FAB (pedido do Wallace,
    # 2026-12-26). Ver `calcular_medias_diarias_vee_one`.

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=media_diaria["dia"], y=media_diaria["montada"], mode="lines+markers",
        name="Contratual (o que a VEE ONE recebe)", line=dict(color=AMBER),
    ))
    fig.add_trace(go.Scatter(
        x=media_vee_one["dia"], y=media_vee_one["montada"], mode="lines+markers",
        name="Real VEE ONE (sem estoque, desde a abertura)",
        line=dict(color=CYAN, dash="dot"), marker=dict(size=5),
    ))
    fig.add_trace(go.Scatter(
        x=media_com_estoque["dia"], y=media_com_estoque["montada"], mode="lines+markers",
        name="Com estoque da FAB (entra na planilha, não negativa)",
        line=dict(color=STATUS["critical"], dash="dashdot"), marker=dict(size=5),
    ))
    fig.update_layout(
        yaxis_title="% montadas", xaxis_title="Dia do mês", yaxis_range=[0, 105],
        xaxis_range=[0.5, resumo.get("ultimo_dia_mes", media_diaria["dia"].max()) + 0.5],
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    layout_grafico(fig, altura=280)
    # `layout_grafico` sempre volta a margem de cima pra 10px — insuficiente
    # pra legenda horizontal acima do gráfico, que ficava sobrepondo as
    # linhas (achado pelo Wallace, 2026-08-14: "só a legenda que ficou
    # embora [embolada/sobreposta]"). Abre espaço só pra essa figura.
    fig.update_layout(margin=dict(t=55))
    st.plotly_chart(fig, width="stretch", key=f"computo_grafico{sufixo_key}")
    st.caption(
        "🟠 Contratual = cômputo oficial acima, o que a VEE ONE recebe (só negativa sem estoque, começa "
        "no próximo dia útil após a data da informação). 🔵 Real VEE ONE = também só sem estoque, mas "
        "desde a própria data de abertura, sem esperar o próximo dia útil (tira os tempos e movimentos "
        "do registro). 🔴 Com estoque = mesma regra da real, contando também as emergências com estoque "
        "da FAB: entram na planilha, a coordenação confere o estoque e marca \"Sim\"; não negativa, mas "
        "o fornecimento continua com a empresa. A real e a com estoque não aplicam a transferência de "
        "matrícula nem as suspensões registradas pelo Fiscal; por isso podem ficar um pouco acima da "
        "oficial em alguns dias. Gráfico completo, com as linhas do relatório diário, na Disponibilidade Diária (Coordenadoria)."
    )

    st.markdown("##### Matriz aeronave x dia (1 = montada, 0 = desmontada) — mês inteiro, sáb/dom marcados em cinza")
    st.caption(
        "Clique numa célula pra ver o motivo da negativação (ou confirmar que ficou montada). "
        "Aeronaves fora do contrato aparecem em baixo, sem pontuação (linhas em branco). "
        "A linha \"Horas voadas (prévia)\", no topo, é só um extrato do que foi lançado na "
        "Disponibilidade Diária entre um relatório e outro — célula em branco não significa 0 "
        "horas voadas, só que o lançamento daquele intervalo ainda não chegou/atrasou."
    )
    pivot = df_matriz_vis.pivot(index="matricula", columns="dia", values="montada")

    mapa_rotulo = {}
    fins_de_semana = set()
    dias_projetados = set()
    for dia in pivot.columns:
        wd = date(mes_escolhido.year, mes_escolhido.month, int(dia)).weekday()
        projetado = em_previsao and int(dia) > resumo["ultimo_dia_calculado"]
        rotulo = f"{dia} {ABREV_SEMANA[wd]}" + ("*" if projetado else "")
        mapa_rotulo[dia] = rotulo
        if wd >= 5:
            fins_de_semana.add(rotulo)
        if projetado:
            dias_projetados.add(rotulo)

    # % de montadas por dia (a mesma média usada no gráfico de evolução
    # acima) — pedido do Wallace: "coloca a porcetnagem em baixo de cada
    # dia", uma linha resumo no final da própria matriz.
    percentual_dia = df_matriz_vis.dropna(subset=["montada"]).groupby("dia")["montada"].mean().mul(100)
    pivot.loc["% Montadas"] = percentual_dia

    # Aeronaves fora do contrato aparecem como linha em branco (sem
    # pontuação, sem preencher nada) — pedido do Wallace: "ajeitar as
    # aeronaves fora do contrato, coloca em baixo, sem preencher nada".
    aeronaves_fora = [str(m) for m in resumo["aeronaves_fora_listadas"]]
    # A matriz já traz as fora do contrato no meio (em ordem de matrícula);
    # tira e reinsere no fim, depois do "% Montadas" — Wallace, 13/11/2026:
    # "o fora do contrato fica em baixo".
    pivot.index = pivot.index.astype(str)
    pivot = pivot.drop(index=[m for m in aeronaves_fora if m in pivot.index])
    for m in aeronaves_fora:
        pivot.loc[m] = pd.Series(float("nan"), index=pivot.columns, dtype="float64")

    # Horas voadas por dia, em cima do número do dia — pedido do Wallace,
    # 2026-08-20: "quero por dia tb ali naquela pagina msm ... em cima do
    # numero do dia da tabela, final de semana nao vai ter, segunda ou
    # feriado vai ser o acumulado daqueles dias q n teve contabilizacao".
    # Reaproveita `horas_intervalos` (já calculado lá em cima pro card) —
    # cada intervalo (relatório atual − relatório anterior) é atribuído ao
    # DIA em que o relatório chegou (data_fim); dias sem relatório (fim de
    # semana, ou um dia útil que não gerou mensagem) ficam em branco —
    # nunca inventamos um valor "por dia" que a fonte não deu.
    # Rótulo "(prévia)" — Wallace: "escreve horas previas, pq o pessoal as
    # vezes demora lançar não significa hora real ... só um extrato do que
    # foi lançado em um dia até o outro". Ou seja: célula em branco NÃO
    # quer dizer 0 horas voadas — só que o lançamento daquele intervalo
    # ainda não chegou/foi lançado com atraso.
    linha_horas = pd.Series(float("nan"), index=pivot.columns, dtype="float64")
    if not horas_intervalos.empty:
        for _, intervalo in horas_intervalos.iterrows():
            dia_fim = intervalo["data_fim"]
            if dia_fim.month == mes_escolhido.month and dia_fim.year == mes_escolhido.year:
                linha_horas[dia_fim.day] = intervalo["horas"]
    pivot = pd.concat([pd.DataFrame([linha_horas], index=["Horas voadas (prévia)"]), pivot])

    pivot = pivot.rename(columns=mapa_rotulo)

    # Formata pra TEXTO já no próprio DataFrame (não só no Styler) —
    # achado ao adicionar a linha "Horas voadas (prévia)" (2026-08-20): o
    # Streamlit (nessa versão) ignora o na_rep/format do Styler ao
    # renderizar e mostra o texto literal "None" nas células NaN em vez de
    # branco — bug mudo que já existia antes nas linhas "% Montadas" e
    # aeronaves fora do contrato, só ficou visível agora. Pré-formatando o
    # próprio conteúdo da tabela (string vazia pra NaN) contorna o
    # problema — o Streamlit não tem NaN nenhum pra reinterpretar.
    def _formatar_valor(matricula, v):
        if matricula == "Horas voadas (prévia)":
            return "" if pd.isna(v) else f"{v:.1f}h"
        if matricula == "% Montadas":
            return "" if pd.isna(v) else f"{v:.0f}%"
        if pd.isna(v):
            return ""
        return f"{v:.0f}"

    pivot_num = pivot
    pivot_texto = pivot_num.apply(lambda row: row.map(lambda v: _formatar_valor(row.name, v)), axis=1)

    def _cor_linha(row):
        matricula = row.name
        estilos = []
        for coluna in row.index:
            v = pivot_num.loc[matricula, coluna]
            if matricula == "Horas voadas (prévia)":
                estilos.append(f"font-style: italic; color: {CYAN}; border-bottom: 2px solid {LINE};")
            elif matricula == "% Montadas":
                estilos.append("font-weight: 700; border-top: 2px solid " + LINE + ";")
            elif matricula in aeronaves_fora:
                estilos.append("color: " + STATUS["critical"] + "44;")
            elif pd.isna(v):
                estilos.append(f"background-color: {LINE}" if coluna in fins_de_semana else "")
            else:
                cor = STATUS["good"] if v == 1 else STATUS["critical"]
                # Dia projetado (previsão) em tom mais claro e itálico.
                if coluna in dias_projetados:
                    estilos.append(f"background-color: {cor}22; font-style: italic;")
                else:
                    estilos.append(f"background-color: {cor}55")
        return estilos

    styler = pivot_texto.style.apply(_cor_linha, axis=1)

    # Sem teto de altura (era min(..., 700)) — Wallace: "arruma o fechamento
    # para nao prcisar rolar o mapa de aeronaves montadas, se eu quiser ver
    # tudo ja ta ali, preciso ficar rolando a tela". Com o teto, a matriz
    # inteira (30+ aeronaves) não cabia nos 700px e ganhava uma barra de
    # rolagem PRÓPRIA, além da rolagem da página — agora a tabela cresce o
    # necessário pra mostrar todas as linhas de uma vez, só a página rola.
    altura_tabela = 35 * (len(pivot) + 1) + 3
    colunas_config = {
        coluna: st.column_config.TextColumn(width="small") for coluna in pivot.columns
    }
    evento = st.dataframe(
        styler, width="stretch", height=altura_tabela,
        column_config=colunas_config,
        on_select="rerun", selection_mode="single-cell", key=f"computo_matriz_selecao{sufixo_key}",
    )

    celulas = evento.selection.get("cells", []) if evento else []
    if celulas:
        linha_idx, coluna_rotulo = celulas[0]
        matricula_sel = pivot.index[linha_idx]
        # Linha de % / Horas voadas / aeronave fora do contrato não têm
        # motivo de negativação — não faz sentido nenhum pra essas linhas.
        if matricula_sel not in ("% Montadas", "Horas voadas (prévia)") and matricula_sel not in aeronaves_fora:
            dia_sel = int(coluna_rotulo.split()[0])
            valor_sel = pivot.iloc[linha_idx][coluna_rotulo]
            if coluna_rotulo in dias_projetados:
                st.info(
                    f"FAB {matricula_sel}, dia {dia_sel}: dia projetado "
                    f"({'montada' if valor_sel == 1 else 'desmontada'}), considerando as emergências "
                    "como estão na última atualização da planilha."
                )
            else:
                _mostrar_motivo_celula(matricula_sel, dia_sel, valor_sel, df_motivos)

    st.markdown("##### Justificativa das negativações")
    if df_motivos.empty:
        st.success("Nenhuma negativação no período — todas as aeronaves pontuadas ficaram montadas.")
    else:
        tabela = df_motivos.rename(columns={
            "matricula": "Matrícula", "numero_emergencia": "Emergência", "pn": "PN",
            "nomenclatura": "Nomenclatura", "tipo": "Tipo",
            "data_abertura": "Data abertura", "data_info": "Data informação", "estoque": "Estoque",
            "inicio_negativacao": "Início negativação", "data_cancelamento": "Cancelamento/conclusão",
            "periodo_no_mes_inicio": "Negativado de", "periodo_no_mes_fim": "Negativado até",
        }).fillna("ainda aberto")
        st.dataframe(tabela, hide_index=True, width="stretch", key=f"computo_justificativas{sufixo_key}")

    csv = df_matriz_vis.to_csv(index=False).encode("utf-8")
    sufixo = "_previsao" if em_previsao else ""
    st.download_button("⬇️ Exportar matriz (CSV)", csv,
                        file_name=f"computo_mensal_{mes_escolhido}{sufixo}.csv", mime="text/csv", key=f"computo_csv{sufixo_key}")
