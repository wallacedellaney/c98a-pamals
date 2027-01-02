const perto = (v) => v.dias < 0 ? "vermelho" : v.dias <= 180 ? "ambar" : "verde";
const meses = (d) => Math.round(Math.abs(d) / 30.44);
const tempo = (d) => d === 0 ? "vence hoje" : d < 0 ? `passou há ${plural(-d, "dia", "dias")}` : d <= 60 ? `faltam ${plural(d, "dia", "dias")}` : `faltam ${meses(d)} meses`;
const aviaoDe = (a) => `<button class="quem-e" data-ficha="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${AVIAO}<span class="mat">${esc(a.mat)}</span><span class="situacao"><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b> <span class="suave">${esc(a.sit)}</span><small>${esc([a.unidade, quando(a)].filter(Boolean).join(", "))}</small></span></button>`;
const prioridade = (x) => x.prioridade ? `<span class="suave">prioridade ${esc(x.prioridade)} na planilha de hélices</span>` : "";

function prazo(v) {
  const texto = v.extensao ? `Venceu em ${esc(v.venc)}. Com ${plural(v.extensao, "mês", "meses")} de extensão, o limite ${v.dias < 0 ? "foi" : "é"} ${esc(v.limite)}.`
    : v.dias < 0 ? `Venceu em ${esc(v.venc)}, sem extensão na planilha de hélices.` : `Vence em ${esc(v.venc)}.`;
  return `<div class="linha hl ${cor(v)}">${aviaoDe(v)}<div class="${perto(v)}"><b class="tom grande-hl">${tempo(v.dias)}</b><p>${texto}</p><p class="suave">${esc([`hélice ${v.sn}`, `PN ${v.pn}`, v.inspecao === "TBO" ? "TBO" : "revisão geral"].join(", "))}</p>${v.prorroga ? `<p>Cabe prorrogação até ${esc(v.prorroga)} <span class="suave">(${esc(v.notaDe)})</span>.${v.dias < 0 ? " Não achei registro de que foi concedida." : ""}</p>` : ""}${prioridade(v)}</div></div>`;
}

const trocada = (v) => `<div class="linha hl ${cor(v)}">${aviaoDe(v)}<div class="ciano"><b class="tom grande-hl">hélice trocada</b><p>${esc(v.trocada)} <span class="suave">(${esc(v.notaDe)})</span></p><p>O TMOT ainda traz a ${esc(v.sn)}, com vencimento em ${esc(v.venc)}; falta lançar a nova para saber o prazo.</p></div></div>`;

const espera = (a) => `<div class="linha hl ${cor(a)}">${aviaoDe(a)}<div class="lilas">${a.itens.map((i) => peca(i) + (i.aviso ? `<p>${esc(i.aviso)}</p>` : "")).join("")}${a.observacao ? `<p>${esc(a.observacao.toLowerCase().replace(/^anv/, "Avião"))}</p>` : ""}${prioridade(a)}</div></div>`;

function demanda(p) {
  if (!p.demanda.length) return "";
  const soma = (c) => p.demanda.reduce((s, d) => s + d[c], 0), linha = (nome, pr, at, obs = "") => `<tr><th scope="row">${esc(nome)}${obs ? `<small>${esc(obs)}</small>` : ""}</th><td>${pr}</td><td>${at}</td><td><b class="${pr - at > 0 ? "ambar" : "verde"} tom">${Math.max(pr - at, 0)}</b></td></tr>`;
  return `<section class="bloco"><h3>Demanda do ano</h3><p class="suave">contas da planilha de hélices, alterada em ${esc(p.alterada)}</p><table><thead><tr><th></th><th>previstas</th><th>atendidas</th><th>faltam</th></tr></thead>
    <tbody>${p.demanda.map((d) => linha(d.nome, d.previstas, d.atendidas, d.obs)).join("")}${linha("Total", soma("previstas"), soma("atendidas"))}</tbody></table></section>`;
}

