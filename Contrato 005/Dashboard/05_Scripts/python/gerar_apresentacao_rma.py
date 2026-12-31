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
1. Capa "RMA do mês" com a MMAM, o IFD, a comparação com o mês anterior e os
   quadrados (matriz aeronave × dia); objetivo e pauta.
2. Tabela 1.2 agrupada por base. MMAM, P, PMAX e IFD da planilha oficial do
   Drive (RMA finalizada, RMA em andamento ou Pré RMA, nessa ordem) quando
   ela já cobre o mês; senão, os números do cômputo do site.
3. Negativação por base (pontos da MMAM) e um slide por avião negativado, em
   blocos por base (ficha e tabela de cada emergência).
4. Trocas de peça entre aviões (coluna U) e os momentos da troca (JSON do mês).
5. Pagamentos por módulo (visual) e as NFs do Módulo I; empréstimos e
   devoluções; reparáveis; atrasos e entregas do mês.
6. Orçamentos dos Módulos II e III, com a etiqueta de com quem está cada um.

Sem explicação de leitura nem de cálculo nos slides (Wallace, 31/12/2026:
"é uma apresentação de slide ... não quero como ler, como é calculado").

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
from slides_editorial import (Slide, Tabela, MM, PT, INK, MUTED, VINHO, TEAL, CINZA, AZUL, AMBAR, fpt, largura,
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


def _arquivo_oficial(arquivos):
    """Planilha oficial do mês na pasta do Drive, na ordem: RMA finalizada (a da
    Fiscalização, sem "VEE ONE" no nome), RMA em andamento, Pré RMA. Só aqui; a
    Ata continua com `_baixar_rma_em_andamento`."""
    xlsx = [f for f in arquivos if f["name"].lower().endswith(".xlsx")]
    def achar(cond):
        candidatos = sorted((f for f in xlsx if cond(f["name"].lower())), key=lambda f: len(f["name"]))
        return candidatos[0] if candidatos else None
    return (achar(lambda n: "rma" in n and "finalizada" in n and "vee one" not in n)
            or achar(lambda n: "rma em andamento" in n)
            or achar(lambda n: "pré rma" in n or "pre rma" in n))


def _indicadores_oficiais(ano, mes):
    """MMAM, P, PMAX e IFD da planilha oficial do mês no Drive (mesma leitura
    da Ata). Devolve (dict ou None, motivo da falha)."""
    try:
        from shared import drive_sync
        from gerar_ata_reuniao import _localizar_pasta_mes, extrair_indicadores_rma
        arquivos = _localizar_pasta_mes(ano, mes)
        escolhido = _arquivo_oficial(arquivos)
        if escolhido is None:
            raise FileNotFoundError("Nenhuma RMA em andamento ou Pré RMA na pasta do mês")
        ind = extrair_indicadores_rma(drive_sync.baixar_arquivo(escolhido["id"]), ano, mes)
        ind["arquivo"] = escolhido["name"]
        ind["finalizada"] = "finalizada" in escolhido["name"].lower()
        if pd.isna(ind.get("ifd")):
            ind["ifd"] = float(ifd(ind["mmam"] * 100).replace(",", "."))
        return ind, None
    except Exception as e:  # sem credencial, sem pasta do mês, planilha fora do padrão
        return None, _motivo_curto(e)


def _oficial_completa(ind, c):
    """A planilha oficial só vale como número principal se já cobre o mês:
    PMAX de pelo menos 85% dos aeronave-dias do cômputo (dezembro/2026: a Pré
    RMA tinha PMAX 120 de 744 e dava 84,17%, número que não representa o mês)."""
    return bool(ind) and ind["pont_max"] >= 0.85 * c["cel"]


def _mmam_do_mes(ind, c):
    """(MMAM em %, rótulo da fonte) para capa e comparação entre meses."""
    if _oficial_completa(ind, c):
        return ind["mmam"] * 100, ("RMA finalizada" if ind.get("finalizada") else "planilha oficial")
    return c["mmam_calc"], "cômputo do site"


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
def _capa(mt, c, c_ant, ind, ind_ant, nome_mes, nome_ant):
    """Abertura "RMA do mês": a porcentagem e os quadrados (pedido do Wallace, 31/12/2026)."""
    P, NEG = c["P"], c["NEG"]
    negs = [a for a in P if NEG[a]]
    total_neg = sum(len(NEG[a]) for a in P)
    mmam, fonte = _mmam_do_mes(ind, c)
    s = mt.novo()
    s.texto(s.x0, s.y, "Reunião Mensal de Acompanhamento", 10, "sans", 600, MUTED)
    s.y += 6 * MM
    s.paragrafo(f"RMA de {nome_mes}", 38, "serif", peso=700, entrelinha=1.12, depois_mm=1)
    s.sub("Contrato nº 005/CELOG-PAMALS/2025 · aeronaves C-98 · VEE ONE")
    itens = [(f"{br(mmam)}%", f"MMAM de {nome_mes.split('/')[0]}\n{fonte}"), (ifd(mmam), "IFD")]
    if c_ant is not None:
        mmam_ant, fonte_ant = _mmam_do_mes(ind_ant, c_ant)
        dif = mmam - mmam_ant
        itens.append((f"{br(mmam_ant)}%", f"{nome_ant.split('/')[0]}\n{fonte_ant}"))
        itens.append((f"{'+' if dif >= 0 else '−'}{br(abs(dif))}", f"pontos em relação\na {nome_ant.split('/')[0]}"))
    itens.append((str(total_neg), f"aeronave-dias negativados\nem {len(negs)} {plural(len(negs), 'avião', 'aviões')}"))
    s.faixa(itens, tam_num=26, gap_mm=13)
    s.legenda([("neg", "negativado"), ("naoconta", "AIFP ou IPLR aberta, não contou"), ("mont", "montado")])
    disponivel = s.resta() - 1 * MM
    larg = s.larg
    row = (disponivel / (larg / 1000) - cr.altura_matriz_vb(0, todos_os_dias=True, pct_dia=False)) / max(len(P), 1)
    if row < 11:
        row = 11.0
        larg = disponivel / ((cr.altura_matriz_vb(len(P), todos_os_dias=True, pct_dia=False, row=row)) / 1000)
    row = min(row, 15.0)
    alt = cr.painel_matriz(s, s.x0, s.y, larg, c["ctx"], todos_os_dias=True, row=row)
    s.conferir(s.y + alt, "capa")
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
    completa = _oficial_completa(ind, c)
    s = mt.novo()
    s.h2(f"Tabela 1.2: {len(negs)} de {len(P)} aviões tiveram dia negativado em {nome_mes}")
    s.sub("Aeronave × dia, agrupada pela base da emergência.")
    s.legenda([("neg", "negativado"), ("naoconta", "AIFP ou IPLR aberta, não contou"), ("mont", "montado")])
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
    s.y = y0
    fr = fpt(8.6, "sans")
    if completa:
        s.paragrafo(ind["arquivo"].replace(".xlsx", ""), 8.6, "sans", x=x_dir, largura_px=l_dir, cor=MUTED,
                    entrelinha=1.35, depois_mm=2)
        valores = [(f"{br(ind['mmam'] * 100)}%", "MMAM"), (inteiro(ind["pontuacao_obtida"]), "pontuação obtida (P)"),
                   (inteiro(ind["pont_max"]), "pontuação máxima no mês (PMAX)"), (br(ind["ifd"]), "IFD")]
    else:
        s.paragrafo("Cômputo do site C-98A", 8.6, "sans", x=x_dir, largura_px=l_dir, cor=MUTED, entrelinha=1.35, depois_mm=2)
        valores = [(f"{br(c['mmam_calc'])}%", "MMAM"), (inteiro(c["mont"]), "pontuação obtida (P)"),
                   (inteiro(c["cel"]), "pontuação máxima no mês (PMAX)"), (ifd(c["mmam_calc"]), "IFD")]
    fn = fpt(19, "sans", 700)
    for numero, rot in valores:
        s.fio(x_dir, s.y, s.x1, INK if rot == "MMAM" else CINZA, 0.8)
        asc, desc = fn.getmetrics()
        s.d.text((x_dir, s.y + 1.5 * MM + asc), numero, font=fn, fill=INK, anchor="ls")
        s.d.text((x_dir, s.y + 1.5 * MM + asc + desc + 3.6 * MM), rot, font=fr, fill=MUTED, anchor="ls")
        s.y += 1.5 * MM + asc + desc + 6.2 * MM
    s.fio(x_dir, s.y, s.x1, INK, 0.8)
    s.y += 3 * MM
    if completa and abs(ind["mmam"] * 100 - c["mmam_calc"]) >= 0.005:
        s.paragrafo(f"Cômputo do site: {br(c['mmam_calc'])}%, {c['mont']} de {c['cel']}.", 9.4, "sans", x=x_dir,
                    largura_px=l_dir, cor=MUTED, entrelinha=1.35)
    elif ind and not completa:
        s.paragrafo(f"{ind['arquivo'].replace('.xlsx', '')}: em preenchimento (PMAX {inteiro(ind['pont_max'])}).", 9.4, "sans",
                    x=x_dir, largura_px=l_dir, cor=MUTED, entrelinha=1.35)
    mt.fechar(s, "tabela 1.2")


def _coluna_numeros(s, x, larg, valores, tam=19):
    """Números grandes empilhados entre fios (como a coluna da Tabela 1.2)."""
    fn = fpt(tam, "sans", 700)
    fr = fpt(8.8, "sans")
    for i, (numero, rot, cor) in enumerate(valores):
        s.fio(x, s.y, x + larg, INK if i == 0 else CINZA, 0.8)
        asc, desc = fn.getmetrics()
        s.d.text((x, s.y + 1.5 * MM + asc), numero, font=fn, fill=cor, anchor="ls")
        s.d.text((x, s.y + 1.5 * MM + asc + desc + 3.6 * MM), rot, font=fr, fill=MUTED, anchor="ls")
        s.y += 1.5 * MM + asc + desc + 6.4 * MM
    s.fio(x, s.y, x + larg, INK, 0.8)
    s.conferir(s.y, "números")


def _resumo_bases(mt, c, nome_mes):
    P, NEG, base, pp = c["P"], c["NEG"], c["base"], c["pp_aviao"]
    negs = [a for a in P if NEG[a]]
    bases_neg = sorted({base[a] for a in negs}, key=lambda b: (-c["pp_base"][b], b))
    perdido = 100 - c["mmam_calc"]
    mes = nome_mes.split("/")[0]
    s = mt.novo()
    if negs:
        b0 = bases_neg[0]
        s.h2(f"Negativação por base: a {b0} concentrou {br(c['pp_base'][b0])} dos {br(perdido)} pontos perdidos")
    else:
        s.h2("Negativação por base: nenhum avião negativou")
    s.sub(f"Dias negativados e pontos da MMAM de {nome_mes}, por base e por avião.")
    (xe, le), (xd, ld) = _duas_colunas(s, 0.62, 12)
    y0 = s.y
    linhas = []
    n_emg_total = 0
    for b in bases_neg:
        avs = sorted([a for a in negs if base[a] == b], key=lambda a: (-len(NEG[a]), a))
        n_emg_base = 0
        for i, a in enumerate(avs):
            n_emg = sum(1 for (num, mat), n in c["dias_emerg"].items() if mat == a and n > 0)
            n_emg_base += n_emg
            linhas.append([b if i == 0 else "", f"FAB {a}", str(len(NEG[a])), str(n_emg), (br(pp[a]), "neg")])
        n_emg_total += n_emg_base
        linhas.append({"celulas": [f"Total {b}", "", str(sum(len(NEG[a]) for a in avs)), str(n_emg_base),
                                   (br(c["pp_base"][b]), "neg")], "total": True})
    linhas.append({"celulas": ["Todas as bases", f"{len(negs)} {plural(len(negs), 'avião', 'aviões')}",
                               str(sum(len(NEG[a]) for a in negs)), str(n_emg_total), (br(perdido), "neg")], "total": True})
    cols = [dict(t="Base"), dict(t="Avião"), dict(t="Dias negativados", al="r"), dict(t="Emergências que negativaram", al="r"),
            dict(t="Pontos perdidos na MMAM", al="r")]
    tab = Tabela(cols, linhas, le, 9.6)
    tab.desenhar(s, xe, y0, onde="resumo por base")
    y_esq = y0 + tab.altura()
    s.y = y0
    valores = [(f"{br(c['mmam_calc'])}%", f"MMAM de {mes}", INK), (f"{br(perdido)}", "pontos perdidos, todas as bases", VINHO),
               (ifd(c["mmam_calc"]), "IFD", INK)]
    if c["mmam_calc"] < 95:
        valores.append((br(95 - c["mmam_calc"]), "pontos que faltaram para IFD 1,00 (95%)", INK))
        soma, usados = 0.0, []
        for a in sorted(negs, key=lambda a: -pp[a]):
            if soma >= 95 - c["mmam_calc"]:
                break
            soma += pp[a]
            usados.append(a)
        if usados and soma >= 95 - c["mmam_calc"]:
            valores.append((f"{br(c['mmam_calc'] + soma)}%", "MMAM sem os dias negativados " + plural(len(usados), "do ", "dos ")
                            + lista_e("FAB " + a for a in usados), TEAL))
    _coluna_numeros(s, xd, ld, valores)
    s.y = max(s.y, y_esq)
    mt.fechar(s, "negativação por base")


ASSINATURA = r"(?:Wallace|Ramon|Godoy)\s+\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?"


def _trechos_assinados(obs):
    """Coluna U em trechos que terminam na assinatura (Wallace, Ramon, Godoy + data)."""
    txt = re.sub(r"\s+", " ", str(obs or "")).strip()
    trechos, ini = [], 0
    for m in re.finditer(ASSINATURA + r"\.?", txt):
        trechos.append(txt[ini:m.end()].strip())
        ini = m.end()
    resto = txt[ini:].strip()
    if resto:
        trechos.append(resto)
    return trechos


def _texto_baixa(obs):
    """O comentário da coluna U que registra a baixa (recibo, DANFE, NF ou TR
    assinado, "atendida via", data de atendimento ou cancelamento), com quem
    escreveu. Pedido do Wallace (31/12/2026): "quem que cancelou? Baixa devido a
    recibo tal ... puxando o textozinho que o Ramon, o Godoy ou eu escreve"."""
    melhor, nota_max = "", 0
    for t in _trechos_assinados(obs):
        tl = t.lower()
        if re.search(r"assinad[oa]s? (no recebimento|em \d|pel)|atendid[ao] (pel[oa]|via|com estoque)|"
                     r"data de atendimento (lançada|corrigida)|localizad[oa] no drive|cancelad[oa] (pel|em)|cancelamento|"
                     r"não é mais necess|baixa (em|no|dada)", tl):
            nota = 3
            if re.search(r"\benviar\b|\bconfirmar\b|aguardando", tl):
                nota = 2
        elif re.search(r"recibo|danfe|nf-?e? ?\d|\btr \d|baixa", tl):
            nota = 2 if not re.search(r"\benviar\b|aguardando", tl) else 1
        else:
            nota = 0
        if nota and nota >= nota_max:
            melhor, nota_max = t, nota
    if len(melhor) > 330:
        assinatura = re.search(ASSINATURA + r"\.?$", melhor)
        corpo = melhor[: 330 - (len(assinatura.group(0)) + 2 if assinatura else 0)].rsplit(" ", 1)[0] + "…"
        melhor = corpo + (" " + assinatura.group(0) if assinatura else "")
    return melhor


def _baixa_curta(obs):
    """Documento da baixa e quem registrou, para tabela estreita: "recibo 1129/FAB/26 · Godoy 17/12/26"."""
    t = _texto_baixa(obs)
    if not t:
        return ""
    doc = re.search(r"(recibo\s+(?:HUB-)?\d+/FAB/\d+|DANFE\s+NF-?e\s*\d+|NF-?e?\s*\d{3,5}|TR\s+\d+|atendida via [^.;,]+|cancelad[ao]|cancelamento)",
                    t, re.I)
    quem = re.search(ASSINATURA, t)
    partes = [doc.group(1)[:40] if doc else "", quem.group(0) if quem else ""]
    return " · ".join(p for p in partes if p)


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
        baixa = _texto_baixa(e.obs_coordenadoria_fiscal) if e is not None and pd.notna(x.data_cancelamento) else ""
        if baixa:
            linhas.append({"nota": baixa, "cor": INK})
    return linhas


COLS_DETALHE = [dict(t="Emergência"), dict(t="PN"), dict(t="Item", quebra=True), dict(t="Cat"), dict(t="Tipo"),
                dict(t="Qtd"), dict(t="DT_EMG"), dict(t="INFO EMG"), dict(t="Prazo"), dict(t="DPE VEE ONE"),
                dict(t="Estoque"), dict(t="Negativa no mês"), dict(t="Dias", al="r"), dict(t="Pontos da MMAM", al="r"),
                dict(t="Atendida")]


def _slides_avioes(mt, c, nome_mes, notas):
    P, NEG, base = c["P"], c["NEG"], c["base"]
    negs = [a for a in P if NEG[a]]
    ordem_bases = sorted({base[a] for a in negs}, key=lambda b: (-c["pp_base"][b], b))
    legf = [("aberta", "AIFP ou IPLR em aberto"), ("neg", "negativado")]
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
            sub = (f"{len(e_anv)} {plural(len(e_anv), 'emergência', 'emergências')} no mês, {len(e_sel)} "
                   f"{plural(len(e_sel), 'negativou', 'negativaram')}. Base {b}: {br(c['pp_base'][b])} pontos no total.")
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
                   ("aguarda", "peça na base, aguardando instalação")])
        alt = cr.painel_momentos(s, s.x0, s.y + 1 * MM, 300 * MM, momentos)
        s.conferir(s.y + alt, "momentos")
        mt.fechar(s, "momentos da troca")
    POR = 7
    for k in range(0, len(trocas), POR):
        s = mt.novo()
        cont = " (continuação)" if k else ""
        n = len(trocas)
        s.h2(f"{n} {plural(n, 'troca', 'trocas')} de peça entre aviões registradas na coluna U{cont}")
        s.sub("Coluna U da planilha de emergências.")
        alt = cr.painel_trocas(s, s.x0, s.y, 300 * MM, trocas[k:k + POR], set(P))
        s.conferir(s.y + alt, "trocas")
        mt.fechar(s, "trocas" + (f" ({k // POR + 1})" if k else ""))
    return True


