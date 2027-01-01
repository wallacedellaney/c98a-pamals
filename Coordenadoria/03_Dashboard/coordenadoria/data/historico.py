"""Histórico rolável de cada avião na ficha do painel: o que mudou na diária,
emergências abertas e atendidas, tratamento informado e comentários dos grupos
das bases. Só cálculo. Ver 00_Instrucoes/painel_frota.md.
"""

from datetime import timedelta

from coordenadoria.data.cruzamento import _data, _matricula, _texto

DIAS, LIMITE = 180, 80


def _da_diaria(dias, mat, desde):
    anterior, itens = None, []
    for dia in sorted(d for d in dias if d and d >= desde):
        a = dias[dia].get(mat)
        if not a:
            continue
        estado = (a["situacao"], a["ocorrencia"].upper(), a["dpe"] or a["condicao"].upper())
        if anterior and estado != anterior:
            dpe = f"DPE {a['dpe']:%d/%m/%Y}" if a["dpe"] else f"DPE: {a['condicao']}" if a["condicao"] else ""
            itens.append((dia, "diaria", "; ".join(x for x in (a["ocorrencia"], dpe.rstrip(".")) if x), a["situacao"]))
        anterior = estado
    return itens


def montar_historico(dias, emergencias, registro, grupos, hoje):
    """{matrícula: [{data, fonte, texto, sit}]}, do mais novo para o mais antigo."""
    desde, por_aviao = hoje - timedelta(days=DIAS), {}
    for mat in {m for frota in dias.values() for m in frota}:
        por_aviao[mat] = _da_diaria(dias, mat, desde)

    def junta(mat, dia, fonte, texto, grupo=""):
        if dia and desde <= dia <= hoje and mat in por_aviao:
            por_aviao[mat].append((dia, fonte, texto, grupo))
    for e in emergencias:
        peca = f"{e['item']} ({e['tipo']}, {e['provedor']}, {e['numero']})"
        junta(e["aeronave"], e["abertura"], "emergencia", f"Aberta: {peca}")
        junta(e["aeronave"], _data(e["baixa"]), "emergencia", f"Atendida ou cancelada: {peca}")
    numero_mat = {e["numero"]: e["aeronave"] for e in emergencias}
    for t in (registro or {}).get("itens", []):
        mat = _matricula(t.get("aeronave")) or numero_mat.get(_texto(t.get("emergencia")), "")
        junta(mat, _data(t.get("data")), "tratamento", f"{_texto(t.get('texto'))} ({_texto(t.get('origem'))})")
    for g in (grupos or {}).get("itens", []):
        junta(_matricula(g.get("aeronave")), _data(g.get("data")), "whatsapp", _texto(g.get("texto")), _texto(g.get("grupo")))
    # "marca" é a situação na diária e o nome do grupo no WhatsApp.
    return {mat: [{"data": f"{d:%d/%m/%Y}", "fonte": f, "texto": t, "marca": m}
                  for d, f, t, m in sorted(itens, key=lambda i: i[0], reverse=True)[:LIMITE]]
            for mat, itens in por_aviao.items()}
