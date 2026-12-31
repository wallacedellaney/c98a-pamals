"""
Apresentação da RMA (Reunião Mensal de Acompanhamento) do Contrato 005, no
padrão da cronologia ilustrada que o Wallace aprovou em 30/12/2026. Ver
00_Instrucoes/apresentacao_rma.md.

2026-12-31: refeita do zero. Antes partia de `04_Relatorios/RMA_referencia.pptx`
(cópia da apresentação de junho/2026) e trocava slides nativos; agora cada
lâmina é desenhada com Pillow (`slides_editorial.py`) no padrão da cronologia
(serifa no texto, sans nos rótulos, grafite, vinho para o que negativa,
verde-petróleo para o que está com a peça, tabelas booktabs) e vai uma
imagem por lâmina para o PPTX, igual aos slides do fechamento de dezembro
(`~/Claude/.agents/skills/cronologia-aeronaves/gerar_slides_fechamento.py`).
Sai também um PDF com as mesmas páginas. Nada depende de Chrome nem de fonte
do sistema: o site roda no Streamlit Cloud com o que está no requirements.txt.

Seções:
1. Capa e objetivo/pauta.
2. Tabela 1.2: matriz aeronave × dia agrupada por base; MMAM, P, PMAX e IFD
   da planilha oficial do mês no Drive ("RMA em andamento" ou "Pré RMA"),
   lida por `extrair_indicadores_rma` (a mesma da Ata), com o cômputo do site
   ao lado.
3. Negativação por base: peso de cada base e de cada avião na MMAM (pontos
   percentuais) e um slide por avião negativado, em blocos por base (ficha
   em aberto × negativado com o motivo de cada dia, linha do tempo e a
   tabela de cada emergência, com o peso dela).
4. Trocas de peça entre aviões (coluna U) e, se houver o JSON do mês, os
   momentos da troca.
5. Pagamentos, empréstimos e devoluções, reparáveis e atrasos.
6. Orçamentos dos Módulos II e III com a situação de cada um (planilha 005
   online, `tipo_registro == "orcamento"`).
7. Como o site faz a conta.

Complementos opcionais do mês, versionados em `04_Relatorios/apresentacao_rma/`:
`AAAA-MM_momentos.json` (momentos da troca, formato da skill
cronologia-aeronaves) e `AAAA-MM_notas.json` ({"2721": "texto"}, só fatos
com fonte).
"""

import argparse
import json
import re
from datetime import date
from io import BytesIO
from pathlib import Path

import pandas as pd
from PIL import Image

from common import DADOS_TRATADOS, RELATORIOS
import slides_editorial as se
from slides_editorial import (Slide, Tabela, MM, PT, INK, MUTED, VINHO, TEAL, TEAL_L, CINZA, VINHO_L, fpt, largura,
                              barras, barra_partes)
import cronologia_rma as cr
from cronologia_rma import br, ifd, nome_item, MESES

# Mantido para compatibilidade (não é mais usado como base de layout).
REFERENCIA = RELATORIOS / "RMA_referencia.pptx"
PASTA_COMPLEMENTOS = RELATORIOS / "apresentacao_rma"

MESES_PT_MAIUSCULO = [m.upper() for m in MESES]

VALORES_ONDE_ENCONTRA_EMPRESA = ["VEE ONE", "AMA - VEE ONE", "V1 PAMA-LS"]
VALORES_ONDE_ENCONTRA_TERCEIRIZADA = ["WILLIAM", "LEAP", "AV AERONAUTICA", "NÃO TEVE MOVIMENTAÇÃO"]

CAB_ESQ = "Contrato 005/CELOG-PAMALS/2025, Fiscalização"


# ------------------------------------------------------------------------------------------ formatos
def f_data(x, curto=True):
    if x is None or str(x) in ("", "nan", "NaT", "None"):
        return ""
    try:
        if isinstance(x, str) and re.match(r"\d{1,2}/\d{1,2}/\d{2,4}", x.strip()):
            d = pd.to_datetime(x.strip(), dayfirst=True)
        else:
            d = pd.Timestamp(x)
    except Exception:
        return str(x)[:10]
    if pd.isna(d):
        return ""
    return d.strftime("%d/%m/%y" if curto else "%d/%m/%Y")


