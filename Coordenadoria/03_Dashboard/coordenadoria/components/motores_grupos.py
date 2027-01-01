"""Desenho dos motores "nos aviões" e "em oficina ou recolhidos" (tela Motores).
Mesma letra e mesmas cores do painel da frota. Todo texto de planilha é escapado."""

from html import escape

import streamlit as st

from coordenadoria.data.motores_grupos import CONDICOES

HORAS_CHEIA = 1500  # intervalo de HSI: barra cheia

CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=B612:wght@400;700&display=swap');
.mt { --verde: #55c98b; --ambar: #f5ae3f; --vermelho: #f4716a; --ardosia: #9db0bc; --suave: #a9bac5; --linha: #2b3944;
  font-family: "B612", "Segoe UI", system-ui, sans-serif; font-size: 15px; line-height: 1.45; color: #f1f5f7; }
.mt h3 { font-family: inherit; font-size: 22px; line-height: 1.25; font-weight: 700; margin: 0; padding: 0; } .mt p { margin: 0; }
.mt .suave, .mt small { color: var(--suave); } .mt small { font-size: 13.5px; }
.mt .tom { color: var(--cor); } .mt .verde { --cor: var(--verde); } .mt .ambar { --cor: var(--ambar); } .mt .vermelho { --cor: var(--vermelho); } .mt .ardosia { --cor: var(--ardosia); }
.mt-numeros { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin-bottom: 18px; }
.mt-numeros > div { display: flex; align-items: center; gap: 12px; border-radius: 8px; padding: 10px 14px; font-size: 14px; line-height: 1.3; background: color-mix(in srgb, var(--cor) 15%, #10151b); }
.mt-numeros b { font-size: 30px; line-height: 1; color: var(--cor); }
.mt-bloco { background: #141c24; border-radius: 10px; padding: 16px 20px; margin-bottom: 18px; }
.mt-linha { display: grid; grid-template-columns: 62px 120px 132px minmax(190px, 1.3fr) 128px minmax(150px, 1fr); gap: 4px 16px; align-items: center; border-top: 1px solid var(--linha); padding: 9px 0; }
.mt-linha:first-of-type { margin-top: 12px; }
.mt-mat { font-size: 20px; font-weight: 700; } .mt-horas b { font-size: 17px; color: var(--cor); }
.mt-barra { display: block; height: 7px; border-radius: 4px; background: #ffffff1a; margin-top: 4px; overflow: hidden; } .mt-barra i { display: block; height: 100%; border-radius: 4px; background: var(--cor); }
.mt details { grid-column: 4 / -1; font-size: 14px; } .mt summary { cursor: pointer; color: var(--suave); } .mt details p { white-space: pre-line; margin-top: 4px; max-width: 100ch; }
.mt-nota { grid-column: 4 / -1; font-size: 14px; color: var(--suave); }
.mt-grupos { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 20px 30px; align-items: start; margin-top: 14px; }
.mt-grupo { border-top: 3px solid var(--cor); padding-top: 8px; min-width: 0; } .mt-grupo > p:first-child b { font-size: 20px; color: var(--cor); }
.mt-fora { border-top: 1px solid var(--linha); padding: 8px 0; margin-top: 6px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0 12px; } .mt-fora > small { grid-column: 1 / -1; }
.mt-sem { display: flex; flex-wrap: wrap; gap: 10px 26px; margin-top: 10px; } .mt-sem b { font-size: 18px; }
@media (max-width: 800px) { .mt-bloco { padding: 14px; } .mt-linha { grid-template-columns: 62px minmax(0, 1fr); } .mt-linha > span:nth-child(n+3), .mt details, .mt-nota { grid-column: 1 / -1; } .mt-grupos { grid-template-columns: minmax(0, 1fr); } }
</style>"""


def _n(v):
    return f"{v:,.0f}".replace(",", ".")


def _plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def _tso(m):
    if m["tso"] is None:
        return ""
    return f"{_n(m['tso'])} h voadas" + (f"<br><small>{m['pct']:.0f}% do TBO</small>" if m["pct"] is not None else "")


def _no_aviao(m):
    novo = m["trocado"]
    if m["saldo"] is None:
        horas = "<b>motor novo</b><br><small>horas ainda não lançadas</small>" if novo else "<small>sem horas na planilha</small>"
    else:
        largura = max(min(m["saldo"] / HORAS_CHEIA * 100, 100), 1)
        horas = f'<b>{_n(m["saldo"])} h</b> <small>disponíveis</small><span class="mt-barra"><i style="width:{largura:.1f}%"></i></span>'
    nota = ""
    if novo:
        nota = (f'<p class="mt-nota">{escape(novo["texto"])} A planilha ainda traz o {escape(novo["antigo"])}. '
                f'Fonte: {escape(novo["fonte"])}.</p>')
    elif m["comentario"]:
        nota = f"<details><summary>Comentário da planilha</summary><p>{escape(m['comentario'])}</p></details>"
    onde = escape(m["unidade"]) + (f"<br><small>{escape(m['cidade'])}</small>" if m["cidade"] else "")
    return (f'<div class="mt-linha {"ambar" if m["atencao"] else "verde"}"><span class="mt-mat">{escape(m["mat"])}</span><span>{onde}</span>'
            f'<span>{escape(m["sn"])}</span><span class="mt-horas">{horas}</span><span class="{"tom" if m["atencao"] else ""}">{escape(m["evento"])}</span>'
            f'<span class="mt-tso">{_tso(m)}</span>{nota}</div>')


def _fora(m):
    partes = [f"ligado ao {m['mat']}" if m["mat"] else "", f"em {m['om']}" if m["om"] else ""]
    papel = " ".join(x for x in (f"Documento {m['documento']}" if m["documento"] else "", f"de {m['desde']}, há {_plural(m['dias'], 'dia', 'dias')}" if m["desde"] else "") if x)
    return (f'<div class="mt-fora"><span><b>{escape(m["sn"])}</b> <small>{escape(", ".join(x for x in partes if x))}</small></span>'
            f'<span style="text-align:right">{_tso(m)}</span>' + "".join(f"<small>{escape(x)}</small>" for x in (papel, m["nota"]) if x) + "</div>")


def desenhar(grupos, data_planilha):
    avioes, fora = grupos["avioes"], grupos["fora"]
    parados = [m for m in grupos["sem_motor"] if not m["longa"]]
    longos = [m for m in grupos["sem_motor"] if m["longa"]]
    atencao = sum(m["atencao"] for m in avioes)
    numeros = [("verde", len(avioes), "motores nos aviões"), ("ambar", atencao, "deles em atenção"),
               ("vermelho", len(parados), "aviões em linha sem motor"), ("ardosia", len(fora), "motores em oficina ou recolhidos")]
    html = ['<div class="mt"><div class="mt-numeros">' + "".join(f'<div class="{c}"><b>{n}</b><span>{t}</span></div>' for c, n, t in numeros) + "</div>"]
    html.append('<section class="mt-bloco"><h3>Nos aviões</h3><p class="suave">Do que tem menos horas para o que tem mais. Em amarelo, os em atenção: '
                "até 100 h, ou TBO/HSI previsto para os próximos 90 dias ou já passado."
                + (f" Horas da planilha de {escape(data_planilha)}." if data_planilha else "") + "</p>" + "".join(map(_no_aviao, avioes)) + "</section>")
    if grupos["sem_motor"]:
        itens = "".join(f'<span class="vermelho"><b class="tom">{escape(m["mat"])}</b> {escape(m["unidade"])}<br><small>{escape(m["motivo"])}</small></span>' for m in parados)
        html.append(f'<section class="mt-bloco"><h3>Aviões sem motor</h3><div class="mt-sem">{itens}</div>'
                    + (f'<p class="suave" style="margin-top:12px">Em montagem ou parada longa: {escape(", ".join(m["mat"] for m in longos))}.</p>' if longos else "") + "</section>")
    blocos = []
    for condicao in dict.fromkeys(m["condicao"] for m in fora):
        lista = [m for m in fora if m["condicao"] == condicao]
        blocos.append(f'<div class="mt-grupo {"ambar" if condicao == "FORA" else "ardosia"}"><p><b>{len(lista)}</b> {escape(CONDICOES.get(condicao, condicao or "Sem condição"))}</p>'
                      + "".join(map(_fora, lista)) + "</div>")
    html.append(f'<section class="mt-bloco"><h3>Em oficina ou recolhidos</h3><p class="suave">Não estão voando. Dentro de cada grupo, o mais antigo primeiro.</p><div class="mt-grupos">{"".join(blocos)}</div></section></div>')
    st.markdown(CSS, unsafe_allow_html=True)
    st.html("".join(html))
