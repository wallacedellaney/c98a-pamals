"""Desenho dos slides no padrão da cronologia ilustrada (aprovado pelo Wallace em 30/12/2026).

O site roda no Streamlit Cloud, sem Chrome. Por isso cada slide é desenhado
com Pillow numa imagem 16:9 e depois vai, uma imagem por lâmina, para o PPTX
(mesmo formato dos slides do fechamento de dezembro/2026) e para um PDF
(fpdf2). Nada aqui depende de fonte instalada no sistema: as fontes ficam em
`shared/fontes/` (licença OFL, ver LICENSE_OFL.txt), Noto Serif no lugar da
Charter (texto) e Lato no lugar da Avenir Next (rótulos), porque as duas da
Apple não podem ir para o repositório público.

Regras visuais (skill `relatorio-editorial-humano`): grafite para o texto,
vinho para o que negativa ou falta, verde-petróleo para o que está com a
peça; tabelas booktabs (só fios horizontais); sem caixas nem faixas
coloridas. Cada slide guarda `avisos` quando algum conteúdo passa do rodapé
ou precisou ser cortado; o gerador junta tudo e mostra no fim.
"""

from functools import lru_cache
from io import BytesIO
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont

PASTA_FONTES = Path(__file__).resolve().parents[4] / "shared" / "fontes"

# Saída 2560 x 1440 (16:9). O desenho é feito no dobro e reduzido no fim,
# para suavizar as linhas diagonais, as hachuras e o contorno dos aviões.
SAIDA_W, SAIDA_H = 2560, 1440
SS = 2
W, H = SAIDA_W * SS, SAIDA_H * SS
LARG_MM, ALT_MM = 338.67, 190.5
MM = W / LARG_MM            # px internos por milímetro
PT = MM * 0.352778          # px internos por ponto tipográfico

INK = (0x1E, 0x29, 0x3B)
MUTED = (0x64, 0x74, 0x8B)
GRID = (0xE5, 0xE7, 0xEB)
VINHO = (0x99, 0x1B, 0x1B)
VINHO_L = (0xE9, 0xC3, 0xC3)
TEAL = (0x11, 0x5E, 0x59)
TEAL_L = (0xBF, 0xDC, 0xD8)
CINZA = (0xCB, 0xD5, 0xE1)
CLARO = (0xF1, 0xF5, 0xF9)
BRANCO = (0xFF, 0xFF, 0xFF)
FIO_FINO = (0xE2, 0xE8, 0xF0)
# Cores extras dos pagamentos e dos orçamentos (pedido do Wallace, 31/12/2026:
# "mais visual, mais colorido, maior").
AZUL = (0x2B, 0x5C, 0x9E)
AZUL_L = (0xC9, 0xD8, 0xEE)
AMBAR = (0xB9, 0x6A, 0x0B)
AMBAR_L = (0xF3, 0xDC, 0xB5)
TEAL_M = (0x3D, 0x86, 0x7E)
ROXO = (0x6B, 0x4C, 0x9A)
VINHO_ESC = (0x5A, 0x0F, 0x0F)
CIANO = (0x1F, 0x7A, 0x8C)

_ARQUIVOS = {
    ("serif", 400, False): "NotoSerif-Regular.ttf",
    ("serif", 700, False): "NotoSerif-Bold.ttf",
    ("serif", 400, True): "NotoSerif-Italic.ttf",
    ("serif", 700, True): "NotoSerif-BoldItalic.ttf",
    ("sans", 400, False): "Lato-Regular.ttf",
    ("sans", 600, False): "Lato-Semibold.ttf",
    ("sans", 700, False): "Lato-Bold.ttf",
    ("sans", 400, True): "Lato-Italic.ttf",
}


@lru_cache(maxsize=512)
def fonte(familia="sans", peso=400, italico=False, tam_px=20.0):
    """Fonte embarcada no tamanho pedido (px internos). Pesos que a família
    não tem caem no mais próximo (serifa 600 -> 700; sans itálico -> Lato Italic)."""
    if familia == "serif":
        peso = 700 if peso >= 600 else 400
    else:
        peso = 700 if peso >= 700 else (600 if peso >= 500 else 400)
        if italico:
            peso = 400
    arquivo = _ARQUIVOS[(familia, peso, italico)]
    return ImageFont.truetype(str(PASTA_FONTES / arquivo), size=max(round(tam_px * 2) / 2, 1))


def fpt(tam_pt, familia="sans", peso=400, italico=False):
    return fonte(familia, peso, italico, tam_pt * PT)


def largura(texto, f):
    return f.getlength(str(texto))


def cortar(texto, f, larg_max):
    """Corta com reticências para caber em `larg_max` (só onde o padrão admite)."""
    texto = str(texto)
    if largura(texto, f) <= larg_max:
        return texto, False
    while texto and largura(texto + "…", f) > larg_max:
        texto = texto[:-1]
    return texto.rstrip() + "…", True


def quebrar(texto, f, larg_max):
    """Quebra por palavras medindo a largura real. Palavra maior que a linha é
    quebrada por caracteres (não some nada)."""
    linhas = []
    for bloco in str(texto).split("\n"):
        atual = ""
        for palavra in bloco.split():
            tentativa = (atual + " " + palavra).strip()
            if largura(tentativa, f) <= larg_max or not atual:
                atual = tentativa
            else:
                linhas.append(atual)
                atual = palavra
            while largura(atual, f) > larg_max and len(atual) > 1:
                k = len(atual)
                while k > 1 and largura(atual[:k], f) > larg_max:
                    k -= 1
                linhas.append(atual[:k])
                atual = atual[k:]
        linhas.append(atual)
    return linhas