export default function (component) {
  const { data: p, parentElement, setTriggerValue } = component;
  carregarLetra();
  const raiz = parentElement.querySelector("#painel"), passou = p.vencem.filter((v) => v.dias < 0), voando = passou.filter((v) => v.voando), emLinha = p.esperam.filter((a) => !a.longa), montagem = p.esperam.filter((a) => a.longa);
  const grupo = (c, nome, l, abre = false) => l.length ? `<div class="grupo ${c}"><div>${[...l].sort((a, b) => a.mat.localeCompare(b.mat)).map((a) => `<button class="aviao" ${abre ? "data-ficha" : "data-ver"}="${esc(a.mat)}" title="${abre ? "Abrir a ficha" : "Ver a hélice"} do FAB ${esc(a.mat)}">${AVIAO}${esc(a.mat)}</button>`).join("")}</div><p><b>${l.length}</b> ${nome}</p></div>` : "";
  raiz.innerHTML = `<header class="patio"><div class="manchete"><h2 class="grande ${passou.length ? "ha" : ""}">${passou.length}</h2><p>${passou.length === 1 ? "hélice passou do prazo" : "hélices passaram do prazo"}</p><p class="suave">${voando.length ? `${esc(voando.map((v) => v.mat).sort().join(" e "))} ${voando.length === 1 ? "disponível" : "disponíveis"} na diária de ${esc(p.diaria)}` : `diária de ${esc(p.diaria)}`}</p></div>
      <div class="fila">${grupo("vermelho", "com prazo vencido", passou)}${grupo("ambar", p.vencem.filter((v) => v.dias >= 0).length === 1 ? "vence nos próximos 12 meses" : "vencem nos próximos 12 meses", p.vencem.filter((v) => v.dias >= 0))}${grupo("ciano", "trocada, sem prazo no TMOT", p.trocadas)}${grupo("lilas", emLinha.length === 1 ? "espera hélice" : "esperam hélice", emLinha)}${grupo("ardosia", "em montagem, sem hélice", montagem)}${grupo("verde", "sem vencimento no TMOT", p.semPrazo, true)}</div></header>
    ${p.vencem.length || p.trocadas.length ? `<section class="base"><div class="base-topo"><h3>Vencem por tempo</h3><span class="cidade">prazo de 72 meses</span></div>${p.vencem.map(prazo).join("")}${p.trocadas.map(trocada).join("")}</section>` : ""}
    ${p.esperam.length ? `<section class="base"><div class="base-topo"><h3>Esperam hélice</h3><span class="cidade">emergência aberta ou falta na RAC</span></div>${emLinha.map(espera).join("")}${montagem.length ? `<p class="faixa-hl">Em montagem ou parada longa</p>${montagem.map(espera).join("")}` : ""}
      ${p.naoPara.length ? `<p class="nota">Pedido que não para o avião (ANCE): ${p.naoPara.map((n) => `${esc(n.mat)}, ${esc(n.numero)}`).join("; ")}.</p>` : ""}</section>` : ""}
    ${demanda(p)}
    ${p.diferencas.length ? `<details class="bloco"><summary>A planilha de hélices está atrás das outras fontes em ${plural(p.diferencas.length, "ponto", "pontos")}</summary><ul>${p.diferencas.map((d) => `<li>${esc(d)}</li>`).join("")}</ul></details>` : ""}
    <p class="fontes">Vencimentos do TMOT e emergências da planilha de emergências, atualizados pelo site. ${p.copia ? `Prioridade, extensão de prazo e demanda são de uma cópia da Diagonal Hélices, feita em ${esc(p.copia)}; a planilha foi alterada pela última vez em ${esc(p.alterada)}.` : "Sem a cópia da Diagonal Hélices: faltam prioridade, extensão de prazo e demanda."}</p>`;
  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-ficha],[data-ver]");
    if (!alvo) return;
    if (alvo.dataset.ficha) return setTriggerValue("ficha", alvo.dataset.ficha);
    const el = raiz.querySelector(`.linha [data-ficha="${CSS.escape(alvo.dataset.ver)}"]`);
    if (el) { el.scrollIntoView({ block: "center" }); el.focus({ preventScroll: true }); }
  };
}
