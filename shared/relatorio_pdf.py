"""
Relatório em PDF com o cabeçalho do site — para "printar e enviar" qualquer
tela (2026-12-11, pedido do Wallace: "escreve lá em cima, bonitinho:
Coordenadoria, C-98, o simbolozinho, aí as informações. Para qualquer coisa
do site").

Fica em shared/ para as 3 áreas usarem o mesmo cabeçalho (marca circular com
a sigla da área, nome da área, "C-98A PAMA-LS", título e data). Primeiro uso:
Coordenadoria > RAC > Montagem de aeronaves.

Papel branco: cores de texto escuras; âmbar/ciano só como acento (as cores
do tema escuro do site somem no papel — ver contrato005/components/exportar.py).
"""

import io
import math

import pandas as pd
from fpdf import FPDF
from fpdf.fonts import FontFace

from shared import horario

AMBER = (242, 169, 59)
CYAN = (40, 150, 160)        # ciano do site escurecido para ler no papel
VERDE = (60, 150, 95)
VERMELHO = (200, 70, 64)
TEXTO = (30, 34, 38)
CINZA = (110, 122, 130)
LINHA = (215, 220, 224)
FUNDO_SUAVE = (246, 247, 248)

_SUBSTITUICOES = {"—": "-", "–": "-", "→": "->", "÷": "/", "≥": ">=", "≤": "<=", "✅": "", "⚠️": "!", "⚠": "!",
                  "🔩": "", "⚙️": "", "“": '"', "”": '"', "’": "'", "‘": "'", "…": "..."}


