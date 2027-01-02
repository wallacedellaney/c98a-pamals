"""Compila a "Diagonal de Manutenção" (projeção de inspeções/indisponibilidade
por aeronave ao longo do tempo) de cada operador num único arquivo tratado.
Ver 00_Instrucoes/diagonal_manutencao.md.

Granularidade: "Semana N" ou faixa de dias ("12 - 18") no cabeçalho viram datas
("exata"). BAMN é mensal por natureza (4 colunas por mês, sem rótulo de semana). PAMA-LS continua vindo por texto simplificado — seus registros são
marcados com confianca="aproximada". O BACG passou a usar a planilha íntegra
recebida em julho/2026.
"""

import calendar
import re
from datetime import date

import pandas as pd

from common import BASES_ORIGINAIS, DADOS_TRATADOS, registrar_log
from diagonal_parse import RE_PLACEHOLDER, eh_programado, juntar_seguidos, ler_grade_generica, ler_matriz, limpar

DIAGONAL_DIR = BASES_ORIGINAIS / "Diagonal_Manutencao"

REGISTRO_GRADE = [
    # Fonte de agosto atualizada 2x no Drive — a versão de 18/08 (.ods) tem
    # mais linhas que a de 06/08 (.xlsx) já baixada pra Vencimentos-
    # Operadores; "sempre pegar o mês mais recente" (vencimentos.md) — usamos
    # a mais nova aqui, já que `ler_grade_generica` já lê .ods nativamente
    # (mesmo leitor da DACTA II).
    {"operador": "BANT", "arquivo": DIAGONAL_DIR / "BANT" / "DIAGONAL_C-98_e_Controle_de_Itens_AGO2026.ods", "aba": "DIAGONAL C-98"},
    {"operador": "DACTA II", "arquivo": DIAGONAL_DIR / "DACTA_II" / "Diagonal_de_Inspecao_CINDACTA-II_OUT2026.ods", "aba": "DIAGONAL 2026"},
    {"operador": "BABR", "arquivo": DIAGONAL_DIR / "BABR" / "Diagonal_do_C98_6ETA_GLOG-BR_OUTUBRO2026.xlsx", "aba": "DIAGONAL 2026"},
    {"operador": "BABE", "arquivo": DIAGONAL_DIR / "BABE" / "Controle_Diagonal_BABE_OUT2026.xlsx", "aba": "DIAGONAL 2026"},
    {"operador": "BACO", "arquivo": DIAGONAL_DIR / "BACO" / "Controle_Diagonal_OUT_2026.xlsx", "aba": "DIAGONAL 2026 e 2027"},
    {"operador": "BACG", "arquivo": DIAGONAL_DIR / "BACG" / "Controle_Diagonal_OUTUBRO2026.xlsx", "aba": "DIAGONAL 2026"},
    {"operador": "CLA", "arquivo": DIAGONAL_DIR / "CLA" / "Controle_de_Diagonal_CLA_OUT_2026.xlsx", "aba": "OUT"},
    # A partir de agosto/2026 a PAMA-LS passou a mandar a Diagonal de verdade
    # (antes só tínhamos EVENTOS_APROXIMADOS, reconstruídos de texto — o
    # binário original não transferia íntegro do Drive). Mesmo layout de
    # grade dos outros operadores (bloco de 2 linhas por aeronave, mês no
    # cabeçalho) — lida pelo mesmo `ler_grade_generica`.
    {"operador": "PAMA-LS", "arquivo": DIAGONAL_DIR / "PAMA-LS" / "Diagonal_2704_AGOSTO_2026.xlsx", "aba": "PROJEÇÃO DE VENCIMENTOS INSPEÇÕ"},
]

BAMN_ARQUIVO = DIAGONAL_DIR / "BAMN" / "Diagonal_de_Manutencao_C98_OUTUBRO_2026.ods"

# PAMA-LS: o binário original não transferiu íntegro. Dados reconstruídos a
# partir de texto simplificado — a atribuição exata mês-a-mês é aproximada,
# não uma leitura direta de coluna. Marcados com confianca="aproximada".
EVENTOS_APROXIMADOS = [
    {"operador": "PAMA-LS", "aeronave": "2704", "ano_mes": "2021-06", "motivo": "ID5-15-03 ID5-15-06 ID5-15-08 ID5-15-20 TR DE MOTOR 2706 INSP 1 COR"},
    {"operador": "PAMA-LS", "aeronave": "2704", "ano_mes": "2021-10", "motivo": "ID5-15-0A ID5-15-01 ID5-15-02 ID5-15-07 ID5-15-09 ID5-15-11 ID5-15-21 IM1800 (1800)"},
    {"operador": "PAMA-LS", "aeronave": "2704", "ano_mes": "2024-04", "motivo": "ID5-15-06 ID5-15-15 BM100 (1900)"},
    {"operador": "PAMA-LS", "aeronave": "2704", "ano_mes": "2024-08", "motivo": "ID5-15-0A ID5-15-12 ID5-15-MG IM2000 (2000) INSP 2 MOLAS TPP LPS3"},
]


MESES = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]


def _mes_inteiro(ano, mes):
    return date(ano, mes, 1), date(ano, mes, calendar.monthrange(ano, mes)[1])