def _segmentos(texto):
    """'**negrito**' e '_itálico_' no texto corrido -> [(palavra, estilo, colada)].
    `colada` marca a palavra que vem grudada na anterior (vírgula ou dois-pontos
    logo depois de um trecho em negrito ou itálico)."""
    saida = []
    partes = []
    for i, parte in enumerate(re.split(r"\*\*", str(texto))):
        estilo_base = "b" if i % 2 else "n"
        for j, sub in enumerate(re.split(r"(?<!\w)_(.+?)_(?!\w)", parte)):
            partes.append((sub, "i" if j % 2 else estilo_base))
    anterior_sem_espaco = False
    for sub, estilo in partes:
        if not sub:
            continue
        palavras = sub.split()
        for k, palavra in enumerate(palavras):
            colada = k == 0 and bool(saida) and anterior_sem_espaco and not sub[0].isspace()
            saida.append((palavra, estilo, colada))
        anterior_sem_espaco = not sub[-1].isspace()
    return saida


class Slide:
    """Uma lâmina 16:9 no padrão: cabeçalho corrente, corpo e rodapé com
    a numeração. `y` é o topo livre do corpo (px internos)."""

    MARGEM_X = 14 * MM
    TOPO = 9 * MM

    def __init__(self, cabecalho_esq, cabecalho_dir, rodape_esq):
        self.img = Image.new("RGB", (W, H), BRANCO)
        self.d = ImageDraw.Draw(self.img)
        self.x0 = self.MARGEM_X
        self.x1 = W - self.MARGEM_X
        self.larg = self.x1 - self.x0
        self.rodape_esq = rodape_esq
        self.avisos = []
        self.nome = ""
        f = fpt(7.5)
        base = self.TOPO + f.getmetrics()[0]
        self.d.text((self.x0, base), cabecalho_esq, font=f, fill=MUTED, anchor="ls")
        self.d.text((self.x1, base), cabecalho_dir, font=f, fill=MUTED, anchor="rs")
        fio_y = base + f.getmetrics()[1] + 2 * MM
        self.fio(self.x0, fio_y, self.x1, CINZA, 0.6)
        self.y = fio_y + 5 * MM
        fr = fpt(7.5)
        self.rodape_base = H - 7 * MM - fr.getmetrics()[1]
        self.limite = self.rodape_base - fr.getmetrics()[0] - 3 * MM

    # ------------------------------------------------------------------ básicos
    def fio(self, xa, y, xb, cor=INK, espessura_px_css=1.0):
        esp = max(1, round(espessura_px_css * 0.2646 * MM))
        self.d.rectangle([xa, y, xb, y + esp - 1], fill=cor)
        return esp

    def texto(self, x, y, s, tam_pt, familia="sans", peso=400, cor=INK, ancora="la", italico=False):
        f = fpt(tam_pt, familia, peso, italico)
        self.d.text((x, y), str(s), font=f, fill=cor, anchor=ancora)
        return f

    def conferir(self, y_fim, onde):
        if y_fim > self.limite + 1:
            self.avisos.append(f"{onde}: passa do rodapé em {((y_fim - self.limite) / MM):.1f} mm")

    def resta(self):
        return self.limite - self.y

    # ------------------------------------------------------------------ texto corrido
    def medir_paragrafo(self, s, tam_pt, largura_px=None, familia="serif", entrelinha=1.5):
        return len(self._linhas_ricas(s, tam_pt, largura_px or self.larg, familia)) * tam_pt * PT * entrelinha

    def _linhas_ricas(self, s, tam_pt, larg_px, familia, peso=400, italico=False):
        fontes = {"n": fpt(tam_pt, familia, peso, italico), "b": fpt(tam_pt, familia, 700, italico),
                  "i": fpt(tam_pt, familia, peso, True)}
        espaco = largura(" ", fontes["n"])
        linhas, atual, w_atual = [], [], 0.0
        segs = []
        for palavra, estilo, colada in _segmentos(s):
            # palavra maior que a linha (caminho, link): quebra por caracteres
            while largura(palavra, fontes[estilo]) > larg_px and len(palavra) > 1:
                k = len(palavra)
                while k > 1 and largura(palavra[:k], fontes[estilo]) > larg_px:
                    k -= 1
                segs.append((palavra[:k], estilo, colada))
                palavra, colada = palavra[k:], False
            segs.append((palavra, estilo, colada))
        for palavra, estilo, colada in segs:
            w = largura(palavra, fontes[estilo])
            esp = 0.0 if colada else espaco
            if atual and not colada and w_atual + esp + w > larg_px:
                linhas.append(atual)
                atual, w_atual = [], 0.0
                esp = 0.0
            w_atual += (esp if atual else 0) + w
            atual.append((palavra, estilo, w, esp if atual else 0.0))
        if atual:
            linhas.append(atual)
        return [(l, fontes, espaco) for l in linhas]

    def paragrafo(self, s, tam_pt=11, familia="serif", x=None, largura_px=None, entrelinha=1.5, cor=INK,
                  peso=400, italico=False, depois_mm=2.4, onde="parágrafo"):
        x = self.x0 if x is None else x
        larg_px = largura_px or (self.x1 - x)
        lh = tam_pt * PT * entrelinha
        y = self.y
        for linha, fontes, espaco in self._linhas_ricas(s, tam_pt, larg_px, familia, peso, italico):
            asc, desc = fontes["n"].getmetrics()
            base = y + (lh - asc - desc) / 2 + asc
            xx = x
            for palavra, estilo, w, esp in linha:
                xx += esp
                self.d.text((xx, base), palavra, font=fontes[estilo], fill=cor, anchor="ls")
                xx += w
            y += lh
        self.conferir(y, onde)
        self.y = y + depois_mm * MM
        return y

    def h1(self, s):
        self.paragrafo(s, 24, "serif", peso=700, entrelinha=1.2, depois_mm=2, onde="título")

    def h2(self, s, x=None, largura_px=None):
        self.paragrafo(s, 17, "serif", x=x, largura_px=largura_px, peso=700, entrelinha=1.25, depois_mm=1.5, onde="título")

    def sub(self, s, x=None, largura_px=None):
        self.paragrafo(s, 9.4, "sans", x=x, largura_px=largura_px, entrelinha=1.4, cor=MUTED, depois_mm=3, onde="subtítulo")

    def nota_lateral(self, s, tam_pt=8.8):
        """Nota do avião: fio cinza à esquerda e texto em serifa (padrão .notaav)."""
        y0 = self.y + 2 * MM
        self.y = y0
        x = self.x0 + 3 * MM + 0.53 * MM
        fim = self.paragrafo(s, tam_pt, "serif", x=x, largura_px=min(305 * MM, self.x1 - x), entrelinha=1.35,
                             depois_mm=0, onde="nota do avião")
        self.d.rectangle([self.x0, y0, self.x0 + 0.53 * MM, fim], fill=CINZA)

    def nota(self, s, tam_pt=10.5, x=None, largura_px=None):
        """Nota editorial em itálico entre dois fios finos (máx. 1 ou 2 por documento)."""
        x = self.x0 if x is None else x
        larg_px = largura_px or (self.x1 - x)
        self.y += 3 * MM
        self.fio(x, self.y, x + larg_px, CINZA, 0.8)
        self.y += 2 * MM
        self.paragrafo(s, tam_pt, "serif", x=x + 4 * MM, largura_px=larg_px - 4 * MM, italico=True, depois_mm=0,
                       onde="nota")
        self.y += 2 * MM
        self.fio(x, self.y, x + larg_px, CINZA, 0.8)
        self.y += 3 * MM

    def lista_numerada(self, itens, tam_pt=11, x=None, largura_px=None, entre_mm=1.4):
        x = self.x0 if x is None else x
        larg_px = largura_px or (self.x1 - x)
        recuo = 5 * MM
        for i, item in enumerate(itens, start=1):
            f = fpt(tam_pt, "serif")
            lh = tam_pt * PT * 1.5
            asc, desc = f.getmetrics()
            self.d.text((x + recuo - 1.2 * MM, self.y + (lh - asc - desc) / 2 + asc), f"{i}.", font=f, fill=INK, anchor="rs")
            self.paragrafo(item, tam_pt, "serif", x=x + recuo, largura_px=larg_px - recuo, depois_mm=entre_mm,
                           onde="lista")

    # ------------------------------------------------------------------ faixa e legenda
    def faixa(self, itens, gap_mm=12, tam_num=21, tam_rot=9.4):
        """Números grandes entre dois fios, sem caixas (padrão .faixa).
        itens: [(numero, "linha 1\\nlinha 2")]."""
        self.y += 2 * MM
        self.fio(self.x0, self.y, self.x1, INK, 0.8)
        y = self.y + 2 * MM
        fn = fpt(tam_num, "sans", 700)
        fr = fpt(tam_rot, "sans")
        x = self.x0
        alt_max = 0
        for numero, rotulo in itens:
            linhas = str(rotulo).split("\n")
            larg_item = max([largura(numero, fn)] + [largura(l, fr) for l in linhas])
            asc, desc = fn.getmetrics()
            self.d.text((x, y + asc), str(numero), font=fn, fill=INK, anchor="ls")
            yy = y + asc + desc + 0.6 * MM
            lh = tam_rot * PT * 1.25
            for l in linhas:
                self.d.text((x, yy + lh * 0.8), l, font=fr, fill=MUTED, anchor="ls")
                yy += lh
            alt_max = max(alt_max, yy - y)
            x += larg_item + gap_mm * MM
            if x > self.x1 + 1:
                self.avisos.append("faixa de números mais larga que a página")
        self.y = y + alt_max + 2 * MM
        self.fio(self.x0, self.y, self.x1, INK, 0.8)
        self.y += 3 * MM
        self.conferir(self.y, "faixa")

    def amostra(self, x, y_centro, tipo, larg_mm=9, alt_mm=3.2):
        """Amostra de legenda desenhada com a mesma hachura do gráfico."""
        w, h = larg_mm * MM, alt_mm * MM
        caixa = (round(x), round(y_centro - h / 2), round(x + w), round(y_centro + h / 2))
        padroes = {"teste": (TEAL_L, TEAL), "aguarda": (BRANCO, MUTED), "naoconta": (BRANCO, VINHO)}
        if tipo in padroes:
            fundo, linha = padroes[tipo]
            hachura(self.img, caixa, fundo, linha, passo=1.45 * MM, esp=0.5 * MM)
            self.d.rectangle(caixa, outline=linha, width=max(1, round(0.12 * MM)))
        else:
            cor = tipo if isinstance(tipo, tuple) else {
                "com": TEAL, "com_l": TEAL_L, "sem": VINHO, "sem_l": VINHO_L, "neg": VINHO, "mont": CLARO,
                "aberta": VINHO_L, "ink": INK, "muted": MUTED, "azul": AZUL, "ambar": AMBAR, "teal": TEAL}[tipo]
            self.d.rectangle(caixa, fill=cor)
        return w

    def legenda(self, itens, tam_pt=8.2, gap_mm=6):
        """itens: [(tipo_ou_None, texto)]."""
        self.y += 1 * MM
        f = fpt(tam_pt, "sans")
        asc, desc = f.getmetrics()
        lh = (asc + desc) * 1.25
        x = self.x0
        y_c = self.y + lh / 2
        for tipo, txt in itens:
            larg_item = (9 * MM + 1.5 * MM if tipo else 0) + largura(txt, f)
            if x + larg_item > self.x1 and x > self.x0:
                x = self.x0
                y_c += lh + 2 * MM
            if tipo:
                x += self.amostra(x, y_c, tipo) + 1.5 * MM
            self.d.text((x, y_c + (asc - desc) / 2), txt, font=f, fill=MUTED, anchor="ls")
            x += largura(txt, f) + gap_mm * MM
        self.y = y_c + lh / 2 + 2 * MM

    # ------------------------------------------------------------------ rodapé e saída
    def reduzir(self):
        """Imagem final (2560 x 1440), ainda sem o rodapé: o número da página só
        é conhecido no fim (ver `carimbar_rodape`). Libera a imagem grande."""
        pequena = self.img.resize((SAIDA_W, SAIDA_H), Image.LANCZOS)
        self.img = self.d = None
        return pequena


