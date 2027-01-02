"""Situação de cada item de Vencimentos na data de hoje. Só cálculo.

O arquivo da base vale para o mês em que foi enviado. Nos itens por calendário,
a data continua correndo depois disso: um item com "2 meses" em outubro já
venceu em janeiro, mesmo que o arquivo não diga. Hora e pouso não correm
sozinhos, e a data deles é só previsão, então valem como vieram.
Ver 00_Instrucoes/vencimentos.md.
"""

import re

import pandas as pd

from coordenadoria.data import cruzamento
from coordenadoria.data.cruzamento import _matricula, _texto
from coordenadoria.data.frota import BASES, LONGAS, _br, em_ordem, motor_do_aviao, motores_trocados, pendencias_por_aviao, ultima_diaria

# Antecedência do aviso de "próximo", definida pelo Wallace: 100 h, 50 pousos, 3 meses.
LIMITE_ALERTA = {"Hora": 100, "Pouso": 50, "Calendário": 90}
# Diferença aceita entre a data e o prazo escritos no mesmo item. Acima disso, um dos dois está errado na fonte.
TOLERANCIA = 90
CONFERIR = "Conferir data"


def situacao(item, hoje):
    """Vencido, Próximo, Ok, Conferir data, ou o próprio tipo quando não há prazo contado."""
    hoje, tipo, prazo = pd.Timestamp(hoje), item["tipo_vencimento"], item["disponibilidade_valor"]
    # Célula vazia volta do Excel como NaN, e bool(NaN) é True.
    if pd.notna(item["vencido"]) and bool(item["vencido"]):
        return "Vencido"
    if tipo not in LIMITE_ALERTA:
        return tipo
    data = pd.to_datetime(item.get("data_vencimento"), errors="coerce")
    if tipo == "Calendário" and pd.notna(data) and pd.notna(prazo):
        mes = item.get("mes_fonte")
        referencia = pd.Timestamp(f"{mes}-01") if isinstance(mes, str) and mes else hoje
        confere = abs((data - referencia).days - prazo) <= TOLERANCIA
        if data < hoje:
            return "Vencido" if confere else CONFERIR
        if confere:
            prazo = (data - hoje).days
    return "Próximo" if prazo <= LIMITE_ALERTA[tipo] else "Ok"


# ---------- Por avião, juntando a base e o TMOT ----------

# Peças de motor e hélice ficam recolhidas (pedido do Wallace em 16/07/2026: já estão na tela Motores).
MOTOR_HELICE = ("DISK", "ANEL DO", "ENGI", "MOTOR", "HUB", "IMPELLER", "HÉLICE", "KIT HSI", "KITHSI", "PROPELLER", "FCU", "FUEL CONTROL", "FUELCONTROL")
ANTIGO = 365  # vencido há mais de um ano com o avião voando: só pode ser falta de baixa
ORDEM = {"Vencido": 0, CONFERIR: 1, "Próximo": 2}
RE_MOTOR_SN = re.compile(r"PCE?-(?:PC|E|EPC)\d{4,5}$")
# O TMOT manda os nomes sem espaço ("BATTERY-MARATHONTSP410NICAD"); estas palavras separam de novo.
_PALAVRAS = re.compile("(" + "|".join(sorted(
    "EMERGENCY LOCATOR TRANSMITTER MODEL DISK HUB COMPRESSOR AIRCRAFT TURBINE ENGINE FUEL CONTROL UNIT BATTERY MARATHON NICKEL CADMIUM PROPELLER "
    "ASSEMBLY GOVERNOR VACUUM REGULAT INNER OUTER WHEEL HALF ASSY LIFE RAFT SOBRE SELVA KIT PORTABLE HALON EXTINGUISHERS FIRE MOUNT RECHARGEABLE DEIC "
    "TSP410 HSI PT6A-114A GERAL".split(), key=len, reverse=True)) + ")")


# Nomes do TMOT que nenhuma base traz em português.
EM_PORTUGUES = {"EMERGENCYLOCATOR": "Transmissor de emergência (ELT)", "BATTERY-MARATHON": "Bateria principal", "BATTERYNICKEL": "Bateria principal",
                "LIFERAFT": "Bote salva-vidas", "AXLE-MAIN": "Eixo do trem principal", "CJSOBRESELVA": "Conjunto de sobrevivência na selva",
                "VACUUMREGULAT": "Regulador de vácuo", "ALTIMETER": "Altímetro"}
SIGLAS = {"ELT", "HSI", "TBO", "FCU", "TKS", "CJ", "GPS", "VHF", "VOR", "ADF", "DME"}
RE_LADO = re.compile(r"[ .]+(ESQ|DIR|ESQUERD[OA]|DIREIT[OA]|D|E)\.?$", re.IGNORECASE)


