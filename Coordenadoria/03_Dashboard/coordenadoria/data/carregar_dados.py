"""Carrega os dados tratados da Coordenadoria (02_Dados_Tratados/) para o dashboard."""

from pathlib import Path

import pandas as pd
import streamlit as st

DASHBOARD_ROOT = Path(__file__).resolve().parents[3]
DADOS_TRATADOS = DASHBOARD_ROOT / "02_Dados_Tratados"


@st.cache_data
def _ler_excel(caminho_str, mtime, **kwargs):
    return pd.read_excel(caminho_str, engine="calamine", **kwargs)


@st.cache_data
def _ler_csv(caminho_str, mtime, **kwargs):
    return pd.read_csv(caminho_str, **kwargs)


def carregar_rac():
    caminho = DADOS_TRATADOS / "base_rac_tratada.xlsx"
    mtime = caminho.stat().st_mtime
    aeronaves = _ler_excel(str(caminho), mtime, sheet_name="Aeronaves")
    pendencias = _ler_excel(str(caminho), mtime, sheet_name="Pendencias")
    return aeronaves, pendencias, mtime


def carregar_historico_rac():
    """Snapshot diário item a item das pendências do RAC, acumulado desde
    2026-07-06 (não existe histórico anterior a essa data). Ver rac.md."""
    caminho = DADOS_TRATADOS / "historico_rac.csv"
    if not caminho.exists():
        return pd.DataFrame(columns=["data", "matricula", "unidade", "pn", "nomenclatura", "quantidade_faltante"])
    mtime = caminho.stat().st_mtime
    df = _ler_csv(str(caminho), mtime, dtype={"matricula": str})
    df["data"] = pd.to_datetime(df["data"])
    return df


def carregar_disponibilidade_diaria():
    caminho = DADOS_TRATADOS / "base_disponibilidade_diaria.xlsx"
    if not caminho.exists():
        return pd.DataFrame(), pd.DataFrame(), None
    mtime = caminho.stat().st_mtime
    relatorios = _ler_excel(str(caminho), mtime, sheet_name="Relatorios")
    aeronaves = _ler_excel(str(caminho), mtime, sheet_name="Aeronaves")
    relatorios["data_referencia"] = pd.to_datetime(relatorios["data_referencia"])
    aeronaves["data_referencia"] = pd.to_datetime(aeronaves["data_referencia"])
    return relatorios, aeronaves, mtime


EMERGENCIAS_005 = (DASHBOARD_ROOT.parent / "Contrato 005" / "Dashboard" / "01_Bases_Originais"
                   / "Prazo_Emergencias_C98" / "Prazo das emergencias - C-98 (Google Sheets).xlsx")


def carregar_emergencias_completas():
    """Planilha de emergências com todos os provedores (a base tratada do
    Contrato 005 só guarda VEE ONE), mais a hora da última busca no Drive
    (a data do arquivo na nuvem é a da publicação, não serve). Lida só quando
    a página precisa."""
    if not EMERGENCIAS_005.exists():
        return pd.DataFrame(), None
    controle = EMERGENCIAS_005.parents[2] / "02_Dados_Tratados" / "estado_atualizacoes.json"
    buscada = None
    if controle.exists():
        buscada = _ler_json(str(controle), controle.stat().st_mtime).get("emergencias", {}).get("local_updated_at")
    mtime = EMERGENCIAS_005.stat().st_mtime
    return _ler_excel(str(EMERGENCIAS_005), mtime, sheet_name="Prazos das emergências", header=None, skiprows=2), buscada


@st.cache_data
def _ler_atualizacoes_vee_one(caminho_str, mtime):
    from coordenadoria.data.enumeradas import ler_atualizacoes

    abas = ("Histórico de Atualizações Vee O", "Atualização Vee One - Atual")
    return ler_atualizacoes(pd.concat([pd.read_excel(caminho_str, engine="calamine", sheet_name=aba, header=None) for aba in abas]))


def carregar_atualizacoes_vee_one():
    """Histórico do que a VEE ONE informou em cada emergência (DPE e texto), para
    os movimentos da ficha. Se as abas mudarem de nome, a ficha fica sem eles."""
    if not EMERGENCIAS_005.exists():
        return {}
    try:
        return _ler_atualizacoes_vee_one(str(EMERGENCIAS_005), EMERGENCIAS_005.stat().st_mtime)
    except (ValueError, KeyError):
        return {}