def carimbar_rodape(img, texto_esq, n, total):
    """Rodapé corrente (fonte e numeração 'n / total') na imagem já reduzida."""
    d = ImageDraw.Draw(img)
    f = fonte("sans", 400, False, 7.5 * PT / SS)
    base = (H - 7 * MM - fpt(7.5).getmetrics()[1]) / SS
    x0, x1 = (Slide.MARGEM_X + 1 * MM) / SS, (W - Slide.MARGEM_X - 1 * MM) / SS
    d.text((x0, base), texto_esq, font=f, fill=MUTED, anchor="ls")
    d.text((x1, base), f"{n} / {total}", font=f, fill=MUTED, anchor="rs")
    return img


# ---------------------------------------------------------------------- hachura e painel
def hachura(img, caixa, fundo, cor, passo, esp, mascara=None):
    """Listras a 45° (de baixo-esquerda para cima-direita), como o padrão SVG
    rotate(45) da cronologia. `caixa` em px internos; `mascara` (modo L, do
    tamanho da caixa) recorta a forma (avião)."""
    x0, y0, x1, y1 = (int(round(v)) for v in caixa)
    w, h = max(x1 - x0, 1), max(y1 - y0, 1)
    tile = Image.new("RGB", (w, h), fundo)
    dt = ImageDraw.Draw(tile)
    passo = max(passo, 3)
    # fase global, para listras contínuas entre células vizinhas
    k = -((x0 + y0) % passo) - h
    while k < w + h:
        dt.line([(k, h), (k + h, 0)], fill=cor, width=max(1, round(esp)))
        k += passo
    img.paste(tile, (x0, y0), mascara)


