"""Dados e painéis da cronologia ilustrada do C-98, para a apresentação da RMA.

Portado de `~/Claude/.agents/skills/cronologia-aeronaves/gerar_cronologia.py`
(padrão aprovado pelo Wallace em 30/12/2026), que desenha em SVG e imprime
com Chrome. Aqui o desenho sai com Pillow (`slides_editorial.Painel`), porque
o site no Streamlit Cloud não tem Chrome. As regras são as mesmas:

- negativação, motivos e períodos vêm do Cômputo Mensal do site
  (`02_Dados_Tratados/computo_mensal/AAAA-MM_*`), nunca recalculados aqui;
- os motivos dos dias em aberto que não contaram usam as funções de
  `calcular_computo_mensal.py` (cancelamento, isenção, suspensão, aviso);
- a base de cada avião é a OM das emergências do mês (moda), com a RAC
  como reserva;
- as trocas de peça entre aviões são lidas da coluna U (obs. Coordenadoria/
  Fiscal), nas frases que a skill documenta.

Novo nesta versão (pedido do Wallace para a RMA, 31/12/2026): o peso de cada
avião, de cada base e de cada emergência na MMAM, em pontos percentuais.
Um aeronave-dia negativado no dia d tira 100 / (dias apurados × aviões
pontuados no dia d) pontos da MMAM; a soma de todos dá 100 − MMAM. Quando
duas emergências do mesmo avião estão abertas no mesmo dia, o dia é dividido
entre elas (o avião perde um ponto só).
"""

import calendar
import json
import re
from datetime import date, timedelta

import pandas as pd

from common import DADOS_TRATADOS, RAIZ_PROJETO
import calcular_computo_mensal as cc
from slides_editorial import (INK, MUTED, GRID, VINHO, VINHO_L, TEAL, CINZA, CLARO, Painel)

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]
SEMANA = ["S", "T", "Q", "Q", "S", "S", "D"]

NOMES = {"FUEL CONTROL,MAIN,TU": "FCU", "FUEL CONTROL UNIT": "FCU", "BOMBA DE COMBUSTÍVEL": "bomba de combustível",
         "FUEL PUMP": "bomba de combustível", "RECEIVER-EXCITER,RAD": "antena de radar", "SLAVING ACCESS,SPEC": "slaving",
         "RETAINER,PACKING": "retentor", "TUBE MAIN 850X10": "tubo principal", "HEADSET-MICROPHONE,": "headset",
         "HEADSET-MICROPHONE": "headset", "PLUG,OIL TANK DRAIN": "plugue do tanque de óleo", "ANEL-O": "anel-O",
         "NUT,SELF-LOCKING,HEX": "porca", "WASHER,FLAT": "arruela", "TRANSMITTER,RATE OF": "transmissor",
         "ALTERNATOR CONTROL U": "controle do alternador", "PACKING,PREFORMED": "gaxeta",
         "FILTER ELEMENT,INTAK": "elemento de filtro", "ELBOW": "cotovelo", "CONTROL,INDICATOR": "indicador",
         "PNEU PRINCIPAL 8.50-": "pneu principal", "GAGE VOLT AMME": "voltamperímetro",
         "IND RDR 2000 IN-182A": "indicador de radar", "TRANSISTOR": "transistor", "DIMMIN ASSY": "dimmer",
         "DUCT-FLEX": "duto flexível", "BATTERY NICKEL CADMI": "bateria", "SPRING ASSY-MAIN GEA": "mola do trem",
         "VALVE,BLEED,TURBINEE": "válvula de sangria", "PASSENGER DOOR - LOW": "porta de passageiros",
         "SPRING ASSY GAS": "mola a gás", "SCREW": "parafuso", "PUMP ASSY": "bomba", "ALTERNADOR": "alternador",
         "FUEL TOTALIZER INDIC": "totalizador de combustível", "CONTROL UNIT ASSY-GE": "unidade de controle",
         "SWITCH-PASSENGER REA": "interruptor", "SWITCH-ELEC TR": "interruptor", "HOSE ASSEMBLY,NONMET": "mangueira",
         "VENT BLOWER ASSY": "ventilador", "RECEIVER,RADIO": "receptor de rádio", "ACTUATOR TRIM (KS272": "atuador do compensador",
         "SERVO PITCH": "servo de arfagem", "GSA-81 TORQUE SERVO": "servo de torque", "AFCS MODE CONTROLLER": "controlador do piloto automático",
         "COUPLING SPLINED": "acoplamento", "FLAP TRACK OUT BOARD": "trilho do flape", "LINE ASSY-TORQUE VEN": "linha do torque",
         "GSA-80 SERVO ROL,YAW": "servo de rolagem", "KING INSTALLATION KI": "kit de instalação", "SEALING COMPOUND": "selante",
         "RECEIVER": "receptor", "SERVOMOTOR,AUTOMATIC": "servomotor", "KIT HSI": "kit HSI"}

ORDEM_MOTIVOS = ["suspensa pelo Fiscal", "isenção do Fiscal", "antes do aviso", "cancelada ou desnecessária",
                 "sem data de aviso", "estoque FAB"]