def texto(valor, max_len=None):
    """Texto seguro para a fonte padrão (latin-1): troca o que não cabe e
    nunca quebra a geração por causa de um caractere novo."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    s = str(valor)
    for a, b in _SUBSTITUICOES.items():
        s = s.replace(a, b)
    s = s.encode("latin-1", "ignore").decode("latin-1").strip()
    if max_len and len(s) > max_len:
        s = s[: max_len - 3].rstrip() + "..."
    return s


class RelatorioPDF(FPDF):
    """A4 com o cabeçalho do site em todas as páginas e rodapé com data e página."""

    def __init__(self, area="COORDENADORIA", sigla="CO", titulo="", subtitulo="", orientacao="P"):
        super().__init__(orientation=orientacao, unit="mm", format="A4")
        self.area = texto(area)
        self.sigla = texto(sigla)
        self.titulo = texto(titulo)
        self.subtitulo = texto(subtitulo)
        self.gerado_em = horario.agora_br().strftime("%d/%m/%Y %H:%M")
        self.set_auto_page_break(auto=True, margin=16)
        self.set_margins(12, 12, 12)
        self.alias_nb_pages()

    def header(self):
        x0, y0 = self.l_margin, 9
        # marca circular (o "simbolozinho" do site)
        self.set_draw_color(*AMBER)
        self.set_line_width(0.7)
        self.ellipse(x0, y0, 11, 11)
        self.set_text_color(*AMBER)
        self.set_font("Helvetica", "B", 7.5)
        self.set_xy(x0, y0 + 3.4)
        self.cell(11, 4, self.sigla, align="C")
        # área e C-98A
        self.set_xy(x0 + 14, y0 + 0.6)
        self.set_text_color(*TEXTO)
        self.set_font("Helvetica", "B", 11)
        self.cell(90, 5, self.area)
        self.set_xy(x0 + 14, y0 + 5.8)
        self.set_text_color(*CINZA)
        self.set_font("Helvetica", "", 7.5)
        self.cell(90, 4, "C-98A  PAMA-LS")
        # título e data à direita
        largura = self.w - self.r_margin - (x0 + 100)
        self.set_xy(x0 + 100, y0 + 0.6)
        self.set_text_color(*TEXTO)
        self.set_font("Helvetica", "B", 10)
        self.cell(largura, 5, self.titulo, align="R")
        self.set_xy(x0 + 100, y0 + 5.8)
        self.set_text_color(*CINZA)
        self.set_font("Helvetica", "", 7.5)
        self.cell(largura, 4, self.subtitulo or f"Emitido em {self.gerado_em}", align="R")
        # filete âmbar
        self.set_draw_color(*AMBER)
        self.set_line_width(0.5)
        self.line(self.l_margin, y0 + 14, self.w - self.r_margin, y0 + 14)
        self.set_y(y0 + 18)

    def footer(self):
        self.set_y(-11)
        self.set_draw_color(*LINHA)
        self.set_line_width(0.2)
        self.line(self.l_margin, self.get_y() - 1, self.w - self.r_margin, self.get_y() - 1)
        self.set_text_color(*CINZA)
        self.set_font("Helvetica", "", 7)
        self.cell(0, 4, f"Site C-98A PAMA-LS  -  gerado em {self.gerado_em}", align="L")
        self.set_x(self.l_margin)
        self.cell(0, 4, f"Página {self.page_no()}/{{nb}}", align="R")

    # ------------------------------------------------------------ blocos

    def secao(self, titulo):
        if self.get_y() > self.h - 40:
            self.add_page()
        self.ln(2)
        self.set_text_color(*AMBER)
        self.set_font("Helvetica", "B", 8.5)
        self.cell(0, 5, texto(titulo).upper(), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*LINHA)
        self.set_line_width(0.2)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(1.5)

    def paragrafo(self, conteudo, tamanho=8.5, cor=TEXTO, estilo=""):
        self.set_text_color(*cor)
        self.set_font("Helvetica", estilo, tamanho)
        self.multi_cell(0, 4.3, texto(conteudo), new_x="LMARGIN", new_y="NEXT")

    def anel(self, x, y, diametro, pct, rotulo="MONTADA"):
        """Medidor circular com o percentual no meio."""
        valor = 0.0 if pct is None else max(0.0, min(100.0, float(pct)))
        cor = VERDE if valor >= 99.5 else (CYAN if valor >= 60 else AMBER)
        r = diametro / 2
        cx, cy = x + r, y + r
        self.set_line_width(diametro * 0.085)
        self.set_draw_color(*LINHA)
        self.ellipse(x, y, diametro, diametro)
        if valor > 0:
            self.set_draw_color(*cor)
            passos = max(2, int(valor * 1.2))
            pontos = []
            for i in range(passos + 1):
                ang = math.radians(-90 + 360 * (valor / 100) * i / passos)
                pontos.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
            for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
                self.line(x1, y1, x2, y2)
        self.set_text_color(*TEXTO)
        self.set_font("Helvetica", "B", diametro * 0.62)
        self.set_xy(x, cy - diametro * 0.16)
        self.cell(diametro, diametro * 0.2, "-" if pct is None else f"{valor:.0f}%", align="C")
        self.set_text_color(*CINZA)
        self.set_font("Helvetica", "", diametro * 0.2)
        self.set_xy(x, cy + diametro * 0.12)
        self.cell(diametro, diametro * 0.1, rotulo, align="C")

    def indicadores(self, x, y, largura, itens, colunas=3):
        """Grade de indicadores: itens = [(rótulo, valor, cor)]."""
        larg = largura / colunas
        alt = 13
        for i, (rotulo, valor, cor) in enumerate(itens):
            cx = x + (i % colunas) * larg
            cy = y + (i // colunas) * (alt + 2)
            self.set_fill_color(*FUNDO_SUAVE)
            self.set_draw_color(*LINHA)
            self.set_line_width(0.2)
            self.rect(cx, cy, larg - 2, alt, style="DF")
            self.set_xy(cx + 2, cy + 1.6)
            self.set_text_color(*(cor or TEXTO))
            self.set_font("Helvetica", "B", 12)
            self.cell(larg - 4, 6, texto(valor))
            self.set_xy(cx + 2, cy + 7.6)
            self.set_text_color(*CINZA)
            self.set_font("Helvetica", "", 6.5)
            self.cell(larg - 4, 4, texto(rotulo).upper())
        linhas = math.ceil(len(itens) / colunas)
        return y + linhas * (alt + 2)

    def barra_empilhada(self, partes, altura=6):
        """partes = [(rótulo, quantidade, cor)] — barra horizontal com legenda."""
        total = sum(q for _, q, _ in partes) or 1
        x, y = self.l_margin, self.get_y()
        largura = self.w - self.l_margin - self.r_margin
        for rotulo, q, cor in partes:
            if q <= 0:
                continue
            w = largura * q / total
            self.set_fill_color(*cor)
            self.rect(x, y, w, altura, style="F")
            if w > 8:
                self.set_xy(x, y + 0.9)
                self.set_text_color(255, 255, 255)
                self.set_font("Helvetica", "B", 7.5)
                self.cell(w, altura - 2, str(q), align="C")
            x += w
        self.set_y(y + altura + 1.5)
        self.set_font("Helvetica", "", 7.5)
        for rotulo, q, cor in partes:
            self.set_fill_color(*cor)
            self.rect(self.get_x(), self.get_y() + 1, 3, 3, style="F")
            self.set_x(self.get_x() + 4)
            self.set_text_color(*TEXTO)
            self.cell(self.get_string_width(texto(rotulo) + f" ({q})") + 6, 5, texto(rotulo) + f" ({q})")
        self.ln(6)

    def grafico_evolucao(self, datas, barras, linha_pct, altura=38):
        """Barras (PNs faltando) + linha de percentual (0-100%)."""
        if not len(datas):
            return
        x0, y0 = self.l_margin + 8, self.get_y() + 2
        largura = self.w - self.l_margin - self.r_margin - 16
        maximo = max(max(barras), 1)
        self.set_draw_color(*LINHA)
        self.set_line_width(0.2)
        self.line(x0, y0 + altura, x0 + largura, y0 + altura)
        n = len(datas)
        passo = largura / n
        for i, b in enumerate(barras):
            h = altura * b / maximo
            self.set_fill_color(250, 214, 160)
            self.rect(x0 + i * passo + passo * 0.1, y0 + altura - h, passo * 0.8, h, style="F")
        self.set_draw_color(*CYAN)
        self.set_line_width(0.7)
        pontos = [(x0 + i * passo + passo / 2, y0 + altura - altura * (p or 0) / 100) for i, p in enumerate(linha_pct)]
        for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
            self.line(x1, y1, x2, y2)
        self.set_font("Helvetica", "", 6.5)
        self.set_text_color(*CINZA)
        self.set_xy(self.l_margin, y0 - 1)
        self.cell(8, 3, str(int(maximo)), align="R")
        self.set_xy(x0 + largura, y0 - 1)
        self.cell(8, 3, "100%")
        for i in sorted({0, n // 2, n - 1}):
            self.set_xy(x0 + i * passo - 6, y0 + altura + 0.8)
            self.cell(passo + 12, 3, pd.Timestamp(datas[i]).strftime("%d/%m"), align="C")
        self.set_y(y0 + altura + 5)
        self.set_font("Helvetica", "", 7)
        self.set_fill_color(250, 214, 160)
        self.rect(self.l_margin, self.get_y() + 1, 3, 3, style="F")
        self.set_x(self.l_margin + 4)
        self.set_text_color(*TEXTO)
        self.cell(40, 5, "PNs consumíveis faltando")
        self.set_draw_color(*CYAN)
        self.line(self.get_x(), self.get_y() + 2.5, self.get_x() + 4, self.get_y() + 2.5)
        self.set_x(self.get_x() + 5)
        self.cell(30, 5, "% montada")
        self.ln(6)

    def grafico_linhas(self, datas, valores, linha_pct=None, altura=38, rotulo="PNs faltando"):
        """Linha principal (âmbar, eixo da esquerda a partir de zero) e, se vier,
        linha de percentual (ciano tracejado, 0-100% no eixo da direita)."""
        if not len(datas):
            return
        x0, y0 = self.l_margin + 8, self.get_y() + 2
        largura = self.w - self.l_margin - self.r_margin - 16
        maximo = max(max(valores), 1)
        n = len(datas)
        passo = largura / max(n - 1, 1)
        self.set_draw_color(*LINHA)
        self.set_line_width(0.15)
        for frac in (0, 0.5, 1):
            yy = y0 + altura - altura * frac
            self.line(x0, yy, x0 + largura, yy)

        def _desenha(pontos, cor, espessura, tracejado=False):
            self.set_draw_color(*cor)
            self.set_line_width(espessura)
            if tracejado:
                self.set_dash_pattern(dash=1.2, gap=1.0)
            for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
                self.line(x1, y1, x2, y2)
            if tracejado:
                self.set_dash_pattern()

        _desenha([(x0 + i * passo, y0 + altura - altura * v / maximo) for i, v in enumerate(valores)], AMBER, 0.8)
        if linha_pct is not None:
            _desenha([(x0 + i * passo, y0 + altura - altura * (p or 0) / 100) for i, p in enumerate(linha_pct)],
                     CYAN, 0.5, tracejado=True)
        self.set_font("Helvetica", "", 6.5)
        self.set_text_color(*CINZA)
        self.set_xy(self.l_margin, y0 - 1)
        self.cell(7, 3, str(int(maximo)), align="R")
        self.set_xy(self.l_margin, y0 + altura - 1.5)
        self.cell(7, 3, "0", align="R")
        if linha_pct is not None:
            self.set_xy(x0 + largura + 1, y0 - 1)
            self.cell(8, 3, "100%")
        for i in sorted({0, n // 2, n - 1}):
            self.set_xy(x0 + i * passo - 8, y0 + altura + 0.8)
            self.cell(16, 3, pd.Timestamp(datas[i]).strftime("%d/%m"), align="C")
        self.set_y(y0 + altura + 5)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(*TEXTO)
        self.set_draw_color(*AMBER)
        self.set_line_width(0.8)
        self.line(self.l_margin, self.get_y() + 2.5, self.l_margin + 5, self.get_y() + 2.5)
        self.set_x(self.l_margin + 6)
        self.cell(32, 5, texto(rotulo))
        if linha_pct is not None:
            self.set_draw_color(*CYAN)
            self.set_line_width(0.5)
            self.line(self.get_x(), self.get_y() + 2.5, self.get_x() + 5, self.get_y() + 2.5)
            self.set_x(self.get_x() + 6)
            self.cell(30, 5, "% montada")
        self.ln(6)

    def grafico_evolucao_montagem(self, datas, faltando, identificados, marcas, rotulos, altura=44):
        """Evolução da montagem: linha "já faltaram (acumulado)" (ciano) e "faltando"
        (âmbar), com a faixa entre elas em verde (= já supridos). Eixo X com uma marca
        por mês (rótulos em português) e eixo Y a partir de zero."""
        if not len(datas):
            return
        datas = [pd.Timestamp(d) for d in datas]
        x0, y0 = self.l_margin + 9, self.get_y() + 3
        largura = self.w - self.l_margin - self.r_margin - 34
        inicio, fim = datas[0], datas[-1]
        total_dias = max((fim - inicio).days, 1)
        maximo = max(max(identificados), 1)
        passo_y = 10 if maximo > 30 else 5
        topo = ((int(maximo) // passo_y) + 1) * passo_y

        def px(d):
            return x0 + largura * (pd.Timestamp(d) - inicio).days / total_dias

        def py(v):
            return y0 + altura - altura * v / topo

        # grade horizontal e rótulos do eixo Y
        self.set_font("Helvetica", "", 6.5)
        self.set_text_color(*CINZA)
        self.set_draw_color(*LINHA)
        self.set_line_width(0.15)
        for v in range(0, topo + 1, passo_y):
            self.line(x0, py(v), x0 + largura, py(v))
            self.set_xy(self.l_margin, py(v) - 1.5)
            self.cell(8, 3, str(v), align="R")
        # marcas mensais
        for m, rot in zip(marcas, rotulos):
            if inicio <= pd.Timestamp(m) <= fim:
                self.set_draw_color(*LINHA)
                self.line(px(m), y0, px(m), y0 + altura)
                self.set_xy(px(m) - 8, y0 + altura + 1)
                self.cell(16, 3, texto(rot), align="C")

        # faixa verde entre as duas linhas (degraus)
        self.set_fill_color(205, 233, 214)
        for i in range(len(datas) - 1):
            xa, xb = px(datas[i]), px(datas[i + 1])
            ya, yb = py(identificados[i]), py(faltando[i])
            if yb > ya and xb > xa:
                self.rect(xa, ya, xb - xa + 0.25, yb - ya, style="F")  # +0,25 mm: sem frestas brancas

        def degraus(valores, cor, espessura):
            self.set_draw_color(*cor)
            self.set_line_width(espessura)
            for i in range(len(datas) - 1):
                xa, xb = px(datas[i]), px(datas[i + 1])
                self.line(xa, py(valores[i]), xb, py(valores[i]))
                self.line(xb, py(valores[i]), xb, py(valores[i + 1]))

        degraus(identificados, CYAN, 0.6)
        degraus(faltando, AMBER, 0.9)
        # valores finais à direita
        self.set_font("Helvetica", "B", 7)
        self.set_text_color(*CYAN)
        self.set_xy(px(fim) + 1.5, py(identificados[-1]) - 3.2)
        self.cell(24, 3, f"{int(identificados[-1])} já faltaram")
        self.set_text_color(*AMBER)
        self.set_xy(px(fim) + 1.5, py(faltando[-1]) + 0.4)
        self.cell(24, 3, f"{int(faltando[-1])} faltando")
        # legenda
        self.set_y(y0 + altura + 6)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(*TEXTO)
        for rotulo, cor, tipo in (("Faltando", AMBER, "linha"), ("Já faltaram (acumulado)", CYAN, "linha"),
                                  ("Já supridos (faixa verde)", (205, 233, 214), "area")):
            x = self.get_x()
            if tipo == "linha":
                self.set_draw_color(*cor)
                self.set_line_width(0.8)
                self.line(x, self.get_y() + 2.5, x + 5, self.get_y() + 2.5)
            else:
                self.set_fill_color(*cor)
                self.rect(x, self.get_y() + 1, 5, 3, style="F")
            self.set_x(x + 6)
            self.cell(self.get_string_width(texto(rotulo)) + 6, 5, texto(rotulo))
        self.ln(6)

    def caixa_alerta(self, titulo, linhas):
        self.set_fill_color(253, 244, 228)
        self.set_draw_color(*AMBER)
        self.set_line_width(0.3)
        y = self.get_y()
        self.set_x(self.l_margin + 3)
        self.set_text_color(*TEXTO)
        self.set_font("Helvetica", "B", 8)
        corpo = texto(titulo) + "\n" + "\n".join("- " + texto(l) for l in linhas)
        largura = self.w - self.l_margin - self.r_margin
        altura = 4.3 * (len(linhas) + 1) + 3
        self.rect(self.l_margin, y, largura, altura, style="DF")
        self.set_fill_color(*AMBER)
        self.rect(self.l_margin, y, 1.2, altura, style="F")
        self.set_xy(self.l_margin + 3, y + 1.5)
        self.set_font("Helvetica", "", 8)
        self.multi_cell(largura - 5, 4.3, corpo)
        self.set_y(y + altura + 2)

    def tabela(self, df, larguras=None, alinhamentos=None, max_len=60, tamanho=7.5):
        if df is None or df.empty:
            self.paragrafo("Nenhum item.", cor=CINZA)
            return
        largura_util = self.w - self.l_margin - self.r_margin
        if larguras is None:
            larguras = [largura_util / len(df.columns)] * len(df.columns)
        else:
            fator = largura_util / sum(larguras)
            larguras = [w * fator for w in larguras]
        self.set_font("Helvetica", "", tamanho)
        self.set_text_color(*TEXTO)
        self.set_draw_color(*LINHA)
        self.set_line_width(0.2)
        self.set_fill_color(*FUNDO_SUAVE)
        with self.table(
            col_widths=larguras, text_align=alinhamentos or "LEFT", line_height=4.2,
            first_row_as_headings=True, borders_layout="HORIZONTAL_LINES",
            headings_style=FontFace(emphasis="BOLD", color=TEXTO, fill_color=(232, 236, 239)),
            cell_fill_color=FUNDO_SUAVE, cell_fill_mode="ROWS",
        ) as tabela:
            cab = tabela.row()
            for c in df.columns:
                cab.cell(texto(c))
            for _, linha in df.iterrows():
                r = tabela.row()
                for v in linha:
                    r.cell(texto(v, max_len))
        self.ln(2)

    def bytes(self):
        saida = io.BytesIO()
        self.output(saida)
        return saida.getvalue()
