"""Dados da tela Disponibilidade Diária: um relatório, o que mudou desde o
anterior e os aviões por unidade. Só cálculo. Ver 00_Instrucoes/disponibilidade_diaria.md.
"""

import re

import pandas as pd

from coordenadoria.data.cruzamento import MONTAGEM, VOANDO, _texto, frota_por_dia
from coordenadoria.data.frota import BASES, LONGAS

ORDEM = ["DI", "DO", "II", "IN", "ITR", "IT", "IS", "IP", "AD"]


def _num(v):
    v = pd.to_numeric(v, errors="coerce")
    return None if pd.isna(v) else float(v)


def _br(d):
    return f"{d:%d/%m/%Y}" if d else ""


def _mudancas(atual, anterior):
    """Uma linha por avião que mudou de situação, entrou, saiu ou trocou a DPE."""
    itens = []
    for mat in sorted(set(atual) | set(anterior)):
        a, b = anterior.get(mat), atual.get(mat)
        antes, depois = (a or {}).get("situacao", ""), (b or {}).get("situacao", "")
        if not a or not b:
            tipo = "entrou no relatório" if b else "saiu do relatório"
        elif antes != depois:
            tipo = ("voltou a ficar disponível" if depois in VOANDO and antes not in VOANDO
                    else "parou" if antes in VOANDO and depois not in VOANDO else "mudou de situação")
        elif depois not in VOANDO and a["dpe"] != b["dpe"]:
            tipo = (f"DPE passou de {a['dpe']:%d/%m} para {b['dpe']:%d/%m}" if a["dpe"] and b["dpe"]
                    else f"ganhou DPE, {b['dpe']:%d/%m}" if b["dpe"] else f"perdeu a DPE, que era {a['dpe']:%d/%m}")
        else:
            continue
        itens.append({"mat": mat, "antes": antes, "depois": depois, "tipo": tipo})
    peso = {"voltou a ficar disponível": 0, "parou": 1, "mudou de situação": 2, "entrou no relatório": 3, "saiu do relatório": 4}
    return sorted(itens, key=lambda i: (peso.get(i["tipo"], 5), i["mat"]))


def montar_dia(relatorios, aeronaves, dia, anterior, hoje):
    """Dicionário pronto para virar JSON. Os dias até a DPE contam de hoje no
    último relatório e da data do relatório nos antigos."""
    dias = frota_por_dia(aeronaves[aeronaves["data_referencia"].dt.date.isin([dia, anterior])])
    frota = dias.get(dia, {})
    ultimo = dia == relatorios["data_referencia"].dt.date.max()
    base = hoje if ultimo else dia
    rel = relatorios[relatorios["data_referencia"].dt.date == dia].iloc[-1]
    antes = relatorios[relatorios["data_referencia"].dt.date == anterior].iloc[-1] if anterior else None
    unidades = {}
    for mat, a in frota.items():
        voando, dpe = a["situacao"] in VOANDO, a["dpe"]
        unidades.setdefault(a["unidade"], []).append({
            "mat": mat, "sit": a["situacao"], "voando": voando, "longa": a["situacao"] in LONGAS or mat in MONTAGEM,
            "ocorrencia": a["ocorrencia"], "condicao": "" if dpe else a["condicao"], "dpe": _br(dpe) if dpe and not voando else "",
            "dpeDias": (dpe - base).days if dpe and not voando else None, "dpeVencida": bool(dpe and not voando and dpe < base)})
    ordem = list(BASES)
    resumo = {chave: _num(rel.get(coluna)) for chave, coluna in {
        "disponiveis": "disponiveis_hoje", "montadas": "montadas_hoje", "fimD": "previsao_fim_dia_disponiveis", "fimM": "previsao_fim_dia_montadas",
        "semanaD": "previsao_semana_disponiveis_qtd", "semanaM": "previsao_semana_montadas_qtd", "motores": "motores_disponiveis",
        "esforco": "esforco_percentual"}.items()}
    return {
        "data": _br(dia), "ultimo": ultimo, "ordem": ORDEM,
        "resumo": resumo | {
            "horas": _texto(rel.get("esforco_anual_realizado")), "horasPrevistas": _texto(rel.get("esforco_anual_previsto")),
            "entramD": re.findall(r"\d{4}", _texto(rel.get("previsao_semana_disponiveis_novas"))),
            "entramM": re.findall(r"\d{4}", _texto(rel.get("previsao_semana_montadas_novas")))},
        "anterior": {"data": _br(anterior), "disponiveis": _num(antes["disponiveis_hoje"]), "montadas": _num(antes["montadas_hoje"])} if anterior else None,
        "mudancas": _mudancas(frota, dias.get(anterior, {})) if anterior else [],
        "unidades": [{"unidade": u, "sigla": BASES.get(u, ("", ""))[0], "cidade": BASES.get(u, ("", ""))[1],
                      "avioes": sorted(unidades[u], key=lambda a: (a["longa"], a["mat"]))}
                     for u in sorted(unidades, key=lambda u: (ordem.index(u) if u in ordem else len(ordem), u))]}
