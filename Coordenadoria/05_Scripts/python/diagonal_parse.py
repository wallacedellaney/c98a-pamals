"""Leitura compartilhada das grades de "Diagonal de Manutenção" (projeção de
inspeções/indisponibilidade por aeronave ao longo do tempo) — ver
00_Instrucoes/diagonal_manutencao.md.

Cada operador desenha a grade de um jeito (semanal com "Semana N", semanal com
faixa de dias "1-11", mensal com 2 linhas por aeronave), mas o sinal comum é
sempre o mesmo: quando a linha "INSP. PROG." / "IMPACTO DIAG." (ou equivalente)
tem texto numa coluna de tempo, aquela aeronave fica indisponível naquele
período por causa do que está escrito ali (confirmado pelo Wallace). Este
módulo generaliza essa leitura em vez de codar um parser por operador.
"""

import calendar
import re
import warnings
from datetime import date
from pathlib import Path

import openpyxl

MESES = {
    "JANEIRO": 1, "FEVEREIRO": 2, "MARÇO": 3, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6,
    "JULHO": 7, "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12,
}
RE_FAB = re.compile(r"^FAB\s*(\d{3,4})$", re.IGNORECASE)
RE_BARE = re.compile(r"^(\d{3,4})$")
RE_ANO = re.compile(r"\b(20\d{2})\b")
RE_INFO = re.compile(r"INSP\.?\s*PROG|IMPACTO\s*DIAG", re.IGNORECASE)

# Textos de modelo/exemplo que aparecem em planilhas não preenchidas (ex.: CLA
# manda o arquivo praticamente em branco, só com "XX:XX"/"INSP-XXX" de
# exemplo) — não são eventos reais, não podem virar indisponibilidade.
RE_PLACEHOLDER = re.compile(r"^(INSP-[A-Z]{2,4}|XX:XX|X{2,})$", re.IGNORECASE)

# "IS" (Indisponível por Suprimento) e "sem motor" são status/condição da
# aeronave, não inspeção programada (confirmado pelo Wallace: "só inspeção
# mesmo") — mesmo aparecendo na linha "INSP. PROG." de algumas fontes, não
# entram como evento de manutenção programada.
RE_NAO_PROGRAMADO = re.compile(r"^(AERONAVE\s*)?(IS\s*(\([^)]*\))?|SEM\s*MOTOR)$", re.IGNORECASE)

# Movimentação ou situação anotada na mesma linha da inspeção (ex.: "RECEBIDO DA
# EEAR EM 09/04/26", "ANV ACIDENTADA", "RECOLHIDA"). Só sai quando não há nenhum
# código de inspeção junto.
RE_SITUACAO = re.compile(r"^(RECEBID|RECEBIMENTO|RECOLHID|AGUARDA|ANV\b|AERONAVE\b|PAMA|EEAR|EEXD|CLA$|[\d.,]+$)", re.IGNORECASE)
PRAZOS = " | prazos: "
RE_INSPECAO = re.compile(r"INSP|\bID ?\d|TBO|HSI|\bCOR|MOLA|\d ?F?H\b", re.IGNORECASE)


def eh_programado(texto):
    """True se o texto representa uma inspeção programada de verdade (não um
    status como "IS"/"sem motor"). Para textos combinados de várias partes
    (BAMN junta com "; "), verifica cada parte."""
    partes = [p.strip() for p in texto.split(";") if p.strip()]
    partes_programadas = [p for p in partes if not RE_NAO_PROGRAMADO.match(p)
                          and not (RE_SITUACAO.match(p) and not RE_INSPECAO.search(p))]
    return "; ".join(partes_programadas) if partes_programadas else None