SITUACAO_CORES = [("Pago", "pago (OB ou SIAFI)", TEAL, "teal"), ("Liquidado", "liquidado (NP)", se.TEAL_M, "teal_m"),
                  ("Faturado", "faturado, aguardando liquidação", AMBAR, "ambar")]
CORES_MODULO = {1: AZUL, 2: se.ROXO, 3: se.CIANO}
DATA_BASE_REAJUSTE = pd.Timestamp(2025, 10, 8)


def _estilo_situacao(sit):
    for chave, _, _, estilo in SITUACAO_CORES:
        if str(sit).startswith(chave):
            return estilo
    return "neg"


def _carregar_reajuste():
    caminho = DADOS_TRATADOS / "base_reajuste_tratada.xlsx"
    try:
        return (pd.read_excel(caminho, sheet_name="Indicadores"), pd.read_excel(caminho, sheet_name="NotasFiscais"))
    except Exception:
        return None, None


def _saldos_modulo(df, indicadores, nfs_dem):
    """Mesma conta da aba Pagamentos do site (pagamentos.py::_saldo_por_modulo):
    saldo após o 1º reajuste − NFs fora da tabela "Antes do 1° Reajuste" −
    orçamentos pedidos sem NF (coluna Pendente)."""
    if indicadores is None:
        return {}
    nf_antes = set()
    if nfs_dem is not None and not nfs_dem.empty:
        antes = nfs_dem[nfs_dem["periodo"].astype(str).str.startswith("Antes")]
        nf_antes = set(pd.to_numeric(antes["nota_fiscal"], errors="coerce").dropna().astype(int))
    numero_nf = pd.to_numeric(df["numero_nota_fiscal"], errors="coerce")
    depois = (numero_nf.notna() & ~numero_nf.isin(nf_antes)) if nf_antes else (pd.to_datetime(df["data"], errors="coerce") > DATA_BASE_REAJUSTE)
    abertos = df[(df["tipo_registro"] == "orcamento") & df["numero_nota_fiscal"].isna()]
    previsto = pd.to_numeric(abertos["pendente"], errors="coerce")
    saida = {}
    for m in (1, 2, 3):
        achados = indicadores[indicadores["indicador"] == f"Saldo do Módulo {m} após 1° Reajuste"]
        if achados.empty:
            continue
        inicial = float(achados.iloc[0]["valor"])
        faturado = float(df.loc[(df["modulo"] == m) & depois, "valor_nfs"].sum())
        comprometido = float(previsto[abertos["modulo"] == m].sum())
        saida[m] = {"hoje": inicial - faturado, "comprometido": comprometido, "livre": inicial - faturado - comprometido}
    return saida


