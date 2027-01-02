"""RAC por avião: o que falta em cada um, separado entre VEE ONE, FAB e sem emergência, e
as peças que param mais aviões. Só cálculo. Ver 00_Instrucoes/rac.md."""

from coordenadoria.data import cruzamento, enumeradas, faltas
from coordenadoria.data.cruzamento import VOANDO, _matricula, _texto
from coordenadoria.data.frota import (
    BASES, LONGAS, _br, _tratamentos, _vazia, em_ordem, formatador, pendencias_por_aviao, ultima_diaria,
)


def _repetidas(avioes):
    """Peças que faltam em mais de um avião. Primeiro as que param avião fora da montagem."""
    pecas = {}
    for a in avioes:
        for i in a["falta"]:
            p = pecas.setdefault(faltas.chave_pn(i["pn"]), {"item": i["item"], "pn": i["pn"], "avioes": []})
            p["avioes"].append({"mat": a["mat"], "longa": a["longa"], "qtd": i["qtd"], "rotulo": i["rotulo"], "cor": i["cor"]})
    for p in pecas.values():
        p["avioes"].sort(key=lambda x: (x["longa"], x["mat"]))
        p["emLinha"] = sum(not x["longa"] for x in p["avioes"])
    return sorted((p for p in pecas.values() if len(p["avioes"]) > 1), key=lambda p: (-p["emLinha"], -len(p["avioes"]), p["item"]))


def montar(dados, tabela, registro, hoje, racDe="", atualizacoes=None):
    """Dicionário pronto para virar JSON, ou None sem diária ou sem RAC."""
    diaria, rac = ultima_diaria(dados.get("disp_aeronaves"), hoje), dados.get("rac_pendencias")
    if diaria is None or rac is None:
        return None
    dias, ultimo = diaria
    emergencias = enumeradas.completar(cruzamento.ler_emergencias(tabela) if not _vazia(tabela) else [], atualizacoes or {})
    por_numero, siloms = {e["numero"]: e for e in emergencias}, faltas.ler_siloms((dados.get("montagem") or {}).get("siloms"))
    formatar = formatador(_tratamentos(registro), {s["numero"]: s["obs"] for s in siloms if s["obs"]}, hoje, atualizacoes)
    pendencias, aeronaves = pendencias_por_aviao(rac), dados.get("rac_aeronaves")
    contrato = {} if _vazia(aeronaves) else {_matricula(r["matricula"]): _texto(r["contrato"]) for r in aeronaves.to_dict("records")}
    bases = {}
    for mat, a in dias[ultimo].items():
        confere = faltas.montar_faltas(mat, pendencias.get(mat, []), emergencias, por_numero, siloms, formatar, hoje)
        dpe = a["dpe"] if a["situacao"] not in VOANDO else None
        bases.setdefault(a["unidade"], []).append({
            "mat": mat, "sit": a["situacao"], "voando": a["situacao"] in VOANDO, "longa": a["situacao"] in LONGAS or mat in cruzamento.MONTAGEM,
            "dpe": _br(dpe) if dpe else "", "dpeDias": (dpe - hoje).days if dpe else None, "dpeVencida": bool(dpe and dpe < hoje),
            "foraContrato": contrato.get(mat) == "Fora do contrato", "falta": confere["falta"], "baixadas": confere["baixadas"],
            # A ANCE não para o avião, e a RAC não a lista mesmo.
            "fora": [i for i in confere["fora"] if i["emgs"][0]["tipo"] != "ANCE"]})
    avioes = [a for lista in bases.values() for a in lista]
    return {"diaria": _br(ultimo), "racDe": racDe, "repetidas": _repetidas(avioes), "soNaRac": sorted(set(contrato) - {a["mat"] for a in avioes}),
            "bases": [{"unidade": u, "sigla": BASES.get(u, ("", ""))[0], "cidade": BASES.get(u, ("", ""))[1], "avioes": av} for u, av in em_ordem(bases)]}