class Painel:
    """Desenho em coordenadas de 'viewBox' (como os SVG da cronologia): largura
    lógica `vb` (1000) mapeada para `largura_px`. Texto: y é a linha de base."""

    def __init__(self, slide, x, y, largura_px, vb=1000):
        self.s = slide
        self.img = slide.img
        self.d = slide.d
        self.ox, self.oy = x, y
        self.k = largura_px / vb

    def X(self, u):
        return self.ox + u * self.k

    def Y(self, u):
        return self.oy + u * self.k

    def px(self, u):
        return u * self.k

    def ret(self, x, y, w, h, fill=None, stroke=None, sw=1.0, tracejado=None):
        if w <= 0 or h <= 0:
            return
        caixa = [self.X(x), self.Y(y), self.X(x + w), self.Y(y + h)]
        if fill == "hachV":
            hachura(self.img, caixa, BRANCO, VINHO, passo=self.px(5), esp=self.px(1.6))
        elif fill == "hach":
            hachura(self.img, caixa, BRANCO, MUTED, passo=self.px(6), esp=self.px(2.2))
        elif fill == "hachT":
            hachura(self.img, caixa, TEAL_L, TEAL, passo=self.px(6), esp=self.px(2))
        elif fill is not None:
            self.d.rectangle(caixa, fill=fill)
        if stroke is not None:
            if tracejado:
                self._ret_tracejado(caixa, stroke, sw, tracejado)
            else:
                self.d.rectangle(caixa, outline=stroke, width=max(1, round(self.px(sw))))

    def _ret_tracejado(self, caixa, cor, sw, tracejado):
        x0, y0, x1, y1 = caixa
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            self._linha_px(a, b, cor, max(1, round(self.px(sw))), [self.px(v) for v in tracejado])

    def _linha_px(self, a, b, cor, esp, tracejado=None):
        if not tracejado:
            self.d.line([a, b], fill=cor, width=esp)
            return
        (xa, ya), (xb, yb) = a, b
        comp = ((xb - xa) ** 2 + (yb - ya) ** 2) ** 0.5
        if comp == 0:
            return
        ux, uy = (xb - xa) / comp, (yb - ya) / comp
        pos, i = 0.0, 0
        while pos < comp:
            seg = tracejado[i % len(tracejado)]
            fim = min(pos + seg, comp)
            if i % 2 == 0:
                self.d.line([(xa + ux * pos, ya + uy * pos), (xa + ux * fim, ya + uy * fim)], fill=cor, width=esp)
            pos = fim
            i += 1

    def linha(self, x1, y1, x2, y2, cor=INK, sw=1.0, tracejado=None, seta=False):
        a, b = (self.X(x1), self.Y(y1)), (self.X(x2), self.Y(y2))
        esp = max(1, round(self.px(sw)))
        if seta:
            comp = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 or 1
            ux, uy = (b[0] - a[0]) / comp, (b[1] - a[1]) / comp
            tam = self.px(7 * sw * 0.85)
            meia = tam * 0.5
            ponta = (b[0] + ux * tam * 0.15, b[1] + uy * tam * 0.15)
            base = (ponta[0] - ux * tam, ponta[1] - uy * tam)
            self._linha_px(a, base, cor, esp, [self.px(v) for v in tracejado] if tracejado else None)
            self.d.polygon([ponta, (base[0] - uy * meia, base[1] + ux * meia), (base[0] + uy * meia, base[1] - ux * meia)],
                           fill=cor)
        else:
            self._linha_px(a, b, cor, esp, [self.px(v) for v in tracejado] if tracejado else None)

    def poligono(self, pontos, fill=None, stroke=None, sw=1.0):
        pts = [(self.X(x), self.Y(y)) for x, y in pontos]
        self.d.polygon(pts, fill=fill, outline=stroke, width=max(1, round(self.px(sw))) if stroke else 0)

    def texto(self, x, y, s, tam=11, peso=400, cor=INK, ancora="start", italico=False, familia="sans"):
        f = fonte(familia, peso, italico, self.px(tam))
        anc = {"start": "ls", "middle": "ms", "end": "rs"}[ancora]
        self.d.text((self.X(x), self.Y(y)), str(s), font=f, fill=cor, anchor=anc)
        return largura(s, f) / self.k

    def largura_texto(self, s, tam=11, peso=400, italico=False, familia="sans"):
        return largura(s, fonte(familia, peso, italico, self.px(tam))) / self.k

    def aviao(self, x, y, cor, esc=1.0, preenchimento=None):
        """Silhueta de monomotor de asa alta vista de cima, nariz para a direita
        (mesmo desenho da cronologia)."""
        def T(px_, py_):
            return (self.X(x + px_ * esc), self.Y(y + py_ * esc))

        def quad(p0, p1, p2, n=10):
            return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0],
                     (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]) for t in (i / n for i in range(1, n + 1))]

        fus = [(4, 22)] + quad((4, 22), (4, 18), (10, 18)) + [(50, 17)] + quad((50, 17), (60, 17), (64, 21)) \
            + quad((64, 21), (60, 25), (50, 25)) + [(10, 24)] + quad((10, 24), (4, 24), (4, 22))
        fus_px = [T(*p) for p in fus]
        asa = [T(30, 1), T(39, 41)]
        cauda = [T(5, 12), T(10, 32)]
        sw = max(1, round(self.px(1.2 * esc)))
        r_asa, r_cauda = self.px(2 * esc), self.px(1.5 * esc)
        if preenchimento in ("hachT", "hach"):
            x0 = min(p[0] for p in fus_px + asa + cauda) - 2
            y0 = min(p[1] for p in fus_px + asa + cauda) - 2
            x1 = max(p[0] for p in fus_px + asa + cauda) + 2
            y1 = max(p[1] for p in fus_px + asa + cauda) + 2
            mascara = Image.new("L", (int(x1 - x0) + 1, int(y1 - y0) + 1), 0)
            dm = ImageDraw.Draw(mascara)
            dm.polygon([(px_ - x0, py_ - y0) for px_, py_ in fus_px], fill=255)
            dm.rounded_rectangle([asa[0][0] - x0, asa[0][1] - y0, asa[1][0] - x0, asa[1][1] - y0], r_asa, fill=255)
            dm.rounded_rectangle([cauda[0][0] - x0, cauda[0][1] - y0, cauda[1][0] - x0, cauda[1][1] - y0], r_cauda, fill=255)
            fundo, linha_c = (TEAL_L, TEAL) if preenchimento == "hachT" else (BRANCO, MUTED)
            hachura(self.img, (x0, y0, x0 + mascara.width, y0 + mascara.height), fundo, linha_c,
                    passo=self.px(6 * esc), esp=self.px(2 * esc), mascara=mascara)
            fill = None
        else:
            fill = cor
        self.d.polygon(fus_px, fill=fill, outline=cor, width=sw)
        self.d.rounded_rectangle([asa[0], asa[1]], r_asa, fill=fill, outline=cor, width=sw)
        self.d.rounded_rectangle([cauda[0], cauda[1]], r_cauda, fill=fill, outline=cor, width=sw)
        a, b = T(66, 13), T(66, 29)
        esp = max(1, round(self.px(2 * esc)))
        self.d.line([a, b], fill=cor, width=esp)
        for p in (a, b):
            self.d.ellipse([p[0] - esp / 2, p[1] - esp / 2, p[0] + esp / 2, p[1] + esp / 2], fill=cor)


