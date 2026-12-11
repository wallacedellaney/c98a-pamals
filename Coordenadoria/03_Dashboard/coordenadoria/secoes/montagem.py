"""
Montagem de aeronaves — dentro da RAC (2026-12-11, pedido do Wallace).

Aeronaves que a intenção é montar (dentro ou fora do contrato): quanto já
andou, o que falta, o que a VEE ONE deve e tem que suprir (usou o estoque da
FAB e não devolveu) e o que depende de orçamento. Ver
00_Instrucoes/montagem_aeronaves.md.

Regras (decididas com o Wallace em 11/12/2026):
* Só CONSUMÍVEL entra na conta por enquanto (categoria "C" da aba Pns da
  RAC). Reparável (R) e T ficam listados à parte, fora do percentual.
* % de montagem = consumíveis já supridos ÷ todos os consumíveis que já
  faltaram desde 06/07/2026 (início do histórico da RAC). A lista cresce
  conforme a aeronave é desmontada/inspecionada, por isso não dá para usar só
  "o que falta hoje".
* "VEE ONE deve" = devoluções do Contrato 005 com situação "Pendente" e
  categoria C, pelo PN. Quando o mesmo PN falta em mais de uma aeronave, a
  dívida vai primeiro para a de maior prioridade (campo "prioridade" da
  configuração; 2728 antes do 2730, por estar no contrato).
* Valores em US$ = preço unitário do SILOMS (aba Relat. SILOMS) — estimativa.
* A origem de cada item hoje é calculada (dívida + orçamento). Quando o Ramon
  criar a planilha de origem, ela passa a ser a fonte (ver instruções).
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

FONTE_VEE = "VEE ONE deve"
FONTE_ORC = "Orçamento"
FONTE_SEM = "Sem fonte definida"
COR_FONTE = {FONTE_VEE: CYAN, FONTE_ORC: AMBER, FONTE_SEM: STATUS["critical"]}
NOME_CATEGORIA = {"C": "Consumível", "R": "Reparável", "T": "Reparável (T)"}


# ---------------------------------------------------------------- cálculo

def chave_pn(valor):
    return str(valor).strip().upper().replace(" ", "")


def _mapa_categorias(montagem):
    """PN normalizado -> categoria, na ordem: aba Pns da RAC, depois SILOMS,
    depois devoluções do 005."""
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
        for _, r in atuais.sort_values("quantidade_faltante", ascending=False).iterrows():
            k = r["pn_chave"]
            qtd = int(r["quantidade_faltante"])
            consumivel = r["categoria"] == "C"
            vee = 0
            if consumivel and saldo_divida.get(k, 0) > 0:
                vee = int(min(qtd, saldo_divida[k]))
                saldo_divida[k] -= vee
            orc_numero, orc_qtd, orc_valor = orc_pn.get(k, (None, 0, 0.0))
            orc_uso = int(min(orc_qtd, qtd - vee)) if consumivel else 0
            sem = qtd - vee - orc_uso if consumivel else 0
            if not consumivel:
                fonte = "Reparável — fora da conta"
            elif vee >= qtd:
                fonte = FONTE_VEE
            elif sem == qtd:
                fonte = FONTE_SEM
            elif vee > 0:
                fonte = f"{FONTE_VEE} (parcial)"
            else:
                fonte = FONTE_ORC if sem == 0 else f"{FONTE_ORC} (parcial)"
            alerta = ""
            if divida_total.get(k, 0) > 0 and orc_qtd > 0:
                alerta = f"Está no Orçamento {orc_numero} e a VEE ONE já deve este PN"
            emg = pd.DataFrame()
            if sil is not None and not sil.empty:
                emg = sil[(sil["matricula"].astype(str) == matricula) & (sil["pn"].map(chave_pn) == k)]
            valor_unit = valores.get(k)
            linhas.append({
                "pn": r["pn"], "nomenclatura": r["nomenclatura"], "quantidade_faltante": qtd,
                "categoria": r["categoria"], "consumivel": consumivel,
                "vee_deve": vee, "vee_deve_total_pn": int(divida_total.get(k, 0)),
                "orcamento": orc_numero if orc_qtd else None, "orcamento_qtd": orc_qtd,
                "orcamento_valor_brl": orc_valor if orc_qtd else None, "orcamento_uso": orc_uso,
                "sem_fonte": sem, "fonte": fonte, "alerta": alerta,
                "emergencias": ", ".join(emg["emergencia"].astype(str)) if not emg.empty else "",
                "situacao_emergencia": ", ".join(sorted(set(emg["situacao_emergencia"].dropna().astype(str))))
                if not emg.empty and "situacao_emergencia" in emg else "",
                "valor_unit_usd": valor_unit,
                "valor_total_usd": valor_unit * qtd if valor_unit else None,
                "pn_chave": k,
            })
        itens = pd.DataFrame(linhas)
        if itens.empty:
            itens = pd.DataFrame(columns=["pn", "nomenclatura", "quantidade_faltante", "categoria", "consumivel",
                                          "vee_deve", "orcamento_qtd", "sem_fonte", "fonte", "alerta",
                                          "valor_total_usd", "pn_chave"])
        itens["valor_total_usd"] = pd.to_numeric(itens["valor_total_usd"], errors="coerce")
        consumiveis = itens[itens["consumivel"] == True]  # noqa: E712
        nao_consumiveis = itens[itens["consumivel"] != True]  # noqa: E712

        # Histórico: consumíveis que já faltaram (acumulado) x faltando em cada dia.
        serie = []
        identificados = set(consumiveis["pn_chave"])
        nomes = dict(zip(consumiveis["pn_chave"], consumiveis["nomenclatura"]))
        pn_texto = dict(zip(consumiveis["pn_chave"], consumiveis["pn"]))
        ultima_vez = {}
        if not hist.empty:
            h = hist[hist["matricula"] == matricula].copy()
            h["categoria"] = h["pn_chave"].map(categorias).fillna("?")
            h = h[h["categoria"] == "C"]
            acumulado = set()
            for data, dia in h.groupby("data"):
                faltando = set(dia["pn_chave"])
                acumulado |= faltando
                for _, r in dia.iterrows():
                    nomes.setdefault(r["pn_chave"], r["nomenclatura"])
                    pn_texto.setdefault(r["pn_chave"], r["pn"])
                    ultima_vez[r["pn_chave"]] = data
                serie.append({
                    "data": data, "faltando": len(faltando), "identificados": len(acumulado),
                    "pct": 100 * (len(acumulado) - len(faltando)) / len(acumulado) if acumulado else None,
                })
            identificados |= acumulado
        supridos_chaves = identificados - set(consumiveis["pn_chave"])
        supridos = pd.DataFrame([
            {"pn": pn_texto.get(k, k), "nomenclatura": nomes.get(k, ""),
             "ultima_vez_faltando": ultima_vez.get(k)}
            for k in sorted(supridos_chaves)
        ], columns=["pn", "nomenclatura", "ultima_vez_faltando"])
        serie_df = pd.DataFrame(serie, columns=["data", "faltando", "identificados", "pct"])

        n_ident = len(identificados)
        n_falta = len(consumiveis)
        pct = 100 * (n_ident - n_falta) / n_ident if n_ident else None
        un_vee = int(consumiveis["vee_deve"].sum()) if n_falta else 0
        un_orc = int(consumiveis["orcamento_uso"].sum()) if n_falta else 0
        un_sem = int(consumiveis["sem_fonte"].sum()) if n_falta else 0
        resultados[matricula] = {
            "config": cfg, "programa_config": config, "itens": itens, "consumiveis": consumiveis, "nao_consumiveis": nao_consumiveis,
            "supridos": supridos, "serie": serie_df, "pct": pct, "identificados": n_ident,
            "supridos_n": len(supridos_chaves), "faltam": n_falta,
            "unidades_faltam": int(consumiveis["quantidade_faltante"].sum()) if n_falta else 0,
            "unidades": {FONTE_VEE: un_vee, FONTE_ORC: un_orc, FONTE_SEM: un_sem},
            "estimativa_usd": float(consumiveis["valor_total_usd"].fillna(0).sum()) if n_falta else 0.0,
            "sem_preco": int(consumiveis["valor_total_usd"].isna().sum()) if n_falta else 0,
            "alertas": consumiveis[consumiveis["alerta"] != ""] if n_falta else consumiveis,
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


def _barra_fontes(r):
    total = sum(r["unidades"].values())
    if not total:
        return ""
    partes = "".join(
        f'<span style="width:{100 * n / total:.1f}%;background:{COR_FONTE[f]};"></span>'
        for f, n in r["unidades"].items() if n
    )
    return f'<div class="mtg-barra">{partes}</div>'


def _resumo_linha(r):
    u = r["unidades"]
    return (
        f'<div class="mtg-linha"><b>{r["supridos_n"]}</b> de <b>{r["identificados"]}</b> PNs consumíveis supridos · '
        f'faltam <b>{r["faltam"]}</b> PNs ({r["unidades_faltam"]} un.)<br>'
        f'<span class="c">VEE ONE deve {u[FONTE_VEE]} un.</span> · '
        f'<span style="color:{AMBER};font-weight:700;">orçamento {u[FONTE_ORC]} un.</span> · '
        f'<span class="r">sem fonte {u[FONTE_SEM]} un.</span></div>'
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
    unidades = dict(zip(dados["rac_aeronaves"]["matricula"].astype(str), dados["rac_aeronaves"]["unidade"]))
    st.markdown(
        '<div class="mtg-faixa"><div class="mtg-titulo">Montagem de aeronaves</div>'
        '<div class="mtg-sub">Aeronaves que a intenção é montar · percentual só de consumíveis · '
        'clique para ver os PNs, o que a VEE ONE deve e o orçamento</div></div>',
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
                f'{_resumo_linha(r)}{_barra_fontes(r)}</div></div>',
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


def _grafico_evolucao(serie):
    fig = go.Figure()
    fig.add_bar(x=serie["data"], y=serie["faltando"], name="PNs consumíveis faltando",
                marker_color=AMBER, opacity=0.55)
    fig.add_scatter(x=serie["data"], y=serie["pct"], name="% montada", yaxis="y2",
                    mode="lines", line=dict(color=CYAN, width=3))
    fig.update_layout(
        yaxis=dict(title="PNs faltando"),
        yaxis2=dict(title="% montada", overlaying="y", side="right", range=[0, 100], showgrid=False,
                    color=CYAN),
        legend=dict(orientation="h", y=1.12, x=0),
        bargap=0.15,
    )
    layout_grafico(fig, altura=300)
    fig.update_layout(margin=dict(l=10, r=10, t=30, b=10))
    return fig


def _grafico_fontes(r):
    fig = go.Figure()
    for fonte, n in r["unidades"].items():
        fig.add_bar(y=["Unidades"], x=[n], name=f"{fonte} ({n})", orientation="h",
                    marker_color=COR_FONTE[fonte], text=[n if n else ""], textposition="inside")
    fig.update_layout(barmode="stack", legend=dict(orientation="h", y=1.35, x=0), yaxis=dict(visible=False))
    layout_grafico(fig, altura=130)
    fig.update_layout(margin=dict(l=10, r=10, t=40, b=10))
    return fig


def _detalhe_pn(linha, r, dados, matricula):
    k = linha["pn_chave"]
    cat = NOME_CATEGORIA.get(linha["categoria"], linha["categoria"])
    valor = f'{_fmt_usd(linha["valor_unit_usd"])} / un.' if pd.notna(linha.get("valor_unit_usd")) and linha.get("valor_unit_usd") else "sem preço no SILOMS"
    orc = (f'Orçamento {linha["orcamento"]}: {int(linha["orcamento_qtd"])} un. · {_fmt_brl(linha["orcamento_valor_brl"])}'
           if linha.get("orcamento") else "—")
    outras = dados["rac_pendencias"].copy()
    outras["matricula"] = outras["matricula"].astype(str)
    outras = outras[(outras["pn"].map(chave_pn) == k) & (outras["matricula"] != matricula)]
    outras_txt = ", ".join(f'FAB {m} ({int(q)})' for m, q in zip(outras["matricula"], outras["quantidade_faltante"])) or "—"
    campos = [
        ("Nomenclatura", linha["nomenclatura"]),
        ("Categoria", cat),
        ("Falta nesta aeronave", f'{int(linha["quantidade_faltante"])} un.'),
        ("Como vai ser suprido", linha["fonte"]),
        ("VEE ONE deve", f'{int(linha["vee_deve"])} un. para esta aeronave · {int(linha["vee_deve_total_pn"])} un. no total deste PN'),
        ("Orçamento", orc),
        ("Emergência SILOMS", f'{linha["emergencias"] or "—"} {("· " + linha["situacao_emergencia"]) if linha["situacao_emergencia"] else ""}'),
        ("Preço (estimativa)", valor),
        ("Também falta em", outras_txt),
    ]
    corpo = "".join(f"<div>{html.escape(a)}</div><div>{html.escape(str(b))}</div>" for a, b in campos)
    alerta = f'<div class="mtg-alerta">⚠️ {html.escape(linha["alerta"])}</div>' if linha.get("alerta") else ""
    st.markdown(f'<div class="mtg-pn"><h4>PN {html.escape(str(linha["pn"]))}</h4>{alerta}<div class="g">{corpo}</div></div>',
                unsafe_allow_html=True)

    dev = r["divida_linhas"]
    if dev is not None and not dev.empty:
        linhas_dev = dev[dev["pn_chave"] == k]
        if not linhas_dev.empty:
            st.caption("Devoluções pendentes da VEE ONE deste PN (planilha Devoluções do Contrato 005)")
            tabela = linhas_dev[["numero_ordem", "quantidade", "pedido_emg", "anv", "destino", "pedido_envio", "motivo"]].rename(columns={
                "numero_ordem": "Nº", "quantidade": "Qtd", "pedido_emg": "Emergência", "anv": "Aeronave que recebeu",
                "destino": "Destino", "pedido_envio": "Envio", "motivo": "Motivo",
            })
            tabela["Envio"] = pd.to_datetime(tabela["Envio"], errors="coerce").dt.strftime("%d/%m/%Y")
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
    unidade = dict(zip(dados["rac_aeronaves"]["matricula"].astype(str), dados["rac_aeronaves"]["unidade"])).get(str(matricula), "")

    col_tit, col_pdf = st.columns([3, 1])
    with col_tit:
        st.markdown(f'<div class="mtg-titulo">Montagem · FAB {matricula}</div>', unsafe_allow_html=True)
    with col_pdf:
        _botao_pdf(programa, {str(matricula): unidade}, so_matricula=str(matricula), chave=f"mtg_pdf_{matricula}")
    kpis = [
        ("Consumíveis que já faltaram", r["identificados"], ""),
        ("Já supridos", r["supridos_n"], "ok"),
        ("Faltam (PNs)", r["faltam"], "at"),
        ("Unidades faltando", r["unidades_faltam"], "at"),
        ("Estimativa do que falta", _fmt_usd(r["estimativa_usd"]), ""),
        ("Reparáveis (fora da conta)", len(r["nao_consumiveis"]), ""),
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
    st.caption(_referencia(r["programa_config"]) + " "
        f"Percentual = consumíveis já supridos ÷ todos os consumíveis que já faltaram desde {INICIO_HISTORICO} "
        f"({r['supridos_n']} de {r['identificados']}). Estimativa = preço unitário do SILOMS"
        + (f" ({r['sem_preco']} PN sem preço)" if r["sem_preco"] else "") + "."
    )

    st.markdown("##### Como os faltantes vão ser supridos")
    st.plotly_chart(_grafico_fontes(r), width="stretch", config={"displayModeBar": False})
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
        st.markdown(f'<div class="mtg-alerta">⚠️ PNs que estão no orçamento, mas a VEE ONE já deve:<ul style="margin:0.3rem 0 0 0;">{itens}</ul></div>',
                    unsafe_allow_html=True)

    st.markdown("##### Evolução")
    if r["serie"].empty:
        st.caption(f"Sem histórico para esta aeronave (o registro da RAC começou em {INICIO_HISTORICO}).")
    else:
        st.plotly_chart(_grafico_evolucao(r["serie"]), width="stretch", config={"displayModeBar": False})

    st.markdown("##### PNs faltantes")
    aberto = st.session_state.get("mtg_ver_faltantes", False)
    rotulo = (f"▾ Esconder os {r['faltam']} PNs faltantes" if aberto
              else f"🔩 Ver os {r['faltam']} PNs consumíveis faltantes")
    if st.button(rotulo, key="mtg_btn_faltantes", width="stretch", type="primary"):
        st.session_state["mtg_ver_faltantes"] = not aberto
        st.rerun()
    if aberto:
        cons = r["consumiveis"].copy()
        filtro = st.radio("Mostrar", ["Todos", FONTE_VEE, FONTE_ORC, FONTE_SEM], horizontal=True, key="mtg_filtro_fonte")
        if filtro != "Todos":
            cons = cons[cons["fonte"].str.startswith(filtro)]
        tabela = cons[["pn", "nomenclatura", "quantidade_faltante", "fonte", "vee_deve", "orcamento_qtd",
                       "valor_total_usd", "emergencias", "alerta"]].reset_index(drop=True)
        st.caption("Clique numa linha para ver a informação completa do PN.")
        evento = st.dataframe(
            tabela, hide_index=True, width="stretch", key="mtg_tabela_pns",
            on_select="rerun", selection_mode="single-row",
            column_config={
                "pn": "PN", "nomenclatura": "Nomenclatura",
                "quantidade_faltante": st.column_config.NumberColumn("Falta", format="%d"),
                "fonte": "Como vai ser suprido",
                "vee_deve": st.column_config.NumberColumn("VEE ONE deve", format="%d"),
                "orcamento_qtd": st.column_config.NumberColumn("No orçamento", format="%d"),
                "valor_total_usd": st.column_config.NumberColumn("Estimativa (US$)", format="%.2f"),
                "emergencias": "Emergência SILOMS",
                "alerta": "Atenção",
            },
        )
        selecionadas = getattr(getattr(evento, "selection", None), "rows", []) or []
        if selecionadas:
            _detalhe_pn(cons.reset_index(drop=True).iloc[selecionadas[0]], r, dados, str(matricula))

    with st.expander(f"✅ Consumíveis já supridos ({r['supridos_n']})"):
        sup = r["supridos"].copy()
        if sup.empty:
            st.caption("Nenhum ainda.")
        else:
            sup["ultima_vez_faltando"] = pd.to_datetime(sup["ultima_vez_faltando"]).dt.strftime("%d/%m/%Y")
            st.dataframe(sup.rename(columns={"pn": "PN", "nomenclatura": "Nomenclatura",
                                             "ultima_vez_faltando": "Último dia em que faltava"}),
                         hide_index=True, width="stretch")
    with st.expander(f"⚙️ Reparáveis — fora da conta por enquanto ({len(r['nao_consumiveis'])})"):
        rep = r["nao_consumiveis"]
        if rep.empty:
            st.caption("Nenhum.")
        else:
            rep = rep.assign(categoria=rep["categoria"].map(lambda c: NOME_CATEGORIA.get(c, c)))
            st.dataframe(rep[["pn", "nomenclatura", "quantidade_faltante", "categoria", "emergencias"]].rename(columns={
                "pn": "PN", "nomenclatura": "Nomenclatura", "quantidade_faltante": "Falta",
                "categoria": "Categoria", "emergencias": "Emergência SILOMS"}), hide_index=True, width="stretch")

    exportar = r["itens"].drop(columns=["pn_chave"], errors="ignore")
    st.download_button("⬇️ Exportar a montagem desta aeronave", exportar.to_csv(index=False).encode("utf-8"),
                       file_name=f"montagem_{matricula}.csv", mime="text/csv")
    st.caption("A origem de cada item hoje é calculada (devoluções pendentes da VEE ONE + orçamento). "
               "Quando a planilha de origem do Ramon existir, ela passa a ser a fonte.")


# ---------------------------------------------------------------- PDF ("printar e enviar")

def _referencia(config):
    """Texto de referência dos dados (pedido do Wallace, 11/12/2026: "fala que são
    as informações disponíveis hoje: base SILOMS trabalhável e a data de hoje")."""
    from shared import horario
    base = (config or {}).get("base_referencia") or "base SILOMS trabalhável"
    return f"Informações disponíveis em {horario.agora_br().strftime('%d/%m/%Y')} ({base})."


def gerar_pdf(programa, unidades, so_matricula=None):
    """PDF da montagem com o cabeçalho do site (shared/relatorio_pdf.py):
    uma página (ou mais) por aeronave. `so_matricula` = só essa aeronave."""
    from shared import relatorio_pdf as rp

    alvo = {m: r for m, r in programa.items() if so_matricula is None or m == str(so_matricula)}
    titulo = "Montagem de aeronaves" if so_matricula is None else f"Montagem - FAB {so_matricula}"
    config = next(iter(alvo.values()))["programa_config"] if alvo else {}
    referencia = _referencia(config)
    pdf = rp.RelatorioPDF(area="COORDENADORIA", sigla="CO", titulo=titulo,
                          subtitulo=referencia.rstrip(".").replace("Informações disponíveis em", "Dados de"))
    cores = {FONTE_VEE: rp.CYAN, FONTE_ORC: rp.AMBER, FONTE_SEM: rp.VERMELHO}
    for matricula, r in alvo.items():
        cfg = r["config"]
        pdf.add_page()
        pdf.set_text_color(*rp.TEXTO)
        pdf.set_font("Helvetica", "B", 15)
        pdf.cell(0, 7, rp.texto(f"FAB {matricula}"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(*rp.CINZA)
        linha = " - ".join(x for x in (str(unidades.get(matricula) or ""), cfg.get("contrato", ""), cfg.get("objetivo", "")) if x)
        pdf.multi_cell(0, 4.3, rp.texto(linha), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*rp.TEXTO)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(0, 4.5, rp.texto(referencia), new_x="LMARGIN", new_y="NEXT")
        y = pdf.get_y() + 2
        pdf.anel(pdf.l_margin + 2, y, 36, r["pct"])
        fim = pdf.indicadores(pdf.l_margin + 46, y, pdf.w - pdf.r_margin - pdf.l_margin - 46, [
            ("Consumíveis que já faltaram", r["identificados"], None),
            ("Já supridos", r["supridos_n"], rp.VERDE),
            ("Faltam (PNs)", r["faltam"], rp.AMBER),
            ("Unidades faltando", r["unidades_faltam"], rp.AMBER),
            ("Estimativa do que falta", _fmt_usd(r["estimativa_usd"]), None),
            ("Reparáveis (fora da conta)", len(r["nao_consumiveis"]), None),
        ])
        pdf.set_y(max(fim, y + 38) + 1)
        pdf.paragrafo(
            f"Percentual = consumíveis já supridos / todos os consumíveis que já faltaram desde {INICIO_HISTORICO} "
            f"({r['supridos_n']} de {r['identificados']}). Estimativa = preço unitário do SILOMS"
            + (f" ({r['sem_preco']} PN sem preço)." if r["sem_preco"] else "."), tamanho=7.5, cor=rp.CINZA)

        pdf.secao("Como os faltantes vão ser supridos (unidades)")
        pdf.barra_empilhada([(f, n, cores[f]) for f, n in r["unidades"].items()])
        for orc in cfg.get("orcamentos", []) or []:
            pdf.paragrafo(f"Orçamento {orc.get('numero')} - {orc.get('descricao', '')}: "
                          f"{_fmt_brl(float(orc.get('valor_total_brl') or 0))} ({orc.get('situacao', '')}).", tamanho=7.5)
            if orc.get("observacao"):
                pdf.paragrafo(orc["observacao"], tamanho=8, estilo="B")
        if not r["alertas"].empty:
            pdf.ln(1)
            pdf.caixa_alerta("PNs que estão no orçamento, mas a VEE ONE já deve:", [
                f"{a['pn']} {a['nomenclatura']}: {int(a['vee_deve_total_pn'])} un. devidas; "
                f"{int(a['orcamento_qtd'])} un. no Orçamento {a['orcamento']}"
                for _, a in r["alertas"].iterrows()
            ])

        if not r["serie"].empty:
            pdf.secao("Evolução")
            pdf.grafico_evolucao(list(r["serie"]["data"]), list(r["serie"]["faltando"]), list(r["serie"]["pct"]))

        pdf.secao(f"PNs consumíveis faltantes ({r['faltam']})")
        cons = r["consumiveis"]
        tabela = pd.DataFrame({
            "PN": cons["pn"], "Nomenclatura": cons["nomenclatura"],
            "Falta": cons["quantidade_faltante"].astype(int),
            "Como vai ser suprido": cons["fonte"],
            "VEE ONE deve": cons["vee_deve"].astype(int).replace(0, ""),
            "Orç.": cons["orcamento_qtd"].astype(int).replace(0, ""),
            "Estimativa US$": cons["valor_total_usd"].map(lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if pd.notna(v) and v else "-"),
            "Emergência SILOMS": cons["emergencias"],
        })
        pdf.tabela(tabela, larguras=[24, 34, 9, 30, 13, 9, 17, 24],
                   alinhamentos=["LEFT", "LEFT", "CENTER", "LEFT", "CENTER", "CENTER", "RIGHT", "LEFT"], max_len=40)

        if not r["supridos"].empty:
            pdf.secao(f"Consumíveis já supridos ({r['supridos_n']})")
            sup = r["supridos"].copy()
            sup["ultima_vez_faltando"] = pd.to_datetime(sup["ultima_vez_faltando"]).dt.strftime("%d/%m/%Y")
            pdf.tabela(sup.rename(columns={"pn": "PN", "nomenclatura": "Nomenclatura",
                                           "ultima_vez_faltando": "Último dia em que faltava"}), larguras=[30, 60, 30])
        if not r["nao_consumiveis"].empty:
            pdf.secao(f"Reparáveis - fora da conta por enquanto ({len(r['nao_consumiveis'])})")
            rep = r["nao_consumiveis"]
            pdf.tabela(pd.DataFrame({
                "PN": rep["pn"], "Nomenclatura": rep["nomenclatura"], "Falta": rep["quantidade_faltante"].astype(int),
                "Categoria": rep["categoria"].map(lambda c: NOME_CATEGORIA.get(c, c)), "Emergência SILOMS": rep["emergencias"],
            }), larguras=[28, 45, 10, 25, 30])
        pdf.paragrafo("Origem de cada item: calculada a partir das devoluções pendentes da VEE ONE (Contrato 005) "
                      "e do orçamento cadastrado. Fonte: RAC (Análise crítica de emergências C-98 2026) e SILOMS.",
                      tamanho=7, cor=rp.CINZA)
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
