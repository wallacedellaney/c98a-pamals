"""Painel da frota por base: junta, por avião, a diária, as emergências, a
diagonal, os motores e o RAC. Só cálculo, sem Streamlit. Nada é guardado: a
cada abertura o painel é refeito a partir das bases, então atualizar qualquer
uma delas já muda a tela. Ver 00_Instrucoes/painel_frota.md.

Regra de prioridade (Wallace, 01/01/2027): a diária manda. A diagonal só vale
para o que começa depois da DPE; o que começa antes já está dentro da parada.
"""

import re
from datetime import date, timedelta

import pandas as pd

from coordenadoria.data import cruzamento, enumeradas, faltas
from coordenadoria.data.historico import montar_historico
from coordenadoria.data.cruzamento import VOANDO, _data, _matricula, _texto

HORIZONTE = 90
# unidade na diária: (sigla da base na diagonal, cidade). A ordem é a da tela.
BASES = {
    "1º ETA": ("BABE", "Belém"), "2º ETA": ("BANT", "Natal"), "5º ETA": ("BACO", "Canoas"),
    "6º ETA": ("BABR", "Brasília"), "7º ETA": ("BAMN", "Manaus"), "CLA": ("CLA", "Alcântara"),
    "DACTA II": ("DACTA II", "Curitiba"), "PAMA-LS": ("PAMA-LS", "Lagoa Santa"),
}
LONGAS = {"IP", "AD"}
DIAS_MOTOR, HORAS_MOTOR = 90, 100


def _br(d, ano=True):
    return f"{d:%d/%m/%Y}" if ano else f"{d:%d/%m}"


def _vazia(tabela):
    return tabela is None or tabela.empty


def _num(v):
    return None if v is None or pd.isna(v) else float(v)


def ultima_nota(texto):
    """Última anotação assinada ("... Wallace 31/12/26.") da coluna da coordenadoria."""
    fins = [m.end() for m in enumeradas.RE_ASSINATURA.finditer(texto)]
    if fins and len(texto) - fins[-1] < 3:
        fins.pop()
    return texto[fins[-1]:].strip(" .;") + ("." if texto.rstrip().endswith(".") else "") if fins else texto


def _tratamentos(registro):
    por_chave = {}
    for item in sorted((registro or {}).get("itens", []), key=lambda i: i.get("data", "")):
        chave = _texto(item.get("emergencia")) or _texto(item.get("aeronave"))
        dia = _data(item.get("data"))
        por_chave[chave] = (_texto(item.get("texto")),
                            ", ".join(x for x in (_texto(item.get("origem")), _br(dia) if dia else "") if x))
    return por_chave


def _emergencia(e, tratamentos, obs_siloms, hoje, atualizacoes=None):
    situacao = faltas.situacao_completa(e["situacao"])
    obs = e.get("obs") or obs_siloms.get(e["numero"], "")
    if e["numero"] in tratamentos:
        texto, fonte = tratamentos[e["numero"]]
    elif e["coord"]:
        texto, fonte = ultima_nota(e["coord"]), "planilha"
    elif e["empresa"]:
        texto, fonte = e["empresa"], "VEE ONE" + (f", planilha de {e['empresaDe']}" if e.get("empresaDe") else "")
    elif "TCTR" in obs.upper():  # nota da coordenação; o resto das observações só diz quem pediu
        texto, fonte = obs, "SILOMS"
    elif situacao.startswith("Expedido"):
        texto, fonte = f"{situacao}, sem outra informação", "SILOMS"
    else:
        texto, fonte = "", ""
    baixa = _data(e["baixa"])
    return {"numero": e["numero"], "tipo": e["tipo"], "provedor": e["provedor"], "situacao": situacao,
            "abertura": _br(e["abertura"]) if e.get("abertura") else "", "informada": _br(e["informada"]) if e.get("informada") else "",
            # Dias em aberto; com baixa, não conta mais.
            "dias": (hoje - e["abertura"]).days if e.get("abertura") and not e["baixa"] else None, "baixa": _br(baixa) if baixa else e["baixa"],
            "prazo": _br(e["prazo"]) if e["prazo"] else "", "vencida": bool(e["prazo"] and e["prazo"] < hoje),
            "dpe": _br(e["dpe"]) if e["dpe"] else "", "dpeAntes": e.get("dpeAntes", ""), "tratamento": texto, "fonte": fonte,
            "obs": obs, "movimentos": enumeradas.movimentos(e, atualizacoes or {})}


