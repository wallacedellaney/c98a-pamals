"""As emergências que param cada avião, numeradas, com o andamento de cada uma.
Só cálculo. Regra do Wallace (01/01/2027): a diária, que vem do SILOMS, diz
quantas são; a planilha de emergências diz quais são, de quem e como estão; a
RAC só confere. Ver 00_Instrucoes/painel_frota.md.
"""

import re
from collections import Counter
from datetime import date, datetime

from coordenadoria.data.cruzamento import _data, _matricula, _texto
from coordenadoria.data.faltas import _rotulo, dono

PARAM = ("AIFP", "IPLR")  # ANCE não para o avião
ORDEM_DONO = {"VEE ONE": 0, "FAB": 1, "": 2}
# "Wallace 30/12/26." assina; "Em 29/12/26 a empresa..." é texto corrido.
RE_ASSINATURA = re.compile(r"(?!Em |Até |Desde |Dia |No )[A-ZÀ-Ú][a-zà-ú]+ \d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\.?(?=\s*(?:$|[A-ZÀ-Ú\"]))")


def _br(d):
    return f"{d:%d/%m/%Y}" if d else ""


def quantidade(ocorrencia):
    """[(7, "AIFP")] do texto da diária; vazio quando ela não traz número."""
    return [(int(n), tipo) for n, tipo in re.findall(r"(\d+)\s*(AIFP|IPLR)", _texto(ocorrencia).upper())]


# ---------- Movimentos da VEE ONE ----------

def _dpe(v):
    """A DPE como data; a planilha às vezes traz mês e dia trocados ("11/30/26") ou
    texto, que fica como está ("15/12/2026 ( 02 ea)", entrega em partes)."""
    d = None if isinstance(v, str) and len(v.strip()) > 10 else _data(v)
    for formato in () if d else ("%d/%m/%y", "%m/%d/%y"):
        try:
            d = datetime.strptime(_texto(v), formato).date()
            break
        except ValueError:
            continue
    return _br(d) or _texto(v)


def ler_atualizacoes(tabela):
    """{emergência: [(dia, DPE, texto da VEE ONE)]} do histórico da planilha: um
    bloco por atualização, com a data na primeira linha e o cabeçalho na segunda.
    As colunas mudaram ao longo do tempo, então cada bloco é lido pelo nome."""
    saida, dia, colunas = {}, None, None
    for linha in tabela.itertuples(index=False):
        cheias = [v for v in linha[:6] if _texto(v)]
        if len(cheias) == 1 and _data(linha[0]):
            dia, colunas = _data(linha[0]), None
            continue
        if any(isinstance(v, str) and v.strip() == "PN" for v in linha):
            nomes = {re.sub(r"[^A-Z]", "", _texto(v).upper()): i for i, v in enumerate(linha) if _texto(v)}
            colunas = [next((i for nome, i in nomes.items() if re.match(padrao, nome)), None) for padrao in ("EMERG", "DPE", "OBSERVA..?.?VEEONE")]
            continue
        if dia and colunas and colunas[0] is not None and re.fullmatch(r"\d+", numero := _matricula(linha[colunas[0]])):
            dpe, texto = (linha[i] if i is not None else None for i in colunas[1:])
            saida.setdefault(numero, []).append((dia, _dpe(dpe), _texto(texto)))
    return saida


def completar(emergencias, atualizacoes):
    """A planilha atual às vezes vem sem o texto ou a DPE que a VEE ONE já tinha
    informado: recupera do histórico e guarda à parte, para a tela dizer de quando é."""
    saida = []
    for e in emergencias:
        passado = atualizacoes.get(e["numero"], [])[::-1] if e["provedor"] == "VEE ONE" else []
        if not e["empresa"]:
            dia, texto = next(((d, t) for d, _, t in passado if t), (None, ""))
            if texto:
                e = e | {"empresa": texto, "empresaDe": _br(dia)}
        if not e["dpe"] and (dpe := next((d for _, d, _ in passado if d), "")):
            e = e | {"dpeAntes": dpe}
        saida.append(e)
    return saida


def _novo(antes, agora):
    """Só o que foi escrito desta vez, a partir do último separador antes da mudança."""
    igual = next((i for i, (a, b) in enumerate(zip(antes, agora)) if a != b), min(len(antes), len(agora)))
    corte = max((agora.rfind(s, 0, igual + len(s)) + len(s) for s in (" - ", ". ") if s in agora[:igual + len(s)]), default=0)
    return (agora[igual:] if igual == len(antes) else agora[corte:]).strip(" -.") or agora


def _notas(texto, abertura):
    """[(dia, autor, nota)] da coluna da coordenadoria; cada nota termina com a assinatura."""
    notas, inicio = [], 0
    for m in RE_ASSINATURA.finditer(texto):
        autor, quando = m.group().rstrip(".").split(" ")
        partes = [int(p) for p in re.split(r"[/.]", quando)]
        ano = partes[2] % 100 + 2000 if len(partes) > 2 else abertura.year + (partes[1] < abertura.month) if abertura else None
        try:
            dia = date(ano, partes[1], partes[0]) if ano else None
        except ValueError:
            dia = None
        notas.append((dia, autor, texto[inicio:m.start()].strip()))
        inicio = m.end()
    resto = texto[inicio:].strip()
    return notas + ([(None, "Coordenadoria", resto)] if resto else [])