# ---------------------------------------------------------------------- tabela booktabs
class Tabela:
    """Tabela booktabs: fio firme em cima, fio fino sob o cabeçalho, fios muito
    leves entre as linhas e fio firme no fim. Larguras automáticas; colunas
    `quebra=True` quebram o texto; se não couber, a letra diminui até `min_pt`.

    colunas: [dict(t="Título", al="l"|"r"|"c", quebra=False, max_mm=None)]
    linhas: listas de células; célula = texto ou (texto, estilo) com estilo
    'neg' (vinho, semibold), 'b' (semibold), 'muted' ou 'teal'. Uma linha
    pode ser dict(celulas=[...], total=True) para a linha de total.
    """

    def __init__(self, colunas, linhas, largura_px, tam_pt=8.2, min_pt=6.6, larg_total=True):
        self.colunas = colunas
        self.linhas = [l if isinstance(l, dict) else {"celulas": l} for l in linhas]
        self.largura_px = largura_px
        self.avisos = []
        tam = tam_pt
        while True:
            ok = self._preparar(tam, larg_total)
            if ok or tam <= min_pt:
                break
            tam = round(tam - 0.3, 2)
        if not ok:
            self._preparar(tam, larg_total, forcar=True)

    @staticmethod
    def _cel(c):
        if isinstance(c, tuple):
            return ("" if c[0] is None else str(c[0])), c[1]
        return ("" if c is None else str(c)), None

    def _fontes(self, estilo, total=False):
        peso = 600 if isinstance(estilo, dict) or estilo in ("neg", "b", "ambar") or total else 400
        return self.f_b if peso == 600 else self.f

    def _preparar(self, tam, larg_total, forcar=False):
        self.tam = tam
        self.f = fpt(tam, "sans")
        self.f_b = fpt(tam, "sans", 600)
        self.f_h = fpt(tam, "sans", 600)
        self.pad_x = 1.4 * MM
        self.pad_v = 0.55 * MM
        self.pad_vh = 0.8 * MM
        self.marca = tam * PT * 0.75 + 1.4 * MM
        asc, desc = self.f.getmetrics()
        self.lh = (asc + desc) * 1.08
        n = len(self.colunas)
        natural, minimo = [], []
        linhas_dados = [l for l in self.linhas if "nota" not in l]
        for j, col in enumerate(self.colunas):
            textos = [(self._cel(l["celulas"][j]), l.get("total")) for l in linhas_dados]
            larg_cel = [largura(t, self._fontes(e, tot)) + (self.marca if isinstance(e, dict) and e.get("marca") else 0)
                        for (t, e), tot in textos] or [0]
            palavras = [largura(p, self._fontes(e, tot)) for (t, e), tot in textos for p in t.split()] or [0]
            h_nat = largura(col["t"], self.f_h)
            h_pal = max([largura(p, self.f_h) for p in col["t"].split()] or [0])
            nat = max(max(larg_cel), h_nat) + 2 * self.pad_x + 2  # 2 px de folga contra arredondamento
            if col.get("quebra"):
                m = max(max(palavras), h_pal, 14 * MM) + 2 * self.pad_x
                if col.get("max_mm"):
                    nat = min(nat, max(col["max_mm"] * MM, m))
            else:
                m = max(max(larg_cel), h_pal) + 2 * self.pad_x + 2
            natural.append(nat)
            minimo.append(min(m, nat))
        total_nat = sum(natural)
        if total_nat <= self.largura_px:
            sobra = self.largura_px - total_nat if larg_total else 0
            self.larguras = [w + sobra * w / total_nat for w in natural]
            ok = True
        elif sum(minimo) <= self.largura_px:
            # encolhe só as colunas que quebram, na proporção do que podem ceder
            excesso = total_nat - self.largura_px
            cedivel = [natural[j] - minimo[j] for j in range(n)]
            soma = sum(cedivel) or 1
            self.larguras = [natural[j] - excesso * cedivel[j] / soma for j in range(n)]
            ok = True
        else:
            ok = False
            if forcar:
                fator = self.largura_px / sum(minimo)
                self.larguras = [m * fator for m in minimo]
                self.avisos.append("tabela larga demais: texto cortado com reticências")
        if not ok and not forcar:
            return False
        # quebra das células e alturas
        self.cab = []
        for j, col in enumerate(self.colunas):
            self.cab.append(quebrar(col["t"], self.f_h, self.larguras[j] - 2 * self.pad_x))
        self.alt_cab = max(len(c) for c in self.cab) * self.lh + 2 * self.pad_vh
        self.celulas, self.alturas = [], []
        self.f_nota = fpt(max(tam - 0.6, 6), "serif", 400, True)
        recuo = self.larguras[0] if self.larguras else 0
        for l in self.linhas:
            if "nota" in l:
                partes = quebrar(l["nota"], self.f_nota, sum(self.larguras) - recuo - self.pad_x)
                self.celulas.append(partes)
                asc_n, desc_n = self.f_nota.getmetrics()
                self.alturas.append(len(partes) * (asc_n + desc_n) * 1.1 + 1.2 * self.pad_v)
                continue
            linha_cel = []
            for j, col in enumerate(self.colunas):
                t, e = self._cel(l["celulas"][j])
                f = self._fontes(e, l.get("total"))
                util = self.larguras[j] - 2 * self.pad_x - (self.marca if isinstance(e, dict) and e.get("marca") else 0)
                if col.get("quebra"):
                    partes = quebrar(t, f, util)
                else:
                    corte, cortou = cortar(t, f, util)
                    if cortou:
                        self.avisos.append(f"célula cortada: {t[:40]}")
                    partes = [corte]
                linha_cel.append((partes, e, f))
            self.celulas.append(linha_cel)
            self.alturas.append(max(len(p) for p, _, _ in linha_cel) * self.lh + 2 * self.pad_v)
        return True

    def altura(self, idx=None):
        idx = range(len(self.linhas)) if idx is None else idx
        return self.alt_cab + sum(self.alturas[i] for i in idx) + 2

    def paginar(self, alt_primeira, alt_seguintes):
        """Índices das linhas de cada página para caber nas alturas dadas."""
        paginas, atual, usado = [], [], self.alt_cab
        limite = alt_primeira
        for i, a in enumerate(self.alturas):
            if "nota" in self.linhas[i]:
                atual.append(i)
                usado += a
                continue
            prox = self.alturas[i + 1] if i + 1 < len(self.linhas) and "nota" in self.linhas[i + 1] else 0
            if atual and usado + a + prox > limite:
                paginas.append(atual)
                atual, usado, limite = [], self.alt_cab, alt_seguintes
            atual.append(i)
            usado += a
        paginas.append(atual)
        return paginas

    def desenhar(self, slide, x, y, idx=None, onde="tabela"):
        d = slide.d
        idx = list(range(len(self.linhas))) if idx is None else list(idx)
        larg = sum(self.larguras)
        slide.fio(x, y, x + larg, INK, 1.4)
        asc, desc = self.f.getmetrics()

        def escrever(xc, yc, w, partes, al, f, cor, marca=False):
            if marca:
                lado = self.marca - 1.4 * MM
                y_q = yc + (self.lh - lado) / 2
                d.rectangle([xc + self.pad_x, y_q, xc + self.pad_x + lado, y_q + lado], fill=cor)
                xc += self.marca
                w -= self.marca
            for k, p in enumerate(partes):
                base = yc + k * self.lh + (self.lh - asc - desc) / 2 + asc
                if al == "r":
                    d.text((xc + w - self.pad_x, base), p, font=f, fill=cor, anchor="rs")
                elif al == "c":
                    d.text((xc + w / 2, base), p, font=f, fill=cor, anchor="ms")
                else:
                    d.text((xc + self.pad_x, base), p, font=f, fill=cor, anchor="ls")

        xc = x
        for j, col in enumerate(self.colunas):
            escrever(xc, y + self.pad_vh, self.larguras[j], self.cab[j], col.get("al", "l"), self.f_h, MUTED)
            xc += self.larguras[j]
        yy = y + self.alt_cab
        slide.fio(x, yy, x + larg, (0x33, 0x41, 0x55), 0.8)
        for n, i in enumerate(idx):
            l = self.linhas[i]
            if "nota" in l:
                asc_n, desc_n = self.f_nota.getmetrics()
                lh_n = (asc_n + desc_n) * 1.1
                for k, p in enumerate(self.celulas[i]):
                    d.text((x + self.larguras[0] + self.pad_x, yy + k * lh_n + asc_n), p, font=self.f_nota,
                           fill=l.get("cor", MUTED), anchor="ls")
                yy += self.alturas[i]
                if n < len(idx) - 1 and not self.linhas[idx[n + 1]].get("total"):
                    slide.fio(x, yy, x + larg, FIO_FINO, 0.5)
                continue
            if l.get("total"):
                slide.fio(x, yy, x + larg, INK, 0.8)
            xc = x
            for j, col in enumerate(self.colunas):
                partes, estilo, f = self.celulas[i][j]
                if isinstance(estilo, dict):
                    cor, marca = estilo.get("cor", INK), estilo.get("marca", False)
                else:
                    cor = {"neg": VINHO, "muted": MUTED, "teal": TEAL, "teal_m": TEAL_M, "azul": AZUL, "ambar": AMBAR}.get(estilo, INK)
                    marca = False
                escrever(xc, yy + self.pad_v, self.larguras[j], partes, col.get("al", "l"), f, cor, marca)
                xc += self.larguras[j]
            yy += self.alturas[i]
            proxima = self.linhas[idx[n + 1]] if n < len(idx) - 1 else None
            if proxima is not None and not proxima.get("total") and "nota" not in proxima:
                slide.fio(x, yy, x + larg, FIO_FINO, 0.5)
        slide.fio(x, yy, x + larg, INK, 1.4)
        yy += 2
        slide.avisos.extend(self.avisos)
        slide.conferir(yy, onde)
        return yy


