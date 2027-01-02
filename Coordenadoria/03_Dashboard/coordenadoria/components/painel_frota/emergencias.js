// Peça que falta ou emergência aberta, com tudo o que se sabe ao clicar. Usado pela ficha do avião e pela RAC.
const DONOS = [["VEE ONE", "VEE ONE", "ciano"], ["FAB", "FAB", "ambar"], ["", "Sem provedor definido", "lilas"]];
const COR_QUEM = { "VEE ONE": "ciano", SILOMS: "ardosia", Planilha: "verde" };
// Andamento da emergência, do mais novo para o mais antigo. Só a abertura não conta como movimento.
function movimentos(e) {
  if (e.movimentos.length < 2) return "";
  return `<h6>Movimentos</h6>${e.provedor === "VEE ONE" ? '<p class="obs">Nas linhas da VEE ONE, a data é a da planilha em que a informação apareceu.</p>' : ""}
    <ol class="mov" tabindex="0" aria-label="Movimentos da emergência ${esc(e.numero)}">${e.movimentos.map((m) => `<li class="${COR_QUEM[m.quem] ?? "lilas"}"><span class="suave">${esc(m.data) || "sem data"}</span> <b class="tom">${esc(m.quem)}</b><br>${esc(m.texto)}</li>`).join("")}</ol>`;
}

// O corpo que abre ao clicar na peça: quem entrega, datas, DPE da empresa, tratamento e movimentos, ou o aviso de que nada foi achado.
function detalhe(i) {
  const campo = (rotulo, valor) => valor ? `<div><dt>${rotulo}</dt><dd>${valor}</dd></div>` : "";
  return `${i.nota ? `<p class="obs">${esc(i.nota)}</p>` : ""}${i.emgs.map((e) => {
    const dpe = esc(e.dpe) || (e.dpeAntes ? `${esc(e.dpeAntes)}<br><span class="suave">última informada; saiu da planilha atual</span>` : "não informada");
    return `<dl class="campos">${campo("Emergência", esc(e.numero))}${campo("Tipo", esc(e.tipo))}${campo("Provedor", esc(e.provedor) || "não informado")}${campo("Situação no SILOMS", esc(e.situacao))}${campo("Aberta em", e.abertura ? `${esc(e.abertura)}${e.dias == null ? "" : `<br><span class="suave">há ${plural(e.dias, "dia", "dias")}</span>`}` : "")}${campo("Informada em", esc(e.informada))}${campo("Prazo", e.prazo ? `<span class="${e.vencida && !e.baixa ? "vencida" : ""}">${esc(e.prazo)}</span>` : "")}${campo(e.provedor === "VEE ONE" ? "DPE da empresa" : "DPE", dpe)}${campo("Baixa na planilha", esc(e.baixa))}${campo("Na RAC", i.naRac == null ? "" : i.naRac ? "sim" : "não lista")}</dl>
      <p>${e.tratamento ? `<b>${e.baixa ? "Comentário da baixa" : "Tratamento"}:</b> ${esc(e.tratamento)}${e.fonte ? ` <span class="suave">(${esc(e.fonte)})</span>` : ""}` : `<b class="falta">${e.baixa ? "Baixa sem comentário na planilha." : "Sem registro de tratamento."}</b>`}</p>${e.obs && e.obs !== e.tratamento ? `<p><span class="suave">Observação no SILOMS:</span> ${esc(e.obs)}</p>` : ""}${movimentos(e)}`;
  }).join("")}`;
}

// O último comentário fica à vista na lista (pedido do Wallace para as que já têm baixa); o do SILOMS só diz "expedido".
function comentario(e) {
  const t = e && e.fonte !== "SILOMS" ? e.tratamento : "";
  return t ? `<small class="coment">${esc(t)}</small>` : e?.baixa ? '<small class="coment">Baixa sem comentário na planilha.</small>' : "";
}

const peca = (i) => `<details class="peca"><summary><span><b>${i.n ? `<span class="n">${i.n}</span> ` : ""}${esc(i.item)}</b><small>${esc([i.emgs[0]?.tipo, i.emgs[0]?.numero, i.pn && `PN ${i.pn}`, i.qtd > 1 ? `${i.qtd} un.` : "", i.emgs[0]?.dias != null ? `aberta há ${plural(i.emgs[0].dias, "dia", "dias")}` : ""].filter(Boolean).join(", "))}</small>${comentario(i.emgs[0])}</span><span class="tom ${i.cor}">${esc(i.rotulo)}</span></summary><div>${detalhe(i)}</div></details>`;

function porDono(lista) {
  return `<div class="donos">${DONOS.map(([dono, nome, c]) => {
    const l = lista.filter((i) => i.dono === dono), baixas = l.filter((i) => i.emgs[0]?.baixa).length;
    return l.length ? `<div class="${c}"><h6><b class="tom">${l.length - baixas}</b> ${nome}${baixas ? ` <span class="suave">e ${baixas} já com baixa</span>` : ""}</h6>${l.slice(0, 10).map(peca).join("")}${l.length > 10 ? `<details class="mais"><summary>Ver mais ${l.length - 10}</summary>${l.slice(10).map(peca).join("")}</details>` : ""}</div>` : "";
  }).join("")}</div>`;
}
