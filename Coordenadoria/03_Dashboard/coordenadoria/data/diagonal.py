"""Diagonal de Manutenção: a mesma linha do tempo do Dashboard, um ano à frente.
Só cálculo. Ver 00_Instrucoes/diagonal_manutencao.md."""

from datetime import timedelta

from coordenadoria.data.cruzamento import _data
from coordenadoria.data.frota import (
    BASES, _br, _num, _texto, _vazia, em_ordem, linha_do_tempo, meses_da_regua, motores_trocados, pendencias_por_aviao, ultima_diaria,
)

HORIZONTE = 365
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def _voo_mensal(meta):
    """{nº do motor: horas por mês que a planilha MOTORES C-98 usa para prever o TBO/HSI}."""
    return {} if _vazia(meta) else {_texto(r["serial"]): _num(r["voo_mensal"]) for r in meta.to_dict("records")}


def proximos_dias(avioes, hoje):
    """Aviões disponíveis no fim de cada um dos próximos sete dias. Hoje é o que a diária
    diz; depois, quem está parado volta no dia da DPE (sem data ou vencida, continua
    parado) e quem está voando sai na inspeção com semana marcada. Inspeção que já
    deveria ter começado e não aparece na diária não tira o avião da conta."""
    def parado(a, i):
        if a["parada"]:
            return a["parada"]["semData"] or i < a["dpeDias"]
        return i > 0 and any(e["ini"] <= i < e["fim"] for e in a["eventos"] if not e["mensal"] and e["desde"] >= 0)
    dias = []
    for i in range(7):
        d = hoje + timedelta(days=i)
        dias.append({"data": _br(d, False), "semana": DIAS_SEMANA[d.weekday()], "disponiveis": sum(not parado(a, i) for a in avioes),
                     "voltam": [a["mat"] for a in avioes if i and parado(a, i - 1) and not parado(a, i)],
                     "saem": [a["mat"] for a in avioes if i and not parado(a, i - 1) and parado(a, i)]})
    return dias


def atrasadas(avioes, hoje, ultimo):
    """Inspeção que já deveria ter começado, com o avião voando na última diária.
    "confirmada" só quando a diária é do começo previsto em diante."""
    return [{"mat": a["mat"], "quando": e["quando"], "titulo": e["titulo"], "confirmada": hoje + timedelta(days=e["desde"]) <= ultimo}
            for a in avioes if a["voando"] and not a["longa"] for e in a["eventos"] if e["desde"] < 0 and not e["mensal"]]


def montar_diagonal(dados, registro, hoje, fontes=None):
    """Dicionário pronto para virar JSON, ou None sem nenhuma diária."""
    diaria = ultima_diaria(dados.get("disp_aeronaves"), hoje)
    if diaria is None:
        return None
    dias, ultimo = diaria
    pendencias, trocados = pendencias_por_aviao(dados.get("rac_pendencias")), motores_trocados(registro)
    voo, diagonal, bases = _voo_mensal(dados.get("motores_diagonal_meta")), dados.get("diagonal"), {}
    # Até onde cada base lançou: depois disso a linha vazia não quer dizer avião livre.
    ate = {} if _vazia(diagonal) else {op: _data(g["periodo_fim"].max()) for op, g in diagonal.groupby("operador")}
    for mat, a in dias[ultimo].items():
        tempo = linha_do_tempo(dados, mat, a, hoje, pendencias.get(mat, []), trocados.get(mat), HORIZONTE)
        donos = tempo["diagonalDe"].split(" e ") if tempo["diagonalDe"] else [BASES.get(a["unidade"], ("",))[0]]
        fim = max((ate[d] for d in donos if d in ate), default=None)
        bases.setdefault(a["unidade"], []).append(tempo | {
            "vooMensal": voo.get(tempo["motor"]["sn"]), "ate": _br(fim) if fim else "",
            "ateDia": min(max((fim - hoje).days + 1, 0), HORIZONTE) if fim else 0})
    fontes, saida = fontes or {}, []
    for unidade, avioes in em_ordem(bases):
        sigla, cidade = BASES.get(unidade, ("", ""))
        saida.append({"unidade": unidade, "sigla": sigla, "cidade": cidade, "avioes": avioes, "voando": sum(a["voando"] for a in avioes),
                      "diagonalMes": fontes.get("diagonal", {}).get(sigla, ""), "ate": _br(ate[sigla]) if sigla in ate else ""})
    avioes = [a for b in saida for a in b["avioes"]]
    return {"hoje": _br(hoje), "diaria": _br(ultimo), "horizonte": HORIZONTE, "meses": meses_da_regua(hoje, HORIZONTE), "bases": saida,
            "proximos": proximos_dias(avioes, hoje),
            "atrasadas": atrasadas(avioes, hoje, ultimo),
            "motoresDe": fontes.get("datas", {}).get("motores", "")}


def tabela(painel):
    """Linhas da tabela: todas as inspeções de hoje em diante, na ordem em que chegam."""
    linhas = [{"Avião": a["mat"], "Unidade": b["unidade"], "Quando": e["quando"], "Data": "só o mês" if e["mensal"] else "semana marcada",
               "Inspeção": e["titulo"], "Texto da base": e["motivo"], "_ini": e["ini"]}
              for b in painel["bases"] for a in b["avioes"] for e in a["eventos"]]
    return [{k: v for k, v in x.items() if k != "_ini"} for x in sorted(linhas, key=lambda x: (x["_ini"], x["Avião"]))]