def nome_item(nom):
    nom = "" if nom is None or (isinstance(nom, float) and pd.isna(nom)) else str(nom).strip()
    return NOMES.get(nom, nom.capitalize() if nom else "")


def br(v, casas=2):
    return f"{v:.{casas}f}".replace(".", ",")


def ifd(mmam):
    for lim, v in ((95, "1,00"), (90, "0,95"), (85, "0,90"), (80, "0,85"), (75, "0,80")):
        if mmam >= lim:
            return v
    return "0,75"


def _num(s):
    return s.astype(str).str.replace(r"\.0$", "", regex=True).str.strip()


# ------------------------------------------------------------------------------------------ dados
def carregar(ano, mes):
    mes_ref = f"{ano}-{mes:02d}"
    cm = DADOS_TRATADOS / "computo_mensal"
    r = json.loads((cm / f"{mes_ref}_resumo.json").read_text(encoding="utf-8"))
    m = pd.read_csv(cm / f"{mes_ref}_matriz.csv", dtype={"matricula": str})
    caminho_pj = cm / f"{mes_ref}_matriz_projecao.csv"
    pj = pd.read_csv(caminho_pj, dtype={"matricula": str}) if caminho_pj.exists() else None
    try:
        mo = pd.read_csv(cm / f"{mes_ref}_motivos.csv", dtype=str)
    except pd.errors.EmptyDataError:
        # mês sem negativação grava motivos.csv vazio (bug já corrigido em 2026-07-14, ver apresentacao_rma.md)
        mo = pd.DataFrame(columns=["matricula", "numero_emergencia", "pn", "nomenclatura", "tipo", "data_abertura",
                                   "data_info", "estoque", "inicio_negativacao", "data_cancelamento",
                                   "periodo_no_mes_inicio", "periodo_no_mes_fim"])
    mo["numero_emergencia"] = _num(mo["numero_emergencia"])
    mo["matricula"] = _num(mo["matricula"])
    h = pd.read_excel(DADOS_TRATADOS / "historico_completo_emergencias.xlsx",
                      dtype={"numero_emergencia": str, "matricula_aeronave": str})
    h["matricula_aeronave"] = _num(h["matricula_aeronave"])
    h["numero_emergencia"] = _num(h["numero_emergencia"])
    h["ab"] = pd.to_datetime(h.data_abertura, errors="coerce").dt.date
    h["dinfo"] = pd.to_datetime(h.data_info, errors="coerce").dt.date
    h["fim"] = pd.to_datetime(h.atendido_cancelado, errors="coerce").dt.date
    try:
        rac = pd.read_excel(RAIZ_PROJETO / "Coordenadoria/02_Dados_Tratados/base_rac_tratada.xlsx", sheet_name="Aeronaves")
        rac["matricula"] = _num(rac["matricula"])
    except Exception:
        rac = pd.DataFrame(columns=["matricula", "unidade"])
    return r, m, pj, mo, h, rac


def bases(P, h, rac, ini=None, fim=None):
    hh = h[h.matricula_aeronave.isin(P)].sort_values("ab")
    om = hh.groupby("matricula_aeronave").om.last().to_dict()
    if ini is not None:
        mes = hh[(hh.ab <= fim) & (hh.fim.isna() | (hh.fim >= ini))]
        om.update(mes.groupby("matricula_aeronave").om.agg(lambda s: s.mode().iat[0]).to_dict())
    uni = dict(zip(rac.matricula, rac.unidade)) if "unidade" in rac else {}
    par = {}
    for a, o in om.items():
        par.setdefault(uni.get(a), []).append(o)
    uni_om = {u: pd.Series(v).mode().iat[0] for u, v in par.items() if u}
    return {a: str(om.get(a) or uni_om.get(uni.get(a)) or uni.get(a) or "sem base") for a in P}


