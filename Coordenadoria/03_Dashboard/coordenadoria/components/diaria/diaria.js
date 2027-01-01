// A cor aqui é a da situação na diária; no painel da frota, é a da volta ao voo.
const COR = { DI: "verde", DO: "ciano", II: "ambar", IN: "vermelho", ITR: "lilas", IT: "lilas", IS: "lilas", IP: "ardosia", AD: "ardosia" };
const corSit = (s) => COR[s] ?? "ardosia";
const com = (n) => n == null ? "—" : num(n);

function volta(a) {
  if (a.voando || a.sit === "AD") return "";
  if (!a.dpe) return `<b>Sem data</b>${a.condicao ? `<small>${esc(a.condicao)}</small>` : ""}`;
  const n = a.dpeDias, quandoE = a.dpeVencida ? `venceu há ${plural(-n, "dia", "dias")}` : n === 0 ? "é hoje" : n === 1 ? "amanhã" : `em ${n} dias`;
  return `<b class="${a.dpeVencida ? "vencida" : ""}">DPE ${esc(a.dpe)}</b><small>${quandoE}</small>`;
}

function patio(p, avioes, e) {
  const r = p.resumo, pct = r.montadas ? Math.round(r.disponiveis / r.montadas * 100) : null;
  return `<header class="patio"><div class="manchete"><h2 class="grande">${com(r.disponiveis)}${r.montadas ? ` <span>de ${com(r.montadas)}</span>` : ""}</h2><p>aviões montados estão disponíveis${pct == null ? "" : `, ${pct}%`}</p><p class="suave">relatório de ${esc(p.data)}</p></div>
    <div class="fila">${p.ordem.map((s) => { const l = avioes.filter((a) => a.sit === s).sort((a, b) => a.mat.localeCompare(b.mat)); return l.length ? `<div class="grupo ${corSit(s)}"><div>${l.map((a) =>
      `<button class="aviao ${e.apaga(a) ? "apagado" : ""}" data-mat="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${AVIAO}${esc(a.mat)}</button>`).join("")}</div><button data-sit="${s}" aria-pressed="${e.sit === s}" title="Destacar só estes"><b>${l.length}</b> ${esc(SITUACAO[s] ?? s)} <span class="suave">${s}</span></button></div>` : ""; }).join("")}</div></header>`;
}

function quadros(p) {
  const r = p.resumo, entram = (l) => l.length ? `Entram: ${l.map((m) => `<button class="chip" data-mat="${esc(m)}">${esc(m)}</button>`).join(" ")}` : "";
  const quadro = (c, titulo, valor, resto = "") => `<div class="quadro ${c}">${titulo}<b>${valor}</b>${resto}</div>`, dm = (d) => `${com(d)} <span>disponíveis</span>`, montadas = (m) => `${com(m)} montadas`;
  return `<div class="quadros">${quadro("verde", "Previsão até o fim do dia", dm(r.fimD), montadas(r.fimM))}${quadro("ciano", "Previsão até o fim da semana", dm(r.semanaD), [montadas(r.semanaM) + (r.entramM.length ? `, entram ${r.entramM.map(esc).join(", ")}` : ""), entram(r.entramD)].filter(Boolean).join("<br>"))}
    ${r.esforco == null ? "" : quadro("ambar", "Esforço aéreo do ano", `${num(r.esforco, 2)}%`, `${r.horas ? `${esc(r.horas)} de ${esc(r.horasPrevistas)}` : ""}<i><i style="width:${Math.min(r.esforco, 100)}%"></i></i>`)}${r.motores == null ? "" : quadro("lilas", "Motores disponíveis", com(r.motores))}</div>`;
}