def movimentos(e, atualizacoes):
    """O andamento da emergência, do mais novo para o mais antigo. Na VEE ONE, a
    data é a da planilha em que a DPE ou o texto apareceu."""
    itens = [(e["abertura"], "SILOMS", "Emergência aberta")] if e.get("abertura") else []
    dpe, texto = "", ""
    for dia, nova, escrito in atualizacoes.get(e["numero"], []) if e["provedor"] == "VEE ONE" else []:
        if escrito and escrito != texto:
            itens.append((dia, "VEE ONE", _novo(texto, escrito)))
            texto = escrito
        if nova and nova != dpe:
            itens.append((dia, "VEE ONE", f"DPE passou de {dpe} para {nova}" if dpe else f"DPE informada: {nova}"))
            dpe = nova
    itens += [n for n in _notas(e["coord"], e.get("abertura")) if n[2]]
    if e["empresa"] and e["empresa"] != texto:
        itens.append((None, "VEE ONE", _novo(texto, e["empresa"])))
    if e["baixa"]:
        itens.append((_data(e["baixa"]), "Planilha", "Baixa na planilha"))
    # Sem data vai para o topo: é o que está escrito hoje. No mesmo dia, o escrito por último vem antes.
    ordem = sorted(enumerate(itens), key=lambda x: (x[1][0] or date.max, x[0]), reverse=True)
    return [{"data": _br(dia), "quem": quem, "texto": t} for _, (dia, quem, t) in ordem]


# ---------- Lista numerada ----------

def _conta(ocorrencia, itens, outras, voando):
    diz, baixas = quantidade(ocorrencia), sum(i["baixa"] for i in itens)
    conta = {"diz": " e ".join(f"{n} {t}" for n, t in diz), "achei": len(itens), "abertas": len(itens) - baixas, "baixas": baixas,
             "donos": {d: sum(i["dono"] == d and not i["baixa"] for i in itens) for d in ORDEM_DONO}, "resultado": "", "cor": "ardosia", "detalhe": ""}
    sobra = len(itens) - sum(n for n, _ in diz)
    if not diz:
        if itens and not voando:
            conta["resultado"] = "a diária não diz quantas"
    elif sobra == 0:
        conta |= {"resultado": "bate com a diária", "cor": "verde"}
        tipos = Counter(i["emgs"][0]["tipo"] for i in itens)
        if any(tipos[t] != n for n, t in diz) and len(tipos) > 1:
            conta["detalhe"] = "Na planilha são " + " e ".join(f"{tipos[t]} {t}" for t in PARAM) + "."
    else:
        conta |= {"resultado": f"{sobra} a mais que a diária" if sobra > 0 else f"falta achar {-sobra}", "cor": "vermelho"}
        if sobra < 0 and outras:
            conta["detalhe"] = ("Pode ser a ANCE aberta, listada abaixo." if len(outras) == 1
                                else f"Pode estar entre as {len(outras)} ANCE abertas, listadas abaixo.")
    return conta


def enumerar(mat, ocorrencia, emergencias, rac, formatar, hoje, voando=False):
    """{"conta", "itens" (AIFP e IPLR abertas no SILOMS, numeradas), "outras"
    (ANCE), "soRac" (o que só a RAC lista)}. Emergência com baixa na planilha e
    ainda aberta no SILOMS entra na lista, porque a diária ainda a conta. "rac"
    são os itens de faltas.montar_faltas; None quando a RAC não foi lida."""
    do_aviao = [e for e in emergencias if e["aeronave"] == mat and e["siloms_aberta"]]
    na_rac = {e["numero"] for i in rac or [] if i["qtd"] for e in i["emgs"]}

    def item(e):
        rotulo, cor, peso = _rotulo([e], hoje)
        return {"item": e["item"], "pn": e["pn"], "qtd": 0, "dono": dono(e["provedor"]), "baixa": bool(e["baixa"]), "rotulo": rotulo, "cor": cor,
                "nota": "", "naRac": None if rac is None else e["numero"] in na_rac, "emgs": [formatar(e)], "_peso": peso}

    itens = sorted((item(e) for e in do_aviao if e["tipo"] in PARAM),
                   key=lambda i: (ORDEM_DONO[i["dono"]], i["baixa"], i["_peso"], i["emgs"][0]["numero"]))
    outras = [item(e) for e in do_aviao if e["tipo"] not in PARAM and not e["baixa"]]
    for k, i in enumerate(itens, 1):
        i["n"] = k
    for i in itens + outras:
        del i["_peso"]
    numeradas = {i["emgs"][0]["numero"] for i in itens}
    return {"conta": _conta(ocorrencia, itens, outras, voando), "itens": itens, "outras": outras,
            "soRac": [i for i in rac or [] if i["qtd"] and not any(e["numero"] in numeradas for e in i["emgs"])]}