def trocas_dos_comentarios(h, ini, fim):
    """Trocas de peça entre aviões registradas na coluna U."""
    achados = []
    padrao1 = re.compile(r"(?:removid[oa]|retirad[oa]|cedid[oa])\s+(?:do\s+(?:FAB|C-98)\s*(27\d\d)\s+)?para\s+atender\s+"
                         r"(?:o\s+|a\s+)?(?:C-98|FAB|ANV\.?|aeronave)\s*(27\d\d)", re.I)
    padrao2 = re.compile(r"em\s+(\d{1,2}/\d{1,2}/\d{2,4}),?\s+((?:(?!em\s+\d{1,2}/)[^;.]){0,140}?)\b(?:do\s+FAB\s*(27\d\d))\s+(?:foram|foi)\s+"
                         r"instalad[oa]s?\s+no\s+FAB\s*(27\d\d)", re.I)
    for _, r in h.iterrows():
        obs = str(r.obs_coordenadoria_fiscal) if pd.notna(r.obs_coordenadoria_fiscal) else ""
        for g in padrao1.finditer(obs):
            de, para = g.group(1) or r.matricula_aeronave, g.group(2)
            if de != para and r.ab and ini <= r.ab <= fim:
                achados.append({"data": r.ab, "de": de, "para": para, "item": nome_item(r.nomenclatura),
                                "pn": str(r.pn), "emergencia": r.numero_emergencia, "mat": r.matricula_aeronave,
                                "fim": r.fim if pd.notna(r.fim) else None})
        for g in padrao2.finditer(obs):
            dd, mm, aa = (int(x) for x in g.group(1).split("/"))
            d = date(aa + 2000 if aa < 100 else aa, mm, dd)
            item = re.sub(r",?\s*após[^,]*,?", "", g.group(2)).strip(" ,")
            item = re.sub(r"^(?:a|o|as|os)\s+", "", item, flags=re.I)
            item = re.sub(r"(,|\be)\s+(?:a|o|as|os)\s+", r"\1 ", item)
            item = item[:1].upper() + item[1:]
            if ini <= d <= fim:
                achados.append({"data": d, "de": g.group(3), "para": g.group(4), "item": item or nome_item(r.nomenclatura),
                                "pn": "", "emergencia": r.numero_emergencia, "mat": r.matricula_aeronave,
                                "fim": r.fim if pd.notna(r.fim) else None})
    vistos, unicos = set(), []
    for a in sorted(achados, key=lambda x: (x["data"], x["de"], x["para"])):
        chave = (a["data"], a["de"], a["para"])
        if chave in vistos:
            continue
        vistos.add(chave)
        # o avião que cede já tinha recebido outra peça antes? então ninguém fica sem
        antes = [u for u in unicos if u["para"] == a["de"] and u["data"] <= a["data"]]
        a["reposta"] = antes[-1]["data"] if antes else None
        unicos.append(a)
    return unicos


def motivo_dia(e, d, matricula):
    """Por que um dia com AIFP/IPLR aberta não negativou (ou None se deveria contar)."""
    obs = e.obs_coordenadoria_fiscal
    if cc._tem_comentario_cancelamento(obs):
        return "cancelada ou desnecessária"
    if cc._tem_isencao_avaliacao_negativa(obs) or cc._gerada_para_outra_aeronave(obs, matricula):
        return "isenção do Fiscal"
    if str(e.estoque).strip() == "Sim":
        return "estoque FAB"
    if e.dinfo is None or pd.isna(e.dinfo):
        return "sem data de aviso"
    if d < cc._proximo_dia_util(e.dinfo):
        return "antes do aviso"
    for a, b in cc._suspensoes_negativacao(obs):
        if a <= d <= b:
            return "suspensa pelo Fiscal"
    return None


def _frase(obs, chaves):
    """Primeira frase da coluna U que contém uma das chaves, sem a assinatura."""
    frases = re.split(r"(?<=\.)\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9])", str(obs))
    for ch in chaves:
        for f in frases:
            if re.search(ch, f, re.I):
                return re.sub(r"\s*(Wallace|Ramon|Godoy)\s+\d{1,2}/\d{1,2}/\d{2,4}\.?\s*$", "", f).strip()
    return ""


def observacao_motivo(motivo, e):
    num = e.numero_emergencia
    obs = e.obs_coordenadoria_fiscal if pd.notna(e.obs_coordenadoria_fiscal) else ""
    if motivo == "suspensa pelo Fiscal":
        txt = _frase(obs, [r"suspens"])
    elif motivo == "isenção do Fiscal":
        txt = _frase(obs, [r"caso fortuito", r"acidentad", r"não será aplicada avaliação negativa", r"gerad[oa] para atender"])
    elif motivo == "cancelada ou desnecessária":
        txt = _frase(obs, [r"cancel", r"necess"])
    elif motivo == "antes do aviso":
        ini = cc._proximo_dia_util(e.dinfo)
        return f"{num}: aviso em {e.dinfo:%d/%m}, conta a partir de {ini:%d/%m}"
    elif motivo == "estoque FAB":
        return f"{nome_item(e.nomenclatura)} ({num}), atendida com estoque FAB"
    else:
        txt = ""
    return f"{num}: {txt}" if txt else str(num)


