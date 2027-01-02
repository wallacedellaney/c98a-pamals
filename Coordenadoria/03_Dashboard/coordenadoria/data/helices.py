"""Hélices: as que vencem por tempo e os aviões que esperam uma. Só cálculo.

Vencimento vem do TMOT e emergência da planilha de emergências, que o site atualiza. Da
cópia da "Diagonal Hélices" entra só o que não existe em outro lugar: prioridade, extensão
do prazo, observação e demanda do ano. Troca de hélice e prorrogação possível são anotadas
à mão em "helices", no tratamento_emergencias.json, e valem enquanto o TMOT trouxer a mesma série. Ver 00_Instrucoes/helices.md.
"""

import calendar
from datetime import date

from coordenadoria.data import cruzamento, enumeradas, faltas
from coordenadoria.data.cruzamento import VOANDO, _data, _matricula, _texto
from coordenadoria.data.frota import BASES, LONGAS, _br, _tratamentos, _vazia, formatador, pendencias_por_aviao, ultima_diaria


def eh_helice(nome):
    """A hélice inteira; governador, degelo de pá e junta têm "PROPELLER" no nome e não são."""
    junto = _texto(nome).upper().replace(" ", "")
    return junto.startswith(("PROPELLERASS", "PROPELLERDEIC"))


def somar_meses(dia, meses):
    ano, mes = divmod(dia.year * 12 + dia.month - 1 + meses, 12)
    return date(ano, mes + 1, min(dia.day, calendar.monthrange(ano, mes + 1)[1]))


def _serie(sn):
    return _texto(sn).lstrip("0")


def _vencem(tmot, demandas, frota, hoje, anotadas=()):
    """Hélices com prazo no TMOT. O limite soma a extensão da cópia, só se ela ainda for
    da mesma hélice e do mesmo vencimento."""
    saida = []
    for r in [] if _vazia(tmot) else tmot.to_dict("records"):
        mat, dia = _matricula(r["matricula"]), _data(r["data_vencimento"])
        if not eh_helice(r["nomenclatura"]) or not dia or mat not in frota:
            continue
        linha = next((d for d in demandas if _serie(d["sn"]) == _serie(r["sn"]) and _data(d["vencimento"]) == dia), {})
        extensao = int(linha.get("extensao") or 0)
        limite = somar_meses(dia, extensao) if extensao else dia
        nota = next((a for a in anotadas if _texto(a["aeronave"]) == mat and _serie(a["sn"]) == _serie(r["sn"])), {})
        ate, quando = _texto(nota.get("prorroga_ate")), _data(nota.get("data"))
        ultimo = date(int(ate[:4]), int(ate[5:7]), calendar.monthrange(int(ate[:4]), int(ate[5:7]))[1]) if ate else None
        saida.append({"trocada": _texto(nota.get("texto")) if nota.get("trocada") else "", "notaDe": ", ".join(x for x in (_texto(nota.get("origem")), _br(quando) if quando else "") if x),
                      "prorroga": f"{ate[5:7]}/{ate[:4]}" if ultimo and ultimo > limite else "", "mat": mat, "pn": _texto(r["pn"]), "sn": _texto(r["sn"]), "inspecao": _texto(r["inspecao"]), "venc": _br(dia), "extensao": extensao,
                      "limite": _br(limite), "dias": (limite - hoje).days, "prioridade": linha.get("prioridade", "")})
    return sorted(saida, key=lambda x: (x["dias"], x["mat"]))


def _diferencas(demandas, por_numero, abertas, tmot_series):
    """O que a planilha de hélices diz e as fontes atualizadas já não dizem."""
    saida = []
    for d in demandas:
        mat, numero = d["matricula"], d["emergencia"]
        e, atual = por_numero.get(numero), next((n for n in abertas.get(mat, []) if n != numero), "")
        quem = f"Na linha do {mat}, a" if mat else "A"
        if e and (not e["siloms_aberta"] or e["baixa"]):
            dono = f"é do {e['aeronave']} e já foi concluída" if e["aeronave"] != mat else "já foi concluída"
            saida.append(f"{quem} emergência {numero} {dono}." + (f" A que está aberta é a {atual}." if atual else ""))
        elif e and e["aeronave"] != mat:
            saida.append(f"{quem} emergência {numero} está {'sem avião na planilha; ' if not mat else ''}{'é' if not mat else 'como'} do {e['aeronave']} e segue aberta.")
        if d["sn"] and _data(d["vencimento"]) and _serie(d["sn"]) not in tmot_series:
            saida.append(f"A hélice {d['sn']}, do {mat}, não aparece mais no TMOT: pode ter sido trocada.")
    return saida


