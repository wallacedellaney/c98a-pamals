"""
Montagem de aeronaves — dentro da RAC (2026-12-11, pedido do Wallace).

Aeronaves que a intenção é montar (dentro ou fora do contrato). Tela SIMPLES
(pedido do Wallace, 11/12/2026): os PNs que faltam, a quantidade que falta, a
linha de evolução ao longo do tempo e "o que já tem" de cada item — orçamento
solicitado, VEE ONE deve. Ver 00_Instrucoes/montagem_aeronaves.md.

Regras (decididas com o Wallace em 11/12/2026):
* TODOS os PNs que faltam entram na lista e no percentual (consumível e
  reparável). O reparável fica de fora só da cobrança à VEE ONE.
* % de montagem = PNs já supridos ÷ todos os PNs que já faltaram desde
  06/07/2026 (início do histórico da RAC). A lista cresce conforme a aeronave
  é desmontada/inspecionada, por isso não dá para usar só "o que falta hoje".
* "O que já tem" é só registro do que existe — "orçamento solicitado", "VEE
  ONE deve". NÃO quer dizer que o item vai vir de lá, e coluna vazia não quer
  dizer que nada foi feito.
* "VEE ONE deve" = devoluções do Contrato 005 com situação "Pendente" e
  categoria C (só consumível), pelo PN. Quando o mesmo PN falta em mais de
  uma aeronave, a dívida vai primeiro para a de maior prioridade (campo
  "prioridade" da configuração; 2728 antes do 2730, por estar no contrato).
* Valores em US$ = preço unitário do SILOMS (aba Relat. SILOMS) — só
  referência interna, na tela; não vai para o PDF.
* Estoque SILOMS (U8): relatório "relatorio-siloms-stock-*" mais recente do
  Drive, com a data "Obtido em" sempre junto ("tem aqui, e a data" — pedido do
  Wallace em 11/12/2026). Regra do Wallace: "só conseguimos coisas do TSAU
  utilizável; TSAM não está disponível; TSAU2 não sei, ESUP talvez — deixa
  escrito". Em "O que já tem": "Disponível no TSAU" (utilizável do TSAU, por
  unidade) e, à parte, "A confirmar" com o utilizável dos outros setores
  (TSAU2, ESUP, SUTI…), cada quantidade com o setor. TSAM fica de fora.
* Quando o Ramon criar a planilha de origem, ela entra como fonte da coluna
  "O que já tem" (ver instruções).
"""

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from coordenadoria.components.paleta import (
    AMBER, CYAN, STATUS, SECONDARY, PANEL, LINE, INK, BG, FONTE_MONO, layout_grafico,
)

CHAVE_SELECIONADA = "rac_montagem_selecionada"
INICIO_HISTORICO = "06/07/2026"
SEM_REGISTRO = "—"
NOME_CATEGORIA = {"C": "Consumível", "R": "Reparável", "T": "Reparável (T)", "?": "Sem categoria"}


# ---------------------------------------------------------------- cálculo

def chave_pn(valor):
    return str(valor).strip().upper().replace(" ", "")


def _mapa_categorias(montagem):
    """PN normalizado -> categoria, na ordem: aba Pns da RAC, depois SILOMS,
    depois devoluções do 005 (a última que escreve vence)."""
    mapa = {}
    dev = montagem.get("devolucoes")
    if dev is not None and not dev.empty and "categoria" in dev:
        for pn, cat in zip(dev["part_number"], dev["categoria"]):
            if pd.notna(cat):
                mapa[chave_pn(pn)] = str(cat).strip().upper()
    sil = montagem.get("siloms")
    if sil is not None and not sil.empty and "categoria" in sil:
        for pn, cat in zip(sil["pn"], sil["categoria"]):
            if pd.notna(cat):
                mapa[chave_pn(pn)] = str(cat).strip().upper()
    cats = montagem.get("categorias")
    if cats is not None and not cats.empty:
        for pn, cat in zip(cats["pn"], cats["categoria"]):
            if pd.notna(cat) and str(cat).strip():
                mapa[chave_pn(pn)] = str(cat).strip().upper()
    return mapa


def _divida_vee(montagem):
    """Devoluções pendentes de consumível, por PN: quantidade total e as linhas."""
    dev = montagem.get("devolucoes")
    if dev is None or dev.empty:
        return {}, pd.DataFrame()
    pend = dev[(dev["status"].astype(str).str.strip() == "Pendente")
               & (dev["categoria"].astype(str).str.strip().str.upper() == "C")].copy()
    pend["pn_chave"] = pend["part_number"].map(chave_pn)
    pend["quantidade"] = pd.to_numeric(pend["quantidade"], errors="coerce").fillna(0)
    total = pend.groupby("pn_chave")["quantidade"].sum().to_dict()
    return total, pend


def _orcamentos_por_pn(config_aeronave):
    """PN -> (número do orçamento, quantidade, valor R$) para a aeronave."""
    resultado = {}
    for orc in config_aeronave.get("orcamentos", []) or []:
        for item in orc.get("itens", []) or []:
            k = chave_pn(item.get("pn"))
            numero, qtd, valor = resultado.get(k, (orc.get("numero"), 0, 0.0))
            resultado[k] = (numero, qtd + int(item.get("qtd") or 0), valor + float(item.get("valor_total_brl") or 0))
    return resultado


def _valor_siloms(montagem):
    sil = montagem.get("siloms")
    if sil is None or sil.empty or "valor_unit_usd" not in sil:
        return {}
    s = sil.copy()
    s["pn_chave"] = s["pn"].map(chave_pn)
    s["valor_unit_usd"] = pd.to_numeric(s["valor_unit_usd"], errors="coerce")
    s = s[s["valor_unit_usd"] > 0]
    return s.groupby("pn_chave")["valor_unit_usd"].max().to_dict()


def data_estoque(montagem):
    """Data do relatório de estoque ("Obtido em"), só a data (dd/mm/aaaa)."""
    obtido = str((montagem.get("estoque_meta") or {}).get("obtido_em") or "").strip()
    return obtido.split(" ")[0] if obtido else ""


