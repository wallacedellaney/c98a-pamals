"""O que falta em cada avião, para a ficha do painel: a RAC diz o que falta; a
planilha de emergências e o SILOMS dizem quem entrega, a DPE e o tratamento.
Só cálculo. Regra do Wallace (01/01/2027): peça da FAB segue a RAC; peça da VEE
ONE segue a planilha de emergências, que costuma estar mais certa.
Ver 00_Instrucoes/painel_frota.md.
"""

import re
from datetime import date, timedelta

from coordenadoria.data.cruzamento import _data, _matricula, _texto

RECENTE = 120  # dias: baixa mais velha que isso é de outro fornecimento do mesmo PN
# A planilha corta o texto da situação; o SILOMS traz inteiro.
SITUACOES = ("Providência tomada", "Aguardando solução", "Expedido total", "Expedido parcial",
             "Atendido parcial", "Atendido total", "Emg concluída")
NAO_ACHEI = "Não achei emergência nem providência para este item. Vale conferir com a base se o pedido foi aberto."
SO_BAIXA = "A planilha já deu baixa, mas a RAC ainda lista. Uma das duas está desatualizada."
BAIXA_SEM_SILOMS = "A planilha já deu baixa, mas a emergência segue aberta no SILOMS e a RAC ainda lista."
SO_PLANILHA = "Está aberta na planilha, mas a RAC não lista. Para peça da VEE ONE vale a planilha."


def chave_pn(pn):
    return re.sub(r"[^A-Z0-9]", "", _texto(pn).upper())


def _nome(texto):
    """Duas primeiras palavras do nome: "FUEL CONTROL UNIT" e "FUEL CONTROL,MAIN" são a mesma peça com PN alternado."""
    palavras = re.findall(r"[A-Z0-9]+", _texto(texto).upper())
    return tuple(palavras[:2]) if len(palavras) > 1 else None


def situacao_completa(texto):
    texto = _texto(texto)
    return next((s for s in SITUACOES if len(texto) >= 8 and s.startswith(texto)), texto)


def dono(provedor):
    provedor = _texto(provedor)
    return "" if provedor in ("", "Sem provedor") else "VEE ONE" if provedor == "VEE ONE" else "FAB"


def ler_siloms(tabela):
    """Linhas do SILOMS que acompanham a RAC, no mesmo formato da planilha de emergências."""
    if tabela is None or tabela.empty:
        return []
    return [{"numero": _matricula(r["emergencia"]), "aeronave": _matricula(r["matricula"]), "pn": _texto(r["pn"]),
             "item": _texto(r["nomenclatura"]), "tipo": _texto(r["tipo_emergencia"]), "abertura": _data(r["data_emergencia"]),
             "situacao": situacao_completa(r["situacao_emergencia"]), "obs": _texto(r["observacao"]), "provedor": "",
             "prazo": None, "dpe": None, "baixa": "", "coord": "", "empresa": "", "siloms_aberta": True}
            for r in tabela.to_dict("records")]


def _rotulo(emgs, hoje):
    """(texto curto, cor, peso na ordem) do item, pela primeira emergência dele."""
    if not emgs:
        return "sem emergência", "lilas", 0
    e = emgs[0]
    if e["baixa"]:
        dia = _data(e["baixa"])
        return f"baixa em {dia:%d/%m}" if dia else "com baixa", "ardosia", 4
    if e["dpe"]:
        return f"DPE {e['dpe']:%d/%m}" + (" vencida" if e["dpe"] < hoje else ""), "vermelho" if e["dpe"] < hoje else "verde", 2
    if e["situacao"].startswith("Expedido"):
        return "expedido", "ciano", 3
    return "sem data", "vermelho", 1