def _mi(v):
    """R$ abreviado para o gráfico: R$ 24,9 mi / R$ 470 mil."""
    if abs(v) >= 1e6:
        return f"R$ {br(v / 1e6, 1)} mi"
    if abs(v) >= 1e3:
        return f"R$ {v / 1e3:,.0f} mil".replace(",", ".")
    return moeda(v)


def _pagamentos_modulos(mt, df, contrato):
    """Pagamentos por módulo, visual e colorido (pedido do Wallace, 31/12/2026)."""
    indicadores, nfs_dem = _carregar_reajuste()
    saldos = _saldos_modulo(df, indicadores, nfs_dem)
    com_nf = df[pd.to_numeric(df["valor_nfs"], errors="coerce").notna() & df["numero_nota_fiscal"].notna()].copy()
    com_nf["valor"] = pd.to_numeric(com_nf["valor_nfs"], errors="coerce")
    aguardando = com_nf[com_nf["situacao"].astype(str).str.startswith("Faturado")]["valor"].sum()
    s = mt.novo()
    s.h2(f"Pagamentos: {moeda(com_nf['valor'].sum())} faturados nos três módulos, {moeda(aguardando)} aguardando liquidação")
    s.sub("Planilha 005 online (Controle de Pagamentos) e Planilha Demonstrativa do reajuste.")
    s.faixa([(moeda(contrato["valor_total_contrato"]), "valor total do contrato"), (moeda(contrato["valor_empenhado"]), "empenhado"),
             (moeda(contrato["valor_liquidado"]), "liquidado"), (moeda(contrato["saldo_a_faturar"]), "saldo a faturar")],
            gap_mm=14, tam_num=18)
    gap = 12 * MM
    larg_col = (s.larg - 2 * gap) / 3
    y0 = s.y + 1 * MM
    nomes = {1: "horas de voo", 2: "orçamentos", 3: "orçamentos"}
    y_max = y0
    for i, m in enumerate((1, 2, 3)):
        x = s.x0 + i * (larg_col + gap)
        cor = CORES_MODULO[m]
        parte = com_nf[com_nf["modulo"] == m]
        y = y0
        s.d.rectangle([x, y, x + larg_col, y + 1.2 * MM], fill=cor)
        y += 3.5 * MM
        f_t = fpt(20, "sans", 700)
        s.d.text((x, y + f_t.getmetrics()[0]), f"Módulo {['I', 'II', 'III'][m - 1]}", font=f_t, fill=cor, anchor="ls")
        s.d.text((x + largura(f"Módulo {['I', 'II', 'III'][m - 1]}", f_t) + 3 * MM, y + f_t.getmetrics()[0]), nomes[m],
                 font=fpt(12, "sans"), fill=MUTED, anchor="ls")
        y += sum(f_t.getmetrics()) + 3 * MM
        f_n = fpt(26, "sans", 700)
        s.d.text((x, y + f_n.getmetrics()[0]), moeda(parte["valor"].sum()), font=f_n, fill=INK, anchor="ls")
        y += sum(f_n.getmetrics()) + 0.5 * MM
        s.d.text((x, y + fpt(9.4).getmetrics()[0]), f"faturado em {len(parte)} {plural(len(parte), 'NF', 'NFs')}",
                 font=fpt(9.4), fill=MUTED, anchor="ls")
        y += 9.4 * PT * 1.5 + 2 * MM
        partes = []
        for chave, rot, cor_s, _ in SITUACAO_CORES:
            v = parte.loc[parte["situacao"].astype(str).str.startswith(chave), "valor"].sum()
            if v:
                partes.append((rot, v, cor_s))
        outros = parte["valor"].sum() - sum(v for _, v, _ in partes)
        if outros > 0.005:
            partes.append(("outra situação", outros, MUTED))
        if partes:
            y = se.barra_partes(s, x, y, larg_col, partes, alt_mm=10, tam_pt=10, tam_num=15, formato=_mi,
                                rotulos_em_coluna=True) + 3 * MM
        sd = saldos.get(m)
        if sd:
            s.fio(x, y, x + larg_col, CINZA, 0.8)
            y += 2.5 * MM
            f_s = fpt(19, "sans", 700)
            s.d.text((x, y + f_s.getmetrics()[0]), moeda(sd["hoje"]), font=f_s, fill=cor, anchor="ls")
            y += sum(f_s.getmetrics()) + 0.5 * MM
            s.d.text((x, y + fpt(9.4).getmetrics()[0]), "saldo do módulo hoje", font=fpt(9.4), fill=MUTED, anchor="ls")
            y += 9.4 * PT * 1.6
            if sd["comprometido"]:
                if sd["livre"] < 0:
                    txt, cor_t = (f"{_mi(sd['comprometido'])} em orçamentos pedidos: passam o saldo em "
                                  f"{_mi(-sd['livre'])}"), VINHO
                else:
                    txt, cor_t = f"{_mi(sd['comprometido'])} em orçamentos pedidos · livre {_mi(sd['livre'])}", INK
                s.y = y
                y = s.paragrafo(txt, 10.5, "sans", x=x, largura_px=larg_col, peso=600, cor=cor_t, entrelinha=1.35,
                                depois_mm=0, onde="pagamentos por módulo")
        y_max = max(y_max, y)
    s.y = y_max
    s.conferir(s.y, "pagamentos por módulo")
    mt.fechar(s, "pagamentos por módulo")