def carregar_tratamentos():
    """Tratamentos que o Wallace informa na conversa (ver 00_Instrucoes/painel_frota.md)."""
    caminho = DASHBOARD_ROOT / "01_Bases_Originais" / "Tratamento" / "tratamento_emergencias.json"
    return _ler_json(str(caminho), caminho.stat().st_mtime) if caminho.exists() else {}


# Planilha privada com os comentários dos grupos das bases. O repositório é
# público, então a conversa nunca passa por ele: o Mac grava na planilha
# (escritorio-fiscalizacao/ferramentas/grupos_site.py) e o site lê daqui com a
# conta de serviço, só depois da senha.
COMENTARIOS_PLANILHA_ID = "1Hxt4W0eTbDqbNguQTFz5YIX9SLd6WJ9AhxKNXsGM7es"
COMENTARIOS_ABA = "Comentarios"


@st.cache_data(ttl=1800, show_spinner=False)
def _ler_comentarios_da_planilha(planilha_id):
    from shared import drive_sync

    drive_sync.garantir_credencial_arquivo()
    linhas = drive_sync.ler_linhas(planilha_id, COMENTARIOS_ABA, "A:D")
    return [dict(zip(("aeronave", "data", "grupo", "texto"), r)) for r in linhas[1:] if len(r) == 4]


def carregar_comentarios_grupos():
    """{"itens": [...]} com os comentários por avião. No Mac, o arquivo local
    (fora do git) serve para ver a tela; no site, vale a planilha. Qualquer
    falha deixa a ficha sem os comentários, nunca derruba a página."""
    caminho = DADOS_TRATADOS / "comentarios_grupos.json"
    if caminho.exists():
        return _ler_json(str(caminho), caminho.stat().st_mtime)
    if not COMENTARIOS_PLANILHA_ID:
        return {}
    try:
        return {"itens": _ler_comentarios_da_planilha(COMENTARIOS_PLANILHA_ID)}
    except Exception:  # noqa: BLE001 (credencial, rede ou compartilhamento)
        return {}


def carregar_copia_helices():
    """Cópia da "Diagonal Hélices", feita à mão por extrair_helices.py; {} se não houver."""
    caminho = DADOS_TRATADOS / "diagonal_helices.json"
    return _ler_json(str(caminho), caminho.stat().st_mtime) if caminho.exists() else {}


def carregar_datas_fontes():
    """Data da última alteração de cada planilha no Drive e o mês da diagonal
    de cada base, para o painel mostrar o quanto cada informação está velha."""
    estados = {}
    for caminho in (DADOS_TRATADOS / "estado_atualizacoes.json",
                    EMERGENCIAS_005.parents[2] / "02_Dados_Tratados" / "estado_atualizacoes.json"):
        if caminho.exists():
            estados |= _ler_json(str(caminho), caminho.stat().st_mtime)
    datas = {}
    for nome in ("emergencias", "rac", "motores"):
        alterada = pd.to_datetime((estados.get(nome) or {}).get("remote_modified_time"), utc=True)
        if pd.notna(alterada):
            datas[nome] = alterada.tz_convert("America/Sao_Paulo").strftime("%d/%m/%Y")
    diagonal = {}
    caminho = DADOS_TRATADOS / "base_diagonal_manutencao.xlsx"
    try:
        fontes = _ler_excel(str(caminho), caminho.stat().st_mtime, sheet_name="Fontes", dtype=str)
        diagonal = {r["operador"]: f"{r['mes'][5:]}/{r['mes'][:4]}" for r in fontes.dropna(subset=["mes"]).to_dict("records")}
    except (OSError, ValueError):  # base antiga, ainda sem a aba "Fontes"
        pass
    return {"datas": datas, "diagonal": diagonal}


def carregar_vencimentos():
    caminho = DADOS_TRATADOS / "base_vencimentos_tratada.xlsx"
    if not caminho.exists():
        return pd.DataFrame(), None
    mtime = caminho.stat().st_mtime
    tmot = _ler_excel(str(caminho), mtime, sheet_name="TMOT", dtype={"matricula": str, "pn": str, "sn": str})
    return tmot, mtime


def carregar_vencimentos_operadores():
    caminho = DADOS_TRATADOS / "base_vencimentos_operadores.xlsx"
    if not caminho.exists():
        return pd.DataFrame(), None
    mtime = caminho.stat().st_mtime
    df = _ler_excel(str(caminho), mtime, sheet_name="Operadores")
    return df, mtime


