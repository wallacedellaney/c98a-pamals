// Peças usadas pelo painel da frota e pela Disponibilidade Diária. Vai colado antes de cada um.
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

// B612: fonte de painel de cabine. Sem internet para ela, fica a do sistema.
function carregarLetra() {
  if (!document.getElementById("fonte-b612")) document.head.insertAdjacentHTML("beforeend", '<link id="fonte-b612" rel="stylesheet" href="https://fonts.googleapis.com/css2?family=B612:wght@400;700&display=swap">');
}

// Linha do tempo de um avião: a parada da diária, as inspeções da diagonal e o TBO/HSI do motor.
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
  t += a.eventos.map((e) => caixa(e.ini, e.fim, e.mensal ? "b-mes" : "b-insp", [e.titulo, e.curto], e.mensal ? "diagonal, só o mês" : "diagonal", `${e.quando}${e.mensal ? " (só o mês)" : ""}: ${e.motivo}`)).join("");
  t += marcos.filter((m) => !naParada.includes(m)).map((m) => `<span class="marco ${esc(m.texto)} ${x(m.dia) > 50 ? "vira" : ""}" style="${x(m.dia) > 50 ? `right:${100 - x(m.dia)}` : `left:${x(m.dia)}`}%">${esc(m.texto)} do motor <small>(motores)</small></span>`).join("");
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
      if (tenta("") || tenta("curto") || (mini && tenta("so-mini"))) return;
      el.className = "texto dentro corta " + classe; el.style.cssText = `left:${a + 7}px;max-width:${b - a - 12}px`;
      if (mini && b - a < 120) { el.classList.add("so-mini"); el.style.cssText = `left:${a + 1}px;width:${b - a - 2}px`; el.hidden = el.scrollWidth > b - a; } else if (b - a < 60) el.hidden = true;
    });
  }
}