def moeda(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return "R$ " + f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def inteiro(v):
    try:
        return f"{int(float(v)):,}".replace(",", ".")
    except (TypeError, ValueError):
        return ""


def nf(v):
    try:
        return str(int(float(v)))
    except (TypeError, ValueError):
        return ""


def plural(n, um, varios):
    return um if n == 1 else varios


def lista_e(itens):
    itens = list(itens)
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def sem_assinatura(txt):
    txt = "" if txt is None or (isinstance(txt, float) and pd.isna(txt)) else str(txt).strip()
    return re.sub(r"\s*(Wallace|Ramon|Godoy)\s+\d{1,2}/\d{1,2}/\d{2,4}\.?\s*$", "", txt).strip()


# ------------------------------------------------------------------------------------------ montagem
class Montagem:
    """Guarda as lâminas já reduzidas (PNG em memória, sem rodapé) e as seções
    para a pauta. O rodapé com 'n / total' entra no fim."""

    def __init__(self, cab_dir, rodape):
        self.cab_dir = cab_dir
        self.rodape = rodape
        self.pngs = []
        self.nomes = []
        self.avisos = []
        self.secoes = []

    def novo(self):
        return Slide(CAB_ESQ, self.cab_dir, self.rodape)

    def fechar(self, slide, nome, posicao=None):
        for a in slide.avisos:
            self.avisos.append(f"{nome}: {a}")
        dado = se.png_bytes(slide.reduzir())
        if posicao is None:
            self.pngs.append(dado)
            self.nomes.append(nome)
        else:
            self.pngs.insert(posicao, dado)
            self.nomes.insert(posicao, nome)

    def secao(self, titulo):
        self.secoes.append((titulo, len(self.pngs) + 1))

    def finais(self):
        total = len(self.pngs)
        saida = []
        for i, dado in enumerate(self.pngs, start=1):
            img = Image.open(BytesIO(dado)).convert("RGB")
            se.carimbar_rodape(img, self.rodape, i, total)
            saida.append(se.png_bytes(img, paleta=True))
        return saida


LARG_UTIL = se.W - 2 * Slide.MARGEM_X
_CACHE_GEOMETRIA = {}


def _altura_util_continuacao():
    """Altura livre de uma lâmina de continuação (só o título h2)."""
    if "cont" not in _CACHE_GEOMETRIA:
        s = Slide(CAB_ESQ, "", "")
        _CACHE_GEOMETRIA["cont"] = s.limite - (s.y + 17 * PT * 1.25 + 1.5 * MM)
        s.img = s.d = None
    return _CACHE_GEOMETRIA["cont"]


def _duas_colunas(slide, prop=0.5, gap_mm=10):
    larg_esq = (slide.larg - gap_mm * MM) * prop
    return (slide.x0, larg_esq), (slide.x0 + larg_esq + gap_mm * MM, slide.larg - larg_esq - gap_mm * MM)


def _tabela_paginada(mt, nome, titulo, sub, tabela, antes=None, titulo_cont=None, depois=None, altura_depois=0):
    """Desenha `tabela` em quantas lâminas forem precisas. `antes(slide)` desenha
    o que vem acima da tabela só na primeira lâmina (faixa, legenda). Se a tabela
    passar da primeira lâmina por poucas linhas, a letra diminui até 1,2 pt para
    caber numa lâmina só (evita lâmina de continuação com uma ou duas linhas)."""
    folga = 1.5 * MM
    restantes = list(range(len(tabela.linhas)))
    tam = tabela.tam
    k = 0
    while True:
        s = mt.novo()
        s.h2((titulo_cont or titulo) + " (continuação)" if k else titulo)
        if sub and not k:
            s.sub(sub)
        if antes and not k:
            antes(s)
        if not restantes:
            s.sub("Nenhum registro.")
            mt.fechar(s, nome)
            return
        disponivel = s.resta() - folga - (altura_depois if depois else 0)
        cabe_seg = _altura_util_continuacao() - folga
        linhas = [tabela.linhas[i] for i in restantes]
        sub_tab = Tabela(tabela.colunas, linhas, tabela.largura_px, tam)
        paginas = sub_tab.paginar(disponivel, cabe_seg)
        if len(paginas) > 1 and not k:
            t = tam
            while t > max(tam - 1.2, 6.6) and len(paginas) > 1:
                t = round(t - 0.2, 2)
                teste = Tabela(tabela.colunas, linhas, tabela.largura_px, t)
                if len(teste.paginar(disponivel, cabe_seg)) == 1:
                    sub_tab, paginas, tam = teste, [list(range(len(linhas)))], t
        pagina = paginas[0]
        sub_tab.desenhar(s, s.x0, s.y, pagina, onde=nome)
        s.y += sub_tab.altura(pagina) + 2 * MM
        restantes = restantes[len(pagina):]
        if depois and not restantes:
            depois(s)
        mt.fechar(s, nome + (f" ({k + 1})" if k else ""))
        k += 1
        if not restantes:
            return


# ------------------------------------------------------------------------------------------ dados das outras seções
def _carregar_pagamentos():
    caminho = DADOS_TRATADOS / "base_pagamentos_tratada.xlsx"
    df = pd.read_excel(caminho, sheet_name="Pagamentos")
    contrato = pd.read_excel(caminho, sheet_name="Contrato").iloc[0]
    return df, contrato


def _carregar_emprestimos(ano, mes):
    df = pd.read_excel(DADOS_TRATADOS / "base_devolucoes_tratada.xlsx")
    df = df[df["status"] != "Desconsiderado"].copy()
    df["pedido_envio_dt"] = pd.to_datetime(df["pedido_envio"], errors="coerce")
    df["data_devolucao_dt"] = pd.to_datetime(df["data_devolucao"], errors="coerce")
    df["quantidade_efetiva"] = pd.to_numeric(df["quantidade"], errors="coerce").fillna(1)
    df = df.sort_values("numero_ordem")
    do_mes = df[(df["pedido_envio_dt"].dt.year == ano) & (df["pedido_envio_dt"].dt.month == mes)].copy()
    return do_mes, df


def _carregar_reparaveis():
    df = pd.read_excel(DADOS_TRATADOS / "base_reparaveis_tratada.xlsx")
    return df[df["em_aberto"]].copy()


def _carregar_atrasos(ano, mes):
    df = pd.read_excel(DADOS_TRATADOS / "historico_completo_emergencias.xlsx", dtype={"numero_emergencia": str,
                                                                                         "matricula_aeronave": str})
    df["numero_emergencia"] = df["numero_emergencia"].astype(str).str.replace(r"\.0$", "", regex=True)
    df["matricula_aeronave"] = df["matricula_aeronave"].astype(str).str.replace(r"\.0$", "", regex=True)
    df["atendido_cancelado_dt"] = pd.to_datetime(df["atendido_cancelado"], errors="coerce")
    abertas = df[df["em_aberto"]].copy()
    # mesma regra da aba Atrasos do site (2026-07-17): comentário de
    # cancelamento na coluna U tira a emergência da lista, mesmo sem baixa formal
    abertas = abertas[~abertas["obs_coordenadoria_fiscal"].apply(cr.cc._tem_comentario_cancelamento)]
    abertas = abertas.sort_values("dias_atraso", ascending=False)
    ini = pd.Timestamp(ano, mes, 1)
    fim = ini + pd.offsets.MonthEnd(0)
    concl = df[(~df["em_aberto"]) & (df["atendido_cancelado_dt"] >= ini) & (df["atendido_cancelado_dt"] <= fim)].copy()
    concl = concl.sort_values(["atendido_cancelado_dt", "numero_emergencia"])
    return abertas, concl, ini, fim


def _indicadores_oficiais(ano, mes):
    """MMAM, P, PMAX e IFD da planilha oficial do mês no Drive (mesma leitura
    da Ata). Devolve (dict ou None, motivo da falha)."""
    try:
        from gerar_ata_reuniao import _localizar_pasta_mes, _baixar_rma_em_andamento, extrair_indicadores_rma
        arquivos = _localizar_pasta_mes(ano, mes)
        conteudo, nome = _baixar_rma_em_andamento(arquivos)
        ind = extrair_indicadores_rma(conteudo, ano, mes)
        ind["arquivo"] = nome
        return ind, None
    except Exception as e:  # sem credencial, sem pasta do mês, planilha fora do padrão
        return None, _motivo_curto(e)


def _motivo_curto(e):
    """Motivo legível no slide, sem caminho de arquivo nem rastro técnico."""
    txt = str(e)
    if "Credencial" in txt or "credencial" in txt:
        return "sem a credencial do Google neste ambiente"
    if "Pasta do mês" in txt or "Pasta do ano" in txt:
        return "a pasta do mês não está em Fechamentos mensais, no Drive"
    if "RMA em andamento" in txt or "Pré RMA" in txt:
        return "a planilha RMA em andamento ou Pré RMA não está na pasta do mês"
    txt = re.sub(r"(/[^\s/]+)+/?", "…", txt)
    return f"{type(e).__name__}: {txt[:120]}"


def _complemento(ano, mes, tipo):
    caminho = PASTA_COMPLEMENTOS / f"{ano}-{mes:02d}_{tipo}.json"
    if not caminho.exists():
        return None
    return json.loads(caminho.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------ seções
def _capa(mt, c, nome_mes, hoje):
    P, NEG, r = c["P"], c["NEG"], c["r"]
    negs = sorted([a for a in P if NEG[a]], key=lambda a: (-len(NEG[a]), a))
    total_neg = sum(len(NEG[a]) for a in P)
    mmam = c["mmam_calc"]
    fechado = c["ult"] >= c["dias"]
    proj = r.get("mmam_projetada")
    s = mt.novo()
    s.y += 6 * MM
    s.h1(f"Reunião Mensal de Acompanhamento do C-98, {nome_mes}")
    s.sub(f"Contrato nº 005/CELOG-PAMALS/2025 (VEE ONE). Dados do site C-98A: planilha de emergências e cômputo mensal "
          f"até {hoje:%d/%m/%Y}" + ("." if fechado else f"; do dia {c['ult'] + 1:02d} em diante é projeção."))
    montadas_ult = int(c["m"][(c["m"].dia == c["ult"]) & c["m"].montada.notna()].montada.sum())
    itens = [(f"{br(mmam)}%", f"MMAM do cômputo do site\n{c['mont']} de {c['cel']} aeronave-dias")]
    if not fechado and proj is not None:
        itens.append((f"{br(float(proj))}%", "projeção do mês\ncom os dias que faltam"))
    ref = mmam if fechado or proj is None else float(proj)
    itens += [(ifd(ref), "IFD pela MMAM\ndo cômputo"),
              (str(total_neg), f"aeronave-dias negativados\nem {len(negs)} {plural(len(negs), 'avião', 'aviões')}"),
              (f"{montadas_ult} de {len(P)}", f"montadas em {hoje:%d/%m}\naviões pontuados")]
    s.faixa(itens)
    (xe, le), (xd, ld) = _duas_colunas(s, 0.46)
    y0 = s.y + 2 * MM
    s.y = y0
    s.h2("Aviões negativados no mês", x=xe, largura_px=le)
    itens_l = [f"FAB {a} ({c['base'][a]}): {len(NEG[a])} {plural(len(NEG[a]), 'dia', 'dias')}, "
               f"{br(c['pp_aviao'][a])} {plural(round(c['pp_aviao'][a], 2), 'ponto', 'pontos')} da MMAM" for a in negs]
    if itens_l:
        s.lista_numerada(itens_l, 11, x=xe, largura_px=le, entre_mm=0.6)
    else:
        s.paragrafo("Nenhum avião negativou no mês.", 11, x=xe, largura_px=le)
    y_esq = s.y
    s.y = y0
    s.h2("Como ler", x=xd, largura_px=ld)
    s.paragrafo("Os aviões negativados aparecem em blocos por base. Cada um tem um slide: a faixa de cima mostra os dias com "
                "AIFP ou IPLR em aberto, a de baixo os dias que tiraram ponto, e em itálico o motivo dos dias em aberto que "
                "não contaram. A tabela traz cada emergência que negativou, da data da emergência ao atendimento, com os dias "
                "e o peso na MMAM.", 11, x=xd, largura_px=ld)
    s.paragrafo(f"Peso na MMAM: um aeronave-dia negativado tira 100 ÷ ({len(c['dias_apurados'])} dias × aviões pontuados "
                f"no dia) pontos percentuais, cerca de {br(100 / (len(c['dias_apurados']) * len(P)), 3)} ponto em "
                f"{nome_mes.split('/')[0]}. A soma dá 100 − MMAM.", 11, x=xd, largura_px=ld, cor=MUTED)
    s.y = max(s.y, y_esq)
    mt.fechar(s, "capa")


def _objetivo_pauta(mt, nome_mes, mes_minusculo):
    s = mt.novo()
    s.h2("Objetivo")
    s.paragrafo(f"Apresentar a média mensal de aeronaves montadas (MMAM) do Contrato 005/CELOG-PAMALS/2025 em "
                f"{mes_minusculo}, o que negativou cada avião, as trocas de peça entre aviões, os pagamentos, os empréstimos "
                "e devoluções, os reparáveis, os atrasos e a situação dos orçamentos.", 12.5, largura_px=270 * MM)
    s.y += 4 * MM
    s.h2("Pauta")
    s.y += 1 * MM
    secoes = mt.secoes
    meio = (len(secoes) + 1) // 2
    (xe, le), (xd, ld) = _duas_colunas(s, 0.5)
    y0 = s.y
    f = fpt(12, "serif")
    fn = fpt(9.4, "sans", 600)
    for col, (x, l) in enumerate(((xe, le), (xd, ld))):
        y = y0
        for i, (titulo, pag) in enumerate(secoes[col * meio:(col + 1) * meio], start=col * meio + 1):
            asc, desc = f.getmetrics()
            base = y + asc
            s.d.text((x, base), f"{i}.", font=f, fill=INK, anchor="ls")
            s.d.text((x + 7 * MM, base), titulo, font=f, fill=INK, anchor="ls")
            s.d.text((x + l, base), f"slide {pag}", font=fn, fill=MUTED, anchor="rs")
            y += (asc + desc) * 1.55
            s.fio(x + 7 * MM, y - 1.2 * MM, x + l, se.FIO_FINO, 0.5)
        s.conferir(y, "pauta")
    mt.fechar(s, "objetivo e pauta", posicao=1)


def _tabela_12(mt, c, ind, motivo_ind, nome_mes, hoje):
    ctx = c["ctx"]
    P, NEG = c["P"], c["NEG"]
    negs = [a for a in P if NEG[a]]
    s = mt.novo()
    s.h2(f"Tabela 1.2: {len(negs)} de {len(P)} aviões tiveram dia negativado em {nome_mes}")
    s.sub("Matriz aeronave × dia agrupada pela base da emergência. "
          + ("MMAM, P, PMAX e IFD da planilha oficial do mês no Drive." if ind
             else "Planilha oficial do mês indisponível: MMAM, P, PMAX e IFD do cômputo do site."))
    s.legenda([("neg", "negativado"), ("naoconta", "AIFP ou IPLR aberta, não contou"), ("mont", "montado"),
               (None, "número à direita: dias negativados")])
    larg_mat = 236 * MM
    x_dir = s.x0 + larg_mat + 9 * MM
    l_dir = s.x1 - x_dir
    y0 = s.y
    pct = {d: 100 * v for d, v in c["m"][c["m"].montada.notna()].groupby("dia").montada.mean().items()}
    k = larg_mat / 1000
    disponivel = s.limite - y0 - 7 * MM
    row = (disponivel / k - cr.altura_matriz_vb(0)) / max(len(P), 1)
    row = max(12.0, min(row, 17.0))
    alt = cr.painel_matriz(s, s.x0, y0, larg_mat, ctx, todos_os_dias=True, pct_dia=pct, row=row)
    s.conferir(y0 + alt, "matriz")
    fora = [str(a) for a in c["r"].get("aeronaves_fora_listadas", [])]
    if fora:
        s.texto(s.x0 + 2 * MM, y0 + alt + 1 * MM, "Fora do contrato no mês, sem pontuação: " + lista_e(f"FAB {a}" for a in fora) + ".",
                8.2, "sans", 400, MUTED)
        s.conferir(y0 + alt + 6 * MM, "matriz")
    # coluna da direita: indicadores oficiais
    s.y = y0
    fr = fpt(8.6, "sans")
    if ind:
        s.paragrafo(f"Planilha oficial: {ind['arquivo']}, aba 1.2", 8.6, "sans", x=x_dir, largura_px=l_dir, cor=MUTED,
                    entrelinha=1.35, depois_mm=2)
        valores = [(f"{br(ind['mmam'] * 100)}%", "MMAM"), (inteiro(ind["pontuacao_obtida"]), "pontuação obtida (P)"),
                   (inteiro(ind["pont_max"]), "pontuação máxima no mês (PMAX)"), (br(ind["ifd"]), "IFD")]
    else:
        s.paragrafo("Planilha oficial do mês indisponível; números do cômputo do site.", 8.6, "sans", x=x_dir,
                    largura_px=l_dir, cor=VINHO, entrelinha=1.35, depois_mm=2)
        valores = [(f"{br(c['mmam_calc'])}%", "MMAM (cômputo do site)"), (inteiro(c["mont"]), "aeronave-dias montados (P)"),
                   (inteiro(c["cel"]), "aeronave-dias pontuados (PMAX)"), (ifd(c["mmam_calc"]), "IFD pela MMAM do cômputo")]
    fn = fpt(19, "sans", 700)
    for numero, rot in valores:
        s.fio(x_dir, s.y, s.x1, INK if rot.startswith("MMAM") else CINZA, 0.8)
        asc, desc = fn.getmetrics()
        s.d.text((x_dir, s.y + 1.5 * MM + asc), numero, font=fn, fill=INK, anchor="ls")
        s.d.text((x_dir, s.y + 1.5 * MM + asc + desc + 3.6 * MM), rot, font=fr, fill=MUTED, anchor="ls")
        s.y += 1.5 * MM + asc + desc + 6.2 * MM
    s.fio(x_dir, s.y, s.x1, INK, 0.8)
    s.y += 3 * MM
    txt = f"Cômputo do site: MMAM de **{br(c['mmam_calc'])}%**, {c['mont']} de {c['cel']} aeronave-dias montados."
    if ind:
        dif = abs(ind["pont_max"] - c["cel"]) > 0.5 or abs(ind["pontuacao_obtida"] - c["mont"]) > 0.5
        if abs(ind["pont_max"] - c["cel"]) > 0.5:
            txt += (f" A planilha oficial tem PMAX {inteiro(ind['pont_max'])}, contra {c['cel']} aeronave-dias no cômputo: "
                    "ainda não foi preenchida até o fim do mês.")
        elif dif:
            txt += f" A pontuação da planilha oficial difere da do cômputo em {abs(ind['pontuacao_obtida'] - c['mont']):.0f}."
        else:
            txt += " Bate com a planilha oficial."
    else:
        txt += f" Planilha oficial não lida: {motivo_ind}."
    s.paragrafo(txt, 9.6, "serif", x=x_dir, largura_px=l_dir, entrelinha=1.4)
    mt.fechar(s, "tabela 1.2")


def _resumo_bases(mt, c, nome_mes):
    P, NEG, base, pp = c["P"], c["NEG"], c["base"], c["pp_aviao"]
    negs = [a for a in P if NEG[a]]
    bases_neg = sorted({base[a] for a in negs}, key=lambda b: (-c["pp_base"][b], b))
    perdido = 100 - c["mmam_calc"]
    s = mt.novo()
    if negs:
        b0 = bases_neg[0]
        s.h2(f"Negativação por base: a {b0} concentrou {br(c['pp_base'][b0])} dos {br(perdido)} pontos perdidos")
    else:
        s.h2("Negativação por base: nenhum avião negativou")
    s.sub(f"Pontos percentuais da MMAM. Um aeronave-dia negativado tira 100 ÷ ({len(c['dias_apurados'])} dias × aviões "
          f"pontuados no dia); a soma de todos dá 100 − MMAM ({br(perdido)}).")
    (xe, le), (xd, ld) = _duas_colunas(s, 0.6)
    y0 = s.y
    linhas = []
    for b in bases_neg:
        avs = sorted([a for a in negs if base[a] == b], key=lambda a: (-len(NEG[a]), a))
        for i, a in enumerate(avs):
            n_emg = sum(1 for (num, mat), n in c["dias_emerg"].items() if mat == a and n > 0)
            linhas.append([b if i == 0 else "", f"FAB {a}", str(len(NEG[a])), (br(pp[a]), "neg"), str(n_emg),
                           f"{br(c['mmam_calc'] + pp[a])}%"])
        linhas.append({"celulas": [f"Total {b}", "", str(sum(len(NEG[a]) for a in avs)), (br(c["pp_base"][b]), "neg"), "",
                                   f"{br(c['mmam_calc'] + c['pp_base'][b])}%"], "total": True})
    linhas.append({"celulas": ["Todas as bases", f"{len(negs)} aviões", str(sum(len(NEG[a]) for a in negs)),
                               (br(perdido), "neg"), "", "100,00%"], "total": True})
    cols = [dict(t="Base"), dict(t="Avião"), dict(t="Dias negativados", al="r"), dict(t="Pontos da MMAM", al="r"),
            dict(t="Emergências que negativaram", al="r"), dict(t="MMAM sem esses dias", al="r")]
    tab = Tabela(cols, linhas, le, 9)
    tab.desenhar(s, xe, y0, onde="resumo por base")
    y_esq = y0 + tab.altura()
    s.y = y0
    s.h2("Quanto pesou", x=xd, largura_px=ld)
    meta = 95.0
    faltou = meta - c["mmam_calc"]
    if c["mmam_calc"] < meta:
        s.paragrafo(f"A MMAM de **{br(c['mmam_calc'])}%** dá IFD {ifd(c['mmam_calc'])}. Para IFD 1,00 (95%) faltaram "
                    f"{br(faltou)} pontos.", 11, x=xd, largura_px=ld)
        maiores = sorted(negs, key=lambda a: -pp[a])
        soma, usados = 0.0, []
        for a in maiores:
            if soma >= faltou:
                break
            soma += pp[a]
            usados.append(a)
        if usados and soma >= faltou:
            s.paragrafo(f"Sem os dias negativados {plural(len(usados), 'do', 'dos')} "
                        f"{lista_e('FAB ' + a for a in usados)}, a MMAM seria {br(c['mmam_calc'] + soma)}%.",
                        11, x=xd, largura_px=ld)
    else:
        s.paragrafo(f"A MMAM de **{br(c['mmam_calc'])}%** já dá IFD {ifd(c['mmam_calc'])}.", 11, x=xd, largura_px=ld)
    s.paragrafo("A coluna “MMAM sem esses dias” mostra a MMAM do mês se o avião (ou a base) não tivesse dia negativado, "
                "com os outros iguais.", 10, x=xd, largura_px=ld, cor=MUTED)
    s.y = max(s.y, y_esq)
    mt.fechar(s, "negativação por base")


def _linhas_detalhe(c, a):
    mo = c["mo"][c["mo"].matricula == a].copy()
    h = c["e_mes"]
    linhas = []
    for _, x in mo.sort_values(["periodo_no_mes_inicio", "numero_emergencia"]).iterrows():
        e = h[(h.numero_emergencia == x.numero_emergencia) & (h.matricula_aeronave == a)]
        e = e.iloc[0] if len(e) else None
        p0, p1 = pd.Timestamp(x.periodo_no_mes_inicio), pd.Timestamp(x.periodo_no_mes_fim)
        qtd = ""
        if e is not None and str(e.quantidade) not in ("", "nan", "None"):
            un = "" if str(e.unidade_medida) in ("nan", "None") else e.unidade_medida
            qtd = f"{str(e.quantidade).replace('.0', '')} {un}".strip()
        chave = (x.numero_emergencia, a)
        if not c["dias_emerg"].get(chave):
            continue  # período no cômputo, mas nenhum dia contou (ex.: todo suspenso)
        faixa = c["faixa_emerg"].get(chave)
        if faixa:
            p0, p1 = pd.Timestamp(c["ano"], c["mes"], faixa[0]), pd.Timestamp(c["ano"], c["mes"], faixa[1])
        linhas.append([
            x.numero_emergencia, str(x.pn), nome_item(x.nomenclatura),
            "" if e is None else str(e.categoria), str(x.tipo), qtd,
            f_data(x.data_abertura), f_data(x.data_info),
            "" if e is None else f_data(e.prazo_entrega), "" if e is None else f_data(e.dpe),
            str(x.estoque), (f"{p0:%d/%m} a {p1:%d/%m}", "neg"), (str(c["dias_emerg"].get(chave, 0)), "neg"),
            (br(c["pp_emerg"].get(chave, 0)), "neg"), f_data(x.data_cancelamento) or "aberta",
        ])
    return linhas


COLS_DETALHE = [dict(t="Emergência"), dict(t="PN"), dict(t="Item", quebra=True), dict(t="Cat"), dict(t="Tipo"),
                dict(t="Qtd"), dict(t="DT_EMG"), dict(t="INFO EMG"), dict(t="Prazo"), dict(t="DPE VEE ONE"),
                dict(t="Estoque"), dict(t="Negativa no mês"), dict(t="Dias", al="r"), dict(t="Pontos da MMAM", al="r"),
                dict(t="Atendida")]


def _slides_avioes(mt, c, nome_mes, notas):
    P, NEG, base = c["P"], c["NEG"], c["base"]
    negs = [a for a in P if NEG[a]]
    ordem_bases = sorted({base[a] for a in negs}, key=lambda b: (-c["pp_base"][b], b))
    legf = [("aberta", "AIFP ou IPLR em aberto"), ("neg", "negativado"), (None, "contorno vermelho: pode negativar"),
            (None, "cheio: dias que contaram"), (None, "seta: segue aberta")]
    for b in ordem_bases:
        avs = sorted([a for a in negs if base[a] == b], key=lambda a: (-len(NEG[a]), a))
        for i_av, a in enumerate(avs, start=1):
            e_anv = c["e_mes"][c["e_mes"].matricula_aeronave == a]
            nums = {num for (num, mat), n in c["dias_emerg"].items() if mat == a and n > 0}
            e_sel = e_anv[e_anv.numero_emergencia.isin(nums)]
            linhas = _linhas_detalhe(c, a)
            linhas.append({"celulas": [f"Total do FAB {a}", "", "", "", "", "", "", "", "", "", "",
                                       ("dias distintos", "muted"), (str(len(NEG[a])), "neg"), (br(c["pp_aviao"][a]), "neg"), ""],
                           "total": True})
            nd = len(NEG[a])
            titulo = (f"{b}, FAB {a}: {nd} {plural(nd, 'dia negativado', 'dias negativados')}, "
                      f"{br(c['pp_aviao'][a])} {plural(round(c['pp_aviao'][a], 2), 'ponto', 'pontos')} da MMAM")
            sub = (f"Base {b} ({i_av} de {len(avs)} {plural(len(avs), 'avião', 'aviões')} da base, {br(c['pp_base'][b])} pontos "
                   f"no total). {len(e_anv)} {plural(len(e_anv), 'emergência', 'emergências')} no mês, {len(e_sel)} "
                   f"{plural(len(e_sel), 'negativou; a ficha mostra só essa', 'negativaram; a ficha mostra só essas')}, e a faixa "
                   "de cima considera todas as AIFP e IPLR em aberto.")
            nota = notas.get(a, "") if notas else ""
            s = mt.novo()
            s.h2(titulo)
            s.sub(sub)
            s.legenda(legf)
            larg_ficha = 255 * MM
            rot = (f"{b}, {len(e_sel)} {plural(len(e_sel), 'emergência que negativou', 'emergências que negativaram')}, "
                   f"{nd} {plural(nd, 'dia negativado', 'dias negativados')}")
            alt_ficha = cr.painel_ficha(s, s.x0, s.y, larg_ficha, c["ctx"], a, e_sel, rotulo=rot, medir=True)
            tab = Tabela(COLS_DETALHE, linhas, s.larg, 8.2)
            alt_nota = (s.medir_paragrafo(nota, 8.8, s.larg - 4 * MM, "serif", 1.35) + 3 * MM) if nota else 0
            cabe = s.resta() - alt_ficha - 2 * MM
            if tab.altura() + alt_nota <= cabe:
                cr.painel_ficha(s, s.x0, s.y, larg_ficha, c["ctx"], a, e_sel, rotulo=rot)
                s.y += alt_ficha + 1 * MM
                tab.desenhar(s, s.x0, s.y, onde=f"FAB {a}")
                s.y += tab.altura()
                if nota:
                    s.nota_lateral(nota)
                mt.fechar(s, f"FAB {a}")
            else:
                # ficha numa lâmina, tabela (e nota) na seguinte
                cr.painel_ficha(s, s.x0, s.y, larg_ficha, c["ctx"], a, e_sel, rotulo=rot)
                s.y += alt_ficha
                s.conferir(s.y, f"ficha FAB {a}")
                mt.fechar(s, f"FAB {a}")
                _tabela_paginada(mt, f"FAB {a} (tabela)", f"{b}, FAB {a}: emergências que negativaram", None, tab,
                                 depois=(lambda sl, n=nota: sl.nota_lateral(n)) if nota else None, altura_depois=alt_nota)


def _trocas(mt, c, momentos, nome_mes):
    P = c["P"]
    trocas = [t for t in c["trocas"] if t["de"] in P or t["para"] in P]
    if not trocas and not momentos:
        return False
    mt.secao("Trocas de peça entre aviões")
    if momentos:
        s = mt.novo()
        s.h2(momentos["titulo"])
        if momentos.get("fonte"):
            s.sub(momentos["fonte"])
        s.legenda([("com", "com a peça"), ("sem", "sem a peça"), ("teste", "peça recuperada, em teste"),
                   ("aguarda", "peça na base, aguardando instalação"), (None, "seta: peça que mudou de avião")])
        alt = cr.painel_momentos(s, s.x0, s.y + 1 * MM, 300 * MM, momentos)
        s.conferir(s.y + alt, "momentos")
        mt.fechar(s, "momentos da troca")
    POR = 7
    for k in range(0, len(trocas), POR):
        s = mt.novo()
        cont = " (continuação)" if k else ""
        n = len(trocas)
        s.h2(f"{n} {plural(n, 'troca', 'trocas')} de peça entre aviões registradas na coluna U{cont}")
        s.sub("Lidas da coluna U (Observação Coordenadoria / Fiscal). O avião que cede a peça fica sem o item; "
              "a negativação acompanha a peça, sem contar o mesmo dia duas vezes.")
        alt = cr.painel_trocas(s, s.x0, s.y, 300 * MM, trocas[k:k + POR], set(P))
        s.conferir(s.y + alt, "trocas")
        mt.fechar(s, "trocas" + (f" ({k // POR + 1})" if k else ""))
    return True


def _pagamentos(mt, df, contrato):
    mensal = df[df["tipo_registro"] == "mensal"].copy()
    mensal["data_dt"] = pd.to_datetime(mensal["data"], errors="coerce")
    mensal = mensal.sort_values("data_dt", ascending=False)
    pend = mensal[~mensal["situacao"].astype(str).str.startswith(("Pago", "Liquidado"))]
    linhas = []
    for _, r in mensal.iterrows():
        sit = str(r["situacao"])
        estilo = "neg" if not sit.startswith(("Pago", "Liquidado")) else None
        pago = f_data(r.get("data_pagamento"))
        linhas.append([str(r["referencia"]), nf(r["numero_nota_fiscal"]), f_data(r["data_dt"]), (moeda(r["valor_nfs"]), None),
                       f_data(r.get("vencimento")), (sit, estilo), pago or "", str(r.get("ordem_pagamento") or "").replace("nan", "")])
    cols = [dict(t="Mês de referência"), dict(t="NF"), dict(t="Emissão"), dict(t="Valor da NF", al="r"), dict(t="Vencimento"),
            dict(t="Situação"), dict(t="Pagamento (OB)"), dict(t="NP")]

    def antes(s):
        s.faixa([(moeda(contrato["valor_total_contrato"]), "valor total\ndo contrato"),
                 (moeda(contrato["valor_empenhado"]), "empenhado"),
                 (moeda(contrato["valor_liquidado"]), "liquidado"),
                 (moeda(contrato["saldo_a_faturar"]), "saldo a faturar\n(empenhado − liquidado)")], gap_mm=14, tam_num=17)

    ultimo = mensal.iloc[0] if len(mensal) else None
    titulo = "Pagamentos do Módulo I (horas de voo)"
    if ultimo is not None:
        titulo = (f"Pagamentos do Módulo I: NF {nf(ultimo['numero_nota_fiscal'])} de {ultimo['referencia']} "
                  f"{'ainda não liquidada' if len(pend) else 'liquidada'}")
        if len(pend) > 1:
            titulo = f"Pagamentos do Módulo I: {len(pend)} NFs ainda não liquidadas"
    tab = Tabela(cols, linhas, LARG_UTIL, 8.4)
    _tabela_paginada(mt, "pagamentos", titulo,
                     "Planilha 005 online (aba Controle de Pagamentos), uma linha por NF mensal, da mais recente para a mais antiga. "
                     "NL/CPR com NP e sem OB depois do vencimento é o fluxo normal do contrato.",
                     tab, antes=antes, titulo_cont="Pagamentos do Módulo I")


def _emprestimos(mt, do_mes, todos, nome_mes, hoje):
    pend = do_mes[do_mes["status"] == "Pendente"]
    q = do_mes["quantidade_efetiva"].sum()
    linhas = []
    for _, r in do_mes.iterrows():
        st_ = str(r["status"])
        linhas.append([inteiro(r["numero_ordem"]), str(r["part_number"]), str(r["descricao"]), str(r["categoria"]),
                       str(r.get("quantidade_texto") or "").replace("nan", ""), str(r.get("pedido_emg") or "").replace("nan", ""),
                       str(r.get("anv") or "").replace("nan", ""), str(r.get("destino") or "").replace("nan", ""),
                       f_data(r["pedido_envio_dt"]), (st_, "neg" if st_ == "Pendente" else ("teal" if st_ in ("OK", "Reparável – computado") else None))])
    cols = [dict(t="Ordem"), dict(t="PN"), dict(t="Descrição", quebra=True, max_mm=60), dict(t="Cat"), dict(t="Qtd"),
            dict(t="Pedido / emergência", quebra=True, max_mm=40), dict(t="ANV"), dict(t="Destino"), dict(t="Pedido de envio"),
            dict(t="Status")]

    def antes(s):
        s.faixa([(str(len(do_mes)), f"itens retirados\nem {nome_mes}"), (inteiro(q), "unidades"),
                 (str(len(pend)), "pendentes de devolução\n(status Pendente)"),
                 (str(len(do_mes) - len(pend)), "com devolução\nou computados")])

    titulo = (f"Empréstimos: {len(do_mes)} {plural(len(do_mes), 'item saiu', 'itens saíram')} do estoque FAB em {nome_mes}"
              if len(do_mes) else f"Empréstimos: nenhum item saiu do estoque FAB em {nome_mes}")
    tab = Tabela(cols, linhas, LARG_UTIL, 8.2)
    _tabela_paginada(mt, "empréstimos do mês", titulo,
                     "Planilha Devoluções, filtrada pela data do pedido de envio. “Desconsiderado” não entra.", tab, antes=antes,
                     titulo_cont=f"Empréstimos de {nome_mes}")

    # devoluções: consumível × reparável, base inteira
    cat = todos["categoria"].astype(str).str.strip().str.upper()
    cons, rep = todos[cat == "C"].copy(), todos[cat.isin(["R", "T"])].copy()
    hoje_ts = pd.Timestamp(hoje)
    c_total = cons["quantidade_efetiva"].sum()
    c_ok = cons.loc[cons["status"] == "OK", "quantidade_efetiva"].sum()
    c_aberto = cons[cons["status"] != "OK"].copy()
    c_aberto["dias"] = (hoje_ts - c_aberto["pedido_envio_dt"]).dt.days
    c_180 = c_aberto.loc[c_aberto["dias"] > 180, "quantidade_efetiva"].sum()
    r_total = rep["quantidade_efetiva"].sum()
    r_comp = rep.loc[rep["status"].isin(["Reparável – computado", "OK"]), "quantidade_efetiva"].sum()
    r_inf = rep.loc[rep["status"] == "Reparável – pendente", "quantidade_efetiva"].sum()
    r_sem = r_total - r_comp - r_inf
    s = mt.novo()
    pct = 100 * c_ok / c_total if c_total else 0
    s.h2(f"Devoluções: {br(pct, 1)}% das unidades consumíveis retiradas voltaram com baixa")
    s.sub("Planilha Devoluções, todos os meses, em unidades. Consumível (CAT C) dá baixa só com “OK” (entrega no PAMA-LS "
          "conferida pela Fiscalização). Reparável (CAT R/T) não dá baixa: só se controla o fluxo.")
    (xe, le), (xd, ld) = _duas_colunas(s, 0.5, 14)
    y0 = s.y
    s.h2("Consumíveis", x=xe, largura_px=le)
    yb = barras(s, xe, s.y + 1 * MM, le, [("retirado", c_total, INK), ("devolvido com baixa (OK)", c_ok, TEAL),
                                          ("em aberto", c_total - c_ok, VINHO), ("em aberto há mais de 180 dias", c_180, VINHO)],
                tam_pt=10, alt_barra_mm=4.2, larg_rotulo_px=62 * MM)
    s.y = y0
    s.h2("Reparáveis", x=xd, largura_px=ld)
    yb2 = barras(s, xd, s.y + 1 * MM, ld, [("retirado", r_total, INK), ("devolvido (computado)", r_comp, TEAL),
                                           ("informada, sem comprovação", r_inf, MUTED), ("sem devolução", r_sem, VINHO)],
                 tam_pt=10, alt_barra_mm=4.2, larg_rotulo_px=62 * MM)
    s.y = max(yb, yb2) + 5 * MM
    # em aberto por destino (base que recebeu o item)
    def por_destino(df, mascara):
        return df.loc[mascara].groupby(df["destino"].fillna("em branco").astype(str).str.strip())["quantidade_efetiva"].sum()
    c_ret = por_destino(cons, cons.index == cons.index)
    c_okd = por_destino(cons, cons["status"] == "OK")
    c_180d = por_destino(c_aberto, c_aberto["dias"] > 180)
    r_ret = por_destino(rep, rep.index == rep.index)
    r_compd = por_destino(rep, rep["status"].isin(["Reparável – computado", "OK"]))
    r_infd = por_destino(rep, rep["status"] == "Reparável – pendente")
    destinos = (c_ret.add(r_ret, fill_value=0)).sort_values(ascending=False)
    principais = list(destinos.index[:8])
    linhas = []
    for dst in principais + (["outros"] if len(destinos) > 8 else []):
        sel = [x for x in destinos.index if x not in principais] if dst == "outros" else [dst]
        g = lambda serie: float(serie.reindex(sel).fillna(0).sum())  # noqa: E731
        cab, cok = g(c_ret), g(c_okd)
        rab, rco, rin = g(r_ret), g(r_compd), g(r_infd)
        linhas.append([dst, inteiro(cab), inteiro(cok), (inteiro(cab - cok), "neg" if cab - cok else None), inteiro(g(c_180d)),
                       inteiro(rab), inteiro(rco), inteiro(rin), (inteiro(rab - rco - rin), "neg" if rab - rco - rin else None)])
    linhas.append({"celulas": ["Total", inteiro(c_total), inteiro(c_ok), (inteiro(c_total - c_ok), "neg"), inteiro(c_180),
                               inteiro(r_total), inteiro(r_comp), inteiro(r_inf), (inteiro(r_sem), "neg")], "total": True})
    cols = [dict(t="Destino"), dict(t="Consumíveis retirados", al="r"), dict(t="devolvidos com baixa", al="r"),
            dict(t="em aberto", al="r"), dict(t="há mais de 180 dias", al="r"), dict(t="Reparáveis retirados", al="r"),
            dict(t="devolvidos (computado)", al="r"), dict(t="informada, sem comprovação", al="r"),
            dict(t="sem devolução", al="r")]
    s.texto(s.x0, s.y, "Unidades por destino", 10, "sans", 600)
    s.y += 6 * MM
    tab = Tabela(cols, linhas, s.larg, 8.8)
    if tab.altura() <= s.resta():
        tab.desenhar(s, s.x0, s.y, onde="devoluções por destino")
        s.y += tab.altura()
    mt.fechar(s, "devoluções")


def _reparaveis(mt, abertas):
    total = len(abertas)
    onde = abertas["onde_se_encontra"].fillna("sem registro").astype(str).str.strip()
    n_emp = int(onde.isin(VALORES_ONDE_ENCONTRA_EMPRESA).sum())
    n_ter = int(onde.isin(VALORES_ONDE_ENCONTRA_TERCEIRIZADA).sum())
    n_fab = total - n_emp - n_ter
    s = mt.novo()
    s.h2(f"Reparáveis: {total} OS em aberto, {n_emp} com a VEE ONE e {n_ter} nas terceirizadas")
    s.sub("Controle reparáveis C-98 (aba Divulgação), só as OS em aberto (ST_OS diferente de “OS concluída”).")
    s.faixa([(str(total), "OS em aberto"), (str(n_emp), "com a empresa\n(VEE ONE)"), (str(n_ter), "nas terceirizadas"),
             (str(n_fab), "nas bases FAB\nou em branco")])
    (xe, le), (xd, ld) = _duas_colunas(s, 0.5, 14)
    y0 = s.y
    cont = onde.value_counts()
    principais = cont.head(11)
    resto = int(cont.iloc[11:].sum())
    itens = [(k, int(v), VINHO if k in VALORES_ONDE_ENCONTRA_EMPRESA else (MUTED if k in VALORES_ONDE_ENCONTRA_TERCEIRIZADA else INK))
             for k, v in principais.items()]
    if resto:
        itens.append(("outros", resto, INK))
    itens = [("em branco" if k == "sem registro" else k, v, cor) for k, v, cor in itens]
    s.texto(xe, y0, "Onde se encontra", 10, "sans", 600)
    s.texto(xe + le, y0, "vinho: empresa · cinza: terceirizada · grafite: FAB", 8.2, "sans", 400, MUTED, ancora="ra")
    yb = barras(s, xe, y0 + 6 * MM, le, itens, tam_pt=9.4, alt_barra_mm=3.0, gap_mm=1.6, larg_rotulo_px=34 * MM)
    cond = abertas["condicao"].fillna("em branco").astype(str).str.strip().replace("", "em branco").value_counts()
    s.texto(xd, y0, "Condição", 10, "sans", 600)
    yb2 = barras(s, xd, y0 + 6 * MM, ld, [(k.capitalize() if k.isupper() else k, int(v), INK) for k, v in cond.head(12).items()],
                 tam_pt=9.4, alt_barra_mm=3.0, gap_mm=1.6, larg_rotulo_px=62 * MM)
    s.y = max(yb, yb2)
    mt.fechar(s, "reparáveis")


def _atrasos(mt, abertas, concl, ini, fim, nome_mes):
    atrasadas = int((abertas["dias_atraso"] > 0).sum())
    linhas = []
    for _, r in abertas.iterrows():
        d = r["dias_atraso"]
        linhas.append([r["numero_emergencia"], f"FAB {r['matricula_aeronave']}", str(r["pn"]), nome_item(r["nomenclatura"]),
                       str(r["tpemg"]), str(r["situacao"]), f_data(r["data_abertura"]), f_data(r["prazo_entrega"]),
                       f_data(r.get("dpe")), (inteiro(d) if pd.notna(d) else "", "neg" if pd.notna(d) and d > 0 else None)])
    cols = [dict(t="Emergência"), dict(t="Aeronave"), dict(t="PN"), dict(t="Item", quebra=True, max_mm=55), dict(t="Tipo"),
            dict(t="Situação", quebra=True, max_mm=45), dict(t="Abertura"), dict(t="Prazo"), dict(t="DPE VEE ONE"),
            dict(t="Dias de atraso", al="r")]

    def antes(s):
        s.faixa([(str(len(abertas)), "em aberto\n(VEE ONE)"), (str(len(abertas) - atrasadas), "dentro do prazo"),
                 (str(atrasadas), "atrasadas")])

    tab = Tabela(cols, linhas, LARG_UTIL, 8.4)
    _tabela_paginada(mt, "atrasos em aberto",
                     f"Atrasos: {len(abertas)} {plural(len(abertas), 'emergência em aberto', 'emergências em aberto')}, "
                     f"{atrasadas} {plural(atrasadas, 'atrasada', 'atrasadas')}",
                     "Situação de agora, qualquer mês. Só provedor VEE ONE; comentário de cancelamento na coluna U tira a "
                     "emergência da lista (mesma regra do site).", tab, antes=antes, titulo_cont="Atrasos em aberto")

    total = len(concl)
    no_prazo = int((concl["dias_atraso"] <= 0).sum())
    atr = total - no_prazo
    pct = 100 * no_prazo / total if total else 0
    linhas = []
    for _, r in concl.iterrows():
        d = r["dias_atraso"]
        linhas.append([r["numero_emergencia"], f"FAB {r['matricula_aeronave']}", nome_item(r["nomenclatura"]), str(r["tpemg"]),
                       f_data(r["data_abertura"]), f_data(r["prazo_entrega"]), f_data(r["atendido_cancelado_dt"]),
                       (inteiro(d) if pd.notna(d) else "", "neg" if pd.notna(d) and d > 0 else None),
                       ("Atrasado", "neg") if pd.notna(d) and d > 0 else ("No prazo", "teal")])
    cols = [dict(t="Emergência"), dict(t="Aeronave"), dict(t="Item", quebra=True, max_mm=70), dict(t="Tipo"), dict(t="Abertura"),
            dict(t="Prazo"), dict(t="Atendida ou cancelada"), dict(t="Dias de atraso", al="r"), dict(t="Situação")]

    def antes2(s):
        s.faixa([(f"{ini:%d/%m} a {fim:%d/%m}", "período de apuração"), (str(total), "entregas previstas\n(atendidas ou canceladas)"),
                 (str(no_prazo), "no prazo"), (str(atr), "atrasadas"), (f"{br(pct)}%", "no prazo, no mês")])
        if total:
            s.y = barra_partes(s, s.x0, s.y, 200 * MM, [("no prazo", no_prazo, TEAL), ("atrasadas", atr, VINHO)], alt_mm=4) + 2 * MM

    tab = Tabela(cols, linhas, LARG_UTIL, 8.2)
    _tabela_paginada(mt, "entregas do mês", f"Entregas de {nome_mes}: {no_prazo} de {total} no prazo ({br(pct)}%)",
                     "Todo item VEE ONE atendido ou cancelado no mês, de qualquer aeronave ou tipo de emergência.", tab,
                     antes=antes2, titulo_cont=f"Entregas de {nome_mes}")


def _orcamentos(mt, df):
    orc = df[df["tipo_registro"] == "orcamento"].copy()
    orc["data_dt"] = pd.to_datetime(orc["data"], errors="coerce")
    abertos = orc[orc["numero_nota_fiscal"].isna()].copy()
    faturados = orc[orc["numero_nota_fiscal"].notna()].copy().sort_values("data_dt", ascending=False)
    abertos["previsto"] = pd.to_numeric(abertos["pendente"], errors="coerce")
    total_prev = abertos["previsto"].sum()

    def modulo(v):
        return {2: "II", 3: "III", 1: "I"}.get(int(v), str(v)) if pd.notna(v) else ""

    def nome_orc(ref):
        return re.sub(r"^Módulo\s+I+\s*[–-]\s*", "", str(ref)).strip()

    linhas = []
    for _, r in abertos.sort_values(["modulo", "referencia"]).iterrows():
        obs = sem_assinatura(r.get("observacao")) or str(r["situacao"])
        sit = str(r["situacao"])
        linhas.append([nome_orc(r["referencia"]), modulo(r["modulo"]),
                       (moeda(r["previsto"]) if pd.notna(r["previsto"]) else "sem valor ainda", None if pd.notna(r["previsto"]) else "muted"),
                       sit, obs])
    cols = [dict(t="Orçamento", quebra=True, max_mm=62), dict(t="Módulo"), dict(t="Valor aprovado ou estimado", al="r"),
            dict(t="Situação na planilha", quebra=True, max_mm=30), dict(t="Andamento (planilha 005 online)", quebra=True)]

    def antes(s):
        por_mod = abertos.groupby("modulo")["previsto"].sum()
        itens = [(str(len(abertos)), "orçamentos pedidos\nainda sem NF"), (moeda(total_prev), "valor aprovado ou\nestimado, somado")]
        for mdl, v in por_mod.items():
            itens.append((moeda(v), f"Módulo {modulo(mdl)}"))
        s.faixa(itens, gap_mm=14, tam_num=17)

    tab = Tabela(cols, linhas, LARG_UTIL, 8, min_pt=6.8)
    mt.secao("Orçamentos dos Módulos II e III")
    _tabela_paginada(mt, "orçamentos em andamento",
                     f"Orçamentos: {len(abertos)} em andamento, {moeda(total_prev)} aprovados ou estimados",
                     "Planilha 005 online, linhas de orçamento sem NF. Valor da coluna Pendente; andamento da coluna Observação.",
                     tab, antes=antes, titulo_cont="Orçamentos em andamento")

    linhas = []
    for _, r in faturados.iterrows():
        sit = str(r["situacao"])
        linhas.append([nome_orc(r["referencia"]), modulo(r["modulo"]), nf(r["numero_nota_fiscal"]), f_data(r["data_dt"]),
                       moeda(r["valor_nfs"]), (sit, None if sit.startswith(("Pago", "Liquidado")) else "neg"),
                       f_data(r.get("data_pagamento")), str(r.get("empenho") or "").replace("nan", "").replace("\n", " ")])
    cols = [dict(t="Orçamento", quebra=True), dict(t="Módulo"), dict(t="NF"), dict(t="Emissão"), dict(t="Valor da NF", al="r"),
            dict(t="Situação"), dict(t="Pagamento (OB)"), dict(t="Empenho", quebra=True, max_mm=45)]
    tab = Tabela(cols, linhas, LARG_UTIL, 8.4)
    soma = faturados["valor_nfs"].sum()
    _tabela_paginada(mt, "orçamentos faturados",
                     f"Orçamentos faturados: {len(faturados)} NFs, {moeda(soma)}",
                     "Planilha 005 online, linhas de orçamento com NF, da mais recente para a mais antiga.", tab,
                     titulo_cont="Orçamentos faturados")


def _como_conta(mt, c, nome_mes):
    s = mt.novo()
    (xe, le), (xd, ld) = _duas_colunas(s, 0.53, 12)
    y0 = s.y
    s.h2("Como o site faz a conta", x=xe, largura_px=le)
    s.lista_numerada([
        "Só entram emergências AIFP ou IPLR com “Estoque = Não”. ANCE e itens com estoque FAB não negativam.",
        "A contagem começa no primeiro dia útil depois da data de informação da emergência (coluna INFO EMG).",
        "Termina no dia anterior à data de atendimento (coluna Atd/cancelada).",
        "Um avião com duas emergências abertas no mesmo dia perde um ponto só naquele dia.",
        "Quando a base tira a peça de um avião e põe em outro, negativa o avião que ficou sem o item.",
        "Se a FAB resolve a falta com peça própria, a emergência recebe baixa no dia em que a FAB resolveu "
        "(“Atendida via ...”); se faltar de novo, abre-se outra.",
        "Suspensão e isenção são decisões do Fiscal registradas na coluna U, com a justificativa embaixo do motivo na ficha.",
        "“Cancelada” e “não é mais necessária” na coluna U tiram a emergência do cálculo.",
    ], 10.6, x=xe, largura_px=le, entre_mm=0.8)
    y_esq = s.y
    s.y = y0
    s.h2("Motivos e pesos", x=xd, largura_px=ld)
    for txt in ["_antes do aviso_: a emergência estava aberta, mas a contagem só começa no dia útil seguinte à data de informação.",
                "_estoque FAB_: atendida com estoque da FAB; não negativa.",
                "_suspensa pelo Fiscal_ ou _isenção do Fiscal_: período ou emergência que o Fiscal tirou da conta na coluna U.",
                "_cancelada ou desnecessária_: comentário de cancelamento; a emergência sai do cálculo.",
                f"Pontos da MMAM: cada aeronave-dia negativado vale 100 ÷ ({len(c['dias_apurados'])} dias × aviões pontuados no dia). "
                "Dia com duas emergências abertas no mesmo avião é dividido entre elas."]:
        s.paragrafo(txt, 10.2, x=xd, largura_px=ld, depois_mm=1.6)
    sem = [a for a in c["P"] if not (c["e_mes"].matricula_aeronave == a).any()]
    if sem:
        s.paragrafo("Sem emergência no mês: " + lista_e(f"FAB {a}" for a in sem) + ".", 10.2, x=xd, largura_px=ld, cor=MUTED)
    s.nota(f"MMAM de {br(c['mmam_calc'])}% em {nome_mes}: média das médias diárias de aviões montados, {c['mont']} de {c['cel']} "
           "aeronave-dias. Os números saem do mesmo cômputo do site; a MMAM oficial é a da RMA assinada.", 9.8, x=xd, largura_px=ld)
    s.y = max(s.y, y_esq)
    mt.fechar(s, "como o site faz a conta")


# ------------------------------------------------------------------------------------------ geração
def gerar_apresentacao_completa(ano, mes, caminho_saida, caminho_pdf=None, usar_drive=True, hoje=None):
    """Gera o PPTX (uma imagem por lâmina) e o PDF do mês. Devolve um dict com
    os caminhos, o número de lâminas, os nomes de cada uma e os avisos de layout."""
    caminho_saida = Path(caminho_saida)
    caminho_pdf = Path(caminho_pdf) if caminho_pdf else caminho_saida.with_suffix(".pdf")
    c = cr.contexto(ano, mes)
    nome_mes = f"{MESES[mes - 1]}/{ano}"
    hoje = hoje or date(ano, mes, c["ult"])
    mt = Montagem(f"Reunião Mensal de Acompanhamento do C-98, {nome_mes}",
                  f"Elaborado pela Fiscalização com dados do site C-98A (planilhas de emergências, Devoluções, reparáveis e "
                  f"005 online; cômputo até {date(ano, mes, c['ult']):%d/%m/%Y}).")
    ind, motivo_ind = _indicadores_oficiais(ano, mes) if usar_drive else (None, "leitura do Drive desligada (--sem-drive)")
    momentos = _complemento(ano, mes, "momentos")
    notas = _complemento(ano, mes, "notas") or {}

    _capa(mt, c, nome_mes, date(ano, mes, c["ult"]))
    mt.secao("Tabela 1.2: matriz aeronave × dia e MMAM")
    _tabela_12(mt, c, ind, motivo_ind, nome_mes, hoje)
    mt.secao("Negativação por base e por avião")
    _resumo_bases(mt, c, nome_mes)
    _slides_avioes(mt, c, nome_mes, notas)
    _trocas(mt, c, momentos, nome_mes)
    df_pag, contrato = _carregar_pagamentos()
    mt.secao("Pagamentos do Módulo I")
    _pagamentos(mt, df_pag, contrato)
    do_mes, todos = _carregar_emprestimos(ano, mes)
    mt.secao("Empréstimos e devoluções")
    _emprestimos(mt, do_mes, todos, nome_mes, hoje)
    mt.secao("Reparáveis")
    _reparaveis(mt, _carregar_reparaveis())
    abertas, concl, ini, fim = _carregar_atrasos(ano, mes)
    mt.secao("Atrasos e entregas do mês")
    _atrasos(mt, abertas, concl, ini, fim, nome_mes)
    _orcamentos(mt, df_pag)
    mt.secao("Como o site faz a conta")
    _como_conta(mt, c, nome_mes)
    # a pauta precisa do número de cada seção: entra por último, na 2ª posição
    mt.secoes = [(t, p + 1) for t, p in mt.secoes]
    _objetivo_pauta(mt, nome_mes, MESES[mes - 1])

    finais = mt.finais()
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    se.salvar_pptx(finais, caminho_saida)
    se.salvar_pdf(finais, caminho_pdf)
    return {"pptx": caminho_saida, "pdf": caminho_pdf, "slides": len(finais), "nomes": mt.nomes, "avisos": mt.avisos,
            "indicadores_oficiais": ind, "motivo_sem_indicadores": motivo_ind, "pngs": finais}


def gerar_apresentacao(ano, mes, caminho_saida, caminho_referencia=None):
    """Compatível com o botão antigo: gera e devolve o caminho do PPTX.
    `caminho_referencia` é ignorado (a base de layout deixou de ser usada)."""
    return gerar_apresentacao_completa(ano, mes, caminho_saida)["pptx"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Apresentação da RMA do C-98 (Contrato 005) no padrão da cronologia ilustrada.")
    ap.add_argument("ano", type=int)
    ap.add_argument("mes", type=int)
    ap.add_argument("--saida", help="caminho do .pptx (o .pdf sai ao lado)")
    ap.add_argument("--credencial", help="arquivo da conta de serviço do Google, se não estiver em .secrets/")
    ap.add_argument("--sem-drive", action="store_true", help="não busca a planilha oficial no Drive")
    ap.add_argument("--imagens", help="pasta para gravar também cada lâmina em PNG (conferência)")
    args = ap.parse_args()
    if args.credencial:
        from shared import drive_sync
        drive_sync.CAMINHO_CREDENCIAIS = Path(args.credencial).expanduser()
    destino = Path(args.saida) if args.saida else DADOS_TRATADOS / "atas" / f"RMA_{MESES[args.mes - 1].capitalize()}_{args.ano}_TESTE.pptx"
    res = gerar_apresentacao_completa(args.ano, args.mes, destino, usar_drive=not args.sem_drive)
    if args.imagens:
        pasta = Path(args.imagens)
        pasta.mkdir(parents=True, exist_ok=True)
        for i, dado in enumerate(res["pngs"], start=1):
            (pasta / f"slide_{i:02d}.png").write_bytes(dado)
    print(f"Gerado: {res['pptx']} e {res['pdf']} ({res['slides']} lâminas)")
    if res["indicadores_oficiais"]:
        print(f"Indicadores oficiais: {res['indicadores_oficiais']['arquivo']}")
    else:
        print(f"Sem indicadores oficiais: {res['motivo_sem_indicadores']}")
    for a in res["avisos"]:
        print("AVISO:", a)
