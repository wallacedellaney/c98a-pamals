const MES_LONGO = ["", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const lista = (l) => l.length < 2 ? l.join("") : `${l.slice(0, -1).join(", ")} e ${l.at(-1)}`;
const chip = (mat, classe = "", dica = "") => `<button class="chip ${classe}" data-mat="${esc(mat)}" title="${esc(dica || `Ver o FAB ${mat}`)}">${esc(mat)}</button>`;

// O mesmo avião, só até onde a tela mostra.
const recortar = (a, H) => ({ ...a, parada: a.parada && { ...a.parada, fim: a.parada.semData ? H : Math.min(a.parada.fim, H) },
  eventos: a.eventos.filter((e) => e.ini < H).map((e) => ({ ...e, fim: Math.min(e.fim, H) })), motor: { ...a.motor, marcos: a.motor.marcos.filter((m) => m.dia < H) } });

function semana(p) {
  const nomes = (certo) => lista(p.atrasadas.filter((x) => x.confirmada === certo).map((x) => `${x.mat} (${x.quando})`));
  const notas = [nomes(true) && `Pela diagonal, já era para estar em inspeção, mas a diária mostra voando: ${nomes(true)}.`, nomes(false) && `A inspeção já deveria ter começado, depois da última diária; a próxima confirma: ${nomes(false)}.`].filter(Boolean);
  return `<section class="bloco"><h3>Próximos sete dias</h3><p class="suave">aviões disponíveis no fim do dia, pela DPE da diária de ${esc(p.diaria)} e pelas inspeções com semana marcada</p>
    <ol class="dias">${p.proximos.map((d, i) => `<li><span class="suave">${i ? `${d.semana} ${d.data}` : `hoje, ${d.data}`}</span><b>${d.disponiveis}</b>
      ${d.voltam.length ? `<span class="verde"><i class="tom">volta${d.voltam.length > 1 ? "m" : ""}</i> ${d.voltam.map((m) => chip(m)).join(" ")}</span>` : ""}${d.saem.length ? `<span class="ambar"><i class="tom">para${d.saem.length > 1 ? "m" : ""}</i> ${d.saem.map((m) => chip(m)).join(" ")}</span>` : ""}</li>`).join("")}</ol>
    ${notas.map((t) => `<p class="nota">${esc(t)}</p>`).join("")}</section>`;
}

// Quantos aviões param em cada mês e quais: é o que mostra se duas paradas caem juntas.
function carga(p, avioes, H) {
  const meses = p.meses.filter((m) => m.dia < H).map((m, i, l) => ({ ...m, fim: l[i + 1]?.dia ?? H }));
  avioes = avioes.toSorted((a, b) => a.mat.localeCompare(b.mat));
  const quem = meses.map((m) => avioes.filter((a) => !a.longa).flatMap((a) => {
    const es = a.eventos.filter((e) => e.ini < m.fim && e.fim > m.dia);
    return es.length ? [{ mat: a.mat, mensal: es.every((e) => e.mensal), dica: es.map((e) => `${e.quando}: ${e.titulo}`).join("\n") }] : [];
  }));
  const motor = meses.map((m) => avioes.filter((a) => !a.longa && !a.motor.falta).flatMap((a) => a.motor.marcos.filter((x) => x.dia >= m.dia && x.dia < m.fim).map((x) => ({ mat: a.mat, texto: x.texto }))));
  const maior = Math.max(1, ...quem.map((q) => q.length));
  return `<section class="bloco"><h3>Quem para em cada mês</h3><p class="suave">inspeções lançadas na diagonal que começam depois da DPE; tracejado quando a base só informou o mês</p>
    <ol class="carga">${meses.map((m, i) => `<li><div class="topo-mes"><span>${MES_LONGO[m.mes]}${m.mes === 1 && i ? ` ${m.ano}` : ""}</span><b>${quem[i].length}</b></div><i class="medida"><i style="width:${quem[i].length / maior * 100}%"></i></i>
      <div>${quem[i].map((q) => chip(q.mat, q.mensal ? "mensal" : "", q.dica)).join("") || '<span class="suave">nenhuma lançada</span>'}</div>
      ${motor[i].length ? `<p><span class="suave">motor:</span> ${motor[i].map((x) => `<b class="${x.texto}">${esc(x.texto)}</b> ${esc(x.mat)}`).join(", ")}</p>` : ""}</li>`).join("")}</ol></section>`;
}

function motorCurto(a) {
  const m = a.motor;
  if (m.falta) return '<b class="falta-motor">Falta motor</b><small>segundo a RAC</small>';
  if (!m.sn) return "<small>sem motor vinculado</small>";
  return `${esc(m.sn)}<small>${m.trocado ? "motor novo, horas ainda não lançadas" : [m.saldo != null ? `${num(m.saldo)} h disponíveis` : "", esc(m.evento)].filter(Boolean).join(", ") || "sem horas na planilha"}</small>`;
}

function simulador(a, e) {
  const m = a.motor;
  if (m.falta || !m.sn) return "";
  if (m.trocado) return `<p class="suave">${esc(m.trocado.texto)} Dá para simular quando a planilha de motores trouxer as horas dele.</p>`;
  if (m.saldo == null || !(m.saldo > 0)) return '<p class="suave">A planilha de motores não traz horas disponíveis, então não dá para simular.</p>';
  const horas = e.horas[a.mat] ?? (a.vooMensal >= 1 ? Math.round(a.vooMensal) : "");
  return `<p><label>Se voar <input type="number" min="1" max="300" step="1" inputmode="numeric" data-horas="${esc(a.mat)}" value="${horas}"> horas por mês</label></p>
    <p class="resultado" aria-live="polite">${acaba(a, horas)}</p><p class="suave">${a.vooMensal ? `A planilha usa ${num(a.vooMensal, 1)} h por mês.` : "A planilha não diz quantas horas ele voa por mês."} A simulação não muda nada nela.</p>`;
}

function acaba(a, horas) {
  if (!(horas > 0)) return "Ponha as horas por mês para ver quando acabam.";
  const meses = a.motor.saldo / horas, d = new Date();
  d.setDate(d.getDate() + Math.round(meses * 30.44));
  return meses > 60 ? `as ${num(a.motor.saldo)} h do motor duram mais de cinco anos` : `as ${num(a.motor.saldo)} h do motor acabam em <b>${MES_LONGO[d.getMonth() + 1]} de ${d.getFullYear()}</b>`;
}

function aberto(a, p, e) {
  return `<section class="ficha ${cor(a)}" aria-label="Inspeções do FAB ${esc(a.mat)}"><div class="topo"><h4>FAB ${esc(a.mat)}</h4><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b><span>${esc(quando(a))}</span><button class="acao fechar" data-ficha="${esc(a.mat)}">Abrir a ficha</button></div>
    ${a.ocorrencia ? `<p>${esc(a.ocorrencia)}</p>` : ""}
    <div class="colunas"><div><h5>Inspeções nos próximos 12 meses</h5>${a.eventos.length ? `<ul class="insp">${a.eventos.map((x) => `<li><b>${esc(x.quando)}</b>${x.mensal ? " (só o mês)" : ""}<br>${esc(x.motivo)}</li>`).join("")}</ul>` : a.parada?.semData ? "Parado sem data: a diagonal volta a valer depois da DPE." : "Nenhuma lançada daqui para a frente."}${a.diagonalDe ? `<p class="suave">Diagonal lançada por ${esc(a.diagonalDe)}.</p>` : ""}</div>
      <div><h5>Motor</h5><p>${motorCurto(a)}</p>${simulador(a, e)}</div></div></section>`;
}

const linha = (a, p, H, e) => { const c = recortar(a, H), vago = a.ateDia < H && !c.parada?.semData;
  return `<button class="linha diag ${cor(a)}" data-abre="${esc(a.mat)}" aria-expanded="${e.sel === a.mat}" aria-pressed="${e.sel === a.mat}">${AVIAO}<span class="mat">${esc(a.mat)}</span>
    <span class="situacao"><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b> <span class="suave">${esc(a.sit)}</span><small>${esc(quando(a))}</small></span><span class="motor">${motorCurto(a)}</span>
    <span class="faixa ${!a.motor.falta && c.motor.marcos.some((m) => m.dia >= (c.parada?.fim ?? 0)) ? "com-marco" : ""}">${vago ? `<span class="vago" style="left:${Math.max(a.ateDia, c.parada?.fim ?? 0) / H * 100}%" title="Nada lançado depois de ${esc(a.ateDia ? a.ate : "hoje")}"></span>` : ""}${trilho(c, { horizonte: H, meses: p.meses.filter((m) => m.dia < H) })}</span></button>${e.sel === a.mat ? aberto(a, p, e) : ""}`; };

function base(b, p, H, e) {
  const meses = p.meses.filter((m) => m.dia < H).map((m, i, l) => i === 0 && l[1]?.dia / H < .05 ? "" : `<span style="left:${m.dia / H * 100}%">${MES[m.mes]}</span>`).join("");
  const curtas = b.avioes.filter((a) => !a.longa), longas = b.avioes.filter((a) => a.longa);
  const notas = [b.diagonalMes ? `Diagonal da base de ${b.diagonalMes}${b.ate ? `, com lançamentos até ${b.ate}` : ""}` : "Esta unidade não tem diagonal própria", ...curtas.filter((a) => a.diagonalDe).map((a) => `${a.mat} usa a de ${a.diagonalDe}`)];
  return `<section class="base"><div class="base-topo"><h3>${esc(b.unidade)}</h3><span class="cidade">${esc([b.cidade, b.sigla !== b.unidade ? b.sigla : ""].filter(Boolean).join(", "))}</span><span class="conta"><b class="tom ${b.voando ? "verde" : "vermelho"}">${b.voando}</b> de ${b.avioes.length} disponíveis</span></div>
    ${curtas.length ? `<div class="linha diag regua"><span class="meses">${meses}</span></div>${curtas.map((a) => linha(a, p, H, e)).join("")}` : ""}
    ${longas.length ? `<p class="longas ardosia">Em montagem ou parada longa: ${longas.map((a) => `<button class="chip" data-ficha="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${esc(a.mat)}</button>`).join(" ")}</p>` : ""}
    <p class="nota">${esc(notas.join(". "))}.</p></section>`;
}

export default function (component) {
  const { data: p, parentElement, setTriggerValue } = component;
  carregarLetra();
  const raiz = parentElement.querySelector("#painel"), e = (raiz._estado ??= { meses: 6, base: "", sel: null, horas: {} });
  // Sempre meses inteiros: 6 em janeiro vai até o fim de junho. meses[0] é hoje; meses[n], o dia 1º do n-ésimo mês à frente.
  const ate = (n) => p.meses[n]?.dia ?? p.horizonte, periodos = [3, 6, 12].map((n) => [n, `até ${MES_LONGO[p.meses[n - 1].mes]}`]);
  const todos = p.bases.flatMap((b) => b.avioes);
  const botoes = (nome, itens, atual) => `<div class="escolha" role="group" aria-label="${nome}">${itens.map(([v, t]) => `<button data-${nome === "Período" ? "dias" : "base"}="${esc(v)}" aria-pressed="${v === atual}">${esc(t)}</button>`).join("")}</div>`;

  function desenhar(foco, rolar) {
    const bases = p.bases.filter((b) => !e.base || b.unidade === e.base), H = ate(e.meses);
    raiz.innerHTML = `${semana(p)}<div class="controles">${botoes("Período", periodos, e.meses)}${botoes("Base", [["", "Todas as bases"], ...p.bases.map((b) => [b.unidade, b.unidade])], e.base)}</div>
      ${carga(p, bases.flatMap((b) => b.avioes), H)}
      <dl class="legenda"><div><dt><i class="b-dpe"></i>Amarelo</dt><dd>parado, com data para voltar (diária)</dd></div><div><dt><i class="b-sem"></i>Vermelho</dt><dd>parado, sem data (diária)</dd></div><div><dt><i class="b-insp"></i>Azul claro</dt><dd>inspeção com semana marcada (diagonal)</dd></div><div><dt><i class="b-mes"></i>Azul tracejado</dt><dd>inspeção em que a base só informou o mês</dd></div><div><dt><i class="vago"></i>Listrado</dt><dd>a base ainda não lançou nada; não quer dizer avião livre</dd></div></dl>
      ${bases.map((b) => base(b, p, H, e)).join("")}<p class="fontes">Diária de ${esc(p.diaria)}${p.motoresDe ? `, motores de ${esc(p.motoresDe)}` : ""}. TBO e HSI são a previsão da planilha de motores.</p>`;
    encaixar(raiz, H);
    if (foco) raiz.querySelector(foco)?.focus({ preventScroll: true });
    if (rolar) raiz.querySelector('.linha[aria-pressed="true"]')?.scrollIntoView({ block: "start" });
  }

  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-mat],[data-abre],[data-ficha],[data-dias],[data-base]");
    if (!alvo) return;
    const d = alvo.dataset;
    if (d.ficha) return setTriggerValue("ficha", d.ficha);
    if (d.dias) { e.meses = +d.dias; return desenhar(`[data-dias="${d.dias}"]`); }
    if ("base" in d) { e.base = d.base; return desenhar(`[data-base="${CSS.escape(d.base)}"]`); }
    if (d.mat && todos.find((a) => a.mat === d.mat)?.longa) return setTriggerValue("ficha", d.mat);
    const mat = d.mat ?? d.abre;
    e.sel = d.abre && e.sel === mat ? null : mat;
    if (!p.bases.some((b) => (!e.base || b.unidade === e.base) && b.avioes.some((a) => a.mat === mat))) e.base = "";
    desenhar(`.linha[data-abre="${CSS.escape(mat)}"]`, !!d.mat);
  };
  raiz.oninput = (ev) => {
    const mat = ev.target.dataset.horas;
    if (!mat) return;
    e.horas[mat] = ev.target.value === "" ? "" : +ev.target.value;
    raiz.querySelector(".resultado").innerHTML = acaba(todos.find((a) => a.mat === mat), e.horas[mat]);
  };
  desenhar();
  const medir = () => encaixar(raiz, ate(e.meses)), vigia = new ResizeObserver(medir);
  vigia.observe(raiz);
  document.fonts?.load('700 13px "B612"').then(medir, () => {});
  return () => vigia.disconnect();
}