def _estoque_por_pn(montagem):
    """PN -> {"util": {unidade: qtd}, "conf": {"unidade setor": qtd}, "rep": {unidade: qtd}}.
    "util" = disponível = setor TSAU com saldo "Utilizável" (regra do Wallace).
    "conf" = utilizável em outro setor (TSAU2, ESUP, SUTI…) — a confirmar.
    "rep" = estoque de reparo (setor TSAM) — não disponível, só contagem."""
    est = montagem.get("estoque")
    if est is None or est.empty:
        return {}
    e = est.copy()
    e["pn_chave"] = e["pn"].map(chave_pn)
    e["quantidade"] = pd.to_numeric(e["quantidade"], errors="coerce").fillna(0)
    e = e[e["quantidade"] > 0]
    mapa = {}
    setor = e["setor"].astype(str).str.strip().str.upper()
    utilizavel = e["tipo_saldo"].astype(str).str.lower().str.startswith("utiliz")
    e["grupo"] = None
    e.loc[utilizavel & ~setor.str.startswith("TSAM"), "grupo"] = "conf"
    e.loc[(setor == "TSAU") & utilizavel, "grupo"] = "util"
    e.loc[setor.str.startswith("TSAM"), "grupo"] = "rep"
    e = e[e["grupo"].notna()]
    e["local"] = e["unidade"].astype(str)
    e.loc[e["grupo"] == "conf", "local"] = e["unidade"].astype(str) + " " + setor
    for (k, grupo, local), qtd in e.groupby(["pn_chave", "grupo", "local"])["quantidade"].sum().items():
        mapa.setdefault(k, {"util": {}, "conf": {}, "rep": {}})[grupo][str(local)] = int(qtd)
    return mapa


def _texto_estoque(por_unidade):
    ordem = sorted(por_unidade.items(), key=lambda kv: (-kv[1], kv[0]))
    return " · ".join(f"{u} {q}" for u, q in ordem)


def calcular_programa(config, pendencias, historico, montagem):
    """Calcula todas as aeronaves do programa de uma vez (a dívida da VEE ONE
    é repartida entre elas pela prioridade). Devolve {matricula: resultado}."""
    if not config or not config.get("aeronaves"):
        return {}
    aeronaves_cfg = sorted(config["aeronaves"], key=lambda a: a.get("prioridade", 99))
    categorias = _mapa_categorias(montagem)
    divida_total, divida_linhas = _divida_vee(montagem)
    saldo_divida = dict(divida_total)
    valores = _valor_siloms(montagem)
    estoque = _estoque_por_pn(montagem)
    dt_estoque = data_estoque(montagem)

    pend = pendencias.copy()
    pend["matricula"] = pend["matricula"].astype(str)
    pend["pn_chave"] = pend["pn"].map(chave_pn)
    hist = historico.copy() if historico is not None else pd.DataFrame()
    if not hist.empty:
        hist["matricula"] = hist["matricula"].astype(str)
        hist["pn_chave"] = hist["pn"].map(chave_pn)
        hist["data"] = pd.to_datetime(hist["data"]).dt.normalize()

    sil = montagem.get("siloms")
    resultados = {}
    for cfg in aeronaves_cfg:
        matricula = str(cfg["matricula"])
        atuais = pend[pend["matricula"] == matricula].copy()
        atuais["categoria"] = atuais["pn_chave"].map(categorias).fillna("?")
        orc_pn = _orcamentos_por_pn(cfg)

        linhas = []
        for _, r in atuais.sort_values(["quantidade_faltante", "pn"], ascending=[False, True]).iterrows():
            k = r["pn_chave"]
            qtd = int(r["quantidade_faltante"])
            consumivel = r["categoria"] == "C"
            vee = 0
            if consumivel and saldo_divida.get(k, 0) > 0:
                vee = int(min(qtd, saldo_divida[k]))
                saldo_divida[k] -= vee
            orc_numero, orc_qtd, orc_valor = orc_pn.get(k, (None, 0, 0.0))
            tem = []
            if orc_qtd:
                tem.append(f"Orçamento {orc_numero} solicitado ({orc_qtd} un.)")
            if vee:
                tem.append(f"VEE ONE deve {vee} un.")
            est = estoque.get(k, {"util": {}, "conf": {}, "rep": {}})
            if est["util"]:
                tem.append(f"Disponível no TSAU: {_texto_estoque(est['util'])}")
            if est["conf"]:
                tem.append(f"A confirmar (outros setores): {_texto_estoque(est['conf'])}")
            alerta = ""
            if divida_total.get(k, 0) > 0 and orc_qtd > 0 and consumivel:
                alerta = f"Está no Orçamento {orc_numero} e a VEE ONE já deve este PN"
            emg = pd.DataFrame()
            if sil is not None and not sil.empty:
                emg = sil[(sil["matricula"].astype(str) == matricula) & (sil["pn"].map(chave_pn) == k)]
            valor_unit = valores.get(k)
            linhas.append({
                "pn": r["pn"], "nomenclatura": r["nomenclatura"], "quantidade_faltante": qtd,
                "categoria": r["categoria"], "consumivel": consumivel,
                "o_que_tem": " · ".join(tem) if tem else SEM_REGISTRO,
                "vee_deve": vee, "vee_deve_total_pn": int(divida_total.get(k, 0)),
                "orcamento": orc_numero if orc_qtd else None, "orcamento_qtd": orc_qtd,
                "orcamento_valor_brl": orc_valor if orc_qtd else None,
                "alerta": alerta,
                "estoque_util": sum(est["util"].values()), "estoque_conf": sum(est["conf"].values()),
                "estoque_rep": sum(est["rep"].values()),
                "emergencias": ", ".join(emg["emergencia"].astype(str)) if not emg.empty else "",
                "situacao_emergencia": ", ".join(sorted(set(emg["situacao_emergencia"].dropna().astype(str))))
                if not emg.empty and "situacao_emergencia" in emg else "",
                "valor_unit_usd": valor_unit,
                "valor_total_usd": valor_unit * qtd if valor_unit else None,
                "pn_chave": k,
            })
        colunas = ["pn", "nomenclatura", "quantidade_faltante", "categoria", "consumivel", "o_que_tem",
                   "vee_deve", "vee_deve_total_pn", "orcamento", "orcamento_qtd", "orcamento_valor_brl", "alerta",
                   "estoque_util", "estoque_conf", "estoque_rep",
                   "emergencias", "situacao_emergencia", "valor_unit_usd", "valor_total_usd", "pn_chave"]
        itens = pd.DataFrame(linhas, columns=colunas)
        itens["valor_total_usd"] = pd.to_numeric(itens["valor_total_usd"], errors="coerce")

        # Histórico: todos os PNs que já faltaram (acumulado) x faltando em cada dia.
        serie = []
        identificados = set(itens["pn_chave"])
        nomes = dict(zip(itens["pn_chave"], itens["nomenclatura"]))
        pn_texto = dict(zip(itens["pn_chave"], itens["pn"]))
        ultima_vez = {}
        if not hist.empty:
            h = hist[hist["matricula"] == matricula]
            acumulado = set()
            anterior = None
            for data, dia in h.groupby("data"):
                faltando = set(dia["pn_chave"])
                # entre um registro e o seguinte: PNs que passaram a faltar (canibalizados /
                # achados na inspeção) e PNs que saíram da lista (supridos)
                entraram = len(faltando - anterior) if anterior is not None else 0
                sairam = len(anterior - faltando) if anterior is not None else 0
                anterior = faltando
                acumulado |= faltando
                for _, r in dia.iterrows():
                    nomes.setdefault(r["pn_chave"], r["nomenclatura"])
                    pn_texto.setdefault(r["pn_chave"], r["pn"])
                    ultima_vez[r["pn_chave"]] = data
                serie.append({
                    "data": data, "faltando": len(faltando), "unidades": int(dia["quantidade_faltante"].sum()),
                    "identificados": len(acumulado), "entraram": entraram, "sairam": sairam,
                    "pct": 100 * (len(acumulado) - len(faltando)) / len(acumulado) if acumulado else None,
                })
            identificados |= acumulado
        supridos_chaves = identificados - set(itens["pn_chave"])
        supridos = pd.DataFrame([
            {"pn": pn_texto.get(k, k), "nomenclatura": nomes.get(k, ""),
             "categoria": NOME_CATEGORIA.get(categorias.get(k, "?"), categorias.get(k, "?")),
             "ultima_vez_faltando": ultima_vez.get(k)}
            for k in sorted(supridos_chaves)
        ], columns=["pn", "nomenclatura", "categoria", "ultima_vez_faltando"])
        serie_df = pd.DataFrame(serie, columns=["data", "faltando", "unidades", "identificados", "entraram", "sairam", "pct"])

        n_ident = len(identificados)
        n_falta = len(itens)
        cons = itens[itens["consumivel"] == True]  # noqa: E712
        resultados[matricula] = {
            "config": cfg, "programa_config": config, "itens": itens,
            "supridos": supridos, "serie": serie_df,
            "pct": 100 * (n_ident - n_falta) / n_ident if n_ident else None,
            "identificados": n_ident, "supridos_n": len(supridos_chaves), "faltam": n_falta,
            "unidades_faltam": int(itens["quantidade_faltante"].sum()),
            "consumiveis_faltam": len(cons), "reparaveis_faltam": n_falta - len(cons),
            "pns_orcamento": int((itens["orcamento_qtd"] > 0).sum()),
            "un_orcamento": int(itens["orcamento_qtd"].clip(upper=itens["quantidade_faltante"]).sum()),
            "pns_vee": int((itens["vee_deve"] > 0).sum()), "un_vee": int(itens["vee_deve"].sum()),
            "pns_sem_registro": int((itens["o_que_tem"] == SEM_REGISTRO).sum()),
            "pns_estoque": int((itens["estoque_util"] > 0).sum()), "data_estoque": dt_estoque,
            "pns_estoque_confirmar": int(((itens["estoque_util"] == 0) & (itens["estoque_conf"] > 0)).sum()),
            "estimativa_usd": float(itens["valor_total_usd"].fillna(0).sum()),
            "sem_preco": int(itens["valor_total_usd"].isna().sum()),
            "alertas": itens[itens["alerta"] != ""],
            "divida_linhas": divida_linhas,
        }
    return resultados