def _pagamentos(mt, df, contrato):
    _pagamentos_modulos(mt, df, contrato)
    mensal = df[df["tipo_registro"] == "mensal"].copy()
    mensal["data_dt"] = pd.to_datetime(mensal["data"], errors="coerce")
    mensal = mensal.sort_values("data_dt", ascending=False)
    pend = mensal[~mensal["situacao"].astype(str).str.startswith(("Pago", "Liquidado"))]
    linhas = []
    for _, r in mensal.iterrows():
        sit = str(r["situacao"])
        linhas.append([str(r["referencia"]), nf(r["numero_nota_fiscal"]), f_data(r["data_dt"]), moeda(r["valor_nfs"]),
                       f_data(r.get("vencimento")), (sit, _estilo_situacao(sit)), f_data(r.get("data_pagamento")),
                       str(r.get("ordem_pagamento") or "").replace("nan", "")])
    cols = [dict(t="Mês de referência"), dict(t="NF"), dict(t="Emissão"), dict(t="Valor da NF", al="r"), dict(t="Vencimento"),
            dict(t="Situação"), dict(t="Pagamento (OB)"), dict(t="NP")]
    ultimo = mensal.iloc[0] if len(mensal) else None
    titulo = "Módulo I: notas fiscais das horas de voo"
    if ultimo is not None:
        titulo = (f"Módulo I: NF {nf(ultimo['numero_nota_fiscal'])} de {ultimo['referencia']} "
                  f"{'ainda não liquidada' if len(pend) else 'liquidada'}")
        if len(pend) > 1:
            titulo = f"Módulo I: {len(pend)} NFs ainda não liquidadas"
    tab = Tabela(cols, linhas, LARG_UTIL, 8.6)
    _tabela_paginada(mt, "pagamentos", titulo, "Planilha 005 online, uma linha por NF mensal.", tab,
                     titulo_cont="Módulo I: notas fiscais")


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
                     f"Planilha Devoluções, pedidos de envio de {nome_mes}.", tab, antes=antes,
                     titulo_cont=f"Empréstimos de {nome_mes}")