def contexto(ano, mes):
    """Tudo o que os slides de negativação precisam, num dict só."""
    r, m, pj, mo, h, rac = carregar(ano, mes)
    P = [str(a) for a in r["aeronaves_pontuadas"]]
    dias = calendar.monthrange(ano, mes)[1]
    ini, fim = date(ano, mes, 1), date(ano, mes, dias)
    ult = int(r["ultimo_dia_calculado"])
    base = bases(P, h, rac, ini, fim)
    m = m[m.matricula.isin(P)]
    NEG = {a: set(m[(m.matricula == a) & (m.montada == 0)].dia.astype(int)) for a in P}
    mm = m[m.montada.notna()]
    mont, cel = int((mm.montada == 1).sum()), len(mm)
    e_mes = h[h.matricula_aeronave.isin(P) & (h.ab <= fim) & (h.fim.isna() | (h.fim >= ini))].copy()
    e_mes = e_mes.sort_values(["matricula_aeronave", "ab", "numero_emergencia"])
    ABERTA, MOT, OBS = {a: set() for a in P}, {a: {} for a in P}, {a: {} for a in P}
    for a in P:
        ea = e_mes[(e_mes.matricula_aeronave == a) & e_mes.tpemg.isin(["AIFP", "IPLR"])]
        for d in range(1, ult + 1):
            dd = date(ano, mes, d)
            abertas = ea[(ea.ab <= dd) & (ea.fim.isna() | (ea.fim > dd))]
            if abertas.empty:
                continue
            ABERTA[a].add(d)
            if d in NEG[a]:
                continue
            pares = [(motivo_dia(e, dd, a), e) for _, e in abertas.iterrows()]
            pares = [(x, e) for x, e in pares if x]
            if pares:
                mt, e = min(pares, key=lambda p: ORDEM_MOTIVOS.index(p[0]))
                MOT[a][d] = mt
                OBS[a][d] = observacao_motivo(mt, e)
            else:
                MOT[a][d] = "ver comentário da U"
                OBS[a][d] = ""
    per = {}
    for _, x in mo.iterrows():
        per.setdefault((x.numero_emergencia, x.matricula), []).append(
            (pd.Timestamp(x.periodo_no_mes_inicio).date(), pd.Timestamp(x.periodo_no_mes_fim).date()))
    no_mes = h[(h.ab <= fim) & (h.fim.isna() | (h.fim >= ini))]
    trocas = trocas_dos_comentarios(no_mes, ini - timedelta(days=45), fim)

    # ---- peso na MMAM (pontos percentuais) ----
    n_dia = mm.groupby("dia").size().to_dict()
    dias_apurados = sorted(n_dia)
    D = len(dias_apurados) or 1
    peso_dia = {d: 100.0 / (D * n) for d, n in n_dia.items()}
    pp_aviao = {a: sum(peso_dia.get(d, 0) for d in NEG[a]) for a in P}
    pp_emerg, dias_emerg, faixa_emerg = {}, {}, {}
    for a in P:
        cobre = {}
        for (num, mat), periodos in per.items():
            if mat != a:
                continue
            ds = set()
            for p0, p1 in periodos:
                ds |= {(p0 + timedelta(days=k)).day for k in range((p1 - p0).days + 1)
                       if (p0 + timedelta(days=k)).month == mes}
            contou = ds & NEG[a]
            dias_emerg[(num, a)] = len(contou)
            faixa_emerg[(num, a)] = (min(contou), max(contou)) if contou else None
            for d in contou:
                cobre.setdefault(d, []).append(num)
        for d in NEG[a]:
            nums = cobre.get(d, [])
            for num in nums:
                pp_emerg[(num, a)] = pp_emerg.get((num, a), 0) + peso_dia.get(d, 0) / len(nums)
    mmam_calc = 100 * mm.groupby("dia").montada.mean().mean() if len(mm) else 100.0
    assert abs(sum(pp_aviao.values()) - (100 - mmam_calc)) < 1e-6, "pesos não fecham com a MMAM"
    pp_base = {}
    for a in P:
        pp_base[base[a]] = pp_base.get(base[a], 0) + pp_aviao[a]

    ctx = dict(P=P, base=base, NEG=NEG, ABERTA=ABERTA, MOT=MOT, OBS=OBS, dias=dias, ult=ult, ini=ini, per=per,
               trocas=trocas)
    return dict(r=r, m=m, pj=pj, mo=mo, h=h, P=P, ano=ano, mes=mes, ini=ini, fim=fim, dias=dias, ult=ult,
                base=base, NEG=NEG, mont=mont, cel=cel, e_mes=e_mes, ctx=ctx, trocas=trocas, mmam_calc=mmam_calc,
                pp_aviao=pp_aviao, pp_base=pp_base, pp_emerg=pp_emerg, dias_emerg=dias_emerg, faixa_emerg=faixa_emerg,
                peso_dia=peso_dia,
                dias_apurados=dias_apurados, n_dia=n_dia)


# ------------------------------------------------------------------------------------------ painéis
def altura_matriz_vb(n_avioes, todos_os_dias=True, pct_dia=True, row=13.5):
    return (30 if todos_os_dias else 24) + row * n_avioes + (64 if pct_dia else 46)