# ---------------------------------------------------------------- visual

def _fmt_usd(v):
    return "US$ " + f"{v:,.0f}".replace(",", ".")


def _fmt_brl(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _anel(pct, tamanho=132, espessura=11):
    """Medidor circular em SVG (identidade Torre de Controle: âmbar sobre painel escuro)."""
    raio = (tamanho - espessura) / 2
    circ = 2 * 3.14159265 * raio
    valor = 0 if pct is None else max(0.0, min(100.0, pct))
    cor = STATUS["good"] if valor >= 99.5 else (CYAN if valor >= 60 else AMBER)
    texto = "—" if pct is None else f"{valor:.0f}%"
    c = tamanho / 2
    return (
        f'<svg width="{tamanho}" height="{tamanho}" viewBox="0 0 {tamanho} {tamanho}" class="mtg-anel">'
        f'<circle cx="{c}" cy="{c}" r="{raio}" fill="none" stroke="{LINE}" stroke-width="{espessura}"/>'
        f'<circle cx="{c}" cy="{c}" r="{raio}" fill="none" stroke="{cor}" stroke-width="{espessura}" '
        f'stroke-linecap="round" stroke-dasharray="{circ * valor / 100:.1f} {circ:.1f}" '
        f'transform="rotate(-90 {c} {c})" style="filter: drop-shadow(0 0 6px {cor}88);"/>'
        f'<text x="50%" y="48%" text-anchor="middle" dominant-baseline="middle" fill="{INK}" '
        f'font-family="{FONTE_MONO}" font-size="{tamanho * 0.24:.0f}" font-weight="700">{texto}</text>'
        f'<text x="50%" y="68%" text-anchor="middle" fill="{SECONDARY}" font-family="{FONTE_MONO}" '
        f'font-size="{tamanho * 0.085:.0f}" letter-spacing="1.5">MONTADA</text>'
        f'</svg>'
    )


def _estilo():
    st.markdown(
        f"""
        <style>
        .mtg-faixa {{
            border: 1px solid {LINE};
            border-radius: 12px;
            padding: 1rem 1.2rem 0.4rem 1.2rem;
            margin: 0.4rem 0 1.2rem 0;
            background:
              linear-gradient(90deg, {AMBER}14 0%, transparent 35%),
              repeating-linear-gradient(0deg, transparent 0 23px, {LINE}55 23px 24px),
              {PANEL};
        }}
        .mtg-titulo {{
            font-family: {FONTE_MONO};
            font-size: 0.78rem; letter-spacing: 0.22em; color: {AMBER};
            text-transform: uppercase; font-weight: 700;
            display: flex; align-items: center; gap: 0.6rem;
        }}
        .mtg-titulo::before {{
            content: ""; width: 8px; height: 8px; border-radius: 50%;
            background: {AMBER}; box-shadow: 0 0 8px {AMBER};
        }}
        .mtg-sub {{ color: {SECONDARY}; font-size: 0.85rem; margin: 0.2rem 0 0.8rem 0; }}
        .mtg-card {{
            display: flex; gap: 1rem; align-items: center;
            background: {BG}cc; border: 1px solid {LINE}; border-radius: 10px;
            padding: 0.8rem 1rem; margin-bottom: 0.4rem;
        }}
        .mtg-card .mtg-info {{ flex: 1; min-width: 0; }}
        .mtg-mat {{ font-family: {FONTE_MONO}; font-size: 1.35rem; font-weight: 700; color: {INK}; letter-spacing: 0.04em; }}
        .mtg-selo {{
            display: inline-block; font-size: 0.62rem; font-weight: 700; letter-spacing: 0.08em;
            padding: 0.12rem 0.5rem; border-radius: 3px; text-transform: uppercase; margin-left: 0.4rem;
            vertical-align: middle;
        }}
        .mtg-selo.dentro {{ background: {CYAN}22; color: {CYAN}; border: 1px solid {CYAN}55; }}
        .mtg-selo.fora {{ background: {STATUS['critical']}22; color: {STATUS['critical']}; border: 1px solid {STATUS['critical']}55; }}
        .mtg-obj {{ color: {SECONDARY}; font-size: 0.85rem; margin: 0.15rem 0 0.5rem 0; }}
        .mtg-linha {{ font-family: {FONTE_MONO}; font-size: 0.82rem; color: {INK}; line-height: 1.7; }}
        .mtg-linha b {{ color: {AMBER}; }}
        .mtg-linha .c {{ color: {CYAN}; font-weight: 700; }}
        .mtg-linha .r {{ color: {STATUS['critical']}; font-weight: 700; }}
        .mtg-barra {{ height: 6px; border-radius: 3px; background: {LINE}; overflow: hidden; display: flex; margin-top: 0.35rem; }}
        .mtg-barra span {{ display: block; height: 100%; }}
        .mtg-kpis {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.6rem; flex: 1; }}
        .mtg-kpi {{ background: {BG}cc; border: 1px solid {LINE}; border-radius: 8px; padding: 0.55rem 0.75rem; }}
        .mtg-kpi .v {{ font-family: {FONTE_MONO}; font-size: 1.5rem; font-weight: 700; color: {INK}; }}
        .mtg-kpi .l {{ font-size: 0.66rem; letter-spacing: 0.1em; text-transform: uppercase; color: {SECONDARY}; }}
        .mtg-kpi.ok .v {{ color: {STATUS['good']}; }}
        .mtg-kpi.at .v {{ color: {AMBER}; }}
        .mtg-alerta {{
            border: 1px solid {AMBER}66; border-left: 3px solid {AMBER}; border-radius: 8px;
            background: {AMBER}10; padding: 0.6rem 0.9rem; font-size: 0.88rem; margin: 0.4rem 0 0.8rem 0;
        }}
        .mtg-pn {{
            border: 1px solid {CYAN}55; border-radius: 10px; background: {BG}cc; padding: 0.9rem 1.1rem; margin-top: 0.6rem;
        }}
        .mtg-pn h4 {{ font-family: {FONTE_MONO}; color: {CYAN}; margin: 0 0 0.3rem 0; font-size: 1.05rem; }}
        .mtg-pn .g {{ display: grid; grid-template-columns: 170px 1fr; gap: 0.25rem 0.8rem; font-size: 0.88rem; }}
        .mtg-pn .g div:nth-child(odd) {{ color: {SECONDARY}; }}
        @media (max-width: 760px) {{
            .mtg-card {{ flex-direction: column; align-items: flex-start; }}
            .mtg-kpis {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )



def _selo(contrato):
    fora = str(contrato).lower().startswith("fora")
    return f'<span class="mtg-selo {"fora" if fora else "dentro"}">{html.escape(str(contrato))}</span>'


def _dados_programa(dados):
    montagem = dados.get("montagem") or {}
    config = montagem.get("config")
    if not config:
        return None, montagem
    return calcular_programa(config, dados["rac_pendencias"], dados.get("rac_historico"), montagem), montagem


def _unidades(dados):
    return dict(zip(dados["rac_aeronaves"]["matricula"].astype(str), dados["rac_aeronaves"]["unidade"]))


def _referencia(config, dt_estoque=""):
    """Texto de referência dos dados (pedido do Wallace, 11/12/2026: "fala que são
    as informações disponíveis hoje: base SILOMS trabalhável e a data de hoje";
    e a data do estoque SILOMS, que é outra)."""
    from shared import horario
    base = (config or {}).get("base_referencia") or "base SILOMS trabalhável"
    texto = f"Informações disponíveis em {horario.agora_br().strftime('%d/%m/%Y')} ({base})"
    if dt_estoque:
        texto += f"; estoque SILOMS de {dt_estoque}"
    return texto + "."


def _resumo_linha(r):
    return (
        f'<div class="mtg-linha">faltam <b>{r["faltam"]}</b> PNs ({r["unidades_faltam"]} un.) · '
        f'<b>{r["supridos_n"]}</b> de <b>{r["identificados"]}</b> já supridos<br>'
        f'<span style="color:{AMBER};font-weight:700;">orçamento solicitado: {r["pns_orcamento"]} PNs</span> · '
        f'<span class="c">VEE ONE deve: {r["pns_vee"]} PNs ({r["un_vee"]} un.)</span> · '
        f'<span style="color:{STATUS["good"]};font-weight:700;">disponível no TSAU'
        f'{" (" + r["data_estoque"] + ")" if r["data_estoque"] else ""}: {r["pns_estoque"]} PNs</span></div>'
    )


def painel(dados):
    """Faixa em destaque no topo da RAC com cada aeronave do programa."""
    try:
        programa, montagem = _dados_programa(dados)
    except Exception as e:  # noqa: BLE001 — a RAC continua de pé mesmo se a montagem falhar
        st.warning(f"Montagem de aeronaves indisponível no momento ({e}).")
        return
    if not programa:
        return
    _estilo()
    unidades = _unidades(dados)
    st.markdown(
        '<div class="mtg-faixa"><div class="mtg-titulo">Montagem de aeronaves</div>'
        '<div class="mtg-sub">Aeronaves que a intenção é montar · clique para ver os PNs que faltam, '
        'a evolução e o que já tem de cada item</div></div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(len(programa))
    for col, (matricula, r) in zip(cols, programa.items()):
        cfg = r["config"]
        with col:
            st.markdown(
                f'<div class="mtg-card">{_anel(r["pct"], 116, 10)}<div class="mtg-info">'
                f'<div class="mtg-mat">FAB {matricula}{_selo(cfg.get("contrato", ""))}</div>'
                f'<div class="mtg-obj">{html.escape(str(unidades.get(matricula) or ""))} · {html.escape(cfg.get("objetivo", ""))}</div>'
                f'{_resumo_linha(r)}</div></div>',
                unsafe_allow_html=True,
            )
            if st.button(f"Abrir montagem do FAB {matricula} →", key=f"mtg_abrir_{matricula}", width="stretch"):
                st.session_state[CHAVE_SELECIONADA] = matricula
                st.session_state.pop("mtg_ver_faltantes", None)
                st.rerun()
    _, col_pdf = st.columns([3, 1])
    with col_pdf:
        _botao_pdf(programa, unidades, chave="mtg_pdf_todas")
    if montagem.get("erros"):
        st.caption("Partes sem dados: " + "; ".join(montagem["erros"]))


MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def rotulo_mes(data):
    data = pd.Timestamp(data)
    return f"{MESES_PT[data.month - 1]}/{data.strftime('%y')}"


def marcas_mensais(datas):
    """Primeiro dia de cada mês dentro do período (para o eixo X) e o rótulo em português."""
    inicio, fim = pd.Timestamp(min(datas)), pd.Timestamp(max(datas))
    marcas = [m for m in pd.date_range(inicio.to_period("M").to_timestamp(), fim, freq="MS") if m > inicio]
    marcas = [inicio] + marcas  # o mês de início fica marcado no primeiro registro (ex.: 06/07 = "jul/26")
    return marcas, [rotulo_mes(m) for m in marcas]


def pct_fim_de_mes(serie):
    """% montada no último registro de cada mês: [(rótulo, pct, supridos, já faltaram)]."""
    s = serie.dropna(subset=["pct"]).copy()
    if s.empty:
        return []
    s["mes"] = pd.to_datetime(s["data"]).dt.to_period("M")
    ultimos = s.sort_values("data").groupby("mes").tail(1)
    return [(rotulo_mes(r["data"]), r["pct"], int(r["identificados"] - r["faltando"]), int(r["identificados"]))
            for _, r in ultimos.iterrows()]


def linha_do_tempo_mensal(serie):
    """PNs faltando mês a mês (pedido do Wallace, 11/12/2026: "a quantidade de PNs
    faltando por linha do tempo, que foi aumentando, o pessoal foi canibalizando").
    Uma linha por mês: faltando no fim do mês, quantos passaram a faltar no mês
    (canibalizados ou achados na inspeção), quantos saíram (supridos), unidades e %.
    O primeiro registro (06/07/2026) não conta como "passou a faltar": é o ponto de partida."""
    if serie is None or serie.empty:
        return pd.DataFrame(columns=["mes", "faltando", "entraram", "sairam", "unidades", "pct", "inicio"])
    s = serie.sort_values("data").copy()
    s["periodo"] = pd.to_datetime(s["data"]).dt.to_period("M")
    linhas = []
    for periodo, grupo in s.groupby("periodo"):
        ultimo = grupo.iloc[-1]
        linhas.append({
            "mes": rotulo_mes(ultimo["data"]),
            "faltando": int(ultimo["faltando"]),
            "entraram": int(grupo["entraram"].sum()),
            "sairam": int(grupo["sairam"].sum()),
            "unidades": int(ultimo["unidades"]),
            "pct": float(ultimo["pct"]) if pd.notna(ultimo["pct"]) else None,
            "inicio": None,
        })
    primeiro = s.iloc[0]
    linhas[0]["inicio"] = (pd.Timestamp(primeiro["data"]).strftime("%d/%m/%Y"), int(primeiro["faltando"]))
    return pd.DataFrame(linhas)


def _grafico_evolucao(serie):
    """Duas linhas (pedido do Wallace, 11/12/2026: "tá difícil de ver, os meses estão ruins"):
    PNs que já faltaram (acumulado) e PNs faltando. A faixa entre elas = já supridos.
    Eixo X com um rótulo por mês, em português; eixo Y a partir de zero."""
    s = serie.sort_values("data")
    fig = go.Figure()
    fig.add_scatter(x=s["data"], y=s["faltando"], name="Faltando", mode="lines",
                    line=dict(color=AMBER, width=3, shape="hv"),
                    hovertemplate="%{x|%d/%m/%Y}<br>Faltando: %{y} PNs<extra></extra>")
    fig.add_scatter(x=s["data"], y=s["identificados"], name="Já faltaram (acumulado)", mode="lines",
                    line=dict(color=CYAN, width=2, shape="hv"), fill="tonexty",
                    fillcolor="rgba(79,180,119,0.22)",
                    customdata=(s["identificados"] - s["faltando"]),
                    hovertemplate="%{x|%d/%m/%Y}<br>Já faltaram: %{y} PNs<br>Já supridos: %{customdata}<extra></extra>")
    fig.add_scatter(x=[None], y=[None], name="Já supridos (faixa verde)", mode="markers",
                    marker=dict(color="rgba(79,180,119,0.6)", size=10, symbol="square"))
    marcas, rotulos = marcas_mensais(s["data"])
    ultimo = s.iloc[-1]
    fig.add_annotation(x=ultimo["data"], y=ultimo["faltando"], text=f"{int(ultimo['faltando'])} faltando",
                       showarrow=False, xanchor="left", xshift=6, font=dict(color=AMBER, size=12))
    fig.add_annotation(x=ultimo["data"], y=ultimo["identificados"], text=f"{int(ultimo['identificados'])} já faltaram",
                       showarrow=False, xanchor="left", xshift=6, font=dict(color=CYAN, size=12))
    fig.update_layout(
        yaxis=dict(title="PNs", rangemode="tozero"),
        xaxis=dict(tickvals=marcas, ticktext=rotulos, showgrid=True),
        legend=dict(orientation="h", y=1.14, x=0),
        hovermode="x unified",
    )
    layout_grafico(fig, altura=320)
    fig.update_layout(margin=dict(l=10, r=90, t=36, b=10))
    return fig


def _resumo_estoque_pn(linha):
    util, rep_ = int(linha.get("estoque_util") or 0), int(linha.get("estoque_rep") or 0)
    conf = int(linha.get("estoque_conf") or 0)
    if not util and not rep_ and not conf:
        return "sem saldo no relatório"
    partes = []
    if util:
        partes.append(f"{util} un. disponíveis no TSAU")
    if conf:
        partes.append(f"{conf} un. em outros setores (a confirmar)")
    if rep_:
        partes.append(f"{rep_} un. no TSAM (estoque de reparo, não disponível)")
    return " · ".join(partes) + " (detalhe abaixo)"


def _detalhe_pn(linha, r, dados, matricula):
    k = linha["pn_chave"]
    cat = NOME_CATEGORIA.get(linha["categoria"], linha["categoria"])
    valor = (f'{_fmt_usd(linha["valor_unit_usd"])} / un. (SILOMS)'
             if pd.notna(linha.get("valor_unit_usd")) and linha.get("valor_unit_usd") else "sem preço no SILOMS")
    orc = (f'Orçamento {linha["orcamento"]} solicitado: {int(linha["orcamento_qtd"])} un. · {_fmt_brl(linha["orcamento_valor_brl"])}'
           if linha.get("orcamento") else SEM_REGISTRO)
    if linha["consumivel"]:
        vee = f'{int(linha["vee_deve"])} un. para esta aeronave · {int(linha["vee_deve_total_pn"])} un. pendentes deste PN no total'
    else:
        vee = "Reparável — fora da cobrança de devolução"
    outras = dados["rac_pendencias"].copy()
    outras["matricula"] = outras["matricula"].astype(str)
    outras = outras[(outras["pn"].map(chave_pn) == k) & (outras["matricula"] != matricula)]
    outras_txt = ", ".join(f'FAB {m} ({int(q)})' for m, q in zip(outras["matricula"], outras["quantidade_faltante"])) or SEM_REGISTRO
    campos = [
        ("Nomenclatura", linha["nomenclatura"]),
        ("Categoria", cat),
        ("Falta nesta aeronave", f'{int(linha["quantidade_faltante"])} un.'),
        ("Orçamento", orc),
        ("VEE ONE deve", vee),
        (f'Estoque SILOMS {r["data_estoque"]}'.strip(), _resumo_estoque_pn(linha)),
        ("Emergência SILOMS", f'{linha["emergencias"] or SEM_REGISTRO} {("· " + linha["situacao_emergencia"]) if linha["situacao_emergencia"] else ""}'),
        ("Preço de referência", valor),
        ("Também falta em", outras_txt),
    ]
    corpo = "".join(f"<div>{html.escape(a)}</div><div>{html.escape(str(b))}</div>" for a, b in campos)
    alerta = f'<div class="mtg-alerta">⚠️ {html.escape(linha["alerta"])}</div>' if linha.get("alerta") else ""
    st.markdown(f'<div class="mtg-pn"><h4>PN {html.escape(str(linha["pn"]))}</h4>{alerta}<div class="g">{corpo}</div></div>',
                unsafe_allow_html=True)

    est = (dados.get("montagem") or {}).get("estoque")
    if est is not None and not est.empty:
        linhas_est = est[est["pn"].map(chave_pn) == k]
        if not linhas_est.empty:
            st.caption(f'Estoque SILOMS do PN (relatório obtido em {(dados["montagem"].get("estoque_meta") or {}).get("obtido_em", "")}). '
                       'Disponível = TSAU utilizável. TSAU2, ESUP e outros setores: a confirmar. TSAM: estoque de reparo, não conta.')
            st.dataframe(linhas_est[["unidade", "setor", "tipo_saldo", "quantidade", "cff"]].rename(columns={
                "unidade": "Unidade", "setor": "Setor", "tipo_saldo": "Tipo de saldo", "quantidade": "Quantidade", "cff": "CFF",
            }).sort_values(["Tipo de saldo", "Quantidade"], ascending=[False, False]), hide_index=True, width="stretch")

    dev = r["divida_linhas"]
    if linha["consumivel"] and dev is not None and not dev.empty:
        linhas_dev = dev[dev["pn_chave"] == k]
        if not linhas_dev.empty:
            st.caption("Devoluções pendentes da VEE ONE deste PN (planilha Devoluções do Contrato 005)")
            tabela = linhas_dev[["numero_ordem", "quantidade", "pedido_emg", "anv", "destino", "pedido_envio", "motivo"]].rename(columns={
                "numero_ordem": "Nº", "quantidade": "Qtd", "pedido_emg": "Emergência", "anv": "Aeronave que recebeu",
                "destino": "Destino", "pedido_envio": "Envio", "motivo": "Motivo",
            })
            tabela["Envio"] = pd.to_datetime(tabela["Envio"], errors="coerce", dayfirst=True).dt.strftime("%d/%m/%Y")
            st.dataframe(tabela, hide_index=True, width="stretch")


def detalhe(dados, matricula):
    _estilo()
    if st.button("← Voltar à RAC"):
        st.session_state[CHAVE_SELECIONADA] = None
        st.session_state.pop("mtg_ver_faltantes", None)
        st.rerun()

    programa, _ = _dados_programa(dados)
    r = (programa or {}).get(str(matricula))
    if r is None:
        st.warning("Aeronave fora do programa de montagem ou sem dados.")
        return
    cfg = r["config"]
    unidade = _unidades(dados).get(str(matricula), "")

    col_tit, col_pdf = st.columns([3, 1])
    with col_tit:
        st.markdown(f'<div class="mtg-titulo">Montagem · FAB {matricula}</div>', unsafe_allow_html=True)
    with col_pdf:
        _botao_pdf(programa, {str(matricula): unidade}, so_matricula=str(matricula), chave=f"mtg_pdf_{matricula}")

    kpis = [
        ("Faltam (PNs)", r["faltam"], "at"),
        ("Unidades faltando", r["unidades_faltam"], "at"),
        ("Já supridos", f'{r["supridos_n"]} de {r["identificados"]}', "ok"),
        ("Orçamento solicitado (PNs)", r["pns_orcamento"], ""),
        ("VEE ONE deve (PNs)", f'{r["pns_vee"]} · {r["un_vee"]} un.', ""),
        (f'Disponível no TSAU {r["data_estoque"]}'.strip() + " (PNs)", r["pns_estoque"], "ok"),
    ]
    kpis_html = "".join(f'<div class="mtg-kpi {c}"><div class="v">{v}</div><div class="l">{html.escape(lbl)}</div></div>'
                        for lbl, v, c in kpis)
    st.markdown(
        f'<div class="mtg-card">{_anel(r["pct"], 170, 13)}<div class="mtg-info">'
        f'<div class="mtg-mat">FAB {matricula}{_selo(cfg.get("contrato", ""))}</div>'
        f'<div class="mtg-obj">{html.escape(str(unidade or ""))} · {html.escape(cfg.get("objetivo", ""))}</div>'
        f'<div class="mtg-kpis">{kpis_html}</div></div></div>',
        unsafe_allow_html=True,
    )
    st.caption(
        _referencia(r["programa_config"], r["data_estoque"]) + " "
        f"Percentual = PNs já supridos ÷ todos os PNs que já faltaram desde {INICIO_HISTORICO} "
        f"({r['supridos_n']} de {r['identificados']}). Faltam {r['consumiveis_faltam']} consumíveis e "
        f"{r['reparaveis_faltam']} reparáveis."
    )

    for orc in cfg.get("orcamentos", []) or []:
        st.caption(f'Orçamento {orc.get("numero")} — {orc.get("descricao", "")}: {_fmt_brl(float(orc.get("valor_total_brl") or 0))} · {orc.get("situacao", "")}')
        if orc.get("observacao"):
            st.markdown(f'<div class="mtg-alerta">💰 {html.escape(orc["observacao"])}</div>', unsafe_allow_html=True)
    if not r["alertas"].empty:
        itens = "".join(
            f'<li><b>{html.escape(str(a["pn"]))}</b> {html.escape(str(a["nomenclatura"]))} — {int(a["vee_deve_total_pn"])} un. devidas · '
            f'{int(a["orcamento_qtd"])} un. no Orçamento {html.escape(str(a["orcamento"]))}</li>'
            for _, a in r["alertas"].iterrows()
        )
        st.markdown(f'<div class="mtg-alerta">⚠️ PNs com orçamento solicitado que a VEE ONE também deve:<ul style="margin:0.3rem 0 0 0;">{itens}</ul></div>',
                    unsafe_allow_html=True)

    st.markdown("##### Evolução")
    if r["serie"].empty:
        st.caption(f"Sem histórico para esta aeronave (o registro da RAC começou em {INICIO_HISTORICO}).")
    else:
        st.plotly_chart(_grafico_evolucao(r["serie"]), width="stretch", config={"displayModeBar": False})
        meses = pct_fim_de_mes(r["serie"])
        if meses:
            celulas = "".join(
                f'<div class="mtg-kpi"><div class="v" style="font-size:1.15rem">{p:.0f}%</div>'
                f'<div class="l">{html.escape(m)} · {sup} de {tot}</div></div>'
                for m, p, sup, tot in meses
            )
            st.markdown(f'<div class="mtg-sub" style="margin:0.2rem 0 0.3rem 0">% montada no fim de cada mês '
                        f'(já supridos ÷ já faltaram)</div>'
                        f'<div class="mtg-kpis" style="grid-template-columns:repeat({len(meses)},minmax(0,1fr))">{celulas}</div>',
                        unsafe_allow_html=True)
        tempo = linha_do_tempo_mensal(r["serie"])
        if not tempo.empty:
            st.markdown("###### PNs faltando ao longo do tempo")
            data_ini, qtd_ini = tempo.iloc[0]["inicio"]
            st.caption(f"Em {data_ini}, início do registro da RAC, já faltavam {qtd_ini} PNs. "
                       "\"Passaram a faltar\" = PNs que entraram na lista no mês (canibalizados ou achados na inspeção); "
                       "\"Supridos\" = PNs que saíram da lista no mês.")
            st.dataframe(
                pd.DataFrame({
                    "Mês": tempo["mes"],
                    "PNs faltando (fim do mês)": tempo["faltando"],
                    "Passaram a faltar no mês": tempo["entraram"].map(lambda v: f"+{v}" if v else "0"),
                    "Supridos no mês": tempo["sairam"].map(lambda v: f"−{v}" if v else "0"),
                    "Unidades faltando": tempo["unidades"],
                    "% montada": tempo["pct"].map(lambda v: "—" if v is None else f"{v:.0f}%"),
                }),
                hide_index=True, width="stretch",
            )

    st.markdown("##### PNs que faltam")
    aberto = st.session_state.get("mtg_ver_faltantes", False)
    rotulo = (f"▾ Esconder os {r['faltam']} PNs" if aberto else f"🔩 Ver os {r['faltam']} PNs que faltam")
    if st.button(rotulo, key="mtg_btn_faltantes", width="stretch", type="primary"):
        st.session_state["mtg_ver_faltantes"] = not aberto
        st.rerun()
    if aberto:
        itens = r["itens"].copy()
        filtro = st.radio("Mostrar", ["Todos", "Orçamento solicitado", "VEE ONE deve", "Disponível no TSAU",
                                      "A confirmar (outros setores)",
                                      "Consumíveis", "Reparáveis"],
                          horizontal=True, key="mtg_filtro")
        if filtro == "Orçamento solicitado":
            itens = itens[itens["orcamento_qtd"] > 0]
        elif filtro == "VEE ONE deve":
            itens = itens[itens["vee_deve"] > 0]
        elif filtro == "Disponível no TSAU":
            itens = itens[itens["estoque_util"] > 0]
        elif filtro == "A confirmar (outros setores)":
            itens = itens[itens["estoque_conf"] > 0]
        elif filtro == "Consumíveis":
            itens = itens[itens["consumivel"] == True]  # noqa: E712
        elif filtro == "Reparáveis":
            itens = itens[itens["consumivel"] != True]  # noqa: E712
        itens = itens.reset_index(drop=True)
        tabela = itens.assign(categoria=itens["categoria"].map(lambda c: NOME_CATEGORIA.get(c, c)))[
            ["pn", "nomenclatura", "quantidade_faltante", "categoria", "o_que_tem"]]
        st.caption("Clique numa linha para ver a informação completa do PN. "
                   "\"O que já tem\" é só o que está registrado: não quer dizer que o item virá de lá, "
                   "e \"—\" não quer dizer que nada foi feito.")
        evento = st.dataframe(
            tabela, hide_index=True, width="stretch", key="mtg_tabela_pns",
            on_select="rerun", selection_mode="single-row",
            column_config={
                "pn": "PN", "nomenclatura": "Nomenclatura",
                "quantidade_faltante": st.column_config.NumberColumn("Falta", format="%d"),
                "categoria": "Categoria",
                "o_que_tem": "O que já tem" + (f" · estoque SILOMS {r['data_estoque']}" if r["data_estoque"] else ""),
            },
        )
        selecionadas = getattr(getattr(evento, "selection", None), "rows", []) or []
        if selecionadas:
            _detalhe_pn(itens.iloc[selecionadas[0]], r, dados, str(matricula))

    with st.expander(f"✅ PNs já supridos ({r['supridos_n']})"):
        sup = r["supridos"].copy()
        if sup.empty:
            st.caption("Nenhum ainda.")
        else:
            sup["ultima_vez_faltando"] = pd.to_datetime(sup["ultima_vez_faltando"]).dt.strftime("%d/%m/%Y")
            st.dataframe(sup.rename(columns={"pn": "PN", "nomenclatura": "Nomenclatura", "categoria": "Categoria",
                                             "ultima_vez_faltando": "Último dia em que faltava"}),
                         hide_index=True, width="stretch")

    st.caption(f"Referência interna: preço do SILOMS do que falta ≈ {_fmt_usd(r['estimativa_usd'])}"
               + (f" ({r['sem_preco']} PN sem preço)." if r["sem_preco"] else "."))
    exportar = r["itens"].drop(columns=["pn_chave", "consumivel"], errors="ignore")
    st.download_button("⬇️ Exportar a montagem desta aeronave (CSV)", exportar.to_csv(index=False).encode("utf-8"),
                       file_name=f"montagem_{matricula}.csv", mime="text/csv")


# ---------------------------------------------------------------- PDF ("printar e enviar")

def gerar_pdf(programa, unidades, so_matricula=None):
    """PDF da montagem na identidade do site (shared/relatorio_pdf.py): faixa do
    hangar na 1ª página, uma seção por aeronave. `so_matricula` = só essa aeronave."""
    from shared import relatorio_pdf as rp
    from shared import horario

    alvo = {m: r for m, r in programa.items() if so_matricula is None or m == str(so_matricula)}
    titulo = "Montagem de aeronaves" if so_matricula is None else f"Montagem · FAB {so_matricula}"
    primeiro = next(iter(alvo.values())) if alvo else {}
    dt_estoque = primeiro.get("data_estoque", "")
    subtitulo = (f"DADOS {horario.agora_br().strftime('%d/%m/%Y')} · BASE SILOMS TRABALHÁVEL"
                 + (f" · ESTOQUE {dt_estoque}" if dt_estoque else ""))
    pdf = rp.RelatorioPDF(area="COORDENADORIA", sigla="CO", titulo=titulo, subtitulo=subtitulo)
    for n, (matricula, r) in enumerate(alvo.items()):
        cfg = r["config"]
        if n == 0 or pdf.get_y() > 60:
            pdf.add_page()
        contrato = cfg.get("contrato", "")
        fora = str(contrato).lower().startswith("fora")
        linha = " · ".join(x for x in (str(unidades.get(matricula) or ""), cfg.get("objetivo", "")) if x)
        pdf.titulo_bloco(f"FAB {matricula}", selo=contrato, selo_cor=rp.CRITICAL if fora else rp.CYAN, linha=linha)
        pdf.ln(2)
        y = pdf.get_y() + 3
        pdf.anel(pdf.l_margin + 3, y, 34, r["pct"])
        fim = pdf.indicadores(pdf.l_margin + 45, y - 3, pdf.w - pdf.r_margin - pdf.l_margin - 45, [
            ("Faltam (PNs)", r["faltam"], rp.AMBER),
            ("Unidades faltando", r["unidades_faltam"], rp.AMBER),
            ("Já supridos", f'{r["supridos_n"]} de {r["identificados"]}', rp.GOOD),
            ("Orçamento solicitado (PNs)", r["pns_orcamento"], rp.INK),
            ("VEE ONE deve (PNs)", f'{r["pns_vee"]} · {r["un_vee"]} un.', rp.CYAN),
            (f'Disponível no TSAU {dt_estoque}'.strip(), f'{r["pns_estoque"]} PNs', rp.GOOD),
        ])
        pdf.set_y(max(fim, y + 37) + 1)
        pdf.paragrafo(
            f"% montada = PNs já supridos ÷ todos os PNs que já faltaram desde {INICIO_HISTORICO} "
            f"({r['supridos_n']} de {r['identificados']}). Faltam {r['consumiveis_faltam']} consumíveis e "
            f"{r['reparaveis_faltam']} reparáveis.", tamanho=6.6, cor=rp.SECONDARY)
        pdf.ln(1.5)
        for orc in cfg.get("orcamentos", []) or []:
            texto_orc = (f"Orçamento {orc.get('numero')} · {orc.get('descricao', '')}: "
                         f"{_fmt_brl(float(orc.get('valor_total_brl') or 0))} — {orc.get('situacao', '')}.")
            if orc.get("observacao"):
                texto_orc += f"\n{orc['observacao']}"
            pdf.nota(texto_orc, cor=rp.AMBER)
        if not r["alertas"].empty:
            pdf.caixa_alerta("PNs com orçamento solicitado que a VEE ONE também deve", [
                f"{a['pn']} {a['nomenclatura']}: {int(a['vee_deve_total_pn'])} un. devidas · "
                f"{int(a['orcamento_qtd'])} un. no Orçamento {a['orcamento']}"
                for _, a in r["alertas"].iterrows()
            ])

        if not r["serie"].empty:
            pdf.secao("Evolução")
            serie = r["serie"].sort_values("data")
            marcas, rotulos = marcas_mensais(serie["data"])
            pdf.grafico_evolucao_montagem(list(serie["data"]), list(serie["faltando"]), list(serie["identificados"]),
                                          marcas, rotulos)
            pdf.faixa_meses(pct_fim_de_mes(serie))
            tempo = linha_do_tempo_mensal(serie)
            if not tempo.empty:
                data_ini, qtd_ini = tempo.iloc[0]["inicio"]
                pdf.secao("PNs faltando ao longo do tempo")
                pdf.tabela(pd.DataFrame({
                    "Mês": tempo["mes"],
                    "PNs faltando (fim do mês)": tempo["faltando"],
                    "Passaram a faltar no mês": tempo["entraram"].map(lambda v: f"+{v}" if v else "0"),
                    "Supridos no mês": tempo["sairam"].map(lambda v: f"−{v}" if v else "0"),
                    "Unidades faltando": tempo["unidades"],
                    "% montada": tempo["pct"].map(lambda v: "—" if v is None else f"{v:.0f}%"),
                }), larguras=[14, 28, 28, 22, 22, 16],
                    alinhamentos=["LEFT", "CENTER", "CENTER", "CENTER", "CENTER", "CENTER"])
                pdf.paragrafo(f"Em {data_ini}, início do registro da RAC, já faltavam {qtd_ini} PNs. "
                              '"Passaram a faltar" = PNs que entraram na lista no mês (canibalizados ou achados na '
                              'inspeção); "Supridos" = PNs que saíram da lista no mês.', tamanho=6.3, cor=rp.SECONDARY)

        pdf.secao(f"PNs que faltam · {r['faltam']}")
        it = r["itens"]
        tabela = pd.DataFrame({
            "PN": it["pn"], "Nomenclatura": it["nomenclatura"],
            "Falta": it["quantidade_faltante"].astype(int),
            "Categoria": it["categoria"].map(lambda c: NOME_CATEGORIA.get(c, c)),
            "O que já tem" + (f" · estoque SILOMS {dt_estoque}" if dt_estoque else ""): it["o_que_tem"],
        })
        pdf.tabela(tabela, larguras=[25, 36, 9, 19, 71],
                   alinhamentos=["LEFT", "LEFT", "CENTER", "LEFT", "LEFT"], max_len=220)
        pdf.paragrafo('"O que já tem" registra o que existe hoje: orçamento solicitado, material que a VEE ONE deve '
                      'devolver e saldo utilizável no TSAU por unidade, na data do estoque SILOMS. "A confirmar" = '
                      'utilizável em outros setores (TSAU2, ESUP, SUTI…), ainda não confirmado como disponível. TSAM '
                      '(estoque de reparo) não conta. Não indica de onde o item virá; "—" não significa que nada foi '
                      'feito. Reparáveis ficam fora da cobrança de devolução.', tamanho=6.3, cor=rp.SECONDARY)

        if not r["supridos"].empty:
            pdf.secao(f"PNs já supridos · {r['supridos_n']}")
            sup = r["supridos"].copy()
            sup["ultima_vez_faltando"] = pd.to_datetime(sup["ultima_vez_faltando"]).dt.strftime("%d/%m/%Y")
            pdf.tabela(sup.rename(columns={"pn": "PN", "nomenclatura": "Nomenclatura", "categoria": "Categoria",
                                           "ultima_vez_faltando": "Último dia em que faltava"}), larguras=[30, 55, 25, 30])
        pdf.paragrafo("Fontes: RAC (Análise crítica de emergências C-98 2026), SILOMS (base trabalhável e estoque) "
                      "e planilha Devoluções do Contrato 005.", tamanho=6.3, cor=rp.SECONDARY)
    return pdf.bytes()


def _botao_pdf(programa, unidades, so_matricula=None, chave="mtg_pdf"):
    try:
        dados_pdf = gerar_pdf(programa, unidades, so_matricula)
    except Exception as e:  # noqa: BLE001 — o PDF nunca derruba a tela
        st.caption(f"PDF indisponível no momento ({e}).")
        return
    nome = f"Montagem_FAB_{so_matricula}.pdf" if so_matricula else "Montagem_de_aeronaves.pdf"
    st.download_button("🖨️ Gerar PDF para enviar", dados_pdf, file_name=nome, mime="application/pdf",
                       key=chave, width="stretch")
