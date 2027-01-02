const FILTROS = [["VEE ONE", "ciano", "da VEE ONE"], ["FAB", "ambar", "da FAB"], ["", "lilas", "sem provedor ou sem emergência"], ["fora", "vermelho", "AIFP ou IPLR aberta que a RAC não lista"], ["baixa", "ardosia", "já com baixa na planilha; falta tirar da RAC"]];
const PARTES = ["falta", "fora", "baixadas"], itens = (v) => PARTES.flatMap((k) => v[k]);
const limpo = (t) => String(t ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
const unidades = (l) => l.reduce((s, i) => s + (i.qtd || 1), 0);

// O que sobra depois do filtro e da busca. Buscar a matrícula mostra tudo daquele avião.
function visiveis(a, e) {
  const b = limpo(e.busca.trim()), acha = (i) => !b || limpo(a.mat).includes(b) || limpo(`${i.item} ${i.pn} ${i.emgs.map((x) => x.numero).join(" ")}`).includes(b);
  const passa = (f) => e.filtro === null || e.filtro === f;
  return { falta: a.falta.filter((i) => passa(i.dono) && acha(i)), fora: a.fora.filter((i) => passa("fora") && acha(i)), baixadas: a.baixadas.filter((i) => passa("baixa") && acha(i)) };
}

function corpo(a, v, e) {
  const grupo = (l, um, varios, aberto) => l.length ? `<details class="ja-baixa" ${aberto ? "open" : ""}><summary>${plural(l.length, um, varios)}</summary><div class="donos"><div class="ardosia">${l.map(peca).join("")}</div></div></details>` : "";
  return `${v.falta.length ? porDono(v.falta) : ""}${grupo(v.fora, "AIFP ou IPLR aberta que a RAC não lista", "AIFP e IPLR abertas que a RAC não lista", !v.falta.length || e.filtro === "fora")}${grupo(v.baixadas, "peça já tem baixa na planilha; falta tirar da RAC", "peças já têm baixa na planilha; falta tirar da RAC", e.filtro === "baixa")}`;
}

const aviaoRac = (a) => `<button class="quem-e" data-ficha="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${AVIAO}<span class="mat">${esc(a.mat)}</span><span class="situacao"><b>${esc(SITUACAO[a.sit] ?? a.sit)}</b> <span class="suave">${esc(a.sit)}</span><small>${esc(quando(a))}</small></span></button>`;
const linha = (a, v, e) => `<div class="linha rc ${cor(a)}"><div>${aviaoRac(a)}<button class="acao" data-historico="${esc(a.mat)}">Histórico na RAC</button></div><div>${corpo(a, v, e)}</div></div>`;

// Montagem e parada longa têm dezenas de peças: cada avião abre ao clicar.
const longa = (a, v, e, abre) => `<details class="rc-longa" ${abre ? "open" : ""}><summary><b>${esc(a.mat)}</b> ${esc(SITUACAO[a.sit] ?? a.sit)}${a.foraContrato ? ", fora do contrato" : ""}: ${plural(v.falta.length, "peça diferente", "peças diferentes")}, ${plural(unidades(v.falta), "unidade", "unidades")}</summary>
  <div class="acoes"><button class="acao" data-ficha="${esc(a.mat)}">Abrir a ficha</button><button class="acao" data-historico="${esc(a.mat)}">Histórico na RAC</button></div>${corpo(a, v, e)}</details>`;

function repetidas(p) {
  const uma = (r) => `<li><b>${esc(r.item)}</b> <span class="suave">PN ${esc(r.pn)}</span><div>${r.avioes.map((x) => `<button class="chip ${x.longa ? "fraco" : ""}" data-ver="${esc(x.mat)}" title="${esc(`${x.longa ? "Montagem ou parada longa. " : ""}${x.qtd ? `${x.qtd} un., ` : ""}${x.rotulo}`)}">${esc(x.mat)}</button>`).join("")}</div></li>`;
  const em = p.repetidas.filter((r) => r.emLinha), resto = p.repetidas.filter((r) => !r.emLinha);
  return p.repetidas.length ? `<section class="bloco"><h3>A mesma peça em mais de um avião</h3><p class="suave">em cinza, os que estão em montagem ou parada longa</p>
    ${em.length ? `<ul class="repetidas">${em.map(uma).join("")}</ul>` : ""}${resto.length ? `<details><summary>${plural(resto.length, "peça falta", "peças faltam")} só nos aviões em montagem</summary><ul class="repetidas">${resto.map(uma).join("")}</ul></details>` : ""}</section>` : "";
}

export default function (component) {
  const { data: p, parentElement, setTriggerValue } = component;
  carregarLetra();
  const raiz = parentElement.querySelector("#painel"), e = (raiz._estado ??= { filtro: null, busca: "" }), avioes = p.bases.flatMap((b) => b.avioes), emLinha = avioes.filter((a) => !a.longa);
  const falta = emLinha.filter((a) => a.falta.length), resto = emLinha.filter((a) => !a.falta.length && itens(a).length), nada = emLinha.filter((a) => !itens(a).length), longas = avioes.filter((a) => a.longa && a.falta.length);
  const grupo = (c, nome, l) => l.length ? `<div class="grupo ${c}"><div>${[...l].sort((a, b) => a.mat.localeCompare(b.mat)).map((a) => `<button class="aviao" data-ver="${esc(a.mat)}" title="Ver o FAB ${esc(a.mat)}">${AVIAO}${esc(a.mat)}</button>`).join("")}</div><p><b>${l.length}</b> ${nome}</p></div>` : "";
  const conta = (f) => emLinha.reduce((s, a) => s + (f === "baixa" ? a.baixadas.length : f === "fora" ? a.fora.length : a.falta.filter((i) => i.dono === f).length), 0);

  raiz.innerHTML = `<header class="patio"><div class="manchete"><h2 class="grande ${falta.length ? "ha" : ""}">${falta.length} <span>de ${emLinha.length}</span></h2><p>aviões com peça faltando</p><p class="suave">sem contar montagem e parada longa</p></div>
      <div class="fila">${grupo("vermelho", "com peça faltando", falta)}${grupo("ambar", "com diferença entre a RAC e a planilha", resto)}${grupo("verde", "sem nada na RAC", nada)}${grupo("ardosia", "em montagem ou parada longa", longas)}</div></header>
    <div class="alertas"></div>${repetidas(p)}
    <div class="busca"><label for="busca-rac">Buscar peça, PN, emergência ou avião</label><input id="busca-rac" type="search" autocomplete="off" value="${esc(e.busca)}"><span class="suave achados" aria-live="polite"></span></div><div class="lista"></div>
    <p class="fontes">RAC${p.racDe ? ` de ${esc(p.racDe)}` : ""}, situação pela diária de ${esc(p.diaria)}. Para peça da VEE ONE vale a planilha de emergências.${p.soNaRac.length ? ` Só na RAC, sem aparecer na diária: ${p.soNaRac.map(esc).join(", ")}.` : ""}</p>`;

  function desenhar(foco) {
    let n = 0;
    raiz.querySelector(".alertas").innerHTML = FILTROS.map(([f, c, nome], k) => `<button class="alerta ${c}" data-filtro="${k}" aria-pressed="${e.filtro === f}"><b>${conta(f)}</b><span>${nome}</span></button>`).join("");
    const buscando = !!e.busca.trim();
    raiz.querySelector(".lista").innerHTML = p.bases.map((b) => {
      const l = b.avioes.map((a) => [a, visiveis(a, e)]), com = l.filter(([, v]) => itens(v).length), vazios = b.avioes.filter((a) => !a.longa && !itens(a).length);
      n += com.reduce((s, [, v]) => s + itens(v).length, 0);
      const limpos = e.filtro === null && !buscando && vazios.length ? `<p class="limpos">Sem nada na RAC: ${vazios.map((a) => `<button class="chip" data-ficha="${esc(a.mat)}" title="Abrir a ficha do FAB ${esc(a.mat)}">${esc(a.mat)}</button>`).join(" ")}</p>` : "";
      return com.length || limpos ? `<section class="base"><div class="base-topo"><h3>${esc(b.unidade)}</h3><span class="cidade">${esc([b.cidade, b.sigla !== b.unidade ? b.sigla : ""].filter(Boolean).join(", "))}</span></div>${com.filter(([a]) => !a.longa).map(([a, v]) => linha(a, v, e)).join("")}${com.filter(([a]) => a.longa).map(([a, v]) => longa(a, v, e, buscando)).join("")}${limpos}</section>` : "";
    }).join("") || '<p class="limpos">Nada encontrado com essa busca.</p>';
    raiz.querySelector(".achados").textContent = buscando || e.filtro !== null ? plural(n, "item", "itens") : "";
    if (foco) raiz.querySelector(foco)?.focus({ preventScroll: true });
  }

  raiz.oninput = (ev) => { if (ev.target.id === "busca-rac") { e.busca = ev.target.value; desenhar(); } };
  raiz.onclick = (ev) => {
    const alvo = ev.target.closest("[data-ficha],[data-historico],[data-ver],[data-filtro]");
    if (!alvo) return;
    const d = alvo.dataset;
    if (d.ficha) return setTriggerValue("ir", { mat: d.ficha, onde: "ficha" });
    if (d.historico) return setTriggerValue("ir", { mat: d.historico, onde: "historico" });
    if (d.ver) {
      if (e.filtro !== null || e.busca) { e.filtro = null; e.busca = ""; raiz.querySelector("#busca-rac").value = ""; desenhar(); }
      const el = raiz.querySelector(`.lista [data-ficha="${CSS.escape(d.ver)}"]`), fechado = el?.closest("details:not([open])");
      if (fechado) fechado.open = true;
      return el && (el.scrollIntoView({ block: "center" }), el.focus({ preventScroll: true }));
    }
    const f = FILTROS[+d.filtro][0];
    e.filtro = e.filtro === f ? null : f;
    desenhar(`[data-filtro="${d.filtro}"]`);
  };
  desenhar();
}