def carregar_diagonal_manutencao():
    caminho = DADOS_TRATADOS / "base_diagonal_manutencao.xlsx"
    if not caminho.exists():
        return pd.DataFrame(), None
    mtime = caminho.stat().st_mtime
    df = _ler_excel(str(caminho), mtime, sheet_name="Diagonal")
    df["periodo_inicio"] = pd.to_datetime(df["periodo_inicio"])
    df["periodo_fim"] = pd.to_datetime(df["periodo_fim"])
    return df, mtime


def carregar_motores():
    """Situação de motores (SILOMS), projeção TBO/HSI (Diagonal Nova) e
    hélices — planilha pessoal "MOTORES C-98" (Drive do Wallace). Ver
    00_Instrucoes/motores.md.

    2026-09-02: aba "OS" removida (fonte parou de ter essa aba, ver
    extrair_motores.py)."""
    caminho = DADOS_TRATADOS / "base_motores_tratada.xlsx"
    if not caminho.exists():
        return None, None, None, None, None, None
    mtime = caminho.stat().st_mtime
    # dtype=str nos campos identificadores — sem isso, o pandas relê "2702"
    # do Excel como número (openpyxl/Excel não guarda "isso é texto" pra
    # string puramente numérica), quebrando a ordenação/serialização Arrow
    # mais adiante (mesmo bug já visto em outras áreas do projeto).
    dtype_id = {"pn": str, "sn": str, "matricula": str, "numero_doc": str, "recolhimento": str}
    situacao = _ler_excel(str(caminho), mtime, sheet_name="Situacao", dtype=dtype_id)
    diagonal = _ler_excel(str(caminho), mtime, sheet_name="Diagonal", dtype={"serial": str})
    helice = _ler_excel(str(caminho), mtime, sheet_name="Helice", dtype=dtype_id)
    diagonal_meta = _ler_excel(str(caminho), mtime, sheet_name="DiagonalMeta", dtype={"serial": str})
    financeiro = _ler_excel(str(caminho), mtime, sheet_name="Financeiro")
    for df in (situacao, diagonal, helice):
        for coluna in df.columns:
            if coluna.startswith("data_") or coluna == "data_status" or coluna.endswith("_prev") or coluna.endswith("_real"):
                df[coluna] = pd.to_datetime(df[coluna], errors="coerce")
    return situacao, diagonal, helice, diagonal_meta, financeiro, mtime


def carregar_historico_motores_situacao():
    """Snapshot diário da Situação de motores (barra temporal, pedido do
    Wallace em 2026-07-14: "vai ter historico pq vai ter atualizacao
    diaria") — só existe a partir do dia em que essa gravação começou."""
    caminho = DADOS_TRATADOS / "historico_motores_situacao.csv"
    if not caminho.exists():
        return pd.DataFrame(columns=[
            "data_snapshot", "om", "pn", "sn", "matricula", "parcial_tso", "totais_tsn",
            "pct_tbo_voada", "tbo", "condicao", "motivo",
        ])
    return _ler_csv(str(caminho), caminho.stat().st_mtime, dtype={"sn": str, "matricula": str, "pn": str})


def carregar_historico_motores_diagonal():
    """Snapshot diário dos eventos TBO/HSI/TBO* projetados (barra temporal,
    pedido do Wallace em 2026-07-15: "mostrar na diagonal dos motores tb,
    um historico de evolucao") — só existe a partir do dia em que essa
    gravação começou."""
    caminho = DADOS_TRATADOS / "historico_motores_diagonal.csv"
    if not caminho.exists():
        return pd.DataFrame(columns=["data_snapshot", "serial", "anv", "ano", "mes", "evento", "comentario"])
    return _ler_csv(str(caminho), caminho.stat().st_mtime, dtype={"serial": str})


MONTAGEM_CONFIG = DASHBOARD_ROOT / "01_Bases_Originais" / "Montagem" / "montagem_aeronaves.json"
DEVOLUCOES_005 = (DASHBOARD_ROOT.parent / "Contrato 005" / "Dashboard" / "02_Dados_Tratados"
                  / "base_devolucoes_tratada.xlsx")


@st.cache_data
def _ler_json(caminho_str, mtime):
    import json
    with open(caminho_str, encoding="utf-8") as f:
        return json.load(f)


