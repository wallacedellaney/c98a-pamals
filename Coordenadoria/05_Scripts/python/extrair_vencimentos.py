"""Lê a aba C-98U8 da planilha "Vencimentos" (TMOT — controle de vencimento de
itens por hora, pouso ou calendário) e gera 02_Dados_Tratados/base_vencimentos_tratada.xlsx.

Fonte: 01_Bases_Originais/Vencimentos/Vencimentos_C-98U8.xlsx (cópia local só
com as colunas usadas — ver 00_Instrucoes/vencimentos.md).

A coluna DISPONIBILIDADE vem em formatos diferentes na planilha original,
dependendo do tipo de vencimento do item (não tem uma coluna própria dizendo
o tipo — é preciso inferir pelo formato do valor):
* timedelta (Excel formata como [h]:mm:ss) -> vencimento por HORA. Convertido
  para um número de horas (positivo ou negativo).
* número puro (int/float) -> vencimento por POUSO (quantidade de pousos).
* texto em meses ("-368m"), dias ("-24d", "23d") ou mês+dia combinados
  ("1me8d") -> vencimento por CALENDÁRIO. Convertido para um total de DIAS
  (mês = 30 dias, aproximado) pra ter uma unidade só de comparação/filtro;
  o texto original (ex.: "1me8d") é mantido à parte pra exibição.

Em qualquer um dos casos, DISPONIBILIDADE negativa = item VENCIDO (já
passou do limite) por aquela quantidade de horas/pousos/dias.
"""

import re

import openpyxl
import pandas as pd

from common import BASES_ORIGINAIS, DADOS_TRATADOS, ESTADO_ATUALIZACOES, registrar_log
from shared import drive_sync, estado, horario
from shared.escrita_atomica import caminho_temporario

FONTE = BASES_ORIGINAIS / "Vencimentos" / "Vencimentos_C-98U8.xlsx"

# A planilha real "Vencimentos" tem 10 abas (uma por tipo de aeronave — C-97A2,
# A-29T2, C-98U8, G-19U2, IU-93A6, T-25T9, T-27T1, PNs TGCC, Lixos) — a aba
# "ativa" por padrão é "C-97A2", não a nossa. Sempre referenciar pelo nome.
ABA = "C-98U8"

# Ver 00_Instrucoes/vencimentos.md — planilha Google nativa "Vencimentos",
# compartilhada com a conta de serviço em 2026-07-09.
DRIVE_FILE_ID = "178vQ-lRP52sw30kQArqcsQGXfj2OLblaFCgjIXWFIl8"

RE_MES_DIA = re.compile(r"^(-?)(\d+)me(\d+)d$", re.IGNORECASE)
RE_MES = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s*m$", re.IGNORECASE)
RE_DIA = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s*d$", re.IGNORECASE)


def _classificar_disponibilidade(valor):
    """Retorna (tipo, valor_numerico, texto_original) a partir do valor bruto
    da coluna DISPONIBILIDADE. Para "Calendário", valor_numerico é sempre em
    dias (mês aproximado como 30 dias)."""
    if valor is None:
        return None, None, None
    if hasattr(valor, "total_seconds"):  # timedelta -> horas
        return "Hora", round(valor.total_seconds() / 3600, 1), None
    if isinstance(valor, (int, float)):
        return "Pouso", valor, None
    if isinstance(valor, str):
        texto = valor.strip()
        m = RE_MES_DIA.match(texto)
        if m:
            sinal = -1 if m.group(1) == "-" else 1
            dias = sinal * (int(m.group(2)) * 30 + int(m.group(3)))
            return "Calendário", dias, texto
        m = RE_MES.match(texto)
        if m:
            return "Calendário", round(float(m.group(1).replace(",", ".")) * 30), texto
        m = RE_DIA.match(texto)
        if m:
            return "Calendário", round(float(m.group(1).replace(",", "."))), texto
    return "Desconhecido", None, str(valor)


CABECALHO = ["DISPONIBILIDADE", "DATAVENC", "INSPEÇÃO", "PN", "SN", "MATRÍCULA", "OPERADOR", "NOMENCLATURADOITEM"]