def _serie_mensal(datas, pesos, meses):
    base = pd.DataFrame({"mes": datas.dt.to_period("M"), "q": pesos}).dropna(subset=["mes"])
    soma = base.groupby("mes")["q"].sum()
    return [float(soma.get(m, 0)) for m in meses]


def _devolucoes(mt, todos, nome_mes, hoje):
    """Devoluções mês a mês, com o que segue em aberto subindo (pedido do Wallace,
    31/12/2026: "os gráficos subindo, o total, para dar foco que eles não estão
    entregando nada"). Consumível dá baixa só com OK; reparável conta o computado."""
    hoje_ts = pd.Timestamp(hoje)
    fim = hoje_ts.to_period("M")
    todos = todos.copy()
    # data de pedido de envio depois do mês (erro de digitação na planilha, ex.: 18/12/2027) conta no último mês
    limite = fim.end_time.normalize()
    for col in ("pedido_envio_dt", "data_devolucao_dt"):
        todos.loc[todos[col] > limite, col] = limite
    cat = todos["categoria"].astype(str).str.strip().str.upper()
    cons, rep = todos[cat == "C"].copy(), todos[cat.isin(["R", "T"])].copy()
    inicio = todos["pedido_envio_dt"].dropna().min().to_period("M")
    meses = list(pd.period_range(inicio, fim, freq="M"))
    rot = [f"{MESES[m.month - 1][:3]}/{str(m.year)[2:]}" for m in meses]

    def fluxo(df, mascara_volta):
        """Retirado e devolvido em cada mês; a linha soma, mês a mês da retirada, o
        que daquele mês ainda não voltou (só sobe: é o que segue em aberto)."""
        saida = _serie_mensal(df["pedido_envio_dt"], df["quantidade_efetiva"], meses)
        volta = _serie_mensal(df.loc[mascara_volta, "data_devolucao_dt"], df.loc[mascara_volta, "quantidade_efetiva"], meses)
        aberto = _serie_mensal(df.loc[~mascara_volta, "pedido_envio_dt"], df.loc[~mascara_volta, "quantidade_efetiva"], meses)
        acum, total = [], 0.0
        for v in aberto:
            total += v
            acum.append(total)
        return saida, volta, acum

    ok_c = cons["status"] == "OK"
    ok_r = rep["status"].isin(["Reparável – computado", "OK"])
    c_s, c_v, c_a = fluxo(cons, ok_c)
    r_s, r_v, r_a = fluxo(rep, ok_r)
    c_total, c_ok = cons["quantidade_efetiva"].sum(), cons.loc[ok_c, "quantidade_efetiva"].sum()
    r_total, r_comp = rep["quantidade_efetiva"].sum(), rep.loc[ok_r, "quantidade_efetiva"].sum()
    c_aberto = cons[cons["status"] != "OK"].copy()
    c_aberto["dias"] = (hoje_ts - c_aberto["pedido_envio_dt"]).dt.days
    c_180 = c_aberto.loc[c_aberto["dias"] > 180, "quantidade_efetiva"].sum()
    s = mt.novo()
    s.h2(f"Devoluções: o consumível em aberto chegou a {inteiro(c_total - c_ok)} unidades; {inteiro(c_ok)} voltaram com baixa")
    s.sub(f"Planilha Devoluções, {rot[0]} a {rot[-1]}, em unidades por mês.")
    s.faixa([(inteiro(c_total), "consumíveis retirados"), (inteiro(c_ok), "consumíveis devolvidos\ncom baixa (OK)"),
             (inteiro(c_total - c_ok), "consumíveis em aberto"), (inteiro(c_180), "em aberto há mais\nde 180 dias"),
             (inteiro(r_total), "reparáveis retirados"), (inteiro(r_total - r_comp), "reparáveis sem\ndevolução computada")],
            gap_mm=11, tam_num=20)
    s.legenda([(INK, "retirado no mês"), (TEAL, "devolvido no mês"), (VINHO, "segue em aberto, acumulado (eixo da direita)")])
    (xe, le), (xd, ld) = _duas_colunas(s, 0.5, 12)
    y0 = s.y
    alt = s.resta() - 8 * MM
    for x, l, titulo, (sa, vo, ac) in ((xe, le, "Consumíveis", (c_s, c_v, c_a)), (xd, ld, "Reparáveis", (r_s, r_v, r_a))):
        s.texto(x, y0, titulo, 12, "serif", 700, INK)
        se.grafico_fluxo(s, x, y0 + 7 * MM, l, alt, rot, sa, vo, ac)
    s.y = y0 + 7 * MM + alt
    mt.fechar(s, "devoluções")
    return cons, rep, c_aberto


