const MES = ["", "jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const SITUACAO = { DI: "Disponível", DO: "Com restrição", II: "Em inspeção", IN: "Não programada", IS: "Espera peça", ITR: "Espera transporte", IT: "Instrumentação", IP: "Parada longa", AD: "Desativação" };
const AVIAO = '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M14.5 2.6h11v1.3h-11zM20 3c1.5 0 2.2 2 2.3 5v5l15.2 1q1 .2 1 1.3v1.3L22.2 19l-1 11.5 5.3 1.1q.5.2.5.9v1.1l-6.4.8L20 36.5l-.6-2.1-6.4-.8v-1.1q0-.7.5-.9l5.3-1.1-1-11.5L1.5 16.6v-1.3q0-1.1 1-1.3l15.2-1V8c.1-3 .8-5 2.3-5z"/></svg>';
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const num = (n, casas = 0) => n == null ? "—" : n.toLocaleString("pt-BR", { maximumFractionDigits: casas });
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const curta = (d) => d ? d.slice(0, 5) : "";

const cor = (a) => a.voando ? "verde" : a.longa ? "ardosia" : a.dpe && !a.dpeVencida ? "ambar" : "vermelho";
const quando = (a) => {
  if (a.voando || a.sit === "AD") return "";
  if (!a.dpe) return "sem data para voltar";
  if (a.dpeVencida) return `DPE venceu em ${curta(a.dpe)}`;
  return `volta ${curta(a.dpe)}, ${a.dpeDias === 0 ? "hoje" : a.dpeDias === 1 ? "amanhã" : `em ${a.dpeDias} dias`}`;
};
const GRUPOS = [
  ["verde", "disponíveis", (a) => a.voando], ["ambar", "voltam com data", (a) => cor(a) === "ambar"],
  ["vermelho", "sem data", (a) => cor(a) === "vermelho"], ["ardosia", "em montagem ou parada longa", (a) => cor(a) === "ardosia"],
];
const ALERTAS = [
  ["ciano", "voltam em até 7 dias", (a) => a.dpeDias !== null && a.dpeDias >= 0 && a.dpeDias <= 7],
  ["vermelho", "com informação que não fecha", (a) => a.naoFecha],
  ["ambar", "com motor em atenção", (a) => a.motorAtencao],
  ["lilas", "emergências sem tratamento", (a) => a.semTratamento > 0, (l) => l.reduce((s, a) => s + a.semTratamento, 0)],
];

function topo(p, avioes, e) {
  const disp = p.resumo.disponiveis ?? avioes.filter((a) => a.voando).length, x = p.resumo.esforco;
  return `<header class="patio"><div class="manchete"><h2 class="grande">${num(disp)}${p.resumo.montadas ? ` <span>de ${num(p.resumo.montadas)}</span>` : ""}</h2><p>aviões montados estão disponíveis</p><p class="suave">diária de ${esc(p.diaria)}</p></div>
    <div class="fila">${GRUPOS.map(([c, nome, f]) => { const l = avioes.filter(f).sort((a, b) => a.mat.localeCompare(b.mat)); return l.length ? `<div class="grupo ${c}"><div>${l.map((a) =>
      `<button class="aviao" data-mat="${esc(a.mat)}" data-onde="t" aria-pressed="${e.sel === a.mat}" title="${esc([SITUACAO[a.sit] ?? a.sit, quando(a)].filter(Boolean).join(", "))}">${AVIAO}${esc(a.mat)}</button>`).join("")}</div><p><b>${l.length}</b> ${nome}</p></div>` : ""; }).join("")}</div></header>
    <div class="alertas">${ALERTAS.map(([c, nome, f, soma], i) => { const l = avioes.filter(f); return `<button class="alerta ${c}" data-num="${i}" aria-pressed="${e.filtro === i}"><b>${soma ? soma(l) : l.length}</b><span>${nome}</span></button>`; }).join("")}
      ${x == null ? "" : `<div class="alerta esforco verde"><span>Esforço aéreo do ano <b>${num(x, 1)}%</b></span><i><i style="width:${Math.min(x, 100)}%"></i></i></div>`}</div>`;
}

// Nome da inspeção: "Inspeção 3000 FH"; sem horas, os códigos; sem código, o próprio texto.
// "EXT 10 H" é extensão de prazo, não inspeção: horas abaixo de 50 ficam fora. O segundo valor é o que cabe em caixa pequena.
function inspecao(motivo) {
  const unicos = (re, f = () => true) => [...new Set([...motivo.matchAll(re)].map((m) => m[1]))].filter(f);
  const horas = unicos(/(\d{2,5}) ?F?HS?\b/gi, (h) => +h >= 50), ids = unicos(/ID ?5?-?1?5?-?([0-9]{1,2}[A-Z]?|M[A-Z])\b/gi);
  const t = horas.length ? `${horas.slice(0, 2).join(" e ")} FH` : ids.length ? `ID ${ids.slice(0, 3).join(", ")}${ids.length > 3 ? "…" : ""}` : motivo;
  return [/^insp/i.test(t) ? t : `Inspeção ${t}`, horas[0] ?? (ids[0] ? `ID ${ids[0]}` : "")];
}

function trilho(a, p) {
  const H = p.horizonte, x = (d) => d / H * 100;
  const caixa = (ini, fim, classe, [texto, mini], fonte, dica) => `<span class="barra ${classe}" style="left:${x(ini)}%;width:${x(fim - ini)}%" title="${esc(dica)}"></span><span class="texto" data-ini="${ini}" data-fim="${fim}" data-classe="${classe}" data-mini="${esc(mini)}"><span>${esc(texto)}</span> <small>(${fonte})</small><em>${esc(mini)}</em></span>`;
  let t = p.meses.slice(1).map((m) => `<span class="mes" style="left:${x(m.dia)}%"></span>`).join("");
  const marcos = a.motor.falta ? [] : a.motor.marcos, naParada = marcos.filter((m) => a.parada && m.dia < a.parada.fim);
  if (a.parada) {
    const nome = a.longa && a.sit !== "AD" ? "Montagem ou parada longa" : SITUACAO[a.sit] ?? a.sit, mot = naParada.map((m) => `, ${m.texto} ${m.quando}`).join("");
    t += caixa(a.parada.ini, a.parada.fim, a.longa ? "b-longa" : a.parada.semData ? "b-sem" : "b-dpe",
      [`${nome}${a.parada.semData ? ", sem data" : ` até ${curta(a.dpe)}`}${mot}`, curta(a.dpe)], mot ? "diária e motores" : "diária", [quando(a), a.ocorrencia].filter(Boolean).join(": "));
  }
  t += a.eventos.map((e) => caixa(e.ini, e.fim, e.mensal ? "b-mes" : "b-insp", inspecao(e.motivo), e.mensal ? "diagonal, só o mês" : "diagonal", `${e.quando}${e.mensal ? " (só o mês)" : ""}: ${e.motivo}`)).join("");
  t += marcos.filter((m) => !naParada.includes(m)).map((m) => `<span class="marco ${esc(m.texto)}" style="left:${Math.min(x(m.dia), 88)}%">${esc(m.texto)} do motor <small>(motores)</small></span>`).join("");
  if (!a.parada && !a.eventos.length && a.semDiagonal && !marcos.length) t += '<span class="nada">Nada lançado na diagonal</span>';
  return `<span class="trilho">${t}</span>`;
}

// Põe cada texto dentro da caixa; se não couber, ao lado dela; sem espaço livre, encurta até caber.
function encaixar(raiz, H) {
  for (const tr of raiz.querySelectorAll(".trilho")) {
    const L = tr.clientWidth, px = (d) => d / H * L, textos = [...tr.querySelectorAll(".texto")];
    textos.forEach((el, i) => {
      const { ini, fim, classe, mini } = el.dataset, a = px(+ini), b = px(+fim), livre = (textos[i + 1] ? px(+textos[i + 1].dataset.ini) : L) - b;
      const tenta = (extra) => {
        el.className = `texto ${extra}`; el.style.cssText = "left:0"; el.hidden = false;
        const w = el.scrollWidth;
        if (w + 14 <= b - a) { el.classList.add("dentro", classe); el.style.left = `${a + 8}px`; return true; }
        if (w + 12 <= livre) { el.classList.add("fora"); el.style.left = `${b + 7}px`; return true; }
        return false;
      };
      if (tenta("") || tenta("curto")) return;
      el.className = "texto dentro corta " + classe; el.style.cssText = `left:${a + 7}px;max-width:${b - a - 12}px`;
      if (mini && b - a < 120) { el.classList.add("so-mini"); el.style.cssText = `left:${a + 1}px;width:${b - a - 2}px`; el.hidden = el.scrollWidth > b - a; } else if (b - a < 60) el.hidden = true;
    });
  }
}

function sinais(a) {
  const m = a.motor, s = [];
  const { falta, baixadas } = a.falta, conta = DONOS.map(([d, nome]) => [falta.filter((i) => i.dono === d).length, d ? nome : "sem provedor"]).filter(([n]) => n);
  s.push(falta.length ? `${falta.length === 1 ? "falta 1" : `faltam ${falta.length}`}: ${conta.length === 1 ? conta[0][1] : conta.map(([n, nome]) => `${n} ${nome}`).join(", ")}` : a.nEmergencias ? plural(a.nEmergencias, "emergência", "emergências") : "sem emergência");
  if (baixadas.length) s.push(`${baixadas.length} na RAC já com baixa`);
  if (a.naoFecha) s.push('<span class="tom vermelho">não fecha</span>');
  if (a.motorAtencao) s.push(`<span class="tom ambar">${esc(m.falta ? "falta motor" : m.evento || (m.saldo != null ? `motor com ${num(m.saldo)} h` : "motor em atenção"))}</span>`);
  if (a.semTratamento) s.push(`<span class="tom lilas">${a.semTratamento} sem tratamento</span>`);
  return `<span class="sinais">${s.map((i) => i.startsWith("<") ? i : `<span>${i}</span>`).join("")}</span>`;
}

const linha = (a, p, sel, apagado) => `<button class="linha ${cor(a)} ${apagado ? "apagado" : ""}" data-mat="${esc(a.mat)}" data-onde="l" aria-pressed="${sel}" aria-expanded="${sel}">
  ${AVIAO}<span class="mat">${esc(a.mat)}</span><span class="situacao"><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b> <span class="suave">${esc(a.sit)}</span><small>${esc(quando(a))}</small></span>
  <span class="fazendo">${a.ocorrencia ? `<span class="oc" title="${esc(a.ocorrencia)}">${esc(a.ocorrencia)}</span>` : ""}${sinais(a)}</span>${trilho(a, p)}</button>`;

function base(b, p, e, apaga) {
  const meses = p.meses.map((m, i) => i === 0 && p.meses[1] && p.meses[1].dia < 7 ? "" : `<span style="left:${m.dia / p.horizonte * 100}%">${MES[m.mes]}</span>`).join("");
  const semanas = b.semanas.map((s, i) => `<span class="${s.max === 0 ? "vermelho" : s.min === 0 ? "ambar" : s.cego ? "ardosia" : "verde"}" style="flex:${Math.min(7, p.horizonte - i * 7)} 1 0">${s.min === s.max ? s.max : `${s.min}–${s.max}`}</span>`).join("");
  const sem = b.avioes.filter((a) => !a.longa && a.semDiagonal).map((a) => a.mat);
  const notas = [b.diagonalMes ? `Diagonal da base de ${b.diagonalMes}` : "", ...b.avioes.filter((a) => a.diagonalDe && !a.longa).map((a) => `${a.mat} usa a de ${a.diagonalDe}`), sem.length ? `Sem inspeção lançada daqui para a frente: ${sem.join(", ")}` : ""].filter(Boolean);
  return `<section class="base"><div class="base-topo"><h3>${esc(b.unidade)}</h3><span class="cidade">${esc([b.cidade, b.sigla !== b.unidade ? b.sigla : ""].filter(Boolean).join(", "))}</span>
      <span class="conta"><b class="tom ${b.voando ? "verde" : "vermelho"}">${b.voando}</b> de ${b.avioes.length} disponíveis</span></div>
    <div class="linha regua"><span class="meses">${meses}</span></div>
    ${b.avioes.map((a) => linha(a, p, a.mat === e.sel, apaga(a)) + (a.mat === e.sel ? ficha(a, p, e.aba) : "")).join("")}
    ${b.emLinha ? `<div class="linha sobram"><span class="rotulo">aviões livres em cada semana</span><span class="semanas">${semanas}</span></div>` : ""}
    <p class="nota">${esc(notas.join(". "))}${notas.length ? "." : ""}</p></section>`;
}

// O corpo que abre ao clicar na peça: quem entrega, datas, DPE da empresa e tratamento, ou o aviso de que nada foi achado.
function detalhe(i) {
  const campo = (rotulo, valor) => valor ? `<div><dt>${rotulo}</dt><dd>${valor}</dd></div>` : "";
  return `${i.nota ? `<p class="obs">${esc(i.nota)}</p>` : ""}${i.emgs.map((e) => {
    const textos = [["Coordenadoria", e.coord], ["VEE ONE", e.empresa], ["SILOMS", e.obs]].filter(([, t]) => t && t !== e.tratamento);
    return `<dl class="campos">${campo("Emergência", esc(e.numero))}${campo("Tipo", esc(e.tipo))}${campo("Provedor", esc(e.provedor) || "não informado")}${campo("Situação no SILOMS", esc(e.situacao))}${campo("Aberta em", esc(e.abertura))}${campo("Prazo", e.prazo ? `<span class="${e.vencida && !e.baixa ? "vencida" : ""}">${esc(e.prazo)}</span>` : "")}${campo(e.provedor === "VEE ONE" ? "DPE da empresa" : "DPE", esc(e.dpe) || "não informada")}${campo("Baixa na planilha", esc(e.baixa))}</dl>
      <p>${e.tratamento ? `<b>Tratamento:</b> ${esc(e.tratamento)}${e.fonte ? ` <span class="suave">(${esc(e.fonte)})</span>` : ""}` : '<b class="falta">Sem tratamento registrado.</b>'}</p>${textos.length ? `<details><summary>Ver tudo que foi escrito</summary>${textos.map(([q, t]) => `<p><span class="suave">${q}:</span> ${esc(t)}</p>`).join("")}</details>` : ""}`;
  }).join("")}`;
}

const peca = (i) => `<details class="peca"><summary><span><b>${esc(i.item)}</b><small>${esc(i.pn)}${i.qtd > 1 ? `, ${i.qtd} un.` : ""}</small></span><span class="tom ${i.cor}">${esc(i.rotulo)}</span></summary><div>${detalhe(i)}</div></details>`;

const DONOS = [["VEE ONE", "VEE ONE", "ciano"], ["FAB", "FAB", "ambar"], ["", "Sem provedor definido", "lilas"]];

function porDono(lista) {
  return `<div class="donos">${DONOS.map(([dono, nome, c]) => {
    const l = lista.filter((i) => i.dono === dono), baixas = l.filter((i) => i.emgs[0]?.baixa).length;
    return l.length ? `<div class="${c}"><h6><b class="tom">${l.length}</b> ${nome}${baixas ? ` <span class="suave">${baixas === l.length ? "todas já com baixa" : `${baixas} já com baixa`}</span>` : ""}</h6>${l.slice(0, 10).map(peca).join("")}${l.length > 10 ? `<details class="mais"><summary>Ver mais ${l.length - 10}</summary>${l.slice(10).map(peca).join("")}</details>` : ""}</div>` : "";
  }).join("")}</div>`;
}

// Peça da VEE ONE segue a planilha de emergências; peça da FAB segue a RAC (Wallace, 01/01/2027).
function oQueFalta(a, p) {
  const { falta, baixadas, fora } = a.falta, n = baixadas.length;
  return `<h5>O que falta</h5><p class="obs">VEE ONE pela planilha de emergências; FAB pela RAC${p.racDe ? ` de ${esc(p.racDe)}` : ""}.</p>${falta.length ? porDono(falta) : `<p>${fora.some((i) => i.nota) ? "A RAC não lista nada, mas há AIFP ou IPLR da FAB em aberto, logo abaixo." : "Nenhuma peça em falta."}</p>`}
    ${n ? `<h5 class="segundo">Ainda na RAC, mas já com baixa na planilha</h5><p class="obs">A RAC lista ${n === 1 ? "esta peça" : `estas ${n} peças`} da VEE ONE como falta, mas a planilha de emergências já deu baixa. Não ${n === 1 ? "conta" : "contam"} no que falta.</p><div class="donos"><div class="ardosia">${baixadas.map(peca).join("")}</div></div>` : ""}
    ${fora.length ? `<h5 class="segundo">Outras emergências abertas, fora da RAC</h5>${porDono(fora)}` : ""}`;
}

function fichaMotor(a) {
  const m = a.motor, t = m.trocado;
  if (t) return `<b>${esc(m.sn)}</b>, motor novo<br>${esc(t.texto)}<br><span class="suave">A planilha de motores ainda traz o ${esc(t.antigo)}. Fonte: ${esc(t.fonte)}</span>`;
  if (m.falta) return `<b>Falta motor</b>, segundo o RAC.${m.sn ? ` A planilha de motores ainda traz o ${esc(m.sn)}.` : ""}`;
  if (!m.sn) return "Sem motor vinculado na planilha.";
  return [`<b>${esc(m.sn)}</b>`, m.saldo != null ? `${num(m.saldo)} h disponíveis` : "", m.tso != null ? `${num(m.tso)} h voadas (TSO)` : "", esc(m.evento)].filter(Boolean).join("<br>");
}

const FONTE = { whatsapp: ["WhatsApp", "verde"], diaria: ["Diária", "ambar"], emergencia: ["Emergência", "vermelho"], tratamento: ["Tratamento", "lilas"] };
const BALAO = '<svg class="balao" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.2a6.6 6.6 0 0 0-5.7 9.9L1.3 14.7l3.7-1A6.6 6.6 0 1 0 8 1.2z"/></svg>';

function historico(a, aba, p) {
  const tem = Object.keys(FONTE).filter((f) => f === "whatsapp" || a.historico.some((h) => h.fonte === f)), atual = tem.includes(aba) ? aba : "";
  const lista = a.historico.filter((h) => !atual || h.fonte === atual);
  const vazio = atual === "whatsapp" ? (p.whatsapp ? "Nenhum comentário dos grupos sobre este avião nos últimos 120 dias." : "Os comentários dos grupos ainda não estão ligados ao site.") : "Nada registrado nos últimos seis meses.";
  const origem = (h) => h.fonte === "whatsapp" ? `${BALAO}WhatsApp</b> <span class="suave">grupo ${esc(h.marca)}</span>` : `${FONTE[h.fonte][0]}</b>`;
  return `<aside class="historico"><h5>Histórico</h5>
    <div class="abas"><button data-aba="" aria-pressed="${!atual}">Tudo</button>${tem.map((f) => `<button data-aba="${f}" class="${FONTE[f][1]}" aria-pressed="${atual === f}">${f === "whatsapp" ? BALAO : ""}${FONTE[f][0]}</button>`).join("")}</div>
    <ol tabindex="0" aria-label="Histórico do FAB ${esc(a.mat)}, do mais novo para o mais antigo">${lista.map((h) => `<li class="${FONTE[h.fonte][1]}"><p><span class="suave">${esc(h.data)}</span> <b class="tom">${origem(h)}</p><p>${h.fonte === "diaria" ? `${esc(SITUACAO[h.marca] ?? h.marca)} (${esc(h.marca)})${h.texto ? ". " : ""}` : ""}${esc(h.texto)}</p></li>`).join("") || `<li class="ardosia">${vazio}</li>`}</ol></aside>`;
}

function ficha(a, p, aba) {
  const m = a.motor, parado = a.desde ? `parado desde ${a.desde}${a.semDiaria ? ` pela diária, que não saiu de ${a.semDiaria}` : ""}` : "";
  return `<section class="ficha ${cor(a)}" aria-label="Ficha do FAB ${esc(a.mat)}">
    <div class="topo"><h4>FAB ${esc(a.mat)}</h4><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b><span>${esc(quando(a))}</span><span class="suave">${esc(parado)}</span><button class="acao fechar" data-fechar>Fechar</button></div>
    ${a.ocorrencia ? `<p>${esc(a.ocorrencia)}${!a.dpe && a.condicao ? `. <span class="suave">DPE: ${esc(a.condicao)}</span>` : ""}</p>` : ""}
    ${a.tratamento ? `<p>${esc(a.tratamento[0])} <span class="suave">(${esc(a.tratamento[1])})</span></p>` : ""}
    ${a.fatos.map((f) => `<p class="fato">${esc(f.fato)}</p>`).join("")}
    ${a.mudancas.length ? `<p class="suave">A DPE mudou ${plural(a.mudancas.length - 1, "vez", "vezes")}: ${esc(a.mudancas.join(", "))}</p>` : ""}
    <div class="corpo"><div><div class="colunas"><div><h5>Motor</h5>${fichaMotor(a)}${m.faltaHelice ? "<br><b>Falta hélice</b>, segundo o RAC." : ""}${p.motoresDe && !m.trocado ? `<br><span class="suave">planilha de ${esc(p.motoresDe)}</span>` : ""}${m.comentario ? `<details><summary>Comentário da planilha</summary><p>${esc(m.comentario)}</p></details>` : ""}</div>
      <div><h5>Inspeções nos próximos ${p.horizonte} dias</h5>${a.eventos.length ? `<ul>${a.eventos.map((e) => `<li>${esc(e.quando)}${e.mensal ? " (só o mês)" : ""}: ${esc(e.motivo)}</li>`).join("")}</ul>` : a.parada && a.parada.semData ? "Parado sem data; a diagonal volta a valer depois da DPE." : a.semDiagonal ? "Nenhuma lançada na diagonal." : "Nenhuma nesse período."}${a.diagonalDe ? `<p class="suave">diagonal de ${esc(a.diagonalDe)}</p>` : ""}</div></div>
    ${oQueFalta(a, p)}
    <div class="acoes"><button class="acao" data-ir="Disponibilidade Diária">Histórico na diária</button><button class="acao" data-ir="RAC">RAC</button><button class="acao" data-ir="Diagonal de Manutenção">Diagonal completa</button><button class="acao" data-ir="Motores">Motores</button></div></div>${historico(a, aba, p)}</div></section>`;
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  // B612: fonte de painel de cabine. Sem internet para ela, fica a do sistema.
  if (!document.getElementById("fonte-b612")) document.head.insertAdjacentHTML("beforeend", '<link id="fonte-b612" rel="stylesheet" href="https://fonts.googleapis.com/css2?family=B612:wght@400;700&display=swap">');
  const raiz = parentElement.querySelector("#painel"), p = data.painel;
  const e = (raiz._estado ??= { sel: null, filtro: null, pedido: null, aba: "" });
  const avioes = p.bases.flatMap((b) => b.avioes);
  const chegou = data.selecionado && data.selecionado !== e.pedido;
  e.pedido = data.selecionado;
  if (chegou) e.sel = data.selecionado;

  function desenhar(foco, rolar) {
    const filtro = e.filtro === null ? null : ALERTAS[e.filtro][2], apaga = (a) => !!filtro && !filtro(a);
    raiz.innerHTML = `${topo(p, avioes, e)}
      <dl class="legenda"><div><dt><i class="b-dpe"></i>Amarelo</dt><dd>parado, com data para voltar (diária)</dd></div><div><dt><i class="b-sem"></i>Vermelho</dt><dd>parado, sem data (diária)</dd></div><div><dt><i class="b-insp"></i>Azul claro</dt><dd>inspeção programada que ainda vai chegar (diagonal)</dd></div><div><dt><i class="b-mes"></i>Azul tracejado</dt><dd>inspeção em que a base só informou o mês (diagonal)</dd></div></dl>
      ${p.bases.map((b) => base(b, p, e, apaga)).join("")}
      <p class="fontes">${esc(p.fontes.join(", "))}.</p><div class="so-leitor" aria-live="polite"></div>`;
    encaixar(raiz, p.horizonte);
    if (foco) raiz.querySelector(foco)?.focus({ preventScroll: true });
    if (rolar) raiz.querySelector('.linha[aria-pressed="true"]')?.scrollIntoView({ block: "start" });
  }

  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-mat],[data-num],[data-ir],[data-fechar],[data-aba]");
    if (!alvo) return;
    const d = alvo.dataset;
    if (d.ir) return setTriggerValue("ir", { pagina: d.ir, mat: e.sel });
    if ("fechar" in d) { const m = e.sel; e.sel = null; return desenhar(`.linha[data-mat="${CSS.escape(m)}"]`); }
    if ("aba" in d) {  // troca só o histórico, para não fechar as peças abertas
      e.aba = d.aba;
      raiz.querySelector(".historico").outerHTML = historico(avioes.find((a) => a.mat === e.sel), e.aba, p);
      return raiz.querySelector(`[data-aba="${d.aba}"]`).focus({ preventScroll: true });
    }
    if (d.num) { e.filtro = e.filtro === +d.num ? null : +d.num; return desenhar(`[data-num="${d.num}"]`); }
    e.sel = e.sel === d.mat ? null : d.mat;
    desenhar(`.linha[data-mat="${CSS.escape(d.mat)}"]`, e.sel && d.onde === "t");
    raiz.querySelector("[aria-live]").textContent = e.sel ? `Ficha do FAB ${d.mat} aberta` : "Ficha fechada";
  };
  desenhar(null, chegou);
  // A largura muda com a janela, e a letra certa chega um instante depois da tela.
  const medir = () => encaixar(raiz, p.horizonte), vigia = new ResizeObserver(medir);
  vigia.observe(raiz);
  document.fonts?.load('700 13px "B612"').then(medir, () => {});
  return () => vigia.disconnect();
}
