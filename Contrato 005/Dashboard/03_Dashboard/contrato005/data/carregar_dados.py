"""
Carrega os arquivos tratados de 02_Dados_Tratados/ para o dashboard.

O cache é invalidado automaticamente quando o arquivo no disco muda (usamos a
data de modificação do arquivo como parte da chave do cache do Streamlit), sem
precisar reiniciar o app.
"""

from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

DASHBOARD_ROOT = Path(__file__).resolve().parents[3]
DADOS_TRATADOS = DASHBOARD_ROOT / "02_Dados_Tratados"
# "Disponibilidade diária" é da Coordenadoria (área compartilhada entre
# projetos, fora de Contrato 005/), não daqui — path sobe até a raiz do
# repositório (C-98A PAMALS) e desce por Coordenadoria/02_Dados_Tratados/.
RAIZ_PROJETO = DASHBOARD_ROOT.parent.parent
DADOS_TRATADOS_COORDENADORIA = RAIZ_PROJETO / "Coordenadoria" / "02_Dados_Tratados"


@st.cache_data
def _ler_excel(caminho_str, mtime, **kwargs):
    return pd.read_excel(caminho_str, engine="calamine", **kwargs)


@st.cache_data
def _ler_csv(caminho_str, mtime, **kwargs):
    return pd.read_csv(caminho_str, **kwargs)


def carregar_emergencias():
    caminho = DADOS_TRATADOS / "base_emergencias_tratada.xlsx"
    mtime = caminho.stat().st_mtime
    return _ler_excel(str(caminho), mtime), mtime


@st.cache_data
def _historico_com_data_convertida(caminho_str, mtime, dtype=None):
    """Lê o histórico e já converte "data_snapshot" pra datetime uma vez só,
    em cache — sem isso, cada consumidor (slider de data global, comparação
    de período, Empréstimos, Análise de Período...) refazia
    `pd.to_datetime()` na coluna inteira a cada rerun do Streamlit (todo
    clique), sobre até ~13 mil linhas somadas — achado real: "ta lendo o
    005, so ele, o c98 nao, cada clique ta carregando, devagar" (2026-07-30).
    Com a coluna já convertida aqui, as chamadas repetidas de
    `pd.to_datetime()` nos consumidores viram passthrough barato (já é
    datetime64), não parsing de string de novo."""
    df = pd.read_csv(caminho_str, dtype=dtype or {})
    df["data_snapshot"] = pd.to_datetime(df["data_snapshot"])
    return df


def carregar_historico_emergencias():
    """Snapshot diário das emergências em aberto, acumulado desde 2026-07-06
    (não existe histórico anterior a essa data). Ver emergencias.md."""
    caminho = DADOS_TRATADOS / "historico_emergencias.csv"
    if not caminho.exists():
        return pd.DataFrame(columns=[
            "data_snapshot", "numero_emergencia", "om", "matricula_aeronave", "pn",
            "nomenclatura", "situacao", "tpemg", "data_abertura", "prazo_entrega", "dpe", "dias_atraso",
            "estoque",
        ])
    mtime = caminho.stat().st_mtime
    return _historico_com_data_convertida(str(caminho), mtime, dtype={"matricula_aeronave": str, "numero_emergencia": str})


def carregar_emergencias_totais():
    """Todo o histórico de emergências (abertas e concluídas) do provedor
    VEE ONE, gerado sob demanda por extrair_historico_completo(). Ver
    emergencias.md — 'Histórico completo (VEE ONE, todas as situações)'."""
    caminho = DADOS_TRATADOS / "historico_completo_emergencias.xlsx"
    if not caminho.exists():
        return pd.DataFrame(), None
    mtime = caminho.stat().st_mtime
    return _ler_excel(str(caminho), mtime), mtime


