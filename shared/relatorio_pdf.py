"""
Relatório em PDF na identidade "Torre de Controle" do site — para "printar e
enviar" qualquer tela (2026-12-11, pedidos do Wallace: "escreve lá em cima,
bonitinho: Coordenadoria, C-98, o simbolozinho" e "deixa mais padrão com a
estrutura do nosso site, a gente tem um brand").

Segue Contrato 005/Dashboard/00_Instrucoes/00_BRAND/identidade_visual.md:
fundo escuro (bg/panel), âmbar = marca e magnitude, ciano = segunda série,
verde/vermelho só para estado, fonte monoespaçada em tudo, cantos quase retos,
sem gradiente. A primeira página abre com o banner da home
(imagens/hero_hangar.jpg, que já traz "C-98A PAMA-LS" e o avião no hangar).

Fonte embutida: DejaVu Sans Mono (licença livre, shared/fontes/LICENSE_DEJAVU.txt)
— o PDF também é gerado no servidor do Streamlit Cloud, então a fonte vai junto
no repositório. Fica em shared/ para as 3 áreas usarem o mesmo padrão.
"""

import io
import math
from pathlib import Path

import pandas as pd
from fpdf import FPDF
from fpdf.fonts import FontFace

from shared import horario

RAIZ = Path(__file__).resolve().parents[1]
FONTES = Path(__file__).resolve().parent / "fontes"
IMAGEM_HANGAR = RAIZ / "imagens" / "hero_hangar.jpg"

# Paleta da marca (identidade_visual.md)
BG = (16, 21, 27)          # #10151b
PANEL = (22, 29, 36)       # #161d24
PANEL_2 = (19, 25, 31)     # linhas alternadas de tabela
INK = (238, 242, 244)      # #eef2f4
SECONDARY = (126, 147, 161)  # #7e93a1
LINE = (42, 52, 61)        # #2a343d
AMBER = (242, 169, 59)     # #f2a93b
CYAN = (95, 208, 217)      # #5fd0d9
GOOD = (79, 180, 119)      # #4fb477
CRITICAL = (226, 86, 79)   # #e2564f

# Nomes usados pelas telas que já geram PDF (mantidos para compatibilidade)
TEXTO, CINZA, VERDE, VERMELHO = INK, SECONDARY, GOOD, CRITICAL

FONTE = "Mono"
_EMOJIS = {"✅": "", "⚠️": "!", "⚠": "!", "🔩": "", "⚙️": "", "💰": "", "🖨️": ""}


def texto(valor, max_len=None):
    """Texto seguro (fonte Unicode embutida; só tira emoji) e com limite de tamanho."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    s = str(valor)
    for a, b in _EMOJIS.items():
        s = s.replace(a, b)
    s = s.strip()
    if max_len and len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def _banner():
    """Banner da home do site (imagens/hero_hangar.jpg): já traz "PORTAL GERENCIAL
    INTEGRADO", "C-98A PAMA-LS" e o C-98 no hangar — usado como está."""
    if not IMAGEM_HANGAR.exists():
        return None
    return io.BytesIO(IMAGEM_HANGAR.read_bytes())