def carregar_montagem():
    """Montagem de aeronaves (2026-12-11, ver 00_Instrucoes/montagem_aeronaves.md):
    configuração das aeronaves do programa, categoria/SILOMS da RAC e as
    devoluções do Contrato 005 (o que a VEE ONE deve). Lido só como arquivo —
    sem importar o pacote do Contrato 005. Cada parte que faltar volta vazia,
    nunca derruba a RAC."""
    resultado = {"config": None, "categorias": pd.DataFrame(), "siloms": pd.DataFrame(),
                 "devolucoes": pd.DataFrame(), "estoque": pd.DataFrame(), "estoque_meta": {},
                 "erros": [], "mtime": None}
    try:
        if MONTAGEM_CONFIG.exists():
            resultado["config"] = _ler_json(str(MONTAGEM_CONFIG), MONTAGEM_CONFIG.stat().st_mtime)
    except Exception as e:  # noqa: BLE001
        resultado["erros"].append(f"configuração: {e}")

    complementar = DADOS_TRATADOS / "base_rac_complementar.xlsx"
    try:
        if complementar.exists():
            mtime = complementar.stat().st_mtime
            resultado["categorias"] = _ler_excel(str(complementar), mtime, sheet_name="Categorias", dtype={"pn": str})
            resultado["siloms"] = _ler_excel(str(complementar), mtime, sheet_name="SILOMS",
                                             dtype={"pn": str, "matricula": str, "emergencia": str})
            resultado["mtime"] = mtime
    except Exception as e:  # noqa: BLE001
        resultado["erros"].append(f"categorias/SILOMS: {e}")

    estoque = DADOS_TRATADOS / "estoque_siloms.xlsx"
    try:
        if estoque.exists():
            mtime = estoque.stat().st_mtime
            resultado["estoque"] = _ler_excel(str(estoque), mtime, sheet_name="Estoque",
                                              dtype={"pn": str, "pn_chave": str, "cff": str})
            meta = _ler_excel(str(estoque), mtime, sheet_name="Meta", dtype=str)
            resultado["estoque_meta"] = meta.iloc[0].to_dict() if not meta.empty else {}
    except Exception as e:  # noqa: BLE001
        resultado["erros"].append(f"estoque SILOMS: {e}")

    try:
        if DEVOLUCOES_005.exists():
            resultado["devolucoes"] = _ler_excel(
                str(DEVOLUCOES_005), DEVOLUCOES_005.stat().st_mtime, sheet_name="Devolucoes",
                dtype={"part_number": str, "anv": str, "pedido_emg": str},
            )
    except Exception as e:  # noqa: BLE001
        resultado["erros"].append(f"devoluções: {e}")
    return resultado


def carregar_tudo():
    aeronaves, pendencias, mtime_rac = carregar_rac()
    historico_rac = carregar_historico_rac()
    disp_relatorios, disp_aeronaves, mtime_disp = carregar_disponibilidade_diaria()
    tmot, mtime_venc = carregar_vencimentos()
    venc_operadores, mtime_venc_op = carregar_vencimentos_operadores()
    diagonal, mtime_diagonal = carregar_diagonal_manutencao()
    motores_situacao, motores_diagonal, motores_helice, motores_diagonal_meta, motores_financeiro, mtime_motores = carregar_motores()
    return {
        "rac_aeronaves": aeronaves,
        "rac_pendencias": pendencias,
        "rac_historico": historico_rac,
        "atualizado_em": mtime_rac,
        "disp_relatorios": disp_relatorios,
        "disp_aeronaves": disp_aeronaves,
        "disp_atualizado_em": mtime_disp,
        "venc_tmot": tmot,
        "venc_atualizado_em": mtime_venc,
        "venc_operadores": venc_operadores,
        "venc_operadores_atualizado_em": mtime_venc_op,
        "diagonal": diagonal,
        "diagonal_atualizado_em": mtime_diagonal,
        "motores_situacao": motores_situacao,
        "motores_diagonal": motores_diagonal,
        "motores_helice": motores_helice,
        "motores_diagonal_meta": motores_diagonal_meta,
        "motores_financeiro": motores_financeiro,
        "motores_atualizado_em": mtime_motores,
        "motores_historico_situacao": carregar_historico_motores_situacao(),
        "motores_historico_diagonal": carregar_historico_motores_diagonal(),
        "montagem": carregar_montagem(),
    }
