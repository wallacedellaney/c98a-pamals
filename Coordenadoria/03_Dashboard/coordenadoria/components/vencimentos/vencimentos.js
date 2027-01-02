// [situação, cor, nome na coluna, nome no quadro]
const TIPOS = [["Vencido", "vermelho", ["vencido", "vencidos"], "vencidos"], ["Próximo", "ambar", ["vence logo", "vencem logo"], "vencem em até 100 horas, 50 pousos ou 3 meses"], ["Conferir data", "lilas", ["a conferir", "a conferir"], "para conferir na base ou no TMOT"]];
const do_ = (a, tipo) => a.itens.filter((i) => i.situacao === tipo);
const turma = (a) => do_(a, "Vencido").length ? 0 : do_(a, "Próximo").length ? 1 : a.itens.length ? 2 : a.total ? 3 : 4;
const TURMAS = [["vermelho", "com item vencido"], ["ambar", "com item a vencer"], ["lilas", "só com item a conferir"], ["verde", "em dia"], ["ardosia", "sem lista nenhuma"]];

// O que só vence logo fica numa linha; PN e série aparecem ao parar o mouse e na lista completa.
const codigos = (i) => [i.inspecao, i.pn && `PN ${i.pn}`, i.sn && `SN ${i.sn}`].filter(Boolean).join(", ");
const peca = (i) => `<li title="${esc(codigos(i))}"><b>${esc(i.nome)}</b> <span class="prazo">${i.fontes.map((f) => `${esc(f.prazo)} <span class="suave">(${esc(f.fonte)})</span>`).join(", ")}</span>${i.situacao === "Próximo" ? "" : `<small>${esc(codigos(i))}</small>`}${i.motivo ? `<small class="motivo">${esc(i.motivo)}</small>` : ""}</li>`;

function coluna(a, [tipo, c, nome], k, sozinha) {
  const todos = do_(a, tipo), motor = todos.filter((i) => i.motor), resto = todos.filter((i) => !i.motor), cabem = sozinha || resto.length === 4 ? 99 : 3;
  if (!todos.length) return "";
  return `<div class="${c}"${sozinha ? "" : ` style="--col:${k + 1}"`}><h4><b class="tom">${todos.length}</b> ${nome[+(todos.length > 1)]}</h4>${resto.length ? `<ul>${resto.slice(0, cabem).map(peca).join("")}</ul>` : ""}${resto.length > cabem ? `<details><summary>mais ${resto.length - cabem}</summary><ul>${resto.slice(cabem).map(peca).join("")}</ul></details>` : ""}${motor.length ? `<details ${resto.length || motor.length > 2 ? "" : "open"}><summary>${plural(motor.length, "item", "itens")} de motor e hélice</summary><ul>${motor.map(peca).join("")}</ul></details>` : ""}</div>`;
}

const origem = (a) => [a.donos.length ? `Lista ${a.outraBase ? "de outra base, " : "da base, "}${a.donos.join(" e ")}` : "Nenhuma base lista este avião", a.tmot ? `${plural(a.tmot, "item", "itens")} no TMOT` : "nada no TMOT"].join("; ") + ".";

const linha = (a, tipos) => `<div class="linha vc ${cor(a)}"><div><button class="quem-e" data-ficha="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${AVIAO}<span class="mat">${esc(a.mat)}</span><span class="situacao"><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b> <span class="suave">${esc(a.sit)}</span><small>${esc(quando(a))}</small></span></button><p class="origem">${esc(origem(a))}</p></div>
  <div class="colunas-vc ${tipos.length === 1 ? "uma" : ""}">${tipos.map((t, k) => coluna(a, t, k, tipos.length === 1)).join("") || '<p class="suave">Nada vencido nem a vencer.</p>'}</div></div>`;

export default function (component) {
  const { data: p, parentElement, setTriggerValue } = component;
  carregarLetra();
  const raiz = parentElement.querySelector("#painel"), e = (raiz._estado ??= { tipo: null }), avioes = p.bases.flatMap((b) => b.avioes), linhaDe = avioes.filter((a) => !a.longa);
  const soma = (t) => linhaDe.flatMap((a) => do_(a, t));

  function desenhar(foco) {
    const tipos = e.tipo === null ? TIPOS : [TIPOS[e.tipo]], mostra = (a) => e.tipo === null || do_(a, TIPOS[e.tipo][0]).length;
    const n = linhaDe.filter((a) => do_(a, "Vencido").length).length;
    raiz.innerHTML = `<header class="patio"><div class="manchete"><h2 class="grande ${n ? "ha" : ""}">${n} <span>de ${linhaDe.length}</span></h2><p>aviões têm algum item vencido</p><p class="suave">sem contar montagem e parada longa</p></div>
      <div class="fila">${TURMAS.map(([c, nome], k) => { const l = linhaDe.filter((a) => turma(a) === k).sort((a, b) => a.mat.localeCompare(b.mat)); return l.length ? `<div class="grupo ${c}"><div>${l.map((a) => `<button class="aviao" data-ver="${esc(a.mat)}" title="Ver os itens do FAB ${esc(a.mat)}">${AVIAO}${esc(a.mat)}</button>`).join("")}</div><p><b>${l.length}</b> ${nome}</p></div>` : ""; }).join("")}</div></header>
      <div class="alertas">${TIPOS.map(([t, c, , nome], k) => { const l = soma(t), m = l.filter((i) => i.motor).length; return `<button class="alerta ${c}" data-tipo="${k}" aria-pressed="${e.tipo === k}"><b>${l.length}</b><span>${nome}${m ? `<small>${m} de motor e hélice</small>` : ""}</span></button>`; }).join("")}</div>
      ${p.bases.map((b) => { const l = b.avioes.filter(mostra), curtas = l.filter((a) => !a.longa), longas = l.filter((a) => a.longa && a.itens.length); return curtas.length || longas.length ? `<section class="base"><div class="base-topo"><h3>${esc(b.unidade)}</h3><span class="cidade">${esc([b.cidade, b.sigla !== b.unidade ? b.sigla : ""].filter(Boolean).join(", "))}</span></div>${curtas.map((a) => linha(a, tipos)).join("")}
        ${longas.length ? `<details class="longas"><summary>Em montagem ou parada longa: ${longas.map((a) => esc(a.mat)).join(", ")}</summary>${longas.map((a) => linha(a, tipos)).join("")}</details>` : ""}</section>` : ""; }).join("")}
      <p class="fontes">O prazo por data continua correndo depois do arquivo; o de horas e pousos vale como a fonte mandou. "TMOT" é a planilha de vencimentos do TMOT.</p>`;
    if (foco) raiz.querySelector(foco)?.focus({ preventScroll: true });
  }

  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-ficha],[data-ver],[data-tipo]");
    if (!alvo) return;
    const d = alvo.dataset;
    if (d.ficha) return setTriggerValue("ficha", d.ficha);
    if (d.ver) {
      if (e.tipo !== null) { e.tipo = null; desenhar(); }
      const el = raiz.querySelector(`[data-ficha="${CSS.escape(d.ver)}"]`);
      return el && (el.scrollIntoView({ block: "start" }), el.focus({ preventScroll: true }));
    }
    e.tipo = e.tipo === +d.tipo ? null : +d.tipo;
    desenhar(`[data-tipo="${d.tipo}"]`);
  };
  desenhar();
}