def _nome(texto, fonte):
    texto = _texto(texto)
    if fonte != "TMOT":
        return texto
    junto = texto.replace(" ", "").upper()
    pronto = next((pt for ingles, pt in EM_PORTUGUES.items() if junto.startswith(ingles)), "")
    return pronto or " ".join(re.sub(r" *([-,(]) *", r"\1", _PALAVRAS.sub(r" \1 ", t)) if len(t) > 5 else t for t in texto.split()).replace("  ", " ").strip()


def _frase(nome):
    """"EXTINTOR PORTÁTIL" vira "Extintor portátil"; código e sigla ficam como estão."""
    palavras = [p if re.search(r"\d", p) or p.strip("(),.-") in SIGLAS or not p.isupper() else p.lower() for p in re.sub(r",(?=\w)", ", ", nome).rstrip(" ,").split()]
    frase = " ".join(palavras)
    return frase[:1].upper() + frase[1:]


def _serie(item):
    """Nº de série só com letras e números, sem zeros à esquerda. Série curta ("38") só vale
    junto com o PN; sem série, não há como comparar e fica vazio."""
    sn, pn = (re.sub(r"[^A-Z0-9]", "", _texto(item.get(c)).upper()).lstrip("0") for c in ("sn", "pn"))
    if not sn or sn in ("SN", "NA") or not re.search(r"\d", sn):
        return ""
    return sn if len(sn) >= 4 else pn + sn


def _prazo(item):
    """O que falta ou passou, do jeito que se fala: horas, pousos ou a data."""
    tipo, valor = item["tipo_vencimento"], item["disponibilidade_valor"]
    data = pd.to_datetime(item.get("data_vencimento"), errors="coerce")
    if tipo in ("Hora", "Pouso") and pd.notna(valor):
        unidade = ("h" if tipo == "Hora" else "pouso" if abs(valor) == 1 else "pousos")
        numero = f"{abs(valor):,.0f}".replace(",", ".")
        return f"{'passou' if valor < 0 else 'falta' if numero in '01' else 'faltam'} {numero} {unidade}"
    return f"{data:%d/%m/%Y}" if pd.notna(data) else _texto(item.get("disponibilidade_texto")).lower() or "sem data"


def _ordem_no_tempo(item, hoje):
    """Dias até vencer, para pôr na ordem. Hora e pouso usam a data prevista pela fonte."""
    data = pd.to_datetime(item.get("data_vencimento"), errors="coerce")
    return int((data - pd.Timestamp(hoje)).days) if pd.notna(data) else 0


def _ler(tabela, fonte, hoje):
    itens = []
    for r in [] if tabela is None or tabela.empty else tabela.to_dict("records"):
        itens.append({"mat": _matricula(r["matricula"]), "operador": _texto(r.get("operador")), "nome": _nome(r.get("nomenclatura"), fonte), "pn": _texto(r.get("pn")), "sn": _texto(r.get("sn")),
                      "inspecao": _texto(r.get("inspecao")), "tipo": r["tipo_vencimento"], "valor": r["disponibilidade_valor"], "serie": _serie(r),
                      "situacao": situacao(r, hoje), "prazo": _prazo(r), "dias": _ordem_no_tempo(r, hoje), "fonte": fonte, "mes": _texto(r.get("mes_fonte"))})
    return itens


def _mesma_coisa(a, b):
    """A base e o TMOT falam da mesma peça e do mesmo prazo? Peça com várias inspeções
    (motor, bateria) só casa quando os prazos são próximos."""
    if not a["serie"] or a["serie"] != b["serie"] or a["tipo"] != b["tipo"]:
        return False
    return abs(a["dias"] - b["dias"]) <= 120 if a["tipo"] == "Calendário" else pd.notna(a["valor"]) and pd.notna(b["valor"]) and abs(a["valor"] - b["valor"]) <= 120


def _juntar(da_base, do_tmot):
    """Uma linha por prazo, com o que cada fonte diz."""
    livres, pares = list(do_tmot), []
    for a in da_base:
        b = next((x for x in livres if _mesma_coisa(a, x)), None)
        if b is None and a["serie"]:  # única nas duas listas: mesma peça, mesmo que os prazos discordem
            mesmos = [x for x in livres if x["serie"] == a["serie"] and x["tipo"] == a["tipo"]]
            sozinha = sum(x["serie"] == a["serie"] and x["tipo"] == a["tipo"] for x in da_base) == 1
            b = mesmos[0] if len(mesmos) == 1 and sozinha and not eh_motor(a["nome"]) else None
        if b is not None:
            livres.remove(b)
        pares.append([a] + ([b] if b else []))
    return pares + [[b] for b in livres]


def eh_motor(nome):
    return any(t in nome.upper() for t in MOTOR_HELICE)