def _devolucoes_destino(mt, cons, rep, c_aberto):
    def por_destino(df, mascara):
        return df.loc[mascara].groupby(df["destino"].fillna("em branco").astype(str).str.strip())["quantidade_efetiva"].sum()
    c_ret = por_destino(cons, cons.index == cons.index)
    c_okd = por_destino(cons, cons["status"] == "OK")
    c_180d = por_destino(c_aberto, c_aberto["dias"] > 180)
    r_ret = por_destino(rep, rep.index == rep.index)
    r_compd = por_destino(rep, rep["status"].isin(["Reparável – computado", "OK"]))
    r_infd = por_destino(rep, rep["status"] == "Reparável – pendente")
    destinos = c_ret.add(r_ret, fill_value=0).sort_values(ascending=False)
    principais = list(destinos.index[:10])
    linhas = []
    for dst in principais + (["outros"] if len(destinos) > 10 else []):
        sel = [x for x in destinos.index if x not in principais] if dst == "outros" else [dst]
        g = lambda serie: float(serie.reindex(sel).fillna(0).sum())  # noqa: E731
        cab, cok, rab, rco, rin = g(c_ret), g(c_okd), g(r_ret), g(r_compd), g(r_infd)
        linhas.append([dst, inteiro(cab), inteiro(cok), (inteiro(cab - cok), "neg" if cab - cok else None), inteiro(g(c_180d)),
                       inteiro(rab), inteiro(rco), inteiro(rin), (inteiro(rab - rco - rin), "neg" if rab - rco - rin else None)])
    tc, tok = cons["quantidade_efetiva"].sum(), cons.loc[cons["status"] == "OK", "quantidade_efetiva"].sum()
    tr = rep["quantidade_efetiva"].sum()
    tco = rep.loc[rep["status"].isin(["Reparável – computado", "OK"]), "quantidade_efetiva"].sum()
    tin = rep.loc[rep["status"] == "Reparável – pendente", "quantidade_efetiva"].sum()
    linhas.append({"celulas": ["Total", inteiro(tc), inteiro(tok), (inteiro(tc - tok), "neg"),
                               inteiro(c_aberto.loc[c_aberto["dias"] > 180, "quantidade_efetiva"].sum()),
                               inteiro(tr), inteiro(tco), inteiro(tin), (inteiro(tr - tco - tin), "neg")], "total": True})
    cols = [dict(t="Destino"), dict(t="Consumíveis retirados", al="r"), dict(t="devolvidos com baixa", al="r"),
            dict(t="em aberto", al="r"), dict(t="há mais de 180 dias", al="r"), dict(t="Reparáveis retirados", al="r"),
            dict(t="devolvidos (computado)", al="r"), dict(t="informada, sem comprovação", al="r"), dict(t="sem devolução", al="r")]
    tab = Tabela(cols, linhas, LARG_UTIL, 10)
    _tabela_paginada(mt, "devoluções por destino",
                     f"Devoluções por destino: a {principais[0] if principais else '–'} tem a maior parte do que segue em aberto",
                     "Planilha Devoluções, todos os meses, em unidades.", tab)


FAIXAS_TAT = [("até 110 dias", 0, 110, TEAL), ("111 a 180", 111, 180, AMBAR), ("181 a 365", 181, 365, VINHO),
              ("mais de 1 ano", 366, 100000, se.VINHO_ESC)]


def _reparaveis(mt, abertas, hoje):
    """OS em aberto, com o TAT de 110 dias das que estão com a empresa ou com as
    terceirizadas (pedido do Wallace, 31/12/2026: "dar uma melhorada nessas OS ...
    vou cobrar o TAT, aquele 110 que está previsto"). TAT = coluna TAT SILOMS;
    regra de reparaveis.md: o prazo só conta para quem está com a empresa."""
    total = len(abertas)
    onde = abertas["onde_se_encontra"].fillna("em branco").astype(str).str.strip()
    empresa = onde.isin(VALORES_ONDE_ENCONTRA_EMPRESA)
    terceir = onde.isin(VALORES_ONDE_ENCONTRA_TERCEIRIZADA)
    grupo = abertas[empresa | terceir].copy()
    grupo["onde"] = onde[empresa | terceir]
    grupo["tat"] = pd.to_numeric(grupo["tat_siloms"], errors="coerce")
    vencidas = grupo[grupo["tat"] > 110].sort_values("tat", ascending=False)
    um_ano = int((grupo["tat"] > 365).sum())
    s = mt.novo()
    s.h2((f"Reparáveis: as {len(grupo)} OS com a empresa passaram do TAT de 110 dias, {um_ano} há mais de um ano"
          if len(vencidas) == len(grupo) else
          f"Reparáveis: {len(vencidas)} de {len(grupo)} OS com a empresa passaram do TAT de 110 dias, {um_ano} há mais de um ano"))
    s.sub("Controle reparáveis C-98, OS em aberto. TAT pela coluna TAT SILOMS.")
    s.faixa([(str(total), "OS em aberto"), (str(int(empresa.sum())), "com a VEE ONE"), (str(int(terceir.sum())), "nas terceirizadas"),
             (str(len(vencidas)), "com a empresa e acima\nde 110 dias"), (f"{grupo['tat'].mean():.0f}".replace(".", ","), "dias em média\ncom a empresa"),
             (str(um_ano), "há mais de um ano")], tam_num=21)
    s.legenda([(cor, rot) for rot, _, _, cor in FAIXAS_TAT])
    (xe, le), (xd, ld) = _duas_colunas(s, 0.55, 14)
    y0 = s.y
    s.texto(xe, y0, "Com a empresa e as terceirizadas, por local e tempo em aberto", 10, "sans", 600)
    itens = []
    for local, g in grupo.groupby("onde"):
        partes = [(int(((g["tat"] >= a) & (g["tat"] <= b)).sum()), cor) for _, a, b, cor in FAIXAS_TAT]
        itens.append((local, partes, len(g)))
    itens.sort(key=lambda x: -x[2])
    larg_rot = max(se.largura(r, fpt(10, "sans")) for r, _, _ in itens) + 4 * MM if itens else 34 * MM
    yb = se.barras_empilhadas(s, xe, y0 + 7 * MM, le, [(r, p) for r, p, _ in itens], tam_pt=10, alt_barra_mm=6,
                              gap_mm=2.4, larg_rotulo_px=larg_rot)
    s.texto(xd, y0, "Todas as OS em aberto, por onde se encontram", 10, "sans", 600)
    cont = onde.value_counts()
    itens2 = [(k, int(v), VINHO if k in VALORES_ONDE_ENCONTRA_EMPRESA else (MUTED if k in VALORES_ONDE_ENCONTRA_TERCEIRIZADA else INK))
              for k, v in cont.head(11).items()]
    if len(cont) > 11:
        itens2.append(("outros", int(cont.iloc[11:].sum()), INK))
    yb2 = barras(s, xd, y0 + 7 * MM, ld, itens2, tam_pt=9.4, alt_barra_mm=3.0, gap_mm=1.6,
                 larg_rotulo_px=max(se.largura(k, fpt(9.4, "sans")) for k, _, _ in itens2) + 4 * MM if itens2 else 34 * MM)
    s.y = max(yb, yb2)
    mt.fechar(s, "reparáveis")

    linhas = []
    for _, r in vencidas.iterrows():
        t = r["tat"]
        linhas.append([str(r["os"]), str(r["pn"]), nome_item(r["nomenclatura"]), str(r["sn"]).replace("nan", ""),
                       str(r["unidade_solicitante"]).replace("nan", ""), str(r["onde"]), f_data(r["data_inicio"]),
                       (inteiro(t), "neg"), (inteiro(t - 110), "neg"),
                       str(r.get("condicao") if pd.notna(r.get("condicao")) else "").capitalize()])
    cols = [dict(t="OS"), dict(t="PN"), dict(t="Item", quebra=True, max_mm=60), dict(t="SN"), dict(t="Unidade solicitante"),
            dict(t="Onde se encontra"), dict(t="Início"), dict(t="Dias em aberto", al="r"), dict(t="Além dos 110 dias", al="r"),
            dict(t="Condição")]
    tab = Tabela(cols, linhas, LARG_UTIL, 8.2)
    _tabela_paginada(mt, "TAT dos reparáveis", f"TAT de 110 dias: {len(vencidas)} OS com a empresa para cobrar, da mais antiga para a mais nova",
                     "OS com a VEE ONE ou com as terceirizadas, TAT SILOMS acima de 110 dias.", tab,
                     titulo_cont="TAT de 110 dias, OS para cobrar")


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
                     "Emergências VEE ONE em aberto.", tab, antes=antes, titulo_cont="Atrasos em aberto")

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
                       ("Atrasado", "neg") if pd.notna(d) and d > 0 else ("No prazo", "teal"),
                       _baixa_curta(r.get("obs_coordenadoria_fiscal"))])
    cols = [dict(t="Emergência"), dict(t="Aeronave"), dict(t="Item", quebra=True, max_mm=45), dict(t="Tipo"), dict(t="Abertura"),
            dict(t="Prazo"), dict(t="Atendida ou cancelada"), dict(t="Dias de atraso", al="r"), dict(t="Situação"),
            dict(t="Baixa (coluna U)", quebra=True, max_mm=70)]

    def antes2(s):
        s.faixa([(f"{ini:%d/%m} a {fim:%d/%m}", "período de apuração"), (str(total), "entregas previstas\n(atendidas ou canceladas)"),
                 (str(no_prazo), "no prazo"), (str(atr), "atrasadas"), (f"{br(pct)}%", "no prazo, no mês")])
        if total:
            s.y = barra_partes(s, s.x0, s.y, 200 * MM, [("no prazo", no_prazo, TEAL), ("atrasadas", atr, VINHO)], alt_mm=4) + 2 * MM

    tab = Tabela(cols, linhas, LARG_UTIL, 8.2)
    _tabela_paginada(mt, "entregas do mês", f"Entregas de {nome_mes}: {no_prazo} de {total} no prazo ({br(pct)}%)",
                     "Emergências VEE ONE atendidas ou canceladas no mês.", tab,
                     antes=antes2, titulo_cont=f"Entregas de {nome_mes}")


