"""Cruzamento da Disponibilidade Diária com a planilha de emergências inteira
(todos os provedores). Só cálculo, sem Streamlit — usado pela página
"O que não bate". Pedido do Wallace em 2026-12-31. Ver
00_Instrucoes/disponibilidade_diaria.md, seção "O que não bate".
"""

import re
from collections import Counter
from datetime import date, datetime, timedelta

import pandas as pd

VOANDO = {"DI", "DO"}
# Aeronaves em montagem ou paradas de longo prazo: concentram a maior parte
# das emergências abertas e escondem o que trava o resto da frota.
MONTAGEM = {"2726", "2728", "2730", "2734"}
COLUNAS_RESUMO = {"DI": "di", "DO": "do_", "II": "ii", "IN": "in_", "ITR": "itr", "IT": "it",
                  "IS": "is_", "IP": "ip", "AD": "ad"}
TITULOS = {
    "dpe-vencida": "DPE vencida", "dpe-hoje": "DPE hoje", "peca-depois": "Peça chega depois da DPE",
    "peca-sem-data": "DPE com peça sem data", "contagem": "Quantidade de AIFP/IPLR diferente",
    "voando-com-aifp": "Disponível com AIFP aberta", "sem-dpe": "Sem data de DPE",
    "dpe-adiada": "DPE adiada", "semana": "Previsão da semana", "resumo": "Resumo da diária",
    "diaria-velha": "Diária do dia", "baixa-siloms": "Baixa na planilha, aberta no SILOMS",
}
GRAVES = {"dpe-vencida", "dpe-hoje", "peca-depois", "peca-sem-data", "contagem", "voando-com-aifp", "diaria-velha"}


def _texto(v):
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else " ".join(str(v).split())


def _matricula(v):
    return re.sub(r"\.0$", "", _texto(v))


def _data(v):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(_texto(v)[:10], formato).date()
        except ValueError:
            continue
    return None


def frota_por_dia(aeronaves):
    """{dia: {matrícula: situação do dia}} a partir da tabela Aeronaves."""
    dias = {}
    for r in aeronaves.to_dict("records"):
        dias.setdefault(_data(r["data_referencia"]), {})[_matricula(r["matricula"])] = {
            "unidade": _texto(r["unidade"]), "situacao": _texto(r["situacao"]), "ocorrencia": _texto(r["ocorrencia"]),
            "dpe": _data(r["dpe_data"]), "condicao": _texto(r["dpe_condicao"])}
    return dias


def ler_emergencias(tabela):
    """Linhas da aba "Prazos das emergências" (sem cabeçalho), de todos os provedores."""
    itens = []
    for r in tabela.itertuples(index=False):
        r = list(r) + [None] * (23 - len(r))
        if not _texto(r[0]) or not re.fullmatch(r"\d{6,}", _matricula(r[2])):
            continue
        dpe = _data(r[14])
        itens.append({"numero": _matricula(r[2]), "pn": _texto(r[3]), "item": _texto(r[4]), "situacao": _texto(r[7]), "aeronave": _matricula(r[6]),
                      "tipo": _texto(r[8]), "abertura": _data(r[9]), "informada": _data(r[10]), "prazo": _data(r[13]), "dpe": dpe,
                      "siloms_aberta": "conclu" not in _texto(r[7]).lower(), "baixa": _texto(r[15]),
                      "provedor": _texto(r[22]) or "Sem provedor", "coord": _texto(r[20]), "empresa": _texto(r[21])})
    return itens


def quantidade(ocorrencia):
    """[(7, "AIFP")] do texto da diária; vazio quando ela não traz número."""
    return [(int(n), tipo) for n, tipo in re.findall(r"(\d+)\s*(AIFP|IPLR)", _texto(ocorrencia).upper())]


def abertas(emergencias):
    return [e for e in emergencias if e["siloms_aberta"] and not e["baixa"]]


# Feriados nacionais de data fixa: não há relatório diário neles.
FERIADOS = {(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)}


def ultimo_dia_util(hoje):
    while hoje.weekday() > 4 or (hoje.month, hoje.day) in FERIADOS:
        hoje -= timedelta(days=1)
    return hoje


def adiamentos(dias, matricula, ate):
    """DPEs informadas na parada atual, da mais antiga para a mais nova, e o início da parada."""
    vistos, desde = [], None
    for d in sorted((x for x in dias if x <= ate), reverse=True):
        a = dias[d].get(matricula)
        if not a or a["situacao"] in VOANDO:
            break
        desde = d
        if a["dpe"] and (not vistos or vistos[-1] != a["dpe"]):
            vistos.append(a["dpe"])
    return vistos[::-1], desde


def _peca(e):
    return f"{e['item']} ({e['numero']}, {e['provedor']})"