def _linha(par, longa, motor, nomes):
    situacoes, dias, motivo = [x["situacao"] for x in par], max(x["dias"] for x in par), ""
    final = min(situacoes, key=lambda x: ORDEM.get(x, 9))
    if len(par) == 2 and CONFERIR in situacoes:
        final = next((x for x in situacoes if x != CONFERIR), CONFERIR)  # a data que não fecha na base é resolvida pelo TMOT
    elif {"Vencido", "Ok"} == set(situacoes):
        final, motivo = CONFERIR, "uma fonte diz vencido e a outra diz em dia"
    if final == CONFERIR and not motivo:
        motivo = "a data e o prazo que a base escreveu não batem"
    outro = next((x["sn"] for x in par if motor and RE_MOTOR_SN.match(x["sn"]) and x["serie"] != _serie({"sn": motor})), "")
    if final in ("Vencido", "Próximo") and outro:
        final, motivo = CONFERIR, f"é do motor {outro}, mas o avião está com o {motor}"
    elif final == "Vencido" and not longa and dias < -ANTIGO:
        final, motivo = CONFERIR, "vencido há mais de um ano: falta dar baixa ou houve extensão de prazo"
    pn = next((x["pn"] for x in par if x["pn"]), "")
    return {"nome": _frase((nomes.get(pn) if par[0]["fonte"] == "TMOT" else "") or par[0]["nome"] or pn), "pn": pn,
            "sn": next((x["sn"] for x in par if x["serie"]), ""), "situacao": final, "motivo": motivo, "dias": dias,
            "inspecao": next((x["inspecao"] for x in par if re.search("[A-Z]", x["inspecao"])), ""), "motor": any(eh_motor(x["nome"]) for x in par),
            "fontes": [{"fonte": x["fonte"], "prazo": x["prazo"]} for x in par]}


def por_aviao(dados, hoje, registro=None, frota=None):
    """{avião: {"itens": o que venceu, vence logo ou precisa conferir, "base": de quem é a
    lista usada, "total"}}. Vale a lista da base em que o avião está; se ela não o lista, a
    de outra base, com o nome dela (a mesma regra da diagonal)."""
    if frota is None:
        diaria = ultima_diaria(dados.get("disp_aeronaves"), hoje)
        frota = diaria[0][diaria[1]] if diaria else {}
    operadores, tmot, saida = _ler(dados.get("venc_operadores"), "", hoje), _ler(dados.get("venc_tmot"), "TMOT", hoje), {}
    # O nome que as bases usam para o PN vale também para o TMOT, que escreve em inglês e sem espaços.
    nomes = {}
    for i in sorted(operadores, key=lambda i: i["operador"] not in ("BANT", "BABR")):
        if i["pn"] and not eh_motor(i["nome"]):
            nomes.setdefault(i["pn"], RE_LADO.sub("", i["nome"]))
    trocados, pendencias = motores_trocados(registro), pendencias_por_aviao(dados.get("rac_pendencias"))
    for mat, a in frota.items():
        sigla = BASES.get(a["unidade"], ("",))[0]
        motor = motor_do_aviao(dados, mat, [_texto(p["nomenclatura"]) for p in pendencias.get(mat, [])], hoje, trocados.get(mat))
        meus = [i for i in operadores if i["mat"] == mat]
        da_base = [i for i in meus if i["operador"] == sigla] or meus
        donos = sorted({(i["operador"], i["mes"]) for i in da_base})
        for i in da_base:
            i["fonte"] = i["operador"]
        do_tmot = [i for i in tmot if i["mat"] == mat]
        longa = a["situacao"] in LONGAS or mat in cruzamento.MONTAGEM
        linhas = [_linha(par, longa, "" if motor["falta"] else motor["sn"], nomes) for par in _juntar(da_base, do_tmot)]
        itens = sorted((x for x in linhas if x["situacao"] in ORDEM), key=lambda x: (ORDEM[x["situacao"]], x["dias"], x["nome"]))
        saida[mat] = {"itens": itens, "total": len(linhas), "donos": [f"{o} de {m[5:]}/{m[:4]}" if m else o for o, m in donos],
                      "outraBase": bool(donos) and all(o != sigla for o, _ in donos), "tmot": len(do_tmot)}
    return saida


def montar(dados, hoje, registro=None):
    """Dicionário da tela Vencimentos, pronto para virar JSON, ou None sem nenhuma diária."""
    diaria = ultima_diaria(dados.get("disp_aeronaves"), hoje)
    if diaria is None:
        return None
    dias, ultimo = diaria
    frota, bases = dias[ultimo], {}
    for mat, v in por_aviao(dados, hoje, registro, frota).items():
        a = frota[mat]
        dpe = a["dpe"] if a["situacao"] not in cruzamento.VOANDO else None
        bases.setdefault(a["unidade"], []).append(v | {
            "mat": mat, "sit": a["situacao"], "voando": a["situacao"] in cruzamento.VOANDO, "longa": a["situacao"] in LONGAS or mat in cruzamento.MONTAGEM,
            "dpe": _br(dpe) if dpe else "", "dpeDias": (dpe - hoje).days if dpe else None, "dpeVencida": bool(dpe and dpe < hoje)})
    return {"diaria": _br(ultimo), "bases": [{"unidade": u, "sigla": BASES.get(u, ("", ""))[0], "cidade": BASES.get(u, ("", ""))[1], "avioes": av} for u, av in em_ordem(bases)]}