def painel_matriz(slide, x, y, largura_px, ctx, todos_os_dias=True, pct_dia=None, row=13.5):
    """Matriz aeronave × dia agrupada pela base (Tabela 1.2 no padrão novo).
    Vermelho: dia negativado; hachura: AIFP ou IPLR aberta que não contou."""
    P, base, NEG, ABERTA, dias, ult, ini = (ctx[k] for k in ("P", "base", "NEG", "ABERTA", "dias", "ult", "ini"))
    ordem = sorted(P, key=lambda a: (base[a], a))
    W, LX, RX = 1000, 150, 950
    dw = (RX - LX) / dias
    topo = 30 if todos_os_dias else 24
    H = topo + row * len(ordem) + (64 if pct_dia else 46)
    pn = Painel(slide, x, y, largura_px, W)
    for d in range(1, dias + 1):
        xc = LX + (d - 1) * dw + dw / 2
        wd = date(ini.year, ini.month, d).weekday()
        if todos_os_dias:
            pn.texto(xc, 11, f"{d:02d}", 7.6, 600, MUTED, "middle")
            pn.texto(xc, 21, SEMANA[wd], 7, 600 if wd >= 5 else 400, INK if wd >= 5 else MUTED, "middle")
        elif d in (1, 7, 14, 21, 28) or d == dias:
            pn.texto(xc, 14, f"{d:02d}", 9, 600, MUTED, "middle")
    pn.texto(RX + 8, 14, "dias", 9, 600, MUTED)
    yy = topo
    base_ant = None
    for a in ordem:
        if base[a] != base_ant:
            pn.linha(10, yy, RX + 45, yy, GRID, 1)
            pn.texto(10, yy + 11, base[a], 9, 700, MUTED)
            base_ant = base[a]
        pn.texto(LX - 8, yy + row / 2 + 3.75, f"FAB {a}", 9.6, 700, INK, "end")
        for d in range(1, dias + 1):
            xx = LX + (d - 1) * dw
            if d > ult:
                pn.ret(xx + 1, yy + 2, dw - 2, row - 3, None, CINZA, 1, tracejado=(2, 2))
                continue
            fill = VINHO if d in NEG[a] else ("hachV" if d in ABERTA[a] else CLARO)
            pn.ret(xx + 1, yy + 2, dw - 2, row - 3, fill)
        n = len(NEG[a])
        pn.texto(RX + 8, yy + row / 2 + 3.75, str(n) if n else "–", 9.6, 700 if n else 400, VINHO if n else MUTED)
        yy += row
    pn.linha(10, yy + 2, RX + 45, yy + 2, INK, 1)
    pn.texto(LX - 8, yy + 18, "negativados no dia", 9, 600, MUTED, "end")
    for d in range(1, min(ult, dias) + 1):
        k = sum(1 for a in P if d in NEG[a])
        pn.texto(LX + (d - 1) * dw + dw / 2, yy + 18, str(k) if k else "", 8.5, 600, VINHO, "middle")
    if pct_dia:
        pn.texto(LX - 8, yy + 36, "montadas no dia (%)", 9, 600, MUTED, "end")
        for d in range(1, min(ult, dias) + 1):
            v = pct_dia.get(d)
            if v is not None:
                pn.texto(LX + (d - 1) * dw + dw / 2, yy + 36, f"{v:.0f}", 7.4, 400, INK, "middle")
    return H * pn.k


def painel_trocas(slide, x, y, largura_px, trocas, P):
    W, row = 1000, 44
    pn = Painel(slide, x, y, largura_px, W)
    pn.texto(10, 14, "Data", 9, 600, MUTED)
    pn.texto(90, 14, "Avião que cedeu", 9, 600, MUTED)
    pn.texto(330, 14, "Avião que recebeu", 9, 600, MUTED)
    pn.texto(560, 14, "Peça e emergência", 9, 600, MUTED)
    pn.texto(820, 14, "Efeito na conta", 9, 600, MUTED)
    yy = 24
    for tr in trocas:
        pn.linha(10, yy, W - 10, yy, GRID, 1)
        pn.texto(10, yy + 28, f"{tr['data']:%d/%m}", 13, 700)
        repos = tr.get("reposta")
        pn.aviao(90, yy + 6, TEAL if repos else VINHO, 0.8)
        pn.texto(152, yy + 24, f"FAB {tr['de']}", 11.5, 700)
        if repos:
            rot_de, cor_de = "cedeu a peça antiga", TEAL
        elif tr["de"] in P:
            rot_de, cor_de = "ficou sem a peça", VINHO
        else:
            rot_de, cor_de = "fora do contrato", MUTED
        pn.texto(152, yy + 38, rot_de, 9, 400, cor_de)
        pn.linha(250, yy + 27, 318, yy + 27, INK, 1.6, seta=True)
        pn.aviao(330, yy + 6, TEAL, 0.8)
        pn.texto(392, yy + 24, f"FAB {tr['para']}", 11.5, 700)
        pn.texto(392, yy + 38, "recebeu a peça", 9, 400, TEAL)
        item = tr["item"] if len(tr["item"]) <= 42 else tr["item"][:40] + "…"
        pn.texto(560, yy + 24, item, 10, 600)
        mat = tr.get("mat")
        rot_em = (f"registrada na emergência {tr['emergencia']} (FAB {mat})" if mat and mat not in (tr["de"], tr["para"])
                  else f"emergência {tr['emergencia']}" + (f", PN {tr['pn']}" if tr["pn"] else ""))
        pn.texto(560, yy + 38, rot_em, 9, 400, MUTED)
        fim_em = tr.get("fim")
        if mat == tr["para"] and fim_em and fim_em <= tr["data"]:
            efeito = f"a emergência {tr['emergencia']} já estava atendida desde {fim_em:%d/%m}; a troca não muda a conta"
        elif repos:
            efeito = f"o {tr['de']} já tinha recebido outra em {repos:%d/%m}; a falta do {tr['para']} foi resolvida pela FAB"
        elif tr["de"] in P:
            efeito = "o " + tr["de"] + " negativa pela emergência dele, se AIFP ou IPLR"
        else:
            efeito = "não entra na MMAM: o " + tr["de"] + " está fora do contrato"
        for k, l in enumerate(_quebrar_vb(pn, efeito, 170, 9.5)[:3]):
            pn.texto(820, yy + 24 + 13 * k, l, 9.5, 400)
        yy += row
    return (30 + row * len(trocas)) * pn.k


