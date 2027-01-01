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
