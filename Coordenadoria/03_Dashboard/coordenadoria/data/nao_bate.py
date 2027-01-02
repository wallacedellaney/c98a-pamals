"""O que não bate, por avião: o que está diferente entre as fontes, onde acertar e quem.
As regras ficam em cruzamento.py (diária × emergências) e faltas.py (RAC); aqui só se
junta por avião. Só cálculo. Ver 00_Instrucoes/disponibilidade_diaria.md."""

import re
from collections import Counter

import pandas as pd

from coordenadoria.data import cruzamento, faltas
from coordenadoria.data.cruzamento import GRAVES, MONTAGEM, VOANDO, _data
from coordenadoria.data.frota import BASES, LONGAS, _br, em_ordem, ultima_diaria

# Regra: (quem acerta, o que fazer). "base" vira o nome da unidade; "peça", quem entrega.
ACERTO = {
    "dpe-vencida": ("base", "informar a nova DPE na diária"), "dpe-hoje": ("base", "confirmar se o avião saiu ou informar a nova DPE"),
    "sem-dpe": ("base", "informar a DPE na diária"), "dpe-adiada": ("", "só acompanhar"),
    "contagem": ("base", "conferir quantas AIFP e IPLR estão abertas no SILOMS"),
    "voando-com-aifp": ("base", "fechar a AIFP no SILOMS ou rever a situação do avião"),
    "peca-depois": ("base", "rever a DPE ou apressar a peça"), "peca-sem-data": ("peça", "informar quando a peça chega"),
    "semana": ("Diária", "corrigir a previsão da semana"), "resumo": ("Diária", "corrigir o resumo"), "diaria-velha": ("Diária", "trazer o relatório que falta"),
    "baixa": ("SILOMS e RAC", "dar baixa também lá"), "diagonal": ("base", "confirmar se a inspeção começou ou mudar a data na diagonal"),
}


def _juntar_baixas(baixadas, na_rac):
    """Um item só para as peças que já têm baixa na planilha: a mesma peça aparecia em até três avisos."""
    n, rac = len(baixadas), sum(e["numero"] in na_rac for e in baixadas)
    siloms = sum(e["siloms_aberta"] for e in baixadas)
    if n == 1:
        fato = "1 peça com baixa na planilha de emergências " + " e ".join(
            x for x in ("segue aberta no SILOMS" if siloms else "", "continua na RAC" if rac else "") if x)
    else:
        fato = f"{n} peças com baixa na planilha de emergências: " + " e ".join(
            x for x in (f"{siloms} ainda no SILOMS" if siloms else "", f"{rac} ainda na RAC" if rac else "") if x)
    lista = [{"item": e["item"], "numero": e["numero"], "quando": _br(d) if (d := _data(e["baixa"])) else e["baixa"],
              "onde": " e ".join(x for x in ("SILOMS" if e["siloms_aberta"] else "", "RAC" if e["numero"] in na_rac else "") if x)}
             for e in sorted(baixadas, key=lambda e: e["numero"])]
    return {"regra": "baixa", "titulo": "Já tem baixa na planilha", "grave": False, "lista": lista,
            "fato": fato + "."}


def _quem(regra, unidade, a, travam):
    """A DPE que só espera a peça ("05 dias após chegada do item") é de quem entrega a peça."""
    quem, acao = ACERTO[regra]
    espera = regra == "sem-dpe" and re.search("CHEGADA", a["condicao"], re.IGNORECASE)
    if quem == "peça" or (espera and travam):
        return sorted({e["provedor"] for e in travam if not e["dpe"]}) or [unidade], ACERTO["peca-sem-data"][1]
    return ([unidade] if quem == "base" else [quem] if quem else []), acao


def montar(dados, tabela, hoje, diagonal=None):
    """Dicionário pronto para virar JSON, ou None sem nenhuma diária. "diagonal" é o
    painel de data/diagonal.py, para as inspeções que já deveriam ter começado."""
    diaria = ultima_diaria(dados.get("disp_aeronaves"), hoje)
    if diaria is None:
        return None
    dias, ultimo = diaria
    frota, relatorios = dias[ultimo], dados["disp_relatorios"]
    do_dia = relatorios[pd.to_datetime(relatorios["data_referencia"]).dt.date == ultimo]
    emergencias = cruzamento.ler_emergencias(tabela)
    _, achados = cruzamento.cruzar(dias, do_dia.iloc[-1].to_dict() if len(do_dia) else {}, emergencias, hoje)
    siloms = faltas.ler_siloms((dados.get("montagem") or {}).get("siloms"))
    na_rac = faltas.baixadas_na_rac(dados.get("rac_pendencias"), emergencias, siloms, hoje)
    travam, gerais, por_aviao = {}, [], {m: [] for m in frota}
    for e in cruzamento.abertas(emergencias):
        if e["tipo"] in ("AIFP", "IPLR"):
            travam.setdefault(e["aeronave"], []).append(e)
    for x in achados:
        mat = x["aeronave"]
        if x["regra"] == "baixa-siloms":
            continue
        quem, acao = _quem(x["regra"], x["unidade"], frota.get(mat, {"condicao": ""}), travam.get(mat, []))
        item = {"regra": x["regra"], "titulo": x["titulo"], "fato": x["fato"], "grave": x["regra"] in GRAVES, "lista": [], "quem": quem, "acao": acao}
        (por_aviao[mat] if mat in frota else gerais).append(item)
    for x in (diagonal or {}).get("atrasadas", []):
        if x["confirmada"] and x["mat"] in frota:
            quem, acao = _quem("diagonal", frota[x["mat"]]["unidade"], {"condicao": ""}, [])
            por_aviao[x["mat"]].append({"regra": "diagonal", "titulo": "Era para estar em inspeção", "grave": False, "lista": [], "quem": quem, "acao": acao,
                                        "fato": f"A diagonal marca {x['titulo'].lower()} de {x['quando']}, e a diária mostra o avião voando."})
    for mat in frota:
        baixadas = [e for e in emergencias if e["aeronave"] == mat and e["baixa"] and (e["siloms_aberta"] or e["numero"] in na_rac)]
        if baixadas:
            por_aviao[mat].append(_juntar_baixas(baixadas, na_rac) | {"quem": ["SILOMS e RAC"], "acao": ACERTO["baixa"][1]})
    for itens in por_aviao.values():
        itens.sort(key=lambda i: (not i["grave"], not i["quem"]))  # o que só se acompanha vai por último
    bases = {}
    for mat, a in frota.items():
        dpe = a["dpe"] if a["situacao"] not in VOANDO else None
        bases.setdefault(a["unidade"], []).append({
            "mat": mat, "sit": a["situacao"], "voando": a["situacao"] in VOANDO, "longa": a["situacao"] in LONGAS or mat in MONTAGEM,
            "dpe": _br(dpe) if dpe else "", "dpeDias": (dpe - hoje).days if dpe else None, "dpeVencida": bool(dpe and dpe < hoje),
            "itens": por_aviao[mat], "naoFecha": any(i["grave"] for i in por_aviao[mat]) and not (a["situacao"] in LONGAS or mat in MONTAGEM)})
    conta = Counter(q for itens in [gerais, *por_aviao.values()] for i in itens for q in i["quem"] or ["Só acompanhar"])
    return {"diaria": _br(ultimo), "gerais": gerais, "quem": sorted(conta.items(), key=lambda q: (q[0] == "Só acompanhar", -q[1], q[0])),
            "bases": [{"unidade": u, "sigla": BASES.get(u, ("", ""))[0], "cidade": BASES.get(u, ("", ""))[1], "avioes": av} for u, av in em_ordem(bases)]}