def _posicoes(ws):
    """(linha do cabeçalho, coluna de cada campo). Pelo nome, nunca pela ordem:
    a planilha inteira, baixada do Drive, tem CODEMP entre PN e SN, e a leitura
    por posição trocava SN, matrícula, operador e nome da peça (corrigido em
    01/01/2027). O PN e o SN que valem são os primeiros, do item."""
    for r in range(1, 6):
        nomes = ["".join(str(c.value or "").split()).upper() for c in ws[r]]
        if all(n in nomes for n in CABECALHO):
            return r, [nomes.index(n) + 1 for n in CABECALHO]
    raise ValueError(f"Cabeçalho da aba {ws.title} não encontrado: a planilha mudou e a base anterior foi mantida.")


def _codigo(valor):
    """Matrícula, PN e SN como texto; número inteiro vem do Drive como 2704.0."""
    if valor is None:
        return None
    return str(int(valor)) if isinstance(valor, float) and valor.is_integer() else str(valor).strip()


def extrair():
    return ler_aba(openpyxl.load_workbook(FONTE, data_only=True)[ABA])


def ler_aba(ws):
    inconsistencias = []
    cabecalho, colunas = _posicoes(ws)

    linhas = []
    for r in range(cabecalho + 1, ws.max_row + 1):
        disponibilidade, data_venc, inspecao, pn, sn, matricula, operador, nomenclatura = (
            ws.cell(row=r, column=c).value for c in colunas
        )
        if matricula is None and pn is None:
            continue

        tipo, valor_numerico, texto_original = _classificar_disponibilidade(disponibilidade)
        if tipo == "Desconhecido":
            inconsistencias.append(
                f"Linha {r}: DISPONIBILIDADE em formato não reconhecido ({disponibilidade!r}) — item ignorado."
            )
            continue
        if tipo is None:
            inconsistencias.append(f"Linha {r}: DISPONIBILIDADE vazia — item ignorado.")
            continue

        linhas.append({
            "matricula": _codigo(matricula),
            "operador": operador,
            "pn": _codigo(pn),
            "sn": _codigo(sn),
            "nomenclatura": nomenclatura,
            "inspecao": str(inspecao) if inspecao is not None else None,
            "tipo_vencimento": tipo,
            "disponibilidade_valor": valor_numerico,
            "disponibilidade_texto": texto_original,
            "data_vencimento": data_venc.date() if hasattr(data_venc, "date") else None,
            "vencido": valor_numerico < 0 if valor_numerico is not None else None,
        })

    df = pd.DataFrame(linhas)
    return df, inconsistencias


def main():
    DADOS_TRATADOS.mkdir(parents=True, exist_ok=True)
    df, inconsistencias = extrair()

    destino = DADOS_TRATADOS / "base_vencimentos_tratada.xlsx"
    with caminho_temporario(destino) as tmp:
        with pd.ExcelWriter(tmp) as writer:
            df.to_excel(writer, index=False, sheet_name="TMOT")

    registrar_log(
        nome_execucao="extrair_vencimentos",
        arquivos_lidos=[str(FONTE)],
        arquivos_gerados=[str(destino)],
        inconsistencias=inconsistencias,
    )

    print(f"{len(df)} itens de vencimento (TMOT) -> {destino}")
    if inconsistencias:
        print(f"{len(inconsistencias)} inconsistência(s) encontrada(s), ver log em 06_Logs/.")

    return df


def atualizar_do_drive():
    """Busca a versão mais recente direto do Google Drive, sobrescreve a
    cópia local e reprocessa. Ver 00_Instrucoes/atualizacoes.md."""
    try:
        metadados = drive_sync.obter_metadados(DRIVE_FILE_ID)
        conteudo = drive_sync.baixar_arquivo(DRIVE_FILE_ID, exportar_como=drive_sync.XLSX_MIME)
        FONTE.parent.mkdir(parents=True, exist_ok=True)
        FONTE.write_bytes(conteudo)
        df = main()
        estado.atualizar_estado(
            ESTADO_ATUALIZACOES, "vencimentos_tmot",
            remote_modified_time=metadados["modifiedTime"],
            local_updated_at=horario.agora_br().isoformat(),
            status="atualizado",
            record_count=len(df),
            last_error=None,
        )
    except Exception as e:
        estado.atualizar_estado(ESTADO_ATUALIZACOES, "vencimentos_tmot", status="erro", last_error=str(e))
        raise
    return estado.obter_entrada(ESTADO_ATUALIZACOES, "vencimentos_tmot")


if __name__ == "__main__":
    import sys
    if "--atualizar-do-drive" in sys.argv:
        atualizar_do_drive()
    else:
        main()