# ---------------------------------------------------------------------- gráficos simples
def barras(slide, x, y, largura_px, itens, tam_pt=9.4, alt_barra_mm=3.6, gap_mm=2.2, formato=None,
           titulo=None, larg_rotulo_px=None):
    """Barras horizontais no estilo editorial: rótulo à esquerda, valor na ponta,
    sem moldura nem grade. itens: [(rotulo, valor, cor)]. Devolve o y final."""
    d = slide.d
    formato = formato or (lambda v: f"{v:,.0f}".replace(",", "."))
    if titulo:
        slide.texto(x, y, titulo, 9.4, "sans", 600, INK)
        y += 9.4 * PT * 1.7
    f = fpt(tam_pt, "sans")
    fv = fpt(tam_pt, "sans", 600)
    asc, desc = f.getmetrics()
    larg_rot = larg_rotulo_px or (max([largura(r, f) for r, _, _ in itens] or [0]) + 3 * MM)
    larg_val = max([largura(formato(v), fv) for _, v, _ in itens] or [0]) + 2 * MM
    area = max(largura_px - larg_rot - larg_val, 10 * MM)
    vmax = max([v for _, v, _ in itens] or [1]) or 1
    hb = alt_barra_mm * MM
    for rot, v, cor in itens:
        yc = y + hb / 2
        rot_txt, _ = cortar(rot, f, larg_rot - 3 * MM)
        d.text((x + larg_rot - 3 * MM, yc + (asc - desc) / 2), rot_txt, font=f, fill=INK, anchor="rs")
        wbar = area * v / vmax
        if wbar > 0:
            d.rectangle([x + larg_rot, y, x + larg_rot + max(wbar, 2), y + hb], fill=cor)
        d.text((x + larg_rot + wbar + 1.5 * MM, yc + (asc - desc) / 2), formato(v), font=fv, fill=INK, anchor="ls")
        y += hb + gap_mm * MM
    slide.conferir(y, "gráfico")
    return y