def montar(dados, copia, tabela, registro, hoje, atualizacoes=None):
    """Dicionário pronto para virar JSON, ou None sem nenhuma diária. "copia" é o
    diagonal_helices.json; vazio, a tela sai sem prioridade, extensão nem demanda."""
    diaria = ultima_diaria(dados.get("disp_aeronaves"), hoje)
    if diaria is None:
        return None
    frota, demandas = diaria[0][diaria[1]], (copia or {}).get("demandas", [])
    emergencias = enumeradas.completar(cruzamento.ler_emergencias(tabela) if not _vazia(tabela) else [], atualizacoes or {})
    por_numero, siloms = {e["numero"]: e for e in emergencias}, faltas.ler_siloms((dados.get("montagem") or {}).get("siloms"))
    formatar = formatador(_tratamentos(registro), {s["numero"]: s["obs"] for s in siloms if s["obs"]}, hoje, atualizacoes)
    pendencias = pendencias_por_aviao(dados.get("rac_pendencias"))
    prioridade = {d["matricula"]: d for d in demandas if d["matricula"] and not _data(d["vencimento"])}

    def aviao(mat):
        a = frota[mat]
        dpe = a["dpe"] if a["situacao"] not in VOANDO else None
        return {"mat": mat, "unidade": a["unidade"], "cidade": BASES.get(a["unidade"], ("", ""))[1], "sit": a["situacao"], "voando": a["situacao"] in VOANDO,
                "longa": a["situacao"] in LONGAS or mat in cruzamento.MONTAGEM, "dpe": _br(dpe) if dpe else "",
                "dpeDias": (dpe - hoje).days if dpe else None, "dpeVencida": bool(dpe and dpe < hoje)}
    esperam, abertas, nao_para = [], {}, []
    for mat in sorted(frota):
        confere = faltas.montar_faltas(mat, pendencias.get(mat, []), emergencias, por_numero, siloms, formatar, hoje)
        itens = [i for i in confere["falta"] + confere["fora"] if eh_helice(i["item"])]
        abertas[mat] = [e["numero"] for i in itens for e in i["emgs"]]
        nao_para += [{"mat": mat, "numero": i["emgs"][0]["numero"]} for i in itens if i["emgs"] and i["emgs"][0]["tipo"] == "ANCE"]
        itens = [i for i in itens if not i["emgs"] or i["emgs"][0]["tipo"] != "ANCE"]
        for i in itens:
            s = next((s for s in siloms if i["emgs"] and s["numero"] == i["emgs"][0]["numero"]), None)
            if s and s["situacao"].startswith("Expedido") and not i["emgs"][0]["situacao"].startswith("Expedido"):
                i["aviso"] = f'No SILOMS que acompanha a RAC já consta "{s["situacao"]}": a hélice pode estar a caminho.'
        if itens:
            linha = prioridade.get(mat, {})
            esperam.append(aviao(mat) | {"itens": itens, "prioridade": linha.get("prioridade", "").strip("*"), "observacao": linha.get("observacao", "")})
    esperam.sort(key=lambda a: (a["longa"], int(a["prioridade"]) if a["prioridade"].isdigit() else 99, a["mat"]))
    vencem = [aviao(v["mat"]) | v for v in _vencem(dados.get("venc_tmot"), demandas, frota, hoje, (registro or {}).get("helices", []))]
    tmot = dados.get("venc_tmot")
    series = set() if _vazia(tmot) else {_serie(s) for s in tmot["sn"]}
    citados = {a["mat"] for a in esperam + vencem}
    return {"diaria": _br(diaria[1]), "vencem": [v for v in vencem if not v["longa"] and not v["trocada"]], "trocadas": [v for v in vencem if v["trocada"]], "vencemLonga": [v for v in vencem if v["longa"]], "esperam": esperam,
            "semPrazo": [aviao(m) for m in sorted(frota) if m not in citados and not aviao(m)["longa"]], "naoPara": nao_para,
            "demanda": (copia or {}).get("demanda_anual", []), "diferencas": _diferencas(demandas, por_numero, abertas, series) if emergencias else [],
            "copia": _br(_data(copia["copiada_em"])) if copia else "", "alterada": _br(_data(copia["alterada_em"])) if copia else ""}