COR_ESTA_COM = {"Fiscalização": VINHO, "VEE ONE": AMBAR, "a confirmar": MUTED}


def _esta_com(obs, situacao):
    """Com quem está o orçamento, pelo que a coluna Observação diz que se aguarda
    (pedido do Wallace, 31/12/2026: "etiqueta por onde tá ... aguardando meu
    despacho ... tá com a empresa"). O arquivo orcamentos_esta_com.json corrige
    o que a regra não acertar."""
    t_todo = str(obs or "").lower()
    aguardando = [f for f in re.split(r"(?<=[.;])\s+", t_todo) if "aguard" in f]
    for t in ([aguardando[-1]] if aguardando else []) + [t_todo]:
        quem = _quem(t)
        if quem:
            return quem
    return "a confirmar"


def _quem(t):
    if re.search(r"decis[aã]o do fiscal|despacho do fiscal|em rascunho|aguardando (o )?fiscal", t):
        return "Fiscalização"
    m = re.search(r"despacho d[oa] (maj|cap|ten|cel|cmt)\.?\s+([a-zà-ú]+)", t)
    if m:
        return f"{m.group(1).capitalize()} {m.group(2).capitalize()}"
    if "ten ariane" in t or ("cdcp" in t and "pedida" in t):
        return "CDCP"
    if re.search(r"aguardando or[cç]amento e pesquisa", t):
        return "VEE ONE e TPLJ"
    if re.search(r"aguardando (itens|ci[eê]ncia|entrega|o or[cç]amento)|previs[aã]o da empresa", t):
        return "VEE ONE"
    if "tplj" in t and "aguardando" in t:
        return "TPLJ"
    return None


def _rotulo_esta_com(quem):
    artigos = {"Fiscalização": "com a Fiscalização", "VEE ONE": "com a VEE ONE", "TPLJ": "com a TPLJ", "CDCP": "com o CDCP",
               "VEE ONE e TPLJ": "com a VEE ONE e a TPLJ", "a confirmar": "a confirmar"}
    return artigos.get(quem, f"com o {quem}")


