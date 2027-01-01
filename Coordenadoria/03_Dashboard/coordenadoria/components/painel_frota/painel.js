const MES = ["", "jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const num = (n, casas = 0) => n == null ? "—" : n.toLocaleString("pt-BR", { maximumFractionDigits: casas });
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const curta = (d) => d ? d.slice(0, 5) : "";

const NUMEROS = (p, avioes) => [
  ["Disponíveis", num(p.resumo.disponiveis ?? avioes.filter((a) => a.voando).length), (a) => a.voando],
  ["Montadas", num(p.resumo.montadas), null],
  ["DPE em 7 dias", null, (a) => a.dpeDias !== null && a.dpeDias >= 0 && a.dpeDias <= 7],
  ["Sem data", null, (a) => !a.longa && !!a.parada && a.parada.semData],
  ["Não fecha", null, (a) => a.naoFecha],
  ["Motor em atenção", null, (a) => a.motorAtencao],
  ["Sem tratamento", num(avioes.reduce((s, a) => s + a.semTratamento, 0)), (a) => a.semTratamento > 0],
  ["Esforço aéreo", p.resumo.esforco == null ? "—" : num(p.resumo.esforco, 1) + "%", null],
];

const selo = (a) => `<span class="selo ${a.voando ? "ok" : a.longa ? "neutro" : a.dpe && !a.dpeVencida ? "atencao" : "critico"}">${esc(a.sit)}</span>`;
const quando = (a) => a.voando ? "disponível" : a.dpe ? (a.dpeVencida ? "DPE vencida " : "DPE ") + curta(a.dpe) : a.sit === "AD" ? "em desativação" : "sem data";

function cartao(a, sel, apagado) {
  const pecas = a.emergencias.length ? plural(a.emergencias.length, "emergência", "emergências") : a.faltam.length ? plural(a.faltam.length, "PN faltando", "PNs faltando") : "sem emergência";
  const m = a.motor, motor = !a.motorAtencao ? "" : m.falta ? "falta motor" : m.evento ? m.evento : m.saldo != null ? `motor: ${num(m.saldo)} h` : "motor em atenção";
  return `<button class="cartao ${apagado ? "apagado" : ""}" data-mat="${esc(a.mat)}" data-onde="c" aria-pressed="${sel}">
    <span class="topo"><span class="mat">${esc(a.mat)}</span>${selo(a)}</span><span>${esc(quando(a))}</span><span>${pecas}</span>
    ${motor ? `<span class="motor">${esc(motor)}</span>` : ""}${a.naoFecha ? '<span class="aviso">não fecha</span>' : ""}</button>`;
}

function trilho(a, p) {
  const H = p.horizonte, pos = (ini, fim) => `left:${ini / H * 100}%;width:${(fim - ini) / H * 100}%`;
  let t = p.meses.slice(1).map((m) => `<span class="mes" style="left:${m.dia / H * 100}%"></span>`).join("");
  if (a.parada) t += `<span class="barra ${a.parada.semData ? "b-sem" : "b-dpe"}" style="${pos(a.parada.ini, a.parada.fim)}" title="${esc(quando(a) + (a.ocorrencia ? ": " + a.ocorrencia : ""))}"></span>`;
  t += a.eventos.map((e) => `<span class="barra ${e.mensal ? "b-mes" : "b-insp"}" style="${pos(e.ini, e.fim)}" title="${esc(e.quando + (e.mensal ? " (só o mês)" : "") + ": " + e.motivo)}"></span>`).join("");
  t += a.motor.falta ? "" : a.motor.marcos.map((m) => `<span class="marco ${esc(m.texto)}" style="left:${Math.min(m.dia / H * 100, 93)}%" title="${esc(m.texto + " em " + m.quando)}">${esc(m.texto)}</span>`).join("");
  if (!a.parada && !a.eventos.length && a.semDiagonal && !a.motor.marcos.length) t += '<span class="nada">sem inspeção lançada</span>';
  return `<span class="trilho">${t}</span>`;
}

function diagonal(b, p, sel, apaga) {
  const regua = p.meses.map((m, i) => i === 0 && p.meses[1] && p.meses[1].dia < 7 ? "" : `<span style="left:${m.dia / p.horizonte * 100}%">${MES[m.mes]}</span>`).join("");
  const linhas = b.avioes.map((a) => `<button class="linha ${apaga(a) ? "apagado" : ""}" data-mat="${esc(a.mat)}" data-onde="d" aria-pressed="${sel === a.mat}"><span class="nome">${esc(a.mat)}</span>${trilho(a, p)}</button>`).join("");
  const semanas = b.semanas.map((s, i) => {
    const dias = Math.min(7, p.horizonte - i * 7), txt = s.min === s.max ? s.max : `${s.min}–${s.max}`;
    return `<span class="${s.max === 0 ? "zero" : s.min === 0 ? "pouco" : s.cego ? "cego" : ""}" style="flex:${dias} 1 0">${txt}</span>`;
  }).join("");
  const sem = b.avioes.filter((a) => !a.longa && a.semDiagonal).map((a) => a.mat);
  const outra = b.avioes.filter((a) => a.diagonalDe).map((a) => `${a.mat} usa a de ${a.diagonalDe}`);
  const notas = [b.diagonalMes ? `Diagonal da base: ${b.diagonalMes}` : "", outra.join(", "), sem.length ? `Sem inspeção lançada daqui para a frente: ${sem.join(", ")}` : ""].filter(Boolean);
  return `<div class="diagonal"><div class="linha"><span></span><span class="regua">${regua}</span></div>${linhas}
    ${b.emLinha ? `<div class="linha sobram" title="Aviões que sobram em cada semana"><span class="suave">livres</span><span class="semanas">${semanas}</span></div>` : ""}
    <p class="nota">${esc(notas.join(". "))}${notas.length ? "." : ""}</p></div>`;
}

function linhaEmergencia(e) {
  const tudo = [["Coordenadoria", e.coord], ["VEE ONE", e.empresa]].filter(([, t]) => t && t !== e.tratamento);
  return `<tr><td>${esc(e.item)}<br><span class="suave">${esc(e.numero)}</span></td><td><span class="selo ${e.tipo === "ANCE" ? "neutro" : "critico"}">${esc(e.tipo)}</span></td>
    <td>${esc(e.provedor)}</td><td class="${e.vencida ? "vencida" : ""}">${esc(e.prazo) || "—"}</td><td>${esc(e.dpe) || "sem data"}</td>
    <td>${e.tratamento ? `${esc(e.tratamento)}${e.fonte && e.fonte !== "Planilha" ? ` <span class="suave">(${esc(e.fonte)})</span>` : ""}` : '<span class="vencida">Sem tratamento registrado</span>'}
    ${tudo.length ? `<details><summary>Ver tudo</summary>${tudo.map(([q, t]) => `<p><span class="suave">${q}:</span> ${esc(t)}</p>`).join("")}</details>` : ""}</td></tr>`;
}

function ficha(a, p) {
  const m = a.motor, es = a.emergencias;
  const motor = m.falta ? `<b>Falta motor</b>, segundo o RAC.${m.sn ? ` A planilha de motores ainda traz o ${esc(m.sn)}.` : ""}`
    : m.sn ? `${esc(m.sn)}${m.saldo != null ? `<br>${num(m.saldo)} h disponíveis` : ""}${m.tso != null ? `<br>${num(m.tso)} h voadas (TSO)` : ""}${m.evento ? `<br>${esc(m.evento)}` : ""}` : "Sem motor vinculado na planilha.";
  const tabela = (lista) => `<div class="rolagem"><table><thead><tr><th>Peça</th><th>Tipo</th><th>Provedor</th><th>Prazo</th><th>DPE</th><th>Tratamento</th></tr></thead><tbody>${lista.map(linhaEmergencia).join("")}</tbody></table></div>`;
  const falta = (x) => `<li>${esc(x.item)} <span class="suave">${esc(x.pn)}${x.qtd > 1 ? `, ${x.qtd} un.` : ""}</span></li>`;
  return `<section class="ficha" aria-label="Ficha do FAB ${esc(a.mat)}">
    <div class="topo"><h4>FAB ${esc(a.mat)}</h4>${selo(a)}<span>${esc(quando(a))}</span>${a.desde ? `<span class="suave">parado desde ${esc(a.desde)}</span>` : ""}<button class="acao fechar" data-fechar>Fechar</button></div>
    ${a.ocorrencia ? `<p>${esc(a.ocorrencia)}${!a.dpe && a.condicao ? `. <span class="suave">DPE: ${esc(a.condicao)}</span>` : ""}</p>` : ""}
    ${a.tratamento ? `<p>${esc(a.tratamento[0])} <span class="suave">(${esc(a.tratamento[1])})</span></p>` : ""}
    ${a.fatos.map((f) => `<p class="fato">${esc(f.fato)}</p>`).join("")}
    ${a.mudancas.length ? `<p class="suave">A DPE mudou ${plural(a.mudancas.length - 1, "vez", "vezes")}: ${esc(a.mudancas.join(" → "))}</p>` : ""}
    <div class="colunas"><div><h5>Motor${p.motoresDe ? ` (planilha de ${esc(p.motoresDe)})` : ""}</h5>${motor}${m.faltaHelice ? "<br><b>Falta hélice</b>, segundo o RAC." : ""}${m.comentario ? `<details><summary>Comentário da planilha</summary><p>${esc(m.comentario)}</p></details>` : ""}</div>
      <div><h5>Próximas inspeções (${p.horizonte} dias)${a.diagonalDe ? `, diagonal de ${esc(a.diagonalDe)}` : ""}</h5>${a.eventos.length ? `<ul>${a.eventos.map((e) => `<li>${esc(e.quando)}${e.mensal ? " (só o mês)" : ""}: ${esc(e.motivo)}</li>`).join("")}</ul>` : a.parada && a.parada.semData ? "Parado sem data; a diagonal volta a valer depois da DPE." : a.semDiagonal ? "Nenhuma lançada na diagonal." : "Nenhuma nesse período."}</div>
      <div><h5>Peças que faltam (RAC)</h5>${a.faltam.length ? `<ul>${a.faltam.slice(0, 8).map(falta).join("")}</ul>${a.faltam.length > 8 ? `<details><summary>Ver mais ${a.faltam.length - 8}</summary><ul>${a.faltam.slice(8).map(falta).join("")}</ul></details>` : ""}` : "Nenhuma."}</div></div>
    <h5>Emergências abertas: ${es.length}</h5>${es.length ? tabela(es.slice(0, 10)) : ""}${es.length > 10 ? `<details><summary>Ver mais ${es.length - 10}</summary>${tabela(es.slice(10))}</details>` : ""}
    <div class="acoes"><button class="acao" data-ir="Disponibilidade Diária">Histórico na diária</button><button class="acao" data-ir="RAC">RAC</button><button class="acao" data-ir="Diagonal de Manutenção">Diagonal completa</button><button class="acao" data-ir="Motores">Motores</button></div></section>`;
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const raiz = parentElement.querySelector("#painel"), p = data.painel;
  const e = (raiz._estado ??= { sel: null, filtro: null, pedido: null });
  const avioes = p.bases.flatMap((b) => b.avioes), numeros = NUMEROS(p, avioes);
  const chegou = data.selecionado && data.selecionado !== e.pedido;
  e.pedido = data.selecionado;
  if (chegou) e.sel = data.selecionado;

  function desenhar(foco, rolar) {
    const filtro = e.filtro === null ? null : numeros[e.filtro][2], apaga = (a) => !!filtro && !filtro(a);
    raiz.innerHTML = `<div class="numeros">${numeros.map(([nome, valor, f], i) => f
      ? `<button class="numero" data-num="${i}" aria-pressed="${e.filtro === i}"><b>${valor ?? avioes.filter(f).length}</b>${nome}</button>` : `<div class="numero"><b>${valor}</b>${nome}</div>`).join("")}</div>
      <div class="legenda"><span><i class="b-dpe"></i>parado até a DPE</span><span><i class="b-sem"></i>parado sem data</span><span><i class="b-insp"></i>inspeção com semana marcada</span><span><i class="b-mes"></i>inspeção só com o mês</span><span>livres = aviões que sobram na semana (cinza: falta diagonal de algum deles)</span></div>
      ${p.bases.map((b) => { const a = b.avioes.find((x) => x.mat === e.sel); return `<section class="base"><div class="base-topo"><h3>${esc(b.unidade)}</h3><span class="suave">${esc([b.cidade, b.sigla !== b.unidade ? b.sigla : ""].filter(Boolean).join(", "))}</span><span class="suave conta">${plural(b.voando, "disponível", "disponíveis")} de ${b.avioes.length}</span></div>
        <div class="corpo"><div class="cartoes">${b.avioes.map((x) => cartao(x, x.mat === e.sel, apaga(x))).join("")}</div>${diagonal(b, p, e.sel, apaga)}</div>${a ? ficha(a, p) : ""}</section>`; }).join("")}
      <p class="fontes">${esc(p.fontes.join(" · "))}</p><div class="so-leitor" aria-live="polite"></div>`;
    if (foco) raiz.querySelector(foco)?.focus({ preventScroll: true });
    if (rolar) raiz.querySelector(".ficha")?.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }

  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-mat],[data-num],[data-ir],[data-fechar]");
    if (!alvo) return;
    const d = alvo.dataset;
    if (d.ir) return setTriggerValue("ir", { pagina: d.ir, mat: e.sel });
    if ("fechar" in d) { const m = e.sel; e.sel = null; return desenhar(`[data-mat="${CSS.escape(m)}"]`); }
    if (d.num) { e.filtro = e.filtro === +d.num ? null : +d.num; return desenhar(`[data-num="${d.num}"]`); }
    e.sel = e.sel === d.mat ? null : d.mat;
    desenhar(`[data-mat="${CSS.escape(d.mat)}"][data-onde="${d.onde}"]`, !!e.sel);
    raiz.querySelector("[aria-live]").textContent = e.sel ? `Ficha do FAB ${d.mat} aberta` : "Ficha fechada";
  };
  desenhar(null, chegou);
}