def _quebrar_vb(pn, txt, larg_vb, tam, peso=400, italico=False):
    linhas, atual = [], ""
    for w in str(txt).split():
        tent = (atual + " " + w).strip()
        if atual and pn.largura_texto(tent, tam, peso, italico) > larg_vb:
            linhas.append(atual)
            atual = w
        else:
            atual = tent
    return linhas + ([atual] if atual else [])


def painel_momentos(slide, x, y, largura_px, mom):
    """Momentos da troca, em colunas, com os aviões desenhados (JSON do mês)."""
    anvs, cols = mom["aeronaves"], mom["momentos"]
    W, ncol = 1000, len(mom["momentos"])
    col_w = (W - 24 - 9 * (ncol - 1)) / ncol
    row_h = 96
    row_y = {a: 100 + i * row_h for i, a in enumerate(anvs)}
    base_cont = 100 + row_h * len(anvs) - 32
    pn = Painel(slide, x, y, largura_px, W)
    for i, c in enumerate(cols):
        cx = 12 + i * (col_w + 9)
        pn.linha(cx, 8, cx + col_w, 8, INK, 1.4)
        pn.texto(cx, 30, c["data"], 17, 700)
        for k, l in enumerate(c["legenda"][:2]):
            pn.texto(cx, 48 + 14 * k, l, 10.5, 400, MUTED)
        for a in anvs:
            yy = row_y[a]
            tipo, txt = c["estado"][a]
            if tipo == "teste":
                pn.aviao(cx + 2, yy, TEAL, 1.0, "hachT")
            elif tipo == "aguarda":
                pn.aviao(cx + 2, yy, MUTED, 1.0, "hach")
            else:
                pn.aviao(cx + 2, yy, TEAL if tipo == "com" else VINHO)
            pn.texto(cx + 80, yy + 14, f"FAB {a}", 12.5, 700)
            for k, linha in enumerate(txt.split("|")):
                pn.texto(cx + 80, yy + 30 + k * 13, linha, 9.6, 400, VINHO if tipo == "sem" and k == 0 else INK)
        if c.get("seta"):
            de, para, rot = c["seta"]
            xa = cx + 36
            if de not in row_y:
                y1, y2 = 70, row_y[para] - 4
                pn.texto(xa + 9, 86, de, 9.5, 700)
            else:
                y1, y2 = row_y[de] + 46, row_y[para] - 4
                pn.texto(xa + 9, (y1 + y2) / 2 + 4, rot, 9.2, 600)
            pn.linha(xa, y1, xa, y2, INK, 1.6, seta=True)
        n = sum(1 for a in anvs if c["estado"][a][0] == "sem")
        pn.linha(cx, base_cont, cx + col_w, base_cont, GRID, 1)
        pn.texto(cx, base_cont + 30, str(n), 22, 700, VINHO if n else TEAL)
        rot = c.get("rodape") or ("avião sem a peça" if n == 1 else "aviões sem a peça")
        for k, l in enumerate(rot.split("|")):
            pn.texto(cx + 24, base_cont + 24 + 14 * k, l, 10, 400, MUTED)
    return (base_cont + 48) * pn.k


def _layout_ficha(pn, ctx, a):
    """Posição dos motivos (em itálico) e das observações embaixo de cada um."""
    dias, ult, ini_mes, MOT = ctx["dias"], ctx["ult"], ctx["ini"], ctx["MOT"]
    W, LX, RX = 1000, 330, 975
    dw = (RX - LX) / dias
    xd = lambda d: LX + (d - ini_mes).days * dw  # noqa: E731
    OBSa = ctx["OBS"][a]
    trechos = []
    for d in range(1, min(ult, dias) + 1):
        mt = MOT[a].get(d)
        ob = OBSa.get(d, "")
        if mt and trechos and trechos[-1][2] == mt and trechos[-1][3] == ob and trechos[-1][1] == d - 1:
            trechos[-1][1] = d
        elif mt:
            trechos.append([d, d, mt, ob])
    ocupado, saida, vistas = [], [], set()
    for d0, d1, mt, ob in trechos:
        x0 = xd(ini_mes + timedelta(days=d0 - 1))
        if ob and ob in vistas:
            ob = "mesma observação do trecho anterior"
        vistas.add(ob)
        larg_disp = max(W - 6 - x0, 230)
        ob_l = _quebrar_vb(pn, ob, larg_disp, 7.4) if ob else []
        if len(ob_l) > 2:
            ob_l = ob_l[:2]
            while ob_l[1] and pn.largura_texto(ob_l[1] + "…", 7.4) > larg_disp:
                ob_l[1] = ob_l[1][:-1]
            ob_l[1] = ob_l[1].rstrip() + "…"
        larg = max([pn.largura_texto(mt, 8, 600, True)] + [pn.largura_texto(l, 7.4) for l in ob_l]) + 10
        xt = min(x0 + 2, W - 4 - larg + 10)
        linha = 0
        while any(l == linha and not (xt >= b or xt + larg <= a_) for a_, b, l in ocupado):
            linha += 1
        ocupado.append((xt, xt + larg, linha))
        saida.append((d0, d1, mt, ob_l, linha, x0, xt))
    return saida