def _diagonal_do_aviao(diagonal, mat, sigla, hoje):
    """Eventos de hoje em diante lançados pela base atual; se ela não lançou
    nada, os de outra base, com o nome dela."""
    if _vazia(diagonal):
        return [], ""
    meus = [r for r in diagonal.to_dict("records") if _matricula(r["aeronave"]) == mat and _data(r["periodo_fim"]) >= hoje]
    da_base = [r for r in meus if r["operador"] == sigla]
    if da_base:
        return da_base, ""
    return meus, " e ".join(sorted({r["operador"] for r in meus}))


def _eventos(linhas, hoje, parada_ate):
    """Junta os textos do mesmo período e descarta o que começa dentro da parada da diária."""
    juntos = {}
    for r in linhas:
        ini, fim = _data(r["periodo_inicio"]), _data(r["periodo_fim"])
        if (parada_ate and ini <= parada_ate) or (ini - hoje).days >= HORIZONTE:
            continue
        juntos.setdefault((ini, fim), {"motivos": [], "mensal": r["confianca"] != "exata"})["motivos"].append(_texto(r["motivo"]))
    return [{"ini": max((ini - hoje).days, 0), "fim": min((fim - hoje).days + 1, HORIZONTE), "mensal": x["mensal"],
             "motivo": " | ".join(dict.fromkeys(x["motivos"])), "quando": f"{_br(ini, False)} a {_br(fim, False)}"}
            for (ini, fim), x in sorted(juntos.items())]


def motores_trocados(registro):
    """{avião: troca de motor que a planilha MOTORES C-98 ainda não mostra}."""
    return {_texto(t.get("aeronave")): t for t in (registro or {}).get("motores_trocados", [])}


def pendencias_por_aviao(rac):
    return {} if _vazia(rac) else {_matricula(m): g.to_dict("records") for m, g in rac.groupby("matricula")}


def motor_do_aviao(dados, mat, faltas, hoje, trocado=None):
    meta, situacao, diagonal = (dados.get(k) for k in ("motores_diagonal_meta", "motores_situacao", "motores_diagonal"))
    motor = {"sn": "", "saldo": None, "tso": None, "evento": "", "eventoDia": None, "comentario": "", "trocado": None,
             "falta": any(re.match(r"ENGINE PT6", n) for n in faltas), "faltaHelice": any(n.startswith("PROPELLER ASS") for n in faltas)}
    if not _vazia(meta):
        for r in meta.to_dict("records"):
            if _matricula(r["anv"]) == mat:
                motor |= {"sn": _texto(r["serial"]), "saldo": _num(r["hr_disp"]), "tso": _num(r["tso"])}
                break
    if not motor["sn"] and not _vazia(situacao):
        for r in situacao.to_dict("records"):
            if _matricula(r["matricula"]) == mat and r["condicao"] == "APL":
                motor |= {"sn": _texto(r["sn"]), "tso": _num(r["parcial_tso"])}
                break
    if trocado and motor["sn"] == _texto(trocado.get("sn_antigo")):
        # A planilha de motores ainda não registrou a troca: horas e TBO/HSI dela são do motor que saiu.
        dia = _data(trocado.get("data"))
        motor |= {"sn": _texto(trocado.get("sn_novo")), "saldo": None, "tso": None, "trocado": {
            "antigo": _texto(trocado["sn_antigo"]), "texto": _texto(trocado.get("texto")),
            "fonte": ", ".join(x for x in (_texto(trocado.get("origem")), _br(dia) if dia else "") if x)}}
    elif motor["sn"] and not _vazia(diagonal):
        # Até dois meses atrás: TBO ou HSI previsto e ainda não retirado da planilha.
        corte = (hoje.replace(day=1) - timedelta(days=45)).replace(day=1)
        marcos = sorted((date(int(r["ano"]), int(r["mes"]), 1), _texto(r["evento"]).rstrip("*"), _texto(r["comentario"]))
                        for r in diagonal.to_dict("records")
                        if r["serial"] == motor["sn"] and _matricula(r["anv"]) == mat and _texto(r["evento"]).rstrip("*") in ("TBO", "HSI")
                        and date(int(r["ano"]), int(r["mes"]), 1) >= corte)
        if marcos:
            dia, evento, comentario = marcos[0]
            motor |= {"evento": f"{evento} em {dia:%m/%Y}", "eventoDia": (dia - hoje).days, "comentario": comentario}
        motor["marcos"] = [{"dia": max((d - hoje).days, 0), "texto": ev, "quando": f"{d:%m/%Y}"}
                           for d, ev, _ in marcos if (d - hoje).days < HORIZONTE]
    motor.setdefault("marcos", [])
    return motor


