"""Guarda no site uma cópia da planilha "Diagonal Hélices" (auxiliar da coordenação do C-98).

A conta do site não tem acesso a essa planilha (conferido em 02/01/2027), então a cópia é
feita à mão: exportar em .xlsx e rodar
    python extrair_helices.py <arquivo.xlsx> <data em que a planilha foi alterada, AAAA-MM-DD>
Só vai para o site o que não existe em outra fonte: prioridade, extensão do prazo, observação
e demanda do ano. Ver 00_Instrucoes/helices.md.
"""

import json
import sys
from datetime import date, datetime

import openpyxl

from common import DADOS_TRATADOS
from shared import horario
from vencimentos_parse import codigo

DESTINO = DADOS_TRATADOS / "diagonal_helices.json"
COLUNAS = {"prioridade": "Prioridade", "pn": "PN", "sn": "SN", "matricula": "MATRÍCULA", "vencimento": "DATAVENC", "extensao": "EXTENSÃO EM MESES",
           "tipo": "Tipo", "emergencia": "Nº Emerg.", "observacao": "Observação"}


def _valor(v):
    if isinstance(v, (datetime, date)):
        return f"{v:%Y-%m-%d}"
    texto = codigo(v) or ""
    return "" if texto in ("-", "None") or texto.startswith("#") else texto


def ler_demandas(ws):
    nomes = [str(c.value or "").strip() for c in ws[1]]
    faltam = [c for c in COLUNAS.values() if c not in nomes]
    if faltam:
        raise ValueError(f"A aba Demandas mudou: não achei {', '.join(faltam)}. A cópia anterior foi mantida.")
    linhas = []
    for r in ws.iter_rows(min_row=2, max_row=200, values_only=True):
        linha = {chave: _valor(r[nomes.index(nome)]) for chave, nome in COLUNAS.items()}
        if linha["pn"] or linha["emergencia"]:
            linhas.append(linha)
    return linhas


def ler_demanda_anual(ws):
    """[{"nome", "previstas", "atendidas", "obs"}], sem a linha de total."""
    saida = []
    for nome, previstas, atendidas, _, obs in ws.iter_rows(min_row=2, max_row=20, max_col=5, values_only=True):
        if nome and str(nome).strip().lower() != "total":
            saida.append({"nome": str(nome).strip(), "previstas": int(previstas or 0), "atendidas": int(atendidas or 0), "obs": _valor(obs)})
    return saida


def main(arquivo, alterada):
    wb = openpyxl.load_workbook(arquivo, data_only=True)
    copia = {"copiada_em": horario.hoje_br().isoformat(), "alterada_em": date.fromisoformat(alterada).isoformat(),
             "demandas": ler_demandas(wb["Demandas"]), "demanda_anual": ler_demanda_anual(wb["Demanda anual"])}
    DESTINO.write_text(json.dumps(copia, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(copia['demandas'])} linhas -> {DESTINO}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