def eventos_bamn(matriz):
    """Grade mensal da aba DIAGONAL: cabeçalho "JAN – 25" cobrindo quatro colunas e uma
    linha por aeronave. Textos diferentes do mesmo mês viram um evento só."""
    meses = {}
    for c, (valor, vao) in matriz[0].items():
        m = re.match(r"([A-ZÇ]{3})[A-ZÇ]*\s*[–-]\s*(\d{2})$", str(valor).strip().upper())
        if m and m[1] in MESES:
            meses |= {x: (2000 + int(m[2]), MESES.index(m[1]) + 1) for x in range(c, c + vao)}
    eventos = []
    for linha in matriz[1:]:
        matricula = str(linha.get(1, ("",))[0]).strip()
        if not matricula.isdigit():
            continue
        do_mes = {}
        for c, (valor, vao) in sorted(linha.items()):
            texto = str(valor).strip()
            if c not in meses or re.match(r"^-?\d{1,3}:\d{2}$", texto) or RE_PLACEHOLDER.match(texto):
                continue
            texto = limpar(eh_programado(texto) or "")
            for mes in sorted({meses[x] for x in range(c, c + vao) if x in meses}) if texto else ():
                do_mes.setdefault(mes, {})[texto] = None
        eventos += [(matricula, *_mes_inteiro(*mes), "; ".join(textos), "mensal") for mes, textos in sorted(do_mes.items())]
    return eventos


def fontes():
    """Mês do arquivo em uso de cada operador, tirado do nome do arquivo —
    o painel por base mostra ao lado da diagonal para ficar claro quando ela está velha."""
    linhas = []
    for operador, arquivo in [(r["operador"], r["arquivo"]) for r in REGISTRO_GRADE] + [("BAMN", BAMN_ARQUIVO)]:
        m = re.search(r"(?<![A-Z])(" + "|".join(MESES) + r")[A-Z]*_?(20\d{2})", arquivo.stem.upper())
        linhas.append({"operador": operador, "arquivo": arquivo.name,
                       "mes": f"{m[2]}-{MESES.index(m[1]) + 1:02d}" if m else None})
    return pd.DataFrame(linhas)


def extrair():
    inconsistencias, linhas = [], []
    leituras = [(r["operador"], r["arquivo"], lambda r=r: juntar_seguidos(ler_grade_generica(r["arquivo"], r["aba"]))) for r in REGISTRO_GRADE]
    leituras.append(("BAMN", BAMN_ARQUIVO, lambda: eventos_bamn(ler_matriz(BAMN_ARQUIVO, "DIAGONAL"))))
    for operador, arquivo, ler in leituras:
        if not arquivo.exists():
            inconsistencias.append(f"{operador}: arquivo não encontrado em {arquivo}.")
            continue
        try:
            eventos = ler()
        except Exception as e:
            inconsistencias.append(f"{operador}: falha ao ler a grade ({e}).")
            continue
        if not eventos:
            inconsistencias.append(f"{operador}: nenhum evento de diagonal encontrado (planilha pode estar sem preenchimento).")
        linhas += [{"operador": operador, "aeronave": m, "periodo_inicio": ini, "periodo_fim": fim, "motivo": motivo, "confianca": confianca}
                   for m, ini, fim, motivo, confianca in eventos]

    for evento in EVENTOS_APROXIMADOS:
        inicio, fim = _mes_inteiro(*map(int, evento["ano_mes"].split("-")))
        linhas.append({"operador": evento["operador"], "aeronave": evento["aeronave"], "periodo_inicio": inicio,
                       "periodo_fim": fim, "motivo": evento["motivo"], "confianca": "aproximada"})

    df = pd.DataFrame(linhas)
    if not df.empty:
        # Algumas grades repetem o mesmo texto em células mescladas/espelhadas.
        # Isso não representa dois eventos: no Gantt produziria barras e
        # contagens duplicadas. Só removemos cópias integralmente idênticas.
        df = (
            df.drop_duplicates(
                subset=["operador", "aeronave", "periodo_inicio", "periodo_fim", "motivo", "confianca"]
            )
            .sort_values(["periodo_inicio", "operador", "aeronave", "motivo"])
            .reset_index(drop=True)
        )
    return df, inconsistencias


def main():
    DADOS_TRATADOS.mkdir(parents=True, exist_ok=True)
    df, inconsistencias = extrair()
    falhas = [i for i in inconsistencias if "falha ao ler" in i or "arquivo não encontrado" in i]
    if falhas:
        # Gravar assim apagaria a diagonal dessas bases (aconteceu em teste em
        # 01/01/2027: sem a odfpy, 378 eventos viraram 116). Fica a base anterior.
        raise SystemExit("A diagonal não foi alterada, porque faltou ler: " + " ".join(falhas))

    destino = DADOS_TRATADOS / "base_diagonal_manutencao.xlsx"
    with pd.ExcelWriter(destino) as escritor:
        df.to_excel(escritor, index=False, sheet_name="Diagonal")
        fontes().to_excel(escritor, index=False, sheet_name="Fontes")

    registrar_log(
        nome_execucao="extrair_diagonal_manutencao",
        arquivos_lidos=[str(r["arquivo"]) for r in REGISTRO_GRADE] + [str(BAMN_ARQUIVO)],
        arquivos_gerados=[str(destino)],
        inconsistencias=inconsistencias,
    )

    print(f"{len(df)} eventos de {df['operador'].nunique() if not df.empty else 0} operador(es) -> {destino}")
    if inconsistencias:
        print(f"{len(inconsistencias)} inconsistência(s) encontrada(s), ver log em 06_Logs/.")


if __name__ == "__main__":
    main()
