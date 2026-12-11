"""
Estoque SILOMS (projeto U8) para a Montagem de aeronaves (2026-12-11, pedido do
Wallace: "o estoque do Brasil tem uma data; confirma a data, puxa dali e põe
nas observações: tem aqui, e a data").

Fonte: pasta Drive do relatório de estoque (a mesma "Estoque" de Planilhas TPLJ,
1bW2czO8BixxvW5DTpH_gtvSpf-0R5qGy). Usa o arquivo mais recente com nome
"relatorio-siloms-stock-*" (formato novo, desde 18/11/2026):

    linha 1  "Relatório SILOMS — Estoque"
    linha 2  "Filtros" | "Projetos: U8"
    linha 3  "Obtido em" | "dd/mm/aaaa hh:mm:ss"   <- data do estoque
    linha 4  cabeçalho: Projeto, PN, CFF, Nomenclatura, Unidade, Setor, Tipo de saldo, Quantidade

Saída: 02_Dados_Tratados/estoque_siloms.xlsx (abas Estoque e Meta), só com os
PNs que aparecem na RAC (o repositório é público — não publicar o estoque
inteiro). A cópia bruta fica em 01_Bases_Originais/Estoque_SILOMS/ (fora do Git).

Nunca derruba a RAC: quem chama trata a exceção. Ver
00_Instrucoes/montagem_aeronaves.md.
"""

import re

import pandas as pd

from common import BASES_ORIGINAIS, DADOS_TRATADOS
from shared import drive_sync
from shared.escrita_atomica import caminho_temporario

PASTA_DRIVE = "1bW2czO8BixxvW5DTpH_gtvSpf-0R5qGy"
PREFIXO = "relatorio-siloms-stock"
PASTA_LOCAL = BASES_ORIGINAIS / "Estoque_SILOMS"
FONTE_LOCAL = PASTA_LOCAL / "relatorio-siloms-stock.xlsx"
NOME_ORIGEM = PASTA_LOCAL / "arquivo_origem.txt"
DESTINO = DADOS_TRATADOS / "estoque_siloms.xlsx"

COLUNAS = {"Projeto": "projeto", "PN": "pn", "CFF": "cff", "Nomenclatura": "nomenclatura", "Unidade": "unidade",
           "Setor": "setor", "Tipo de saldo": "tipo_saldo", "Quantidade": "quantidade"}


def chave_pn(valor):
    return str(valor).strip().upper().replace(" ", "")


def ler_relatorio(caminho):
    """Devolve (DataFrame, obtido_em_texto). Procura a linha "Obtido em" e o
    cabeçalho pelo conteúdo, não por posição fixa."""
    bruto = pd.read_excel(caminho, header=None, dtype=str)
    obtido_em = None
    linha_cabecalho = None
    for i, linha in bruto.head(15).iterrows():
        valores = [str(v).strip() for v in linha.tolist() if pd.notna(v)]
        if valores and valores[0].lower().startswith("obtido em") and len(valores) > 1:
            obtido_em = valores[1]
        if "PN" in valores and "Quantidade" in valores:
            linha_cabecalho = i
            break
    if linha_cabecalho is None:
        raise ValueError("cabeçalho (PN/Quantidade) não encontrado no relatório de estoque")
    if not obtido_em or not re.match(r"\d{2}/\d{2}/\d{4}", obtido_em):
        raise ValueError(f'data "Obtido em" não encontrada ou fora do padrão: {obtido_em!r}')
    df = pd.read_excel(caminho, header=linha_cabecalho, dtype={"PN": str, "CFF": str})
    faltando = [c for c in COLUNAS if c not in df.columns]
    if faltando:
        raise ValueError(f"colunas ausentes no relatório de estoque: {faltando}")
    df = df[list(COLUNAS)].rename(columns=COLUNAS).dropna(subset=["pn"])
    df["quantidade"] = pd.to_numeric(df["quantidade"], errors="coerce").fillna(0)
    df["pn_chave"] = df["pn"].map(chave_pn)
    return df, obtido_em


def obtido_em_brasilia(texto):
    """O "Obtido em" do relatório vem em UTC (o arquivo de 11/12/2026 baixado às
    18h00 diz "21:00:42", igual ao nome relatorio-siloms-stock-20261211-210042).
    Converte para o horário de Brasília (UTC-3, sem horário de verão)."""
    from datetime import datetime, timedelta
    try:
        utc = datetime.strptime(texto.strip(), "%d/%m/%Y %H:%M:%S")
    except ValueError:
        return texto
    return (utc - timedelta(hours=3)).strftime("%d/%m/%Y %H:%M:%S")


def processar(pns_rac, caminho=FONTE_LOCAL, arquivo_origem=None):
    """Filtra o estoque para os PNs da RAC e grava estoque_siloms.xlsx."""
    df, obtido_em = ler_relatorio(caminho)
    chaves = {chave_pn(p) for p in pns_rac}
    filtrado = df[df["pn_chave"].isin(chaves)].copy()
    meta = pd.DataFrame([{
        "obtido_em": obtido_em_brasilia(obtido_em),
        "obtido_em_utc_relatorio": obtido_em,
        "arquivo": arquivo_origem or caminho.name,
        "linhas_relatorio": len(df),
        "linhas_rac": len(filtrado),
    }])
    DADOS_TRATADOS.mkdir(parents=True, exist_ok=True)
    with caminho_temporario(DESTINO) as tmp:
        with pd.ExcelWriter(tmp) as writer:
            filtrado.to_excel(writer, index=False, sheet_name="Estoque")
            meta.to_excel(writer, index=False, sheet_name="Meta")
    return filtrado, obtido_em


def baixar_mais_recente():
    """Baixa o "relatorio-siloms-stock-*" mais recente da pasta do Drive para
    01_Bases_Originais/Estoque_SILOMS/. Devolve o nome do arquivo de origem."""
    arquivos = [a for a in drive_sync.listar_pasta(PASTA_DRIVE)
                if a.get("name", "").lower().startswith(PREFIXO)]
    if not arquivos:
        raise RuntimeError(f'nenhum "{PREFIXO}*" na pasta {PASTA_DRIVE}')
    mais_recente = max(arquivos, key=lambda a: a["modifiedTime"])
    PASTA_LOCAL.mkdir(parents=True, exist_ok=True)
    FONTE_LOCAL.write_bytes(drive_sync.baixar_arquivo(mais_recente["id"]))
    NOME_ORIGEM.write_text(mais_recente["name"], encoding="utf-8")
    return mais_recente["name"]


def processar_local(pns_rac):
    """Reprocessa a cópia local, se existir (chamado pelo extrair_rac.main)."""
    if not FONTE_LOCAL.exists():
        return None
    origem = NOME_ORIGEM.read_text(encoding="utf-8").strip() if NOME_ORIGEM.exists() else None
    return processar(pns_rac, FONTE_LOCAL, origem)