def painel_ficha(slide, x, y, largura_px, ctx, a, e_anv, rotulo=None, medir=False):
    """Ficha do avião: AIFP/IPLR em aberto × negativado, motivos e linha do tempo."""
    dias, ult, ini_mes, NEG, ABERTA, per, trocas = (ctx[k] for k in ("dias", "ult", "ini", "NEG", "ABERTA", "per", "trocas"))
    W, LX, RX = 1000, 330, 975
    dw = (RX - LX) / dias
    xd = lambda d: LX + (d - ini_mes).days * dw  # noqa: E731
    row = 12
    pn = Painel(slide, x, y, largura_px, W)
    trechos = _layout_ficha(pn, ctx, a)
    nlin = 1 + max([l for *_, l, _, _ in trechos], default=-1)
    top = 74 + 30 * nlin + 4 if nlin else 80
    H = top + row * len(e_anv) + 8
    if medir:
        return H * pn.k
    pn.linha(10, 4, RX, 4, INK, 1.2)
    pn.texto(10, 22, f"FAB {a}", 14, 700)
    pn.texto(80, 22, rotulo or f"{ctx['base'][a]}, {len(e_anv)} emergências no mês, {len(NEG[a])} dias negativados", 9.5, 400, MUTED)
    grupos = {}
    for tr in trocas:
        if a in (tr["de"], tr["para"]) and tr["data"].month == ini_mes.month and tr["data"].year == ini_mes.year:
            xx = xd(tr["data"])
            pn.linha(xx, 32, xx, 68, INK, 1, tracejado=(2, 2))
            chave = f"peça para o {tr['para']}" if a == tr["de"] else f"peça do {tr['de']}"
            grupos.setdefault(chave, []).append(f"{tr['data']:%d/%m}")
    if grupos:
        partes = []
        for chave, datas in grupos.items():
            ds = datas[0] if len(datas) == 1 else ", ".join(datas[:-1]) + " e " + datas[-1]
            partes.append(f"{ds}: {chave}")
        pn.texto(RX, 22, "Trocas: " + "; ".join(partes), 8.6, 600, INK, "end")
    for d in (1, 7, 14, 21, 28):
        pn.texto(xd(ini_mes + timedelta(days=d - 1)) + dw / 2, 35, f"{d:02d}", 8, 600, MUTED, "middle")
    pn.texto(LX - 6, 48, "AIFP/IPLR em aberto", 8.5, 600, MUTED, "end")
    pn.texto(LX - 6, 64, "Negativado na MMAM", 8.5, 600, MUTED, "end")
    for d in range(1, dias + 1):
        xx = xd(ini_mes + timedelta(days=d - 1))
        if d > ult:
            for yy in (39, 55):
                pn.ret(xx + 1, yy, dw - 2, 12, None, CINZA, 1, tracejado=(2, 2))
            continue
        pn.ret(xx + 1, 39, dw - 2, 12, VINHO_L if d in ABERTA[a] else CLARO)
        pn.ret(xx + 1, 55, dw - 2, 12, VINHO if d in NEG[a] else CLARO)
    for d0, d1, mt, ob_l, linha, x0, xt in trechos:
        x1 = xd(ini_mes + timedelta(days=d1 - 1)) + dw
        yb = 69 + 30 * linha
        pn.linha(x0 + 1, yb, x0 + 1, yb + 2, MUTED, 0.8)
        pn.linha(x0 + 1, yb + 2, x1 - 1, yb + 2, MUTED, 0.8)
        pn.linha(x1 - 1, yb + 2, x1 - 1, yb, MUTED, 0.8)
        pn.texto(xt, yb + 10, mt, 8, 600, MUTED, italico=True)
        for k, l in enumerate(ob_l):
            pn.texto(xt, yb + 18.5 + 8.6 * k, l, 7.4, 400, INK)
    yy = top
    fim_mes = ini_mes + timedelta(days=dias - 1)
    for _, r in e_anv.iterrows():
        num = r.numero_emergencia
        conta = r.tpemg in ("AIFP", "IPLR") and str(r.estoque).strip() == "Não"
        nome = nome_item(r.nomenclatura)
        if r.ab < ini_mes:
            nome += f" (desde {r.ab:%d/%m})"
        pn.texto(10, yy + 9.5, num, 8.8, 600)
        pn.texto(88, yy + 9.5, nome[:36], 8.8, 400)
        regra = r.tpemg if r.tpemg == "ANCE" or conta else f"{r.tpemg}, estoque FAB"
        pn.texto(LX - 6, yy + 9.5, regra, 8.2, 400, MUTED, "end")
        i0 = max(r.ab, ini_mes)
        f0 = (r.fim - timedelta(days=1)) if pd.notna(r.fim) else fim_mes
        f0 = min(f0, fim_mes)
        cor = VINHO if conta else MUTED
        xa0, xb0 = xd(i0), xd(f0) + dw
        if f0 >= i0:
            pn.ret(xa0 + 0.5, yy + 3, max(xb0 - xa0 - 1, 2), 7, (255, 255, 255), cor, 0.9)
        # cheio só nos dias que contaram (período da emergência ∩ dias negativados do avião)
        for p0, p1 in per.get((num, a), []):
            dia = p0
            while dia <= p1:
                if dia.month == ini_mes.month and dia.day in NEG[a]:
                    fim_run = dia
                    while (fim_run + timedelta(days=1)) <= p1 and (fim_run + timedelta(days=1)).day in NEG[a] \
                            and (fim_run + timedelta(days=1)).month == ini_mes.month:
                        fim_run += timedelta(days=1)
                    pa, pb = xd(dia), xd(fim_run) + dw
                    pn.ret(pa + 0.5, yy + 3, pb - pa - 1, 7, VINHO)
                    dia = fim_run
                dia += timedelta(days=1)
        if pd.isna(r.fim) or r.fim > fim_mes:
            pn.poligono([(xb0 + 1, yy + 3), (xb0 + 6, yy + 6.5), (xb0 + 1, yy + 10)], fill=cor)
        yy += row
    return H * pn.k