def _sem_diaria(dias, desde, ultimo):
    """Último intervalo de mais de uma semana sem relatório dentro da parada:
    o avião pode ter voado ali e a diária não mostra."""
    vistos = sorted(d for d in dias if d and desde <= d <= ultimo)
    for antes, depois in reversed(list(zip(vistos, vistos[1:]))):
        if (depois - antes).days > 7:
            return f"{_br(antes, False)} a {_br(depois, False)}"
    return ""


def em_atencao(motor, ocorrencia):
    return bool(motor["falta"] or re.search(r"\bHSI\b|SEM MOTOR", ocorrencia.upper())
                or (motor["eventoDia"] is not None and motor["eventoDia"] <= DIAS_MOTOR)
                or (motor["saldo"] is not None and motor["saldo"] <= HORAS_MOTOR))


def _semanas(avioes):
    """Quantos aviões da base sobram em cada semana. "max" tira só o que é certo
    (parada da diária e inspeção com semana marcada); "min" tira também a
    inspeção lançada só pelo mês, que pode cair em qualquer semana. "cego" conta
    os que parecem livres só porque a diagonal deles não tem nada lançado."""
    semanas = []
    for ini in range(0, HORIZONTE, 7):
        fim, certo, possivel, cego = min(ini + 7, HORIZONTE), 0, 0, 0
        metade = (fim - ini) / 2

        def cobre(p):
            return min(p["fim"], fim) - max(p["ini"], ini) > metade
        uteis = [a for a in avioes if not a["longa"]]
        for a in uteis:
            if (a["parada"] and cobre(a["parada"])) or any(cobre(e) for e in a["eventos"] if not e["mensal"]):
                certo += 1
            elif any(cobre(e) for e in a["eventos"] if e["mensal"]):
                possivel += 1
            elif a["semDiagonal"]:
                cego += 1
        semanas.append({"min": len(uteis) - certo - possivel, "max": len(uteis) - certo, "cego": cego})
    return semanas