def carregar_computo_mensal(ano, mes):
    """Cômputo Mensal (aba 1.2 da Pré-RMA) — matriz aeronave x dia calculada
    por calcular_computo_mensal.py. Ver 00_Instrucoes/computo_mensal.md."""
    pasta = DADOS_TRATADOS / "computo_mensal"
    mes_ref = f"{ano}-{mes:02d}"
    caminho_matriz = pasta / f"{mes_ref}_matriz.csv"
    caminho_motivos = pasta / f"{mes_ref}_motivos.csv"
    caminho_resumo = pasta / f"{mes_ref}_resumo.json"
    if not caminho_matriz.exists():
        return None, None, None
    mtime = caminho_matriz.stat().st_mtime
    df_matriz = _ler_csv(str(caminho_matriz), mtime, dtype={"matricula": str})
    try:
        # Mês sem nenhuma negativação grava um motivos.csv vazio (0 bytes) —
        # pd.read_csv quebra com EmptyDataError nesse caso (bug real visto em
        # 2026-07-14, reproduzido com 2025-12, mês sem histórico de emergências).
        df_motivos = (
            _ler_csv(str(caminho_motivos), caminho_motivos.stat().st_mtime, dtype={"matricula": str})
            if caminho_motivos.exists() else pd.DataFrame()
        )
    except pd.errors.EmptyDataError:
        df_motivos = pd.DataFrame()
    import json
    with open(caminho_resumo, encoding="utf-8") as f:
        resumo = json.load(f)
    return df_matriz, df_motivos, resumo


def carregar_historico_mmam():
    """MMAM prévia de cada mês já calculado pelo Cômputo Mensal (um resumo.json
    por mês, ver carregar_computo_mensal) — pedido do Wallace em 2026-07-18:
    "coloca tb um historico da MMAM do ano de 2026" (Análise de Período).
    Não recalcula nada, só lê os resumos já salvos em 02_Dados_Tratados/computo_mensal/."""
    import json
    import re

    pasta = DADOS_TRATADOS / "computo_mensal"
    if not pasta.exists():
        return pd.DataFrame(columns=["ano", "mes", "mmam_previa", "aeronaves_pontuadas"])

    linhas = []
    for caminho in sorted(pasta.glob("*_resumo.json")):
        m = re.match(r"(\d{4})-(\d{2})_resumo\.json", caminho.name)
        if not m:
            continue
        with open(caminho, encoding="utf-8") as f:
            resumo = json.load(f)
        linhas.append({
            "ano": int(m.group(1)), "mes": int(m.group(2)),
            "mmam_previa": resumo.get("mmam_previa"),
            "aeronaves_pontuadas": len(resumo.get("aeronaves_pontuadas", [])),
        })
    return pd.DataFrame(linhas).sort_values(["ano", "mes"]).reset_index(drop=True)