class RelatorioPDF(FPDF):
    """A4 escuro com a marca do site: faixa do hangar na 1ª página, cabeçalho
    enxuto nas demais e rodapé com data e página."""

    def __init__(self, area="COORDENADORIA", sigla="CO", titulo="", subtitulo="", orientacao="P"):
        super().__init__(orientation=orientacao, unit="mm", format="A4")
        self.add_font(FONTE, "", str(FONTES / "DejaVuSansMono.ttf"))
        self.add_font(FONTE, "B", str(FONTES / "DejaVuSansMono-Bold.ttf"))
        self.area = texto(area)
        self.sigla = texto(sigla)
        self.titulo = texto(titulo)
        self.subtitulo = texto(subtitulo)
        self.gerado_em = horario.agora_br().strftime("%d/%m/%Y %H:%M")
        self.set_page_background(BG)
        self.set_auto_page_break(auto=True, margin=16)
        self.set_margins(12, 12, 12)
        self.alias_nb_pages()
        self._faixa = None

    # ------------------------------------------------------------ moldura

    def _espaco(self, valor):
        self.set_char_spacing(valor)

    def _marca(self, x, y, d=9.5):
        """Marca do site: círculo com borda âmbar e "98"."""
        self.set_draw_color(*AMBER)
        self.set_line_width(0.45)
        self.ellipse(x, y, d, d)
        self.set_text_color(*AMBER)
        self.set_font(FONTE, "B", d * 0.68)
        self.set_xy(x, y + d / 2 - d * 0.17)
        self.cell(d, d * 0.34, "98", align="C")

    def header(self):
        largura = self.w
        if self.page_no() == 1:
            if self._faixa is None:
                self._faixa = _banner() or False
            altura = 0
            if self._faixa:
                from PIL import Image
                self._faixa.seek(0)
                with Image.open(self._faixa) as im:
                    altura = largura * im.height / im.width
                self._faixa.seek(0)
                self.image(self._faixa, x=0, y=0, w=largura, h=altura)
            else:  # sem a imagem: marca em texto
                altura = 30
                self.set_fill_color(*PANEL)
                self.rect(0, 0, largura, altura, style="F")
                self.set_xy(self.l_margin, 10)
                self.set_font(FONTE, "B", 21)
                self.set_text_color(*AMBER)
                self.cell(self.get_string_width("C-98A "), 10, "C-98A ")
                self.set_text_color(*INK)
                self.cell(60, 10, "PAMA-LS")
            # faixa de identificação logo abaixo do banner
            self.set_fill_color(*PANEL)
            self.rect(0, altura, largura, 10, style="F")
            self.set_draw_color(*AMBER)
            self.set_line_width(0.6)
            self.line(0, altura, largura, altura)
            self.set_draw_color(*LINE)
            self.set_line_width(0.3)
            self.line(0, altura + 10, largura, altura + 10)
            self._marca(self.l_margin, altura + 1.6, d=6.8)
            self.set_xy(self.l_margin + 9, altura + 3.4)
            self.set_font(FONTE, "B", 7)
            self._espaco(1.0)
            self.set_text_color(*INK)
            self.cell(110, 3.5, f"{self.area} · {self.titulo}".upper())
            self._espaco(0)
            self.set_font(FONTE, "", 6.4)
            self.set_text_color(*CYAN)
            self.set_xy(largura - self.r_margin - 100, altura + 3.4)
            self.cell(100, 3.5, self.subtitulo or f"Emitido em {self.gerado_em}", align="R")
            self.set_y(altura + 16)
        else:
            self._marca(self.l_margin, 7)
            self.set_xy(self.l_margin + 12, 8)
            self.set_font(FONTE, "B", 9)
            self.set_text_color(*AMBER)
            self.cell(self.get_string_width("C-98A "), 4, "C-98A ")
            self.set_text_color(*INK)
            self.cell(30, 4, "PAMA-LS")
            self.set_xy(self.l_margin + 12, 12.6)
            self.set_font(FONTE, "", 5.8)
            self._espaco(0.8)
            self.set_text_color(*SECONDARY)
            self.cell(90, 3, self.area)
            self._espaco(0)
            self.set_font(FONTE, "", 6.6)
            self.set_xy(largura - self.r_margin - 100, 8)
            self.set_text_color(*INK)
            self.cell(100, 4, self.titulo, align="R")
            self.set_xy(largura - self.r_margin - 100, 12.4)
            self.set_text_color(*CYAN)
            self.cell(100, 3.5, self.subtitulo, align="R")
            self.set_draw_color(*LINE)
            self.set_line_width(0.3)
            self.line(self.l_margin, 19, largura - self.r_margin, 19)
            self.set_y(24)

    def footer(self):
        self.set_y(-11)
        self.set_draw_color(*LINE)
        self.set_line_width(0.25)
        self.line(self.l_margin, self.get_y() - 1, self.w - self.r_margin, self.get_y() - 1)
        self.set_font(FONTE, "", 6)
        self._espaco(0.5)
        self.set_text_color(*SECONDARY)
        self.cell(0, 4, f"C-98A PAMA-LS · PORTAL GERENCIAL DE COORDENAÇÃO E CONTRATO · GERADO EM {self.gerado_em}")
        self.set_x(self.l_margin)
        self.cell(0, 4, f"PÁG {self.page_no()}/{{nb}}", align="R")
        self._espaco(0)

    # ------------------------------------------------------------ blocos

    def secao(self, titulo):
        if self.get_y() > self.h - 42:
            self.add_page()
        self.ln(3)
        self.set_font(FONTE, "B", 7.6)
        self._espaco(1.2)
        self.set_text_color(*AMBER)
        self.cell(0, 5, texto(titulo).upper(), new_x="LMARGIN", new_y="NEXT")
        self._espaco(0)
        self.set_draw_color(*LINE)
        self.set_line_width(0.3)
        self.line(self.l_margin, self.get_y() + 0.5, self.w - self.r_margin, self.get_y() + 0.5)
        self.ln(2.5)

    def paragrafo(self, conteudo, tamanho=7.6, cor=INK, estilo=""):
        self.set_text_color(*cor)
        self.set_font(FONTE, estilo, tamanho)
        self.multi_cell(0, tamanho * 0.5 + 0.4, texto(conteudo), new_x="LMARGIN", new_y="NEXT")

    def titulo_bloco(self, titulo, selo="", selo_cor=CYAN, linha=""):
        """Título grande (ex.: "FAB 2728") com selo e uma linha de contexto."""
        self.set_font(FONTE, "B", 17)
        self.set_text_color(*INK)
        y = self.get_y()
        self.cell(self.get_string_width(texto(titulo)) + 3, 8, texto(titulo))
        if selo:
            self.set_font(FONTE, "B", 5.8)
            self._espaco(0.8)
            w = self.get_string_width(texto(selo).upper()) + 4
            self.set_draw_color(*selo_cor)
            self.set_line_width(0.3)
            self.set_fill_color(*PANEL)
            self.rect(self.get_x(), y + 2.2, w, 4.2, style="DF", round_corners=True, corner_radius=0.6)
            self.set_text_color(*selo_cor)
            self.set_xy(self.get_x(), y + 2.6)
            self.cell(w, 3.4, texto(selo).upper(), align="C")
            self._espaco(0)
        self.set_xy(self.l_margin, y + 8.5)
        if linha:
            self.set_font(FONTE, "", 7.2)
            self.set_text_color(*SECONDARY)
            self.multi_cell(0, 3.8, texto(linha), new_x="LMARGIN", new_y="NEXT")

    def anel(self, x, y, diametro, pct, rotulo="MONTADA"):
        """Medidor circular: trilho na cor da grade, arco âmbar (magnitude)."""
        valor = 0.0 if pct is None else max(0.0, min(100.0, float(pct)))
        r = diametro / 2
        cx, cy = x + r, y + r
        espessura = diametro * 0.09
        self.set_fill_color(*PANEL)
        self.set_draw_color(*LINE)
        self.set_line_width(0.3)
        self.rect(x - 3, y - 3, diametro + 6, diametro + 6, style="DF", round_corners=True, corner_radius=0.8)
        self.set_line_width(espessura)
        self.set_draw_color(*LINE)
        self.ellipse(x + espessura / 2, y + espessura / 2, diametro - espessura, diametro - espessura)
        if valor > 0:
            self.set_draw_color(*AMBER)
            ra = r - espessura / 2
            passos = max(3, int(valor * 1.5))
            pontos = [(cx + ra * math.cos(math.radians(-90 + 360 * valor / 100 * i / passos)),
                       cy + ra * math.sin(math.radians(-90 + 360 * valor / 100 * i / passos)))
                      for i in range(passos + 1)]
            for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
                self.line(x1, y1, x2, y2)
        self.set_text_color(*INK)
        self.set_font(FONTE, "B", diametro * 0.52)
        self.set_xy(x, cy - diametro * 0.15)
        self.cell(diametro, diametro * 0.2, "—" if pct is None else f"{valor:.0f}%", align="C")
        self.set_text_color(*SECONDARY)
        self.set_font(FONTE, "", diametro * 0.15)
        self._espaco(0.8)
        self.set_xy(x, cy + diametro * 0.13)
        self.cell(diametro, diametro * 0.1, rotulo, align="C")
        self._espaco(0)

    def indicadores(self, x, y, largura, itens, colunas=3):
        """Cartões no padrão dos painéis do site: itens = [(rótulo, valor, cor)]."""
        larg = largura / colunas
        alt = 15
        for i, (rotulo, valor, cor) in enumerate(itens):
            cx = x + (i % colunas) * larg
            cy = y + (i // colunas) * (alt + 2.5)
            self.set_fill_color(*PANEL)
            self.set_draw_color(*LINE)
            self.set_line_width(0.3)
            self.rect(cx, cy, larg - 2.5, alt, style="DF", round_corners=True, corner_radius=0.8)
            self.set_xy(cx + 2.5, cy + 2.2)
            self.set_text_color(*(cor or INK))
            self.set_font(FONTE, "B", 12.5)
            self.cell(larg - 5, 6, texto(valor))
            self.set_xy(cx + 2.5, cy + 9.4)
            self.set_text_color(*SECONDARY)
            self.set_font(FONTE, "", 5.4)
            self._espaco(0.6)
            self.cell(larg - 5, 3.5, texto(rotulo).upper())
            self._espaco(0)
        linhas = math.ceil(len(itens) / colunas)
        return y + linhas * (alt + 2.5)

    def nota(self, conteudo, cor=AMBER, tamanho=7.4, estilo=""):
        """Faixa de destaque: painel com barra colorida à esquerda."""
        largura = self.w - self.l_margin - self.r_margin
        self.set_font(FONTE, estilo, tamanho)
        linhas = self.multi_cell(largura - 7, tamanho * 0.5 + 0.5, texto(conteudo), dry_run=True, output="LINES")
        altura = len(linhas) * (tamanho * 0.5 + 0.5) + 4
        y = self.get_y()
        self.set_fill_color(*PANEL)
        self.set_draw_color(*LINE)
        self.set_line_width(0.3)
        self.rect(self.l_margin, y, largura, altura, style="DF", round_corners=True, corner_radius=0.8)
        self.set_fill_color(*cor)
        self.rect(self.l_margin, y, 1.1, altura, style="F")
        self.set_xy(self.l_margin + 4, y + 2)
        self.set_text_color(*INK)
        self.multi_cell(largura - 7, tamanho * 0.5 + 0.5, texto(conteudo))
        self.set_y(y + altura + 2)

    def caixa_alerta(self, titulo, linhas):
        largura = self.w - self.l_margin - self.r_margin
        y = self.get_y()
        altura = 4.2 * (len(linhas) + 1) + 4
        self.set_fill_color(*PANEL)
        self.set_draw_color(*AMBER)
        self.set_line_width(0.35)
        self.rect(self.l_margin, y, largura, altura, style="DF", round_corners=True, corner_radius=0.8)
        self.set_xy(self.l_margin + 4, y + 2)
        self.set_font(FONTE, "B", 7.4)
        self.set_text_color(*AMBER)
        self.cell(largura - 8, 4.2, texto(titulo), new_x="LMARGIN", new_y="NEXT")
        self.set_font(FONTE, "", 7.2)
        self.set_text_color(*INK)
        for linha in linhas:
            self.set_x(self.l_margin + 4)
            self.cell(largura - 8, 4.2, "› " + texto(linha), new_x="LMARGIN", new_y="NEXT")
        self.set_y(y + altura + 2)

    def grafico_evolucao_montagem(self, datas, faltando, identificados, marcas, rotulos, altura=46):
        """Evolução: "já faltaram (acumulado)" (ciano) e "faltando" (âmbar); faixa
        verde translúcida entre as duas = já supridos. Uma marca por mês."""
        if not len(datas):
            return
        datas = [pd.Timestamp(d) for d in datas]
        largura_total = self.w - self.l_margin - self.r_margin
        ytopo = self.get_y()
        self.set_fill_color(*PANEL)
        self.set_draw_color(*LINE)
        self.set_line_width(0.3)
        self.rect(self.l_margin, ytopo, largura_total, altura + 20, style="DF", round_corners=True, corner_radius=0.8)
        x0, y0 = self.l_margin + 11, ytopo + 5
        largura = largura_total - 40
        inicio, fim = datas[0], datas[-1]
        total_dias = max((fim - inicio).days, 1)
        maximo = max(max(identificados), 1)
        passo_y = 10 if maximo > 30 else 5
        topo = ((int(maximo) // passo_y) + 1) * passo_y

        def px(d):
            return x0 + largura * (pd.Timestamp(d) - inicio).days / total_dias

        def py(v):
            return y0 + altura - altura * v / topo

        self.set_font(FONTE, "", 5.8)
        self.set_text_color(*SECONDARY)
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        for v in range(0, topo + 1, passo_y):
            self.line(x0, py(v), x0 + largura, py(v))
            self.set_xy(self.l_margin + 1, py(v) - 1.5)
            self.cell(8.5, 3, str(v), align="R")
        for m, rot in zip(marcas, rotulos):
            if inicio <= pd.Timestamp(m) <= fim:
                self.line(px(m), y0, px(m), y0 + altura)
                self.set_xy(px(m) - 8, y0 + altura + 1.2)
                self.cell(16, 3, texto(rot), align="C")

        with self.local_context(fill_opacity=0.28):
            self.set_fill_color(*GOOD)
            for i in range(len(datas) - 1):
                xa, xb = px(datas[i]), px(datas[i + 1])
                ya, yb = py(identificados[i]), py(faltando[i])
                if yb > ya and xb > xa:
                    self.rect(xa, ya, xb - xa + 0.25, yb - ya, style="F")

        def degraus(valores, cor, espessura):
            self.set_draw_color(*cor)
            self.set_line_width(espessura)
            for i in range(len(datas) - 1):
                xa, xb = px(datas[i]), px(datas[i + 1])
                self.line(xa, py(valores[i]), xb, py(valores[i]))
                self.line(xb, py(valores[i]), xb, py(valores[i + 1]))

        degraus(identificados, CYAN, 0.6)
        degraus(faltando, AMBER, 0.9)
        self.set_font(FONTE, "B", 6.4)
        self.set_text_color(*CYAN)
        self.set_xy(px(fim) + 1.5, py(identificados[-1]) - 3.3)
        self.cell(28, 3, f"{int(identificados[-1])} já faltaram")
        self.set_text_color(*AMBER)
        self.set_xy(px(fim) + 1.5, py(faltando[-1]) + 0.4)
        self.cell(28, 3, f"{int(faltando[-1])} faltando")
        # legenda
        self.set_xy(x0, y0 + altura + 6.5)
        self.set_font(FONTE, "", 6.2)
        for rotulo, cor, tipo in (("Faltando", AMBER, "linha"), ("Já faltaram (acumulado)", CYAN, "linha"),
                                  ("Já supridos (faixa verde)", GOOD, "area")):
            x = self.get_x()
            if tipo == "linha":
                self.set_draw_color(*cor)
                self.set_line_width(0.8)
                self.line(x, self.get_y() + 2, x + 5, self.get_y() + 2)
            else:
                with self.local_context(fill_opacity=0.45):
                    self.set_fill_color(*cor)
                    self.rect(x, self.get_y() + 0.8, 5, 2.6, style="F")
            self.set_x(x + 6.5)
            self.set_text_color(*SECONDARY)
            self.cell(self.get_string_width(texto(rotulo)) + 7, 4, texto(rotulo))
        self.set_y(ytopo + altura + 22)

    def faixa_meses(self, meses, titulo="% montada no fim de cada mês"):
        """meses = [(rótulo, pct, supridos, já faltaram)] — uma célula por mês."""
        if not meses:
            return
        self.set_font(FONTE, "", 5.6)
        self._espaco(0.7)
        self.set_text_color(*SECONDARY)
        self.cell(0, 4, texto(titulo).upper() + " · JÁ SUPRIDOS ÷ JÁ FALTARAM", new_x="LMARGIN", new_y="NEXT")
        self._espaco(0)
        largura = (self.w - self.l_margin - self.r_margin) / len(meses)
        y = self.get_y() + 0.5
        for i, (rot, pct, sup, tot) in enumerate(meses):
            x = self.l_margin + i * largura
            self.set_fill_color(*PANEL)
            self.set_draw_color(*LINE)
            self.set_line_width(0.3)
            self.rect(x, y, largura - 2, 11, style="DF", round_corners=True, corner_radius=0.8)
            self.set_xy(x + 2, y + 1.3)
            self.set_font(FONTE, "B", 9.5)
            self.set_text_color(*AMBER)
            self.cell(largura - 6, 4.5, f"{pct:.0f}%")
            self.set_xy(x + 2, y + 6.4)
            self.set_font(FONTE, "", 5.6)
            self.set_text_color(*SECONDARY)
            self.cell(largura - 6, 3.2, f"{texto(rot).upper()} · {sup}/{tot}")
        self.set_y(y + 13)

    def tabela(self, df, larguras=None, alinhamentos=None, max_len=60, tamanho=6.8):
        if df is None or df.empty:
            self.paragrafo("Nenhum item.", cor=SECONDARY)
            return
        largura_util = self.w - self.l_margin - self.r_margin
        if larguras is None:
            larguras = [largura_util / len(df.columns)] * len(df.columns)
        else:
            fator = largura_util / sum(larguras)
            larguras = [w * fator for w in larguras]
        self.set_font(FONTE, "", tamanho)
        self.set_text_color(*INK)
        self.set_draw_color(*LINE)
        self.set_line_width(0.25)
        with self.table(
            col_widths=larguras, text_align=alinhamentos or "LEFT", line_height=tamanho * 0.55 + 0.4,
            first_row_as_headings=True, borders_layout="HORIZONTAL_LINES",
            headings_style=FontFace(family=FONTE, emphasis="BOLD", color=SECONDARY, fill_color=PANEL,
                                    size_pt=tamanho - 0.6),
            cell_fill_color=PANEL_2, cell_fill_mode="ROWS", padding=(0.9, 1.2),
        ) as tabela:
            cab = tabela.row()
            for c in df.columns:
                cab.cell(texto(c).upper())
            for _, linha in df.iterrows():
                r = tabela.row()
                for v in linha:
                    r.cell(texto(v, max_len))
        self.ln(2)

    def bytes(self):
        saida = io.BytesIO()
        self.output(saida)
        return saida.getvalue()