def _orcamentos(mt, df):
    orc = df[df["tipo_registro"] == "orcamento"].copy()
    orc["data_dt"] = pd.to_datetime(orc["data"], errors="coerce")
    abertos = orc[orc["numero_nota_fiscal"].isna()].copy()
    faturados = orc[orc["numero_nota_fiscal"].notna()].copy().sort_values("data_dt", ascending=False)
    abertos["previsto"] = pd.to_numeric(abertos["pendente"], errors="coerce")
    total_prev = abertos["previsto"].sum()
    correcoes = {}
    caminho = PASTA_COMPLEMENTOS / "orcamentos_esta_com.json"
    if caminho.exists():
        correcoes = json.loads(caminho.read_text(encoding="utf-8"))

    def modulo(v):
        return {2: "II", 3: "III", 1: "I"}.get(int(v), str(v)) if pd.notna(v) else ""

    def nome_orc(ref):
        return re.sub(r"^Módulo\s+I+\s*[–-]\s*", "", str(ref)).strip()

    def numero(ref):
        g = re.search(r"Orçamento\s+(\d{1,2}/\d{2}|\d+)", str(ref))
        return g.group(1) if g else ""

    abertos["quem"] = [correcoes.get(numero(r["referencia"])) or _esta_com(r.get("observacao"), r["situacao"])
                       for _, r in abertos.iterrows()]
    ordem_quem = lambda q: (0 if q == "Fiscalização" else 2 if q == "VEE ONE" else 3 if q == "a confirmar" else 1)  # noqa: E731
    abertos["ordem"] = abertos["quem"].map(ordem_quem)
    linhas = []
    for _, r in abertos.sort_values(["ordem", "quem", "modulo", "referencia"]).iterrows():
        obs = sem_assinatura(r.get("observacao")) or str(r["situacao"])
        cor = COR_ESTA_COM.get(r["quem"], AZUL)
        linhas.append([(_rotulo_esta_com(r["quem"]), {"cor": cor, "marca": True}), nome_orc(r["referencia"]), modulo(r["modulo"]),
                       (moeda(r["previsto"]) if pd.notna(r["previsto"]) else "sem valor ainda", None if pd.notna(r["previsto"]) else "muted"),
                       obs])
    cols = [dict(t="Está com"), dict(t="Orçamento", quebra=True, max_mm=55), dict(t="Módulo"),
            dict(t="Valor aprovado ou estimado", al="r"), dict(t="Andamento (planilha 005 online)", quebra=True)]

    def antes(s):
        cont = abertos.groupby("quem").size()
        grupos = [("Fiscalização", "com a Fiscalização"), ("VEE ONE", "com a VEE ONE")]
        itens = [(str(len(abertos)), "orçamentos pedidos\nainda sem NF"), (moeda(total_prev), "aprovado ou\nestimado")]
        for q, rot in grupos:
            if cont.get(q):
                itens.append((str(int(cont[q])), rot))
        outros = int(sum(v for q, v in cont.items() if q not in ("Fiscalização", "VEE ONE", "a confirmar")))
        if outros:
            itens.append((str(outros), "com outros setores"))
        if cont.get("a confirmar"):
            itens.append((str(int(cont["a confirmar"])), "a confirmar"))
        s.faixa(itens, gap_mm=13, tam_num=19)

    tab = Tabela(cols, linhas, LARG_UTIL, 8, min_pt=6.8)
    mt.secao("Orçamentos dos Módulos II e III")
    _tabela_paginada(mt, "orçamentos em andamento",
                     f"Orçamentos: {len(abertos)} em andamento, {moeda(total_prev)} aprovados ou estimados",
                     "Planilha 005 online, orçamentos sem NF.", tab, antes=antes, titulo_cont="Orçamentos em andamento")

    linhas = []
    for _, r in faturados.iterrows():
        sit = str(r["situacao"])
        linhas.append([nome_orc(r["referencia"]), modulo(r["modulo"]), nf(r["numero_nota_fiscal"]), f_data(r["data_dt"]),
                       moeda(r["valor_nfs"]), (sit, _estilo_situacao(sit)), f_data(r.get("data_pagamento")),
                       str(r.get("empenho") or "").replace("nan", "").replace("\n", " ")])
    cols = [dict(t="Orçamento", quebra=True), dict(t="Módulo"), dict(t="NF"), dict(t="Emissão"), dict(t="Valor da NF", al="r"),
            dict(t="Situação"), dict(t="Pagamento (OB)"), dict(t="Empenho", quebra=True, max_mm=45)]
    tab = Tabela(cols, linhas, LARG_UTIL, 8.6)
    _tabela_paginada(mt, "orçamentos faturados", f"Orçamentos faturados: {len(faturados)} NFs, {moeda(faturados['valor_nfs'].sum())}",
                     "Planilha 005 online, orçamentos com NF.", tab, titulo_cont="Orçamentos faturados")



def _mes_anterior(ano, mes):
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def gerar_apresentacao_completa(ano, mes, caminho_saida, caminho_pdf=None, usar_drive=True, hoje=None):
    """Gera o PPTX (uma imagem por lâmina) e o PDF do mês. Devolve um dict com
    os caminhos, o número de lâminas, os nomes de cada uma e os avisos de layout."""
    caminho_saida = Path(caminho_saida)
    caminho_pdf = Path(caminho_pdf) if caminho_pdf else caminho_saida.with_suffix(".pdf")
    c = cr.contexto(ano, mes)
    ano_ant, mes_ant = _mes_anterior(ano, mes)
    try:
        c_ant = cr.contexto(ano_ant, mes_ant)
    except FileNotFoundError:
        c_ant = None  # sem cômputo do mês anterior: a capa e a virada do mês ficam sem a comparação
    nome_mes = f"{MESES[mes - 1]}/{ano}"
    nome_ant = f"{MESES[mes_ant - 1]}/{ano_ant}"
    hoje = hoje or date(ano, mes, c["ult"])
    mt = Montagem(f"RMA de {nome_mes}",
                  f"Fiscalização do Contrato 005, com dados do site C-98A (cômputo até {date(ano, mes, c['ult']):%d/%m/%Y}).")
    if usar_drive:
        ind, motivo_ind = _indicadores_oficiais(ano, mes)
        ind_ant, _ = _indicadores_oficiais(ano_ant, mes_ant) if c_ant is not None else (None, None)
    else:
        ind, motivo_ind, ind_ant = None, "leitura do Drive desligada (--sem-drive)", None
    momentos = _complemento(ano, mes, "momentos")
    notas = _complemento(ano, mes, "notas") or {}

    _capa(mt, c, c_ant, ind, ind_ant, nome_mes, nome_ant)
    mt.secao("Tabela 1.2: aeronave × dia e MMAM")
    _tabela_12(mt, c, ind, motivo_ind, nome_mes, hoje)
    mt.secao("Negativação por base e por avião")
    _resumo_bases(mt, c, nome_mes)
    _slides_avioes(mt, c, nome_mes, notas)
    _trocas(mt, c, momentos, nome_mes)
    df_pag, contrato = _carregar_pagamentos()
    mt.secao("Pagamentos por módulo")
    _pagamentos(mt, df_pag, contrato)
    do_mes, todos = _carregar_emprestimos(ano, mes)
    mt.secao("Empréstimos e devoluções")
    _emprestimos(mt, do_mes, todos, nome_mes, hoje)
    cons, rep, c_aberto = _devolucoes(mt, todos, nome_mes, hoje)
    _devolucoes_destino(mt, cons, rep, c_aberto)
    mt.secao("Reparáveis e TAT de 110 dias")
    _reparaveis(mt, _carregar_reparaveis(), hoje)
    abertas, concl, ini, fim = _carregar_atrasos(ano, mes)
    mt.secao("Atrasos e entregas do mês")
    _atrasos(mt, abertas, concl, ini, fim, nome_mes)
    _orcamentos(mt, df_pag)
    # a pauta precisa do número de cada seção: entra por último, na 2ª posição
    mt.secoes = [(t, p + 1) for t, p in mt.secoes]
    _objetivo_pauta(mt, nome_mes, MESES[mes - 1])

    finais = mt.finais()
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    se.salvar_pptx(finais, caminho_saida)
    se.salvar_pdf(finais, caminho_pdf)
    return {"pptx": caminho_saida, "pdf": caminho_pdf, "slides": len(finais), "nomes": mt.nomes, "avisos": mt.avisos,
            "indicadores_oficiais": ind if _oficial_completa(ind, c) else None, "planilha_lida": ind,
            "motivo_sem_indicadores": motivo_ind if ind is None else
            (None if _oficial_completa(ind, c) else f"{ind['arquivo']} ainda em preenchimento (PMAX {inteiro(ind['pont_max'])})"),
            "pngs": finais}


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
