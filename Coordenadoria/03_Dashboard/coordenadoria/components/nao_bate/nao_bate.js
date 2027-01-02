const ACOMPANHAR = "Só acompanhar";
const de = (i, quem) => !quem || (i.quem.length ? i.quem.includes(quem) : quem === ACOMPANHAR);
const pior = (a) => a.naoFecha ? "vermelho" : a.itens.length ? "ambar" : "verde";
const TURMAS = [["vermelho", "não fecham"], ["ambar", "com algo a acertar ou acompanhar"], ["verde", "batendo em tudo"]];

const diferenca = (i) => `<li class="${i.grave ? "vermelho" : i.quem.length ? "ambar" : "ardosia"}"><b class="tom">${esc(i.titulo)}</b><p>${esc(i.fato)}</p>
  ${i.lista.length ? `<details><summary>Ver ${i.lista.length > 1 ? "as peças" : "a peça"}</summary><ul>${i.lista.map((x) => `<li>${esc(x.item)} <span class="suave">${esc(x.numero)}, baixa em ${esc(x.quando)}, falta ${esc(x.onde)}</span></li>`).join("")}</ul></details>` : ""}
  <p class="acerta">${i.quem.length ? `<b>${esc(i.quem.join(" e "))}:</b> ` : ""}${esc(i.acao)}</p></li>`;

const linha = (a, quem) => `<div class="linha nb ${cor(a)}"><button class="quem-e" data-ficha="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${AVIAO}<span class="mat">${esc(a.mat)}</span><span class="situacao"><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b> <span class="suave">${esc(a.sit)}</span><small>${esc(quando(a))}</small></span></button>
  <ol>${a.itens.filter((i) => de(i, quem)).map(diferenca).join("")}</ol></div>`;

function topo(p, avioes) {
  const n = avioes.filter((a) => a.naoFecha).length;
  return `<header class="patio"><div class="manchete"><h2 class="grande ${n ? "ha" : ""}">${n}</h2><p>${n === 1 ? "avião com informação que não fecha" : "aviões com informação que não fecha"}</p><p class="suave">diária de ${esc(p.diaria)}</p></div>
    <div class="fila">${TURMAS.map(([c, nome]) => { const l = avioes.filter((a) => !a.longa && pior(a) === c).sort((a, b) => a.mat.localeCompare(b.mat)); return l.length ? `<div class="grupo ${c}"><div>${l.map((a) =>
      `<button class="aviao" data-ver="${esc(a.mat)}" title="${esc(a.itens.map((i) => i.titulo).join(", ") || "Nada diferente")}">${AVIAO}${esc(a.mat)}</button>`).join("")}</div><p><b>${l.length}</b> ${nome}</p></div>` : ""; }).join("")}</div></header>`;
}

export default function (component) {
  const { data: p, parentElement, setTriggerValue } = component;
  carregarLetra();
  const raiz = parentElement.querySelector("#painel"), e = (raiz._estado ??= { quem: "" }), avioes = p.bases.flatMap((b) => b.avioes);
  if (e.quem && !p.quem.some(([q]) => q === e.quem)) e.quem = "";

  function desenhar(foco) {
    const bases = p.bases.map((b) => ({ ...b, avioes: b.avioes.filter((a) => a.itens.some((i) => de(i, e.quem))) })).filter((b) => b.avioes.length), gerais = p.gerais.filter((i) => de(i, e.quem));
    raiz.innerHTML = `${topo(p, avioes)}<div class="filtro" role="group" aria-label="Quem acerta"><span>Quem acerta:</span><button data-quem="" aria-pressed="${!e.quem}">Todos</button>${p.quem.map(([q, n]) => `<button data-quem="${esc(q)}" aria-pressed="${e.quem === q}">${esc(q)} <b>${n}</b></button>`).join("")}</div>
      ${gerais.length ? `<section class="base"><div class="base-topo"><h3>Na própria diária</h3></div><div class="linha nb geral"><ol>${gerais.map(diferenca).join("")}</ol></div></section>` : ""}
      ${bases.map((b) => `<section class="base"><div class="base-topo"><h3>${esc(b.unidade)}</h3><span class="cidade">${esc([b.cidade, b.sigla !== b.unidade ? b.sigla : ""].filter(Boolean).join(", "))}</span></div>${b.avioes.map((a) => linha(a, e.quem)).join("")}</section>`).join("") || (gerais.length ? "" : '<p class="tudo-certo">Tudo bate: diária, emergências e RAC dizem a mesma coisa.</p>')}`;
    if (foco) raiz.querySelector(foco)?.focus({ preventScroll: true });
  }

  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-ficha],[data-ver],[data-quem]");
    if (!alvo) return;
    const d = alvo.dataset;
    if (d.ficha) return setTriggerValue("ficha", d.ficha);
    if (d.ver) {  // no pátio: desce até a linha do avião; sem diferença nenhuma, abre a ficha
      if (e.quem) { e.quem = ""; desenhar(); }
      const el = raiz.querySelector(`[data-ficha="${CSS.escape(d.ver)}"]`);
      return el ? (el.scrollIntoView({ block: "center" }), el.focus({ preventScroll: true })) : setTriggerValue("ficha", d.ver);
    }
    e.quem = d.quem;
    desenhar(`[data-quem="${CSS.escape(d.quem)}"]`);
  };
  desenhar();
}
