"""Motores separados em "nos aviões" e "em oficina ou recolhidos", para a tela
Motores. O motor de cada avião sai da mesma conta da ficha do painel
(frota.motor_do_aviao), então as duas telas nunca divergem. Só cálculo.
Pedido do Wallace em 01/01/2027. Ver 00_Instrucoes/motores.md.
"""

import pandas as pd

from coordenadoria.data import cruzamento
from coordenadoria.data.cruzamento import _data, _matricula, _texto
from coordenadoria.data.frota import BASES, LONGAS, em_atencao, motor_do_aviao, motores_trocados, pendencias_por_aviao

# Ordem em que os grupos aparecem na tela.
CONDICOES = {"FORA": "Fora do avião, ainda aplicado na planilha", "OS": "Em ordem de serviço", "REPARA": "Para reparo",
             "RECOLH": "Recolhidos", "REMOV": "Removidos", "REQUIS": "Em requisição"}


def _num(v):
    return None if v is None or pd.isna(v) else float(v)


def separar(dados, registro, hoje):
    """{"avioes": [...], "sem_motor": [...], "fora": [...]} ou None sem diária ou sem planilha."""
    situacao, aeronaves = dados.get("motores_situacao"), dados.get("disp_aeronaves")
    if situacao is None or situacao.empty or aeronaves is None or aeronaves.empty:
        return None
    dias = cruzamento.frota_por_dia(aeronaves)
    passados = [d for d in dias if d and d <= hoje]
    if not passados:
        return None
    linhas = {_texto(r["sn"]): r for r in situacao.to_dict("records")}
    trocados, pendencias = motores_trocados(registro), pendencias_por_aviao(dados.get("rac_pendencias"))
    avioes, sem_motor, saiu = [], [], {}
    for mat, a in sorted(dias[max(passados)].items()):
        faltas = [_texto(p["nomenclatura"]) for p in pendencias.get(mat, [])]
        motor = motor_do_aviao(dados, mat, faltas, hoje, trocados.get(mat))
        base = {"mat": mat, "unidade": a["unidade"], "cidade": BASES.get(a["unidade"], ("", ""))[1], "sit": a["situacao"]}
        if motor["sn"] and not motor["falta"]:
            linha = linhas.get(motor["sn"], {})
            avioes.append(base | {"sn": motor["sn"], "saldo": motor["saldo"], "tso": motor["tso"], "pct": None if motor["trocado"] else _num(linha.get("pct_tbo_voada")),
                                  "evento": motor["evento"], "comentario": motor["comentario"], "trocado": motor["trocado"],
                                  "atencao": em_atencao(motor, a["ocorrencia"])})
            if motor["trocado"]:
                saiu[motor["trocado"]["antigo"]] = f"Saiu do {mat} na troca de motor; a planilha ainda mostra aplicado."
        else:
            if motor["sn"]:
                saiu[motor["sn"]] = f"A planilha ainda mostra no {mat}, mas a RAC diz que falta motor nele."
            sem_motor.append(base | {"longa": a["situacao"] in LONGAS or mat in cruzamento.MONTAGEM,
                                     "motivo": "falta motor, segundo a RAC" if motor["falta"] else "sem motor aplicado na planilha"})
    avioes.sort(key=lambda m: (m["saldo"] is None, m["saldo"] or 0))
    sem_motor.sort(key=lambda m: (m["longa"], m["mat"]))
    usados = {m["sn"] for m in avioes}
    fora = []
    for sn, r in linhas.items():
        if sn in usados or not sn:
            continue
        condicao, dia = _texto(r["condicao"]), _data(r["data_doc"])
        fora.append({"sn": sn, "om": _texto(r["om"]), "mat": _matricula(r["matricula"]), "tso": _num(r["parcial_tso"]), "pct": _num(r["pct_tbo_voada"]),
                     "condicao": "FORA" if sn in saiu or condicao == "APL" else condicao, "documento": _texto(r["numero_doc"]),
                     "desde": f"{dia:%d/%m/%Y}" if dia else "", "dias": (hoje - dia).days if dia else None,
                     "nota": saiu.get(sn, "Aplicado na planilha, mas sem avião correspondente na diária." if condicao == "APL" else "")})
    ordem = list(CONDICOES)
    fora.sort(key=lambda m: (ordem.index(m["condicao"]) if m["condicao"] in ordem else len(ordem), -(m["dias"] or 0), m["sn"]))
    return {"avioes": avioes, "sem_motor": sem_motor, "fora": fora}