def barra_partes(slide, x, y, largura_px, partes, alt_mm=5.5, tam_pt=9.4, formato=None, tam_num=None, gap_mm=12,
                 rotulos_em_coluna=False):
    """Uma barra 100% dividida em partes, com o número e o rótulo de cada parte
    embaixo. partes: [(rotulo, valor, cor)]. `formato` formata o número;
    `rotulos_em_coluna` empilha os rótulos (colunas estreitas)."""
    d = slide.d
    total = sum(v for _, v, _ in partes) or 1
    xx = x
    h = alt_mm * MM
    f = fpt(tam_pt, "sans")
    fb = fpt(tam_num or tam_pt + 3, "sans", 700)
    asc, desc = f.getmetrics()
    formato = formato or (lambda v: f"{v:,.0f}".replace(",", "."))
    posicoes = []
    for rot, v, cor in partes:
        w = largura_px * v / total
        if w > 0:
            d.rectangle([xx, y, xx + w, y + h], fill=cor)
        posicoes.append((xx, w, rot, v, cor))
        xx += w
    yy = y + h + 2 * MM
    xt = x
    a_b = fb.getmetrics()[0]
    passo = a_b + 1.4 * MM + asc + desc + 2.4 * MM
    for i, (x0, w, rot, v, cor) in enumerate(posicoes):
        pct = 100 * v / total
        num = formato(v)
        rot_txt = f"{rot} ({pct:.0f}%)".replace(".", ",")
        if rotulos_em_coluna:
            xt, yb = x, yy + i * passo
            d.rectangle([xt, yb + 0.6 * MM, xt + 2.4 * MM, yb + a_b], fill=cor)
            xt += 4 * MM
        else:
            yb = yy
        d.text((xt, yb + a_b), num, font=fb, fill=cor, anchor="ls")
        d.text((xt, yb + a_b + 1.4 * MM + asc), rot_txt, font=f, fill=MUTED, anchor="ls")
        if not rotulos_em_coluna:
            xt += max(largura(num, fb), largura(rot_txt, f)) + gap_mm * MM
    n_lin = len(posicoes) if rotulos_em_coluna else 1
    yf = yy + n_lin * passo - 1.4 * MM
    slide.conferir(yf, "gráfico")
    return yf