def _data_planilha_br(valor):
    """Converte uma data da planilha "Devoluções" (Google Sheets em pt-BR).

    A coluna mistura data de verdade (célula formatada como data), texto
    "dd/mm/aaaa" (célula de texto), alguns textos "m/d/aaaa" digitados no
    formato americano e números de série do Sheets/Excel (ex.: 45805).
    `pd.to_datetime` sem formato lia "07/05/2026" como 5 de julho e deixava
    "30/06/2026" vazio (achado em 04/12/2026, na divisão consumíveis ×
    reparáveis pedida pelo Wallace). Regra: dia/mês primeiro; mês/dia só
    quando dia/mês é impossível."""
    if valor is None:
        return pd.NaT
    if isinstance(valor, (pd.Timestamp, datetime)):
        return pd.Timestamp(valor)
    if isinstance(valor, (int, float)):
        if pd.isna(valor) or not (20000 <= float(valor) <= 80000):
            return pd.NaT
        return pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(valor))
    texto = str(valor).strip()
    if not texto:
        return pd.NaT
    for formato in ("%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return pd.to_datetime(texto, format=formato)
        except (ValueError, TypeError):
            continue
    return pd.NaT


def converter_datas_planilha_br(serie):
    return pd.to_datetime(serie.map(_data_planilha_br), errors="coerce")


def carregar_devolucoes():
    """Empréstimos/devoluções de material — planilha "Devoluções". Ver
    00_Instrucoes/emprestimos.md. Status "Desconsiderado" (pedido do
    Wallace, 2026-07-13: "arrumei os status desses itens, chama
    desconsiderado, nao entra nunca na conta de nada") é removido aqui,
    antes de qualquer estatística/gráfico/tabela — itens que distorciam
    a soma por quantidade (linhas de quantidade grande já resolvidas por
    outro motivo, não uma devolução real)."""
    caminho = DADOS_TRATADOS / "base_devolucoes_tratada.xlsx"
    if not caminho.exists():
        return pd.DataFrame(), None
    mtime = caminho.stat().st_mtime
    df = _ler_excel(str(caminho), mtime)
    df["pedido_envio"] = converter_datas_planilha_br(df["pedido_envio"])
    df["data_devolucao"] = converter_datas_planilha_br(df["data_devolucao"])
    df = df[df["status"] != "Desconsiderado"].copy()
    return df, mtime


def carregar_reparaveis():
    caminho = DADOS_TRATADOS / "base_reparaveis_tratada.xlsx"
    mtime = caminho.stat().st_mtime
    return _ler_excel(str(caminho), mtime), mtime


def carregar_reparaveis_complemento_rma():
    """Complemento de "Data de devolução empresa"/"Onde se encontra"/"Recibo"
    vindo da RMA em andamento do mês (pedido do Wallace, 2026-08-12) — pra OS
    que a empresa já devolveu mas a burocracia da planilha geral ainda não
    fechou. Mesclado por cima na exibição do Reparáveis, nunca sobrescreve a
    base tratada. Ver `extrair_reparaveis_rma.py`."""
    caminho = DADOS_TRATADOS / "reparaveis_complemento_rma.xlsx"
    if not caminho.exists():
        return pd.DataFrame(columns=[
            "os", "mes_referencia", "ano_referencia", "data_devolucao_empresa",
            "data_devolucao_empresa_texto", "onde_se_encontra", "recibo", "fonte", "arquivo_fonte",
        ])
    mtime = caminho.stat().st_mtime
    return _ler_excel(str(caminho), mtime, dtype={"os": str})


def _carregar_historico_generico(nome_arquivo, dtype=None):
    """Loader genérico pros históricos diários usados no controle de data
    global (ver components/data_global.py) — todos seguem o mesmo formato
    (1 coluna data_snapshot + colunas específicas da fonte). "data_snapshot"
    já sai convertida pra datetime (ver _historico_com_data_convertida)."""
    caminho = DADOS_TRATADOS / nome_arquivo
    if not caminho.exists():
        return pd.DataFrame(columns=["data_snapshot"])
    mtime = caminho.stat().st_mtime
    return _historico_com_data_convertida(str(caminho), mtime, dtype=dtype)


def carregar_historico_reparaveis():
    """Snapshot diário das OS em aberto — só existe a partir de 2026-07-10
    (dia em que essa gravação começou). Ver 00_Instrucoes/analise_periodo.md."""
    return _carregar_historico_generico("historico_reparaveis.csv", dtype={"os": str})


def carregar_historico_pagamentos():
    """Snapshot diário dos lançamentos de pagamento — só existe a partir de
    2026-07-10. Ver 00_Instrucoes/analise_periodo.md."""
    return _carregar_historico_generico("historico_pagamentos.csv")


def carregar_historico_devolucoes():
    """Snapshot diário dos itens de Empréstimos — só existe a partir de
    2026-07-10. Ver 00_Instrucoes/analise_periodo.md."""
    return _carregar_historico_generico("historico_devolucoes.csv", dtype={"numero_ordem": str})


def carregar_disponibilidade_historico():
    """Relatórios diários de disponibilidade (Coordenadoria) desde
    17/02/2025 — usado pro histórico mensal de % montada/disponível "desde
    o início do contrato", independente do Cômputo Mensal oficial (que só
    dá pra calcular a partir de quando a planilha passou a ter a coluna
    "Estoque" nas emergências, meados de 2026). Ver
    00_Instrucoes/disponibilidade_historico.md."""
    caminho = DADOS_TRATADOS_COORDENADORIA / "base_disponibilidade_diaria.xlsx"
    if not caminho.exists():
        return pd.DataFrame(), None
    mtime = caminho.stat().st_mtime
    df = _ler_excel(str(caminho), mtime, sheet_name="Relatorios")
    return df, mtime


def carregar_pagamentos():
    caminho = DADOS_TRATADOS / "base_pagamentos_tratada.xlsx"
    mtime = caminho.stat().st_mtime
    df = _ler_excel(str(caminho), mtime, sheet_name="Pagamentos")
    contrato = _ler_excel(str(caminho), mtime, sheet_name="Contrato").iloc[0]
    empenhos = _ler_excel(str(caminho), mtime, sheet_name="Empenhos")
    return df, contrato, empenhos, mtime


def carregar_reajuste():
    """Planilha Demonstrativa -2_Reajuste- (valor do contrato, saldos por
    módulo, notas fiscais e cronograma físico financeiro). Ver
    00_Instrucoes/reajuste.md."""
    caminho = DADOS_TRATADOS / "base_reajuste_tratada.xlsx"
    if not caminho.exists():
        vazio = pd.DataFrame()
        return vazio, vazio, vazio, vazio, None
    mtime = caminho.stat().st_mtime
    indicadores = _ler_excel(str(caminho), mtime, sheet_name="Indicadores")
    notas_fiscais = _ler_excel(str(caminho), mtime, sheet_name="NotasFiscais")
    cronograma_mensal = _ler_excel(str(caminho), mtime, sheet_name="CronogramaMensal")
    cronograma_resumo = _ler_excel(str(caminho), mtime, sheet_name="CronogramaResumo")
    return indicadores, notas_fiscais, cronograma_mensal, cronograma_resumo, mtime


def carregar_tudo():
    df_emergencias, mtime_emerg = carregar_emergencias()
    historico_emergencias = carregar_historico_emergencias()
    df_emergencias_totais, mtime_emerg_totais = carregar_emergencias_totais()
    df_devolucoes, mtime_devolucoes = carregar_devolucoes()
    df_reparaveis, mtime_rep = carregar_reparaveis()
    df_pagamentos, contrato, empenhos, mtime_pag = carregar_pagamentos()
    reajuste_indicadores, reajuste_nf, reajuste_cronograma, reajuste_resumo, mtime_reajuste = carregar_reajuste()
    historico_mmam = carregar_historico_mmam()
    return {
        "emergencias": df_emergencias,
        "emergencias_atualizado_em": mtime_emerg,
        "historico_emergencias": historico_emergencias,
        "emergencias_totais": df_emergencias_totais,
        "emergencias_totais_atualizado_em": mtime_emerg_totais,
        "devolucoes": df_devolucoes,
        "devolucoes_atualizado_em": mtime_devolucoes,
        "historico_devolucoes": carregar_historico_devolucoes(),
        "reparaveis": df_reparaveis,
        "reparaveis_atualizado_em": mtime_rep,
        "historico_reparaveis": carregar_historico_reparaveis(),
        "reparaveis_complemento_rma": carregar_reparaveis_complemento_rma(),
        "pagamentos": df_pagamentos,
        "pagamentos_atualizado_em": mtime_pag,
        "historico_pagamentos": carregar_historico_pagamentos(),
        "contrato": contrato,
        "empenhos": empenhos,
        "reajuste_indicadores": reajuste_indicadores,
        "reajuste_notas_fiscais": reajuste_nf,
        "reajuste_cronograma_mensal": reajuste_cronograma,
        "reajuste_cronograma_resumo": reajuste_resumo,
        "reajuste_atualizado_em": mtime_reajuste,
        "historico_mmam": historico_mmam,
        "atualizado_em": max(mtime_emerg, mtime_rep, mtime_pag),
    }