def estado_dias(c, a):
    """{date: 'neg' | 'aberta' | 'mont' | None} de um avião no mês do contexto `c`."""
    ctx = c["ctx"]
    saida = {}
    pontuado = a in ctx["P"]
    for d in range(1, c["dias"] + 1):
        dia = date(c["ano"], c["mes"], d)
        if not pontuado or d > c["ult"]:
            saida[dia] = None
        elif d in ctx["NEG"][a]:
            saida[dia] = "neg"
        elif d in ctx["ABERTA"][a]:
            saida[dia] = "aberta"
        else:
            saida[dia] = "mont"
    return saida


def painel_dois_meses(slide, x, y, largura_px, linhas, datas, rot_meses, row=14.5):
    """Faixa de dias que atravessa a virada do mês (fim do mês anterior + mês atual).
    linhas: [(base, matricula, {date: estado}, (dias_neg_mes_anterior, dias_neg_mes))]
    rot_meses: (nome do mês anterior, nome do mês)."""
    W, LX, RX = 1000, 150, 905
    n = len(datas)
    dw = (RX - LX) / n
    topo = 36
    H = topo + row * len(linhas) + 34
    pn = Painel(slide, x, y, largura_px, W)
    virada = next((i for i, d in enumerate(datas) if d.day == 1 and i > 0), None)
    if virada is not None:
        pn.texto(LX + virada * dw / 2, 10, rot_meses[0], 9, 700, MUTED, "middle")
        pn.texto(LX + virada * dw + (n - virada) * dw / 2, 10, rot_meses[1], 9, 700, INK, "middle")
    for i, d in enumerate(datas):
        if d.day in (1, 7, 14, 21, 28) or i == 0 or i == n - 1:
            pn.texto(LX + i * dw + dw / 2, 27, f"{d.day:02d}", 7.6, 600, MUTED, "middle")
    pn.texto(RX + 22, 27, rot_meses[0][:3], 8, 600, MUTED, "middle")
    pn.texto(RX + 62, 27, rot_meses[1][:3], 8, 600, INK, "middle")
    yy = topo
    base_ant = None
    for base, a, estados, (n_ant, n_at) in linhas:
        if base != base_ant:
            pn.linha(10, yy, RX + 80, yy, GRID, 1)
            pn.texto(10, yy + row / 2 + 3.5, base, 9, 700, MUTED)
            base_ant = base
        pn.texto(LX - 8, yy + row / 2 + 3.75, f"FAB {a}", 9.6, 700, INK, "end")
        for i, d in enumerate(datas):
            st = estados.get(d)
            xx = LX + i * dw
            if st is None:
                pn.ret(xx + 1, yy + 2, dw - 2, row - 3, None, CINZA, 1, tracejado=(2, 2))
                continue
            fill = VINHO if st == "neg" else ("hachV" if st == "aberta" else CLARO)
            pn.ret(xx + 1, yy + 2, dw - 2, row - 3, fill)
        pn.texto(RX + 22, yy + row / 2 + 3.75, str(n_ant) if n_ant else "–", 9.6, 700 if n_ant else 400,
                 VINHO if n_ant else MUTED, "middle")
        pn.texto(RX + 62, yy + row / 2 + 3.75, str(n_at) if n_at else "–", 9.6, 700 if n_at else 400,
                 VINHO if n_at else MUTED, "middle")
        yy += row
    if virada is not None:
        xv = LX + virada * dw
        pn.linha(xv, 16, xv, yy + 4, INK, 1.4)
    pn.linha(10, yy + 2, RX + 80, yy + 2, INK, 1)
    pn.texto(LX - 8, yy + 20, "negativados no dia", 9, 600, MUTED, "end")
    for i, d in enumerate(datas):
        k = sum(1 for *_, est, _ in linhas if est.get(d) == "neg")
        pn.texto(LX + i * dw + dw / 2, yy + 20, str(k) if k else "", 8.5, 600, VINHO, "middle")
    return H * pn.k