def barras_empilhadas(slide, x, y, largura_px, itens, tam_pt=9.4, alt_barra_mm=3.6, gap_mm=2.2, larg_rotulo_px=None):
    """Barras horizontais empilhadas. itens: [(rotulo, [(valor, cor), ...])]; o
    total vai na ponta. Devolve o y final."""
    d = slide.d
    f = fpt(tam_pt, "sans")
    fv = fpt(tam_pt, "sans", 600)
    asc, desc = f.getmetrics()
    totais = [sum(v for v, _ in partes) for _, partes in itens]
    larg_rot = larg_rotulo_px or (max([largura(r, f) for r, _ in itens] or [0]) + 3 * MM)
    larg_val = max([largura(f"{t:,.0f}", fv) for t in totais] or [0]) + 2 * MM
    area = max(largura_px - larg_rot - larg_val, 10 * MM)
    vmax = max(totais or [1]) or 1
    hb = alt_barra_mm * MM
    for (rot, partes), tot in zip(itens, totais):
        yc = y + hb / 2
        d.text((x + larg_rot - 3 * MM, yc + (asc - desc) / 2), cortar(rot, f, larg_rot - 3 * MM)[0], font=f, fill=INK,
               anchor="rs")
        xx = x + larg_rot
        for v, cor in partes:
            w = area * v / vmax
            if w > 0:
                d.rectangle([xx, y, xx + w, y + hb], fill=cor)
            xx += w
        d.text((xx + 1.5 * MM, yc + (asc - desc) / 2), f"{tot:,.0f}".replace(",", "."), font=fv, fill=INK, anchor="ls")
        y += hb + gap_mm * MM
    slide.conferir(y, "gráfico")
    return y


def grafico_fluxo(slide, x, y, largura_px, altura_px, meses, saida, volta, acumulado, cor_saida=INK, cor_volta=TEAL,
                  cor_acum=VINHO, rot_acum="em aberto (acumulado)", tam_pt=8.6):
    """Colunas por mês (saiu × voltou) e a linha do que segue em aberto, subindo,
    no eixo da direita. Sem moldura; grade horizontal leve."""
    d = slide.d
    f = fpt(tam_pt, "sans")
    fb = fpt(tam_pt, "sans", 600)
    asc, desc = f.getmetrics()
    margem_esq, margem_dir = 10 * MM, 14 * MM
    base_y = y + altura_px - (asc + desc) * 1.6
    topo_y = y + 4 * MM
    x0, x1 = x + margem_esq, x + largura_px - margem_dir
    n = max(len(meses), 1)
    passo = (x1 - x0) / n
    vmax = max(list(saida) + list(volta) + [1])
    amax = max(list(acumulado) + [1])

    def esc(v, m):
        return base_y - (base_y - topo_y) * v / m

    for k in range(0, 5):
        yy = base_y - (base_y - topo_y) * k / 4
        d.line([(x0, yy), (x1, yy)], fill=GRID if k else INK, width=max(1, round(0.12 * MM)))
        d.text((x0 - 1.5 * MM, yy + (asc - desc) / 2), f"{vmax * k / 4:,.0f}".replace(",", "."), font=f, fill=MUTED, anchor="rs")
        d.text((x1 + 1.5 * MM, yy + (asc - desc) / 2), f"{amax * k / 4:,.0f}".replace(",", "."), font=f, fill=cor_acum, anchor="ls")
    lb = passo * 0.34
    pontos = []
    for i, mes in enumerate(meses):
        cx = x0 + passo * (i + 0.5)
        if saida[i]:
            d.rectangle([cx - lb - 0.3 * MM, esc(saida[i], vmax), cx - 0.3 * MM, base_y], fill=cor_saida)
        if volta[i]:
            d.rectangle([cx + 0.3 * MM, esc(volta[i], vmax), cx + lb + 0.3 * MM, base_y], fill=cor_volta)
        passo_rot = max(1, -(-n // 10))
        if i % passo_rot == 0 or i == n - 1:
            d.text((cx, base_y + asc + 1 * MM), mes, font=f, fill=MUTED, anchor="ms")
        pontos.append((cx, esc(acumulado[i], amax)))
    if len(pontos) > 1:
        d.line(pontos, fill=cor_acum, width=max(2, round(0.55 * MM)), joint="curve")
    r = 0.9 * MM
    for px_, py_ in pontos:
        d.ellipse([px_ - r, py_ - r, px_ + r, py_ + r], fill=cor_acum)
    if pontos:
        ult = f"{acumulado[-1]:,.0f}".replace(",", ".")
        d.text((pontos[-1][0], pontos[-1][1] - 2.2 * MM), ult, font=fpt(tam_pt + 4, "sans", 700), fill=cor_acum, anchor="rs")
    slide.conferir(y + altura_px, "gráfico")
    return y + altura_px


# ---------------------------------------------------------------------- montagem dos arquivos
def png_bytes(img, paleta=False):
    """PNG em memória. `paleta=True` (saída final) reduz a 256 cores sem
    pontilhado: o slide só tem grafite, vinho, verde-petróleo e cinzas, e o
    arquivo cai para menos da metade sem diferença visível no texto."""
    buf = BytesIO()
    if paleta:
        img.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(
            buf, format="PNG", optimize=True)
    else:
        img.save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


def salvar_pptx(pngs, caminho):
    """Uma imagem por lâmina, 16:9, ocupando o slide inteiro (pngs: bytes)."""
    from pptx import Presentation
    from pptx.util import Emu
    prs = Presentation()
    prs.slide_width = Emu(12192000)
    prs.slide_height = Emu(6858000)
    for dado in pngs:
        s = prs.slides.add_slide(prs.slide_layouts[6])
        s.shapes.add_picture(BytesIO(dado), 0, 0, width=prs.slide_width, height=prs.slide_height)
    prs.save(str(caminho))
    return caminho


def salvar_pdf(pngs, caminho):
    """PDF 16:9 com as mesmas imagens (PNG sem perda), via fpdf2."""
    from fpdf import FPDF
    pdf = FPDF(orientation="L", unit="mm", format=(ALT_MM, LARG_MM))
    pdf.set_auto_page_break(False)
    pdf.set_margins(0, 0, 0)
    for dado in pngs:
        pdf.add_page()
        pdf.image(BytesIO(dado), x=0, y=0, w=LARG_MM, h=ALT_MM)
    pdf.output(str(caminho))
    return caminho