def cruzar(dias, resumo, emergencias, hoje):
    """Lista de achados da diária mais recente, os mais graves primeiro."""
    ultimo = max(d for d in dias if d <= hoje)
    frota, achados = dias[ultimo], []

    def achado(regra, matricula, fato):
        achados.append({"regra": regra, "titulo": TITULOS[regra], "aeronave": matricula, "fato": fato,
                        "unidade": frota.get(matricula, {}).get("unidade", "")})

    if ultimo < ultimo_dia_util(hoje):
        achado("diaria-velha", "", f"A última diária é de {ultimo:%d/%m/%Y}; falta a de {ultimo_dia_util(hoje):%d/%m/%Y}.")
    conta = Counter(a["situacao"] for a in frota.values())
    for codigo, coluna in COLUNAS_RESUMO.items():
        valor = resumo.get(coluna)
        if valor is not None and not pd.isna(valor) and int(valor) != conta[codigo]:
            achado("resumo", "", f"O resumo diz {int(valor)} {codigo}, mas a lista tem {conta[codigo]}.")

    por_aviao, baixadas = {}, [e for e in emergencias if e["siloms_aberta"] and e["baixa"]]
    for e in abertas(emergencias):
        por_aviao.setdefault(e["aeronave"], []).append(e)
    for mat, a in sorted(frota.items()):
        travam = [e for e in por_aviao.get(mat, []) if e["tipo"] in ("AIFP", "IPLR")]
        if a["situacao"] in VOANDO:
            aifp = [e for e in travam if e["tipo"] == "AIFP"]
            if aifp:
                achado("voando-com-aifp", mat, f"{a['situacao']} na diária, com AIFP aberta: "
                       + "; ".join(map(_peca, aifp)) + ".")
            continue
        if a["situacao"] in ("IP", "AD"):
            continue
        dpe = a["dpe"]
        if dpe and dpe < hoje:
            achado("dpe-vencida", mat, f"A DPE era {dpe:%d/%m/%Y} e a aeronave segue {a['situacao']} na diária de {ultimo:%d/%m}.")
        elif dpe == hoje:
            achado("dpe-hoje", mat, f"A DPE é hoje, {dpe:%d/%m/%Y}, e a aeronave segue {a['situacao']}.")
        if mat in MONTAGEM:
            continue
        datas, desde = adiamentos(dias, mat, ultimo)
        if len(datas) >= 3:
            achado("dpe-adiada", mat, f"A DPE mudou {len(datas) - 1} vezes desde {desde:%d/%m/%Y}: "
                   + ("… → " if len(datas) > 6 else "") + " → ".join(f"{d:%d/%m}" for d in datas[-6:]) + ".")
        if not dpe:
            achado("sem-dpe", mat, f"{a['situacao']} desde {desde:%d/%m/%Y}, DPE: "
                   f"{(a['condicao'] or 'não informada').rstrip('.')}.")
        diz = quantidade(a["ocorrencia"])
        # A diária conta o que está aberto no SILOMS, mesmo o que já tem baixa na planilha.
        fechar = sum(e["aeronave"] == mat and e["tipo"] in ("AIFP", "IPLR") for e in baixadas)
        if diz and len(travam) + fechar != sum(n for n, _ in diz):
            achado("contagem", mat, f"A diária diz {' e '.join(f'{n} {t}' for n, t in diz)}; a planilha tem {len(travam) + fechar}: "
                   f"{len(travam)} em aberto e {fechar} já com baixa.")
        if dpe:
            tarde = [e for e in travam if e["dpe"] and e["dpe"] > dpe]
            sem = [e for e in travam if not e["dpe"]]
            if tarde:
                achado("peca-depois", mat, f"DPE {dpe:%d/%m/%Y}, mas a peça chega depois: "
                       + "; ".join(f"{_peca(e)}, {e['dpe']:%d/%m/%Y}" for e in tarde) + ".")
            if sem:
                achado("peca-sem-data", mat, f"DPE {dpe:%d/%m/%Y}, com peça sem data: " + "; ".join(map(_peca, sem[:4]))
                       + (f" e mais {len(sem) - 4}" if len(sem) > 4 else "") + ".")
    for mat in re.findall(r"\d{4}", _texto(resumo.get("previsao_semana_disponiveis_novas"))):
        dpe = frota.get(mat, {}).get("dpe")
        if dpe and dpe > ultimo + timedelta(days=7):
            achado("semana", mat, f"Está na previsão da semana, mas a DPE é {dpe:%d/%m/%Y}.")
    for mat in sorted({e["aeronave"] for e in baixadas}):
        n = sum(e["aeronave"] == mat for e in baixadas)
        achado("baixa-siloms", mat, f"{n} {'emergências com baixa na planilha seguem abertas' if n > 1 else 'emergência com baixa na planilha segue aberta'} no SILOMS.")
    ordem = list(TITULOS)
    achados.sort(key=lambda x: (x["regra"] not in GRAVES, ordem.index(x["regra"]), x["aeronave"]))
    return ultimo, achados