def montar_painel(dados, tabela_emergencias, registro, hoje, fontes=None, grupos=None, atualizacoes=None):
    """Dicionário pronto para virar JSON, ou None sem nenhuma diária. "atualizacoes"
    é o histórico da VEE ONE (enumeradas.ler_atualizacoes)."""
    aeronaves = dados.get("disp_aeronaves")
    if _vazia(aeronaves):
        return None
    dias = cruzamento.frota_por_dia(aeronaves)
    passados = [d for d in dias if d and d <= hoje]
    if not passados:
        return None
    ultimo = max(passados)
    relatorios, resumo = dados.get("disp_relatorios"), {}
    if not _vazia(relatorios):
        do_dia = relatorios[pd.to_datetime(relatorios["data_referencia"]).dt.date == ultimo]
        resumo = do_dia.iloc[-1].to_dict() if len(do_dia) else {}
    emergencias = cruzamento.ler_emergencias(tabela_emergencias) if not _vazia(tabela_emergencias) else []
    emergencias = enumeradas.completar(emergencias, atualizacoes or {})
    _, achados = cruzamento.cruzar(dias, resumo, emergencias, hoje)
    abertas = cruzamento.abertas(emergencias)
    tratamentos = _tratamentos(registro)
    trocados = motores_trocados(registro)
    rac, diagonal = dados.get("rac_pendencias"), dados.get("diagonal")
    pendencias = pendencias_por_aviao(rac)

    siloms = faltas.ler_siloms((dados.get("montagem") or {}).get("siloms"))
    obs_siloms = {s["numero"]: s["obs"] for s in siloms if s["obs"]}
    por_numero = {e["numero"]: e for e in emergencias}

    prontas = {}

    def formatar(e):
        if e["numero"] not in prontas:
            prontas[e["numero"]] = _emergencia(e, tratamentos, obs_siloms, hoje, atualizacoes)
        return prontas[e["numero"]]
    historico = montar_historico(dias, emergencias, registro, grupos, hoje)
    bases = {}
    for mat, a in dias[ultimo].items():
        sigla = BASES.get(a["unidade"], (a["unidade"], ""))[0]
        voando, dpe = a["situacao"] in VOANDO, a["dpe"]
        vencida = bool(not voando and dpe and dpe < hoje)
        sem_data = not voando and (not dpe or vencida)
        parada = None if voando else {
            "ini": 0, "fim": HORIZONTE if sem_data else min((dpe - hoje).days + 1, HORIZONTE), "semData": sem_data}
        linhas, outra = _diagonal_do_aviao(diagonal, mat, sigla, hoje)
        faltam = pendencias.get(mat, [])
        confere = faltas.montar_faltas(mat, faltam, emergencias, por_numero, siloms, formatar, hoje)
        na_rac = None if _vazia(rac) else confere["falta"] + confere["baixadas"]
        motor = motor_do_aviao(dados, mat, [_texto(p["nomenclatura"]) for p in faltam], hoje, trocados.get(mat))
        meus = [formatar(e) for e in abertas if e["aeronave"] == mat]
        datas, desde = ([], None) if voando else cruzamento.adiamentos(dias, mat, ultimo)
        fatos = [x for x in achados if x["aeronave"] == mat]
        longa = a["situacao"] in LONGAS or mat in cruzamento.MONTAGEM
        bases.setdefault(a["unidade"], []).append({
            "mat": mat, "sit": a["situacao"], "voando": voando, "longa": longa, "ocorrencia": a["ocorrencia"],
            "dpe": _br(dpe) if dpe and not voando else "", "dpeDias": (dpe - hoje).days if dpe and not voando else None,
            "dpeVencida": vencida, "condicao": a["condicao"], "desde": _br(desde) if desde else "",
            "semDiaria": _sem_diaria(dias, desde, ultimo) if desde else "",
            "mudancas": [_br(d, False) for d in datas] if len(datas) > 1 else [],
            "parada": parada, "eventos": _eventos(linhas, hoje, None if voando else (date.max if sem_data else dpe)),
            "diagonalDe": outra, "semDiagonal": not linhas, "motor": motor,
            "motorAtencao": not longa and em_atencao(motor, a["ocorrencia"]),
            "naoFecha": not longa and any(x["regra"] in cruzamento.GRAVES for x in fatos),
            # A contagem já aparece na lista numerada.
            "fatos": [{"fato": x["fato"]} for x in fatos if x["regra"] not in ("dpe-adiada", "sem-dpe", "contagem")],
            "nEmergencias": len(meus), # Dias em aberto de cada emergência sem nada escrito, da mais antiga para a mais nova.
            "semRegistro": [] if longa else sorted((e["dias"] or 0 for e in meus if not e["tratamento"]), reverse=True),
            "tratamento": list(tratamentos[mat]) if mat in tratamentos else None,
            "historico": historico.get(mat, []),
            "lista": enumeradas.enumerar(mat, a["ocorrencia"], emergencias, na_rac, formatar, hoje, voando),
        })
    fontes = fontes or {}
    datas = fontes.get("datas", {})
    ordem = list(BASES)
    saida = []
    for unidade in sorted(bases, key=lambda u: (ordem.index(u) if u in ordem else len(ordem), u)):
        avioes = sorted(bases[unidade], key=lambda a: (a["longa"], a["mat"]))
        sigla, cidade = BASES.get(unidade, ("", ""))
        saida.append({"unidade": unidade, "sigla": sigla, "cidade": cidade, "avioes": avioes,
                      "diagonalMes": fontes.get("diagonal", {}).get(sigla, ""), "semanas": _semanas(avioes),
                      "voando": sum(a["voando"] for a in avioes), "emLinha": sum(not a["longa"] for a in avioes)})
    meses = []
    for i in range(HORIZONTE):
        d = hoje + timedelta(days=i)
        if d.day == 1 or i == 0:
            meses.append({"dia": i, "mes": d.month, "ano": d.year})
    return {"hoje": _br(hoje), "diaria": _br(ultimo), "horizonte": HORIZONTE, "meses": meses, "bases": saida,
            "resumo": {"disponiveis": _num(resumo.get("disponiveis_hoje")), "montadas": _num(resumo.get("montadas_hoje")),
                       "esforco": _num(resumo.get("esforco_percentual"))},
            "whatsapp": bool((grupos or {}).get("itens")), "motoresDe": datas.get("motores", ""), "racDe": datas.get("rac", ""),
            "fontes": [f"Diária de {_br(ultimo)}"] + [f"{nome} de {datas[chave]}" for chave, nome in (
                ("emergencias", "Emergências"), ("rac", "RAC"), ("motores", "Motores")) if chave in datas]}