def montar_faltas(mat, pendencias, emergencias, por_numero, siloms, formatar, hoje):
    """O que falta ("falta"), o que a RAC ainda lista mas a planilha já baixou, da
    VEE ONE ("baixadas"), e as demais emergências abertas que a RAC não lista ("fora")."""
    do_aviao, usadas = {}, set()
    for e in emergencias:
        if e["aeronave"] == mat:
            do_aviao.setdefault(chave_pn(e["pn"]), []).append(e)
    no_siloms = {chave_pn(s["pn"]): s for s in siloms if s["aeronave"] == mat}

    def validas(lista):
        """As abertas; sem nenhuma, a última que teve baixa e ainda diz respeito a esta falta."""
        vivas = [e for e in lista if e["siloms_aberta"] and not e["baixa"]]
        baixas = [e for e in lista if e["baixa"] and (e["siloms_aberta"] or (_data(e["baixa"]) or date.min) >= hoje - timedelta(days=RECENTE))]
        return vivas or sorted(baixas, key=lambda e: _data(e["baixa"]) or date.min)[-1:]

    # PN alternado: só quando há uma única peça com esse nome de cada lado, para não casar parafuso com parafuso.
    pns_rac = {chave_pn(p["pn"]) for p in pendencias}
    nomes_rac, sobras = {}, {}
    for p in pendencias:
        if not validas(do_aviao.get(chave_pn(p["pn"]), [])):
            nomes_rac.setdefault(_nome(p["nomenclatura"]), []).append(p)
    for pn, lista in do_aviao.items():
        if pn not in pns_rac:
            for e in lista:
                if e["siloms_aberta"]:
                    sobras.setdefault(_nome(e["item"]), []).append(e)

    def item(nome, pn, qtd, emgs, nota):
        texto, cor, peso = _rotulo(emgs, hoje)
        return {"item": nome, "pn": pn, "qtd": qtd, "dono": dono(emgs[0]["provedor"]) if emgs else "", "rotulo": texto, "cor": cor,
                "nota": nota, "emgs": [formatar(e) for e in emgs], "_ordem": (peso, emgs[0]["prazo"] or date.max if emgs else date.min, nome)}

    rac = []
    for p in pendencias:
        pn, nota = _texto(p["pn"]), ""
        emgs = validas(do_aviao.get(chave_pn(pn), []))
        if not emgs and chave_pn(pn) not in no_siloms:
            nome = _nome(p["nomenclatura"])
            parecidas = sobras.get(nome, []) if nome else []
            if len(parecidas) == 1 and len(nomes_rac.get(nome, [])) == 1:
                emgs = parecidas
                nota = f"Achei pelo nome: na emergência o PN é {emgs[0]['pn']}. Confira se é o alternado. "
        if emgs and emgs[0]["baixa"]:
            nota += BAIXA_SEM_SILOMS if emgs[0]["siloms_aberta"] else SO_BAIXA
        nota = nota.strip()
        if not emgs and chave_pn(pn) in no_siloms:
            s = no_siloms[chave_pn(pn)]
            achada = por_numero.get(s["numero"])
            emgs = [achada or s]
            nota = (f"Na planilha, esta emergência está no FAB {achada['aeronave']}." if achada and achada["aeronave"] != mat
                    else "" if achada else "Está no SILOMS, mas não na planilha de emergências: falta definir o provedor.")
        usadas.update(e["numero"] for e in emgs)
        rac.append(item(_texto(p["nomenclatura"]), pn, int(p["quantidade_faltante"]), emgs, nota or ("" if emgs else NAO_ACHEI)))
    baixadas = [i for i in rac if i["dono"] == "VEE ONE" and i["emgs"][0]["baixa"]]
    falta, fora = [i for i in rac if i not in baixadas], []
    for lista in do_aviao.values():
        for e in lista:
            if not e["siloms_aberta"] or e["baixa"] or e["numero"] in usadas:
                continue
            if e["tipo"] == "ANCE":  # não para o avião; a RAC não lista mesmo
                fora.append(item(e["item"], e["pn"], 0, [e], ""))
            elif dono(e["provedor"]) == "VEE ONE":
                falta.append(item(e["item"], e["pn"], 0, [e], SO_PLANILHA))
            else:
                fora.append(item(e["item"], e["pn"], 0, [e], f"É {e['tipo']}, mas a RAC não lista esta peça."))
    for lista in (falta, baixadas, fora):
        lista.sort(key=lambda i: i["_ordem"])
        for i in lista:
            del i["_ordem"]
    return {"falta": falta, "baixadas": baixadas, "fora": fora}


def achados_rac(pendencias, emergencias, siloms, unidades, hoje):
    """Um achado por avião para a página "O que não bate": peças da VEE ONE que
    a RAC ainda lista e a planilha já baixou."""
    por_numero, achados = {e["numero"]: e for e in emergencias}, []
    if pendencias is None or pendencias.empty:
        return achados
    for mat, grupo in pendencias.groupby("matricula"):
        mat = _matricula(mat)
        baixadas = montar_faltas(mat, grupo.to_dict("records"), emergencias, por_numero, siloms, lambda e: e, hoje)["baixadas"]
        if baixadas:
            lista = "; ".join(f"{i['item']} ({i['emgs'][0]['numero']}, {i['rotulo']})" for i in baixadas)
            n = len(baixadas)
            achados.append({"regra": "rac-baixada", "titulo": "Na RAC, já com baixa na planilha", "aeronave": mat,
                            "unidade": unidades.get(mat, ""),
                            "fato": f"A RAC ainda lista {n} peça{'s' if n > 1 else ''} da VEE ONE que já "
                                    f"{'têm' if n > 1 else 'tem'} baixa na planilha de emergências: {lista}."})
    return achados