def matricula_de(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    m = RE_FAB.match(texto)
    if m:
        return m.group(1)
    m = RE_BARE.match(texto)
    if m:
        return m.group(1)
    return None


def _ler_xlsx(caminho, aba):
    warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")
    ws = openpyxl.load_workbook(caminho, data_only=True)[aba]
    largura = {(m.min_row, m.min_col): m.max_col - m.min_col + 1 for m in ws.merged_cells.ranges}
    return [{c.column: (c.value, largura.get((c.row, c.column), 1)) for c in linha if c.value not in (None, "")}
            for linha in ws.iter_rows(max_col=400)]  # a folha do BACO vai até a coluna XFD, vazia


def _ler_ods(caminho, aba):
    """Cada célula na sua coluna de verdade: as repetidas (numbercolumnsrepeated) e as
    cobertas por mesclagem também ocupam lugar. Até 01/01/2027 elas eram puladas e as
    inspeções de BANT, DACTA II e BAMN caíam em outro mês."""
    from odf.opendocument import load
    from odf.table import Table, TableRow
    from odf.teletype import extractText
    from odf.text import P

    tabela = next(t for t in load(str(caminho)).spreadsheet.getElementsByType(Table) if t.getAttribute("name").strip() == aba)
    linhas = []
    for linha in tabela.getElementsByType(TableRow):
        celulas, coluna = {}, 1
        for cel in linha.childNodes:
            if cel.qname[1] not in ("table-cell", "covered-table-cell"):
                continue
            repete = int(cel.getAttribute("numbercolumnsrepeated") or 1)
            texto = "\n".join(extractText(p) for p in cel.getElementsByType(P)).strip() if cel.qname[1] == "table-cell" else ""
            if texto:
                vao = int(cel.getAttribute("numbercolumnsspanned") or 1)
                for i in range(min(repete, 400)):
                    celulas[coluna + i] = (texto, vao)
            coluna += repete
        linhas.append(celulas)
    return linhas


def ler_matriz(caminho, aba):
    """Uma linha por dicionário: {coluna: (valor, quantas colunas a célula ocupa)}."""
    return (_ler_ods if Path(caminho).suffix.lower() == ".ods" else _ler_xlsx)(caminho, aba)


def limpar(texto):
    """Texto de uma linha só. O BANT escreve primeiro os prazos e, depois de "======", a
    inspeção; aqui a inspeção vem na frente."""
    partes = [re.sub(r"\s*\n\s*", ", ", re.sub(r"[ \t]+", " ", p).strip()) for p in re.split(r"\s*={3,}\s*", texto)]
    partes = [p for p in (re.sub(r"(, )+", ", ", p).strip(" ,/") for p in partes) if p]
    return partes[-1] + (PRAZOS + ", ".join(partes[:-1]) if len(partes) > 1 else "") if partes else ""


def _texto(celula):
    return str(celula[0]).strip() if celula else ""


def _meses_com_ano(linha, rotulos):
    """[(coluna, ano, mês)]. O ano começa no primeiro rótulo ("CONTROLE DE INSPEÇÕES
    2026") e vira quando o mês volta para trás: 2026 e 2027 ficam lado a lado na mesma
    linha. Até 01/01/2027 valia o último ano da linha, e o que era de 2026 saía em 2027."""
    meses = [(c, MESES[_texto(v).upper()]) for c, v in sorted(linha.items()) if _texto(v).upper() in MESES]
    if not meses or not rotulos:
        return []
    ano, saida = rotulos[0][1], []
    for i, (c, mes) in enumerate(meses):
        if i and mes <= meses[i - 1][1]:
            ano += 1
        saida.append((c, ano, mes))
    for coluna, rotulo in rotulos:
        antes = [a for c, a, _ in saida if c <= coluna]
        if antes and antes[-1] != rotulo:
            raise ValueError(f"o rótulo {rotulo} não bate com a sequência dos meses, que dá {antes[-1]}")
    return saida


def _periodos(meses, abaixo):
    """{coluna: (início, fim, confiança)}. Linha de baixo: "Semana 2" ou os dias ("12 - 18").
    Coluna sem rótulo (TOTAL, TSN) não é tempo."""
    dias = {}
    for c, celula in abaixo.items():
        t = _texto(celula)
        if m := re.fullmatch(r"SEMANA\s*(\d)", t, re.IGNORECASE):
            dias[c] = (int(m[1]), None, celula[1])
        elif m := re.fullmatch(r"(\d{1,2})\s*[-–]\s*(\d{1,2})", t):
            dias[c] = (int(m[1]), int(m[2]), celula[1])
    saida = {}
    for i, (ini, ano, mes) in enumerate(meses):
        fim_col = meses[i + 1][0] if i + 1 < len(meses) else ini + 12
        ultimo = calendar.monthrange(ano, mes)[1]
        do_mes = [(c, d) for c, d in sorted(dias.items()) if ini <= c < fim_col]
        if not dias:
            saida |= {c: (date(ano, mes, 1), date(ano, mes, ultimo), "mensal") for c in range(ini, fim_col)}
        semanas = max((d[0] for _, d in do_mes if d[1] is None), default=0)
        anterior = 0
        for c, (a, b, vao) in do_mes:
            if b is None:  # Semana N: de sete em sete dias; a última vai até o fim do mês.
                if a <= anterior:
                    break  # a contagem recomeçou: é outro mês, sem nome no cabeçalho
                anterior = a
                a, b = (a - 1) * 7 + 1, a * 7 if a < semanas else ultimo
            saida |= {x: (date(ano, mes, a), date(ano, mes, min(b, ultimo)), "exata") for x in range(c, c + vao)}
    return saida


def eventos_da_grade(matriz):
    """Lê uma grade estilo BANT/DACTA II/BABR/BABE/BACO/CLA: cabeçalho com os meses
    (uma vez no topo ou repetido por bloco), linha das semanas ou dos dias, e blocos por
    aeronave com as linhas "HORAS VOO", "INSP. PROG." e, em alguns, "IMPACTO DIAG.".
    A matrícula vale da linha em que aparece até o próximo bloco: nunca se olha para
    baixo, porque ali já é o avião seguinte.

    Devolve [(matrícula, início, fim, motivo, confiança)]."""
    rotulos, periodos, matricula, eventos = [], {}, None, []
    for i, linha in enumerate(matriz):
        anos = [(c, int(m[1])) for c, v in sorted(linha.items()) if isinstance(v[0], str) and (m := RE_ANO.search(v[0]))
                and not re.search(r"\d/\d|INSP\.|\bID", v[0])]
        if anos and not any(RE_INFO.search(_texto(v)) for v in linha.values()):
            rotulos = anos
        meses = _meses_com_ano(linha, rotulos)
        if meses:
            periodos, matricula = _periodos(meses, matriz[i + 1] if i + 1 < len(matriz) else {}), None
            continue
        matricula = next((m for c in range(1, 6) if (m := matricula_de(_texto(linha.get(c))))), matricula)
        info = next((c for c, v in sorted(linha.items()) if isinstance(v[0], str) and RE_INFO.search(v[0])), None)
        if info is None or not matricula:
            continue
        for c, (valor, vao) in sorted(linha.items()):
            trecho = [periodos[x] for x in range(c, c + vao) if x in periodos]
            texto = str(valor).strip()
            if c <= info or not trecho or RE_PLACEHOLDER.match(texto):
                continue
            texto = eh_programado(texto)
            if texto:
                eventos.append((matricula, trecho[0][0], trecho[-1][1], limpar(texto), trecho[0][2]))
    return eventos


def ler_grade_generica(caminho, aba):
    return eventos_da_grade(ler_matriz(caminho, aba))


def juntar_seguidos(eventos):
    """A mesma inspeção (mesmas horas ou mesmo texto) em semanas seguidas é uma parada só,
    com o texto mais completo. Quem informa só o
    mês fica como está: repetir o texto no mês seguinte não diz que a parada é contínua."""
    def qual(e):
        inspecao = e[3].split(PRAZOS)[0]
        horas = re.search(r"\d{3,5} ?FH", inspecao)
        return e[0], horas[0] if horas else re.sub(r"\W+|^ID", "", inspecao), e[4]
    prontos = []
    for e in sorted(eventos, key=lambda e: (*qual(e), e[1])):
        ultimo = prontos[-1] if prontos else None
        if ultimo and e[4] == "exata" and qual(e) == qual(ultimo) and (e[1] - ultimo[2]).days <= 1:
            prontos[-1] = (ultimo[0], ultimo[1], max(ultimo[2], e[2]), max(ultimo[3], e[3], key=len), ultimo[4])
        else:
            prontos.append(e)
    return prontos