function mudou(p) {
  const a = p.anterior;
  if (!a) return "";
  const passo = (nome, de, para) => `${nome} ${com(de)} → <b class="tom ${para > de ? "verde" : para < de ? "vermelho" : ""}">${com(para)}</b>`;
  return `<section class="bloco"><h3>O que mudou desde ${esc(a.data)}</h3><p class="suave">${passo("Disponíveis", a.disponiveis, p.resumo.disponiveis)}, ${passo("montadas", a.montadas, p.resumo.montadas)}</p>
    ${p.mudancas.length ? `<ul class="mudou">${p.mudancas.map((m) => `<li><button class="${corSit(m.depois)}" data-mat="${esc(m.mat)}" title="Abrir a ficha do FAB ${esc(m.mat)}">${AVIAO}<span class="mat">${esc(m.mat)}</span><span class="passo">${m.antes === m.depois ? `<b>${esc(m.depois)}</b>` : `${esc(m.antes) || "—"} → <b>${esc(m.depois) || "—"}</b>`}</span><span>${esc(m.tipo)}</span></button></li>`).join("")}</ul>` : "<p>Nenhum avião mudou.</p>"}</section>`;
}

const linhaDia = (a, e) => `<button class="linha dia ${corSit(a.sit)} ${e.apaga(a) ? "apagado" : ""}" data-mat="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${AVIAO}<span class="mat">${esc(a.mat)}</span>
  <span class="situacao"><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b> <span class="suave">${esc(a.sit)}</span></span><span class="fazendo"><span class="oc">${esc(a.ocorrencia)}</span></span><span class="dpe">${volta(a)}</span></button>`;

function unidades(p, e) {
  return p.unidades.map((u) => { const n = u.avioes.filter((a) => a.voando).length; return `<section class="base"><div class="base-topo"><h3>${esc(u.unidade)}</h3><span class="cidade">${esc([u.cidade, u.sigla !== u.unidade ? u.sigla : ""].filter(Boolean).join(", "))}</span>
    <span class="conta"><b class="tom ${n ? "verde" : "vermelho"}">${n}</b> de ${u.avioes.length} disponíveis</span></div>${u.avioes.map((a) => linhaDia(a, e)).join("")}</section>`; }).join("");
}

export default function (component) {
  const { data: p, parentElement, setTriggerValue } = component;
  carregarLetra();
  const raiz = parentElement.querySelector("#painel"), avioes = p.unidades.flatMap((u) => u.avioes.map((a) => ({ ...a, unidade: u.unidade, cidade: u.cidade })));
  const e = (raiz._estado ??= { sit: null, busca: "" }), porMat = new Map(avioes.map((a) => [a.mat, a]));
  const limpo = (t) => String(t ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  e.apaga = ({ mat }) => { const a = porMat.get(mat), b = limpo(e.busca.trim()); return (!!e.sit && a.sit !== e.sit) || (!!b && !limpo([a.mat, a.unidade, a.cidade, a.sit, SITUACAO[a.sit], a.ocorrencia].join(" ")).includes(b)); };
  if (e.sit && !avioes.some((a) => a.sit === e.sit)) e.sit = null;

  const achados = () => e.sit || e.busca.trim() ? `${plural(avioes.filter((a) => !e.apaga(a)).length, "avião em destaque", "aviões em destaque")}` : "";
  function marcar() {
    for (const el of raiz.querySelectorAll(".aviao, .linha.dia")) el.classList.toggle("apagado", e.apaga({ mat: el.dataset.mat }));
    for (const el of raiz.querySelectorAll("[data-sit]")) el.setAttribute("aria-pressed", e.sit === el.dataset.sit);
    raiz.querySelector(".achados").textContent = achados();
  }
  raiz.innerHTML = `${p.ultimo ? "" : `<p class="antigo">Este é o relatório de ${esc(p.data)}. Ao clicar num avião, a ficha abre com a situação de hoje.</p>`}${patio(p, avioes, e)}${quadros(p)}${mudou(p)}
    <div class="busca"><label for="busca-diaria">Buscar avião, unidade ou ocorrência</label><input id="busca-diaria" type="search" autocomplete="off" value="${esc(e.busca)}"><span class="achados suave" aria-live="polite">${achados()}</span></div>${unidades(p, e)}`;
  raiz.oninput = (ev) => { if (ev.target.id === "busca-diaria") { e.busca = ev.target.value; marcar(); } };
  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-mat],[data-sit]");
    if (!alvo) return;
    if (alvo.dataset.mat) return setTriggerValue("ficha", alvo.dataset.mat);
    e.sit = e.sit === alvo.dataset.sit ? null : alvo.dataset.sit;
    marcar();
  };
}
