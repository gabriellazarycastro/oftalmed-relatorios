"use strict";
// Painel Oftalmed — JavaScript puro, sem bibliotecas externas.
// Todo texto vindo do servidor entra via textContent (nunca innerHTML).

// ---------------- utilidades ----------------
const $ = (s) => document.querySelector(s);
const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const BRL0 = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
const NUM = new Intl.NumberFormat("pt-BR");
const fmt = {
  brl: (v) => (v == null ? "—" : BRL.format(v)),
  brl0: (v) => (v == null ? "—" : BRL0.format(v)),
  num: (v) => (v == null ? "<5" : NUM.format(v)),
  pct: (v) => (v == null ? "—" : (v * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + "%"),
  data: (v) => (v ? v.slice(0, 10).split("-").reverse().join("/") : "—"),
  txt: (v) => (v == null ? "—" : String(v)),
  compacto: (v) => v >= 1e6 ? (v / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mi"
    : v >= 1e3 ? (v / 1e3).toLocaleString("pt-BR", { maximumFractionDigits: 0 }) + " mil" : NUM.format(v),
};
const ROTULOS = {
  consultorio: "Consultório", diagnostico: "Setor de diagnóstico", externo: "Externo (parceiro)",
  centro_cirurgico: "Centro cirúrgico", consulta: "Consultas", exame: "Exames", cirurgia: "Cirurgias",
  procedimento: "Procedimentos", lentes: "Lentes", outros: "Outros",
  debito: "Débito", credito: "Crédito à vista", parcelado: "Crédito parcelado", avista: "À vista",
  clinic: "Clinic", manual: "Lançamento manual",
  a_caminho: "A caminho", em_estoque: "Em estoque", consignada: "Consignada", utilizada: "Utilizada",
  devolvida: "Devolvida", solicitado: "Solicitado", recebido: "Recebido", entregue: "Entregue", cancelado: "Cancelado",
};
const rot = (v) => ROTULOS[v] || v;

function el(tag, attrs = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const f of filhos.flat()) if (f != null) e.append(f instanceof Node ? f : document.createTextNode(String(f)));
  return e;
}
const SVGNS = "http://www.w3.org/2000/svg";
function sv(tag, attrs = {}, texto) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v);
  if (texto != null) e.textContent = texto;
  return e;
}

// Transporte: HTTP normal no servidor da clínica; no site de teste, window.OFTALMED_TRANSPORTE
// entrega a requisição ao mesmo código Python rodando no navegador.
async function api(caminho, opcoes = {}) {
  const metodo = opcoes.metodo || "GET";
  const corpo = opcoes.corpo ? JSON.stringify(opcoes.corpo) : undefined;
  let status, dados;
  if (window.OFTALMED_TRANSPORTE) {
    ({ status, dados } = await window.OFTALMED_TRANSPORTE(metodo, caminho, corpo));
  } else {
    let r;
    try {
      r = await fetch(caminho, { method: metodo, body: corpo, credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Oftalmed": "1" } });
    } catch {
      const e = new Error("Sem conexão com o servidor da clínica. Verifique a internet ou a VPN e tente de novo.");
      e.semConexao = true; throw e;
    }
    status = r.status; dados = await r.json().catch(() => ({}));
  }
  if (status === 401 && !opcoes.semRedirecionar) { mostrarLogin(); throw new Error(dados.erro || "Sessão expirada"); }
  if (status >= 400) throw new Error(dados.erro || `Erro ${status}`);
  return dados;
}

// Caixa de diálogo própria (confirm() e downloads são bloqueados em algumas janelas, como no site de teste)
function dialogo(titulo, conteudo, botoes) {
  return new Promise((resolver) => {
    const fundo = el("div", { class: "dialogo-fundo" });
    const fechar = (v) => { fundo.remove(); document.removeEventListener("keydown", tecla); resolver(v); };
    const tecla = (e) => { if (e.key === "Escape") fechar(false); };
    document.addEventListener("keydown", tecla);
    const caixa = el("div", { class: "dialogo cartao", role: "dialog", "aria-modal": "true", "aria-label": titulo },
      el("h2", { text: titulo }), conteudo,
      el("div", { class: "dialogo-botoes" }, botoes.map(([t, v, cls]) => el("button", { class: cls || "acao", onclick: () => fechar(v) }, t))));
    fundo.append(caixa);
    fundo.addEventListener("click", (e) => { if (e.target === fundo) fechar(false); });
    document.body.append(fundo);
    caixa.querySelector("button.primario")?.focus();
  });
}
const confirmar = (msg) => dialogo("Confirmar", el("p", { text: msg }), [["Cancelar", false], ["Confirmar", true, "primario"]]);

// ---------------- dica (tooltip) ----------------
const dica = $("#dica");
function mostrarDica(ev, linhas) {
  dica.replaceChildren(...linhas.map((l, i) => el("div", i === 0 ? { text: l, class: "forte" } : { text: l })));
  dica.classList.add("vis");
  const x = Math.min(ev.clientX + 14, window.innerWidth - dica.offsetWidth - 8);
  dica.style.left = x + "px";
  dica.style.top = (ev.clientY + 14) + "px";
}
const esconderDica = () => dica.classList.remove("vis");

// ---------------- componentes ----------------
function exportarCSV(nome, cols, linhas) {
  const esc = (v) => { const s = v == null ? "" : String(v); return /[";\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const valor = (c, l) => typeof l[c.k] === "number" ? String(l[c.k]).replace(".", ",") : (c.csv ? c.csv(l) : l[c.k]);
  const csv = [cols.map((c) => esc(c.t)).join(";"), ...linhas.map((l) => cols.map((c) => esc(valor(c, l))).join(";"))].join("\n");
  if (window.OFTALMED_DEMO) {  // no site de teste o navegador bloqueia downloads: mostra o CSV para copiar
    const area = el("textarea", { class: "csv", readonly: true, rows: 12 }); area.value = csv;
    const aviso = el("p", { class: "nota", text: "Copie e cole no Excel ou Google Planilhas (separador ponto e vírgula)." });
    const copiar = el("button", { class: "primario", onclick: async () => {
      try { await navigator.clipboard.writeText(csv); aviso.textContent = "Copiado."; }
      catch { area.select(); aviso.textContent = "Selecionei o texto: use Ctrl+C."; } } }, "Copiar");
    dialogo(`CSV: ${nome}`, el("div", {}, area, aviso, copiar), [["Fechar", false]]);
  } else {
    const a = el("a", { href: URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv" })),
      download: `oftalmed_${nome}_${estado.inicio}_${estado.fim}.csv` });
    a.click();
  }
  api("/api/auditar-exportacao", { metodo: "POST", corpo: { relatorio: estado.aba, tabela: nome } }).catch(() => {});
}

function tabela(cols, linhas, { total = false, nome = "tabela" } = {}) {
  let ordem = null, asc = false;
  const corpo = el("tbody");
  const desenhar = () => {
    let ls = [...linhas];
    if (ordem) ls.sort((a, b) => { const x = a[ordem], y = b[ordem];
      return (x == null) - (y == null) || (x < y ? -1 : x > y ? 1 : 0) * (asc ? 1 : -1); });
    corpo.replaceChildren(...ls.map((l) => el("tr", {}, cols.map((c) =>
      el("td", { class: c.n ? "n" : null }, c.render ? c.render(l) : (c.f || fmt.txt)(l[c.k]))))));
  };
  const cab = el("tr", {}, cols.map((c) => el("th", { class: c.n ? "n" : null, title: "Clique para ordenar",
    onclick: () => { asc = ordem === c.k ? !asc : false; ordem = c.k; desenhar(); } }, c.t)));
  const t = el("table", {}, el("thead", {}, cab), corpo);
  if (total) {
    t.append(el("tfoot", {}, el("tr", {}, cols.map((c, i) => {
      if (i === 0) return el("td", { text: "Total" });
      if (!c.soma) return el("td");
      const s = linhas.reduce((a, l) => a + (l[c.k] || 0), 0);
      return el("td", { class: "n" }, (c.f || fmt.txt)(s));
    }))));
  }
  desenhar();
  if (!linhas.length) return el("div", { class: "vazio", text: "Nenhum registro no período e filtros escolhidos." });
  const caixa = el("div", { class: "tabela-rolagem" }, t);
  caixa._exportar = () => exportarCSV(nome, cols.filter((c) => !c.semCsv), linhas);
  return caixa;
}

function cartao(titulo, sub, ...conteudo) {
  const tabelaCsv = conteudo.flat().find((c) => c && c._exportar);
  return el("div", { class: "cartao" },
    el("div", { class: "cab-cartao" }, el("div", {}, el("h2", { text: titulo }), sub ? el("p", { class: "sub", text: sub }) : null),
      tabelaCsv ? el("button", { class: "exportar", onclick: tabelaCsv._exportar, text: "Exportar CSV" }) : null),
    ...conteudo);
}

function kpis(lista) {
  return el("div", { class: "kpis" }, lista.map(([r, v, d]) =>
    el("div", { class: "kpi" }, el("div", { class: "rot", text: r }), el("div", { class: "val", text: v }),
      d ? el("div", { class: "det", text: d }) : null)));
}

function legenda(itens) {
  return el("div", { class: "legenda" }, itens.map(([cls, t]) => el("span", {}, el("i", { class: cls }), t)));
}

// Barras horizontais (uma série; rótulo e valor direto em cada barra)
function barrasH(linhas, { rotulo, valor, f = fmt.num, dicaExtra, cls = "c1" }) {
  if (!linhas.length) return el("div", { class: "vazio", text: "Sem dados." });
  const W = 640, alt = 26, esq = 190, dir = 110, H = linhas.length * alt + 6;
  const max = Math.max(...linhas.map(valor)) || 1;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
  linhas.forEach((l, i) => {
    const y = i * alt + 4, w = Math.max(2, (valor(l) / max) * (W - esq - dir));
    svg.append(sv("text", { x: esq - 8, y: y + 14, "text-anchor": "end", class: "forte" }, rotulo(l)));
    const r = sv("rect", { x: esq, y: y + 2, width: w, height: alt - 10, rx: 3, class: cls + " marca-barra" });
    const alvo = sv("rect", { x: 0, y, width: W, height: alt, fill: "transparent" });
    const linhasDica = () => [rotulo(l), f(valor(l)), ...(dicaExtra ? dicaExtra(l) : [])];
    alvo.addEventListener("mousemove", (ev) => mostrarDica(ev, linhasDica()));
    alvo.addEventListener("mouseleave", esconderDica);
    svg.append(r, sv("text", { x: esq + w + 6, y: y + 14 }, f(valor(l))), alvo);
  });
  return el("div", { class: "grafico" }, svg);
}

// Colunas empilhadas (séries em ordem fixa de cor)
function colunasEmpilhadas(grupos, series, { f = fmt.brl0, rotuloGrupo }) {
  if (!grupos.length) return el("div", { class: "vazio", text: "Sem dados." });
  const W = 680, H = 240, esq = 56, base = H - 24, topo = 10;
  const tot = grupos.map((g) => series.reduce((a, s) => a + (g.v[s.k] || 0), 0));
  const max = Math.max(...tot, 1);
  const bruto = max / 4, mag = Math.pow(10, Math.floor(Math.log10(bruto)));
  const passo = [1, 2, 5, 10].map((m) => m * mag).find((x) => x >= bruto);
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
  for (let v = 0; v <= max; v += passo) {
    const y = base - (v / max) * (base - topo);
    svg.append(sv("line", { x1: esq, x2: W, y1: y, y2: y, class: "linha-grade" }),
      sv("text", { x: esq - 6, y: y + 4, "text-anchor": "end" }, fmt.compacto(v)));
  }
  const bw = (W - esq) / grupos.length;
  grupos.forEach((g, i) => {
    let y = base;
    const x = esq + i * bw + bw * 0.15, w = bw * 0.7;
    series.forEach((s) => {
      const v = g.v[s.k] || 0; if (!v) return;
      const h = (v / max) * (base - topo);
      y -= h;
      svg.append(sv("rect", { x, y, width: w, height: Math.max(h - 1, 0.5), class: s.cls + " marca-barra" }));
    });
    const alvo = sv("rect", { x: esq + i * bw, y: topo, width: bw, height: base - topo, fill: "transparent" });
    alvo.addEventListener("mousemove", (ev) => mostrarDica(ev, [rotuloGrupo(g), ...series.map((s) => `${s.t}: ${f(g.v[s.k] || 0)}`), `Total: ${f(tot[i])}`]));
    alvo.addEventListener("mouseleave", esconderDica);
    svg.append(alvo);
    if (grupos.length <= 14 || i % 2 === 0) svg.append(sv("text", { x: x + w / 2, y: H - 6, "text-anchor": "middle" }, rotuloGrupo(g)));
  });
  svg.append(sv("line", { x1: esq, x2: W, y1: base, y2: base, class: "eixo" }));
  return el("div", { class: "grafico" }, legenda(series.map((s) => [s.cls, s.t])), svg);
}

function statusFalta(t) {
  const c = t >= 0.15 ? ["critico", "▲ alta"] : t >= 0.10 ? ["alerta", "● atenção"] : ["bom", "✓ ok"];
  return el("span", { class: "status " + c[0] }, `${fmt.pct(t)} ${c[1]}`);
}

// ---------------- estado e filtros ----------------
const hojeISO = () => new Date().toISOString().slice(0, 10);
const estado = { eu: null, aba: null, inicio: null, fim: null, medico: "", convenio: "", lab: "", tipoLente: "" };

function periodo(p) {
  const h = new Date(); const y = h.getFullYear(), m = h.getMonth();
  const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
  if (p === "mes") return [iso(new Date(y, m, 1)), iso(h)];
  if (p === "mes_ant") return [iso(new Date(y, m - 1, 1)), iso(new Date(y, m, 0))];
  if (p === "90") return [iso(new Date(h.getTime() - 89 * 864e5)), iso(h)];
  return [iso(new Date(y, 0, 1)), iso(h)];
}
function aplicarPeriodo(p) {
  [estado.inicio, estado.fim] = periodo(p);
  $("#f-inicio").value = estado.inicio; $("#f-fim").value = estado.fim;
  document.querySelectorAll("#atalhos-periodo button").forEach((b) => b.classList.toggle("ativo", b.dataset.p === p));
  carregarAba();
}

function q(extra = {}) {
  const p = new URLSearchParams({ inicio: estado.inicio, fim: estado.fim, ...extra });
  if (estado.medico) p.set("medico", estado.medico);
  if (estado.convenio) p.set("convenio", estado.convenio);
  return p.toString();
}

// ---------------- abas ----------------
const ABAS = [
  { id: "geral", t: "Visão geral", pode: (v) => v.has("geral"), render: renderGeral },
  { id: "faturamento", t: "Faturamento por convênio", pode: (v) => v.has("faturamento"), render: renderFaturamento },
  { id: "repasse", t: "Repasse médico", pode: (v) => v.has("repasse"), render: renderRepasse },
  { id: "atendimentos", t: "Consultas e faltas", pode: (v) => v.has("atendimentos"), render: renderAtendimentos },
  { id: "exames", t: "Exames", pode: (v) => v.has("exames"), render: renderExames },
  { id: "cirurgias", t: "Cirurgias", pode: (v) => v.has("cirurgias"), render: renderCirurgias },
  { id: "recebimentos", t: "Recebimentos", pode: (v) => v.has("recebimentos") || v.has("recebimentos_proprios"), render: renderRecebimentos },
  { id: "lentes", t: "Lentes de contato", pode: (v) => v.has("lentes"), render: renderLentes, semFiltroClinico: true },
  { id: "lio", t: "Lentes intraoculares", pode: (v) => v.has("lio"), render: renderLio, semFiltroClinico: true, semPeriodo: true },
  { id: "usuarios", t: "Usuários", pode: (v) => v.has("usuarios"), render: renderUsuarios, semFiltroClinico: true, semPeriodo: true },
  { id: "auditoria", t: "Registro de acessos", pode: (v) => v.has("auditoria"), render: renderAuditoria, semFiltroClinico: true, semPeriodo: true },
];

function montarAbas() {
  const ver = new Set(estado.eu.ver);
  const visiveis = ABAS.filter((a) => a.pode(ver));
  $("#abas").replaceChildren(...visiveis.map((a) => el("button", { role: "tab", "data-aba": a.id,
    onclick: () => { estado.aba = a.id; carregarAba(); } }, a.t)));
  estado.aba = visiveis[0]?.id;
}

let geracao = 0;
async function carregarAba() {
  const aba = ABAS.find((a) => a.id === estado.aba);
  if (!aba) return;
  document.querySelectorAll("#abas button").forEach((b) => b.setAttribute("aria-selected", b.dataset.aba === aba.id));
  document.querySelectorAll(".f-medico, .f-convenio").forEach((e) => e.classList.toggle("oculto", !!aba.semFiltroClinico));
  $("#filtros").classList.toggle("oculto", !!aba.semPeriodo);
  const minha = ++geracao;
  const c = $("#conteudo");
  c.replaceChildren(el("div", { class: "vazio", text: "Carregando…" }));
  try {
    const conteudo = await aba.render();
    if (minha === geracao) c.replaceChildren(...[conteudo].flat());
  } catch (e) {
    if (minha === geracao) c.replaceChildren(el("div", { class: "cartao erro", text: e.message }));
  }
}

// ---------------- renderizações ----------------
const SERIES_CAT = [
  { k: "consulta", t: "Consultas", cls: "c1" }, { k: "exame", t: "Exames", cls: "c2" },
  { k: "cirurgia", t: "Cirurgias", cls: "c3" }, { k: "procedimento", t: "Procedimentos", cls: "c4" },
];

async function renderGeral() {
  const d = await api("/api/relatorio/geral?" + q());
  const k = d.kpis;
  const semanas = {};
  d.serie_semanal.forEach((s) => { (semanas[s.semana] ||= { inicio: s.inicio, v: {} }).v[s.categoria] = s.valor; });
  return [
    kpis([
      ["Faturamento bruto", fmt.brl0(k.bruto), "atendimentos realizados"],
      ["Imposto estimado", fmt.brl0(k.imposto), k.bruto ? fmt.pct(k.imposto / k.bruto) + " do bruto" : ""],
      ["Repasse a médicos", fmt.brl0(k.repasse_medicos), "sobre o bruto"],
      ["Parte da clínica", fmt.brl0(k.clinica), "após imposto: " + fmt.brl0(k.clinica_apos_imposto)],
      ["Consultas realizadas", fmt.num(k.consultas), `${fmt.num(k.faltas)} faltas (${fmt.pct(k.taxa_falta)})`],
      ["Exames", fmt.num(k.exames)], ["Cirurgias", fmt.num(k.cirurgias)],
      ["Recebido (maquininhas + Pix)", fmt.brl0(k.recebido_bruto), "líquido: " + fmt.brl0(k.recebido_liquido)],
      ["A conciliar", fmt.brl0(k.a_conciliar), "recebimentos sem conferência"],
    ]),
    el("div", { class: "grade-2" },
      cartao("Faturamento bruto por semana", "Por categoria. Toque ou passe o mouse sobre a barra para ver os valores.",
        colunasEmpilhadas(Object.values(semanas), SERIES_CAT, { rotuloGrupo: (g) => fmt.data(g.inicio).slice(0, 5) })),
      cartao("Faturamento bruto por convênio", null,
        barrasH(d.por_convenio, { rotulo: (l) => l.nome, valor: (l) => l.bruto, f: fmt.brl0,
          dicaExtra: (l) => [`${fmt.num(l.qtd)} atendimentos`, `Glosa: ${fmt.brl(l.glosa)}`] }))),
  ];
}

async function renderFaturamento() {
  const d = await api("/api/relatorio/faturamento?" + q());
  const cols = [
    { k: "nome", t: "Convênio" }, { k: "qtd", t: "Atendimentos", n: 1, f: fmt.num, soma: 1 },
    { k: "bruto", t: "Bruto", n: 1, f: fmt.brl, soma: 1 }, { k: "a_faturar", t: "A faturar", n: 1, f: fmt.brl, soma: 1 },
    { k: "faturado", t: "Faturado (aguardando)", n: 1, f: fmt.brl, soma: 1 },
    { k: "recebido", t: "Pago / particular", n: 1, f: fmt.brl, soma: 1 },
    { k: "glosa", t: "Glosa", n: 1, f: fmt.brl, soma: 1 }, { k: "imposto", t: "Imposto estimado", n: 1, f: fmt.brl, soma: 1 },
  ];
  const cats = {};
  d.por_convenio_categoria.forEach((r) => { (cats[r.convenio] ||= { nome: r.convenio })[r.categoria] = r.bruto; });
  return [
    cartao("Produção e faturamento por convênio", "Situação do faturamento conforme o Clinic. Imposto pela alíquota configurada.",
      tabela(cols, d.por_convenio, { total: true, nome: "faturamento_convenio" })),
    cartao("Bruto por convênio e categoria", null, tabela([
      { k: "nome", t: "Convênio" }, ...SERIES_CAT.map((s) => ({ k: s.k, t: s.t, n: 1, f: fmt.brl, soma: 1 })),
    ], Object.values(cats), { total: true, nome: "convenio_categoria" })),
  ];
}

async function renderRepasse() {
  const d = await api("/api/relatorio/repasse?" + q());
  const cols = [
    { k: "nome", t: "Médico" }, { k: "regra", t: "Regra" },
    { k: "consultas", t: "Consultas", n: 1, f: fmt.brl, soma: 1 }, { k: "exames", t: "Exames", n: 1, f: fmt.brl, soma: 1 },
    { k: "procedimentos", t: "Procedimentos", n: 1, f: fmt.brl, soma: 1 },
    { k: "cir_principal", t: "Cirurgia (principal)", n: 1, f: fmt.brl, soma: 1 },
    { k: "cir_auxiliar", t: "Cirurgia (auxiliar)", n: 1, f: fmt.brl, soma: 1 },
    { k: "total", t: "Total do repasse", n: 1, f: fmt.brl, soma: 1 },
  ];
  return [
    cartao("Repasse por médico", d.obs + " Dado restrito: visível só para diretoria e financeiro.",
      tabela(cols, d.por_medico, { total: true, nome: "repasse_medicos" })),
    cartao("Honorários de adaptação de lentes de contato", "Divisão do honorário entre médico e clínica.",
      tabela([{ k: "nome", t: "Médico" }, { k: "pedidos", t: "Pedidos", n: 1, f: fmt.num, soma: 1 },
        { k: "honorarios", t: "Honorários", n: 1, f: fmt.brl, soma: 1 }, { k: "medico", t: "Médico", n: 1, f: fmt.brl, soma: 1 },
        { k: "clinica", t: "Clínica", n: 1, f: fmt.brl, soma: 1 }], d.honorarios_lentes, { total: true, nome: "honorarios_lentes" })),
  ];
}

async function renderAtendimentos() {
  const d = await api("/api/relatorio/atendimentos?" + q());
  const cols = (rotulo) => [
    { k: "nome", t: rotulo }, { k: "agendadas", t: "Agendadas", n: 1, f: fmt.num, soma: 1 },
    { k: "realizadas", t: "Realizadas", n: 1, f: fmt.num, soma: 1 }, { k: "faltas", t: "Faltas", n: 1, f: fmt.num, soma: 1 },
    { k: "canceladas", t: "Canceladas", n: 1, f: fmt.num, soma: 1 },
    { k: "taxa_falta", t: "Taxa de falta", n: 1, render: (l) => statusFalta(l.taxa_falta), csv: (l) => l.taxa_falta },
  ];
  const faixas = ["0-11", "12-17", "18-39", "40-59", "60+"];
  const demo = faixas.map((f) => {
    const g = (s) => d.demografia.find((x) => x.faixa === f && x.sexo === s);
    const F = g("F"), M = g("M");
    return { faixa: f, F: F ? F.qtd : 0, M: M ? M.qtd : 0 };
  });
  const totalDemo = demo.reduce((a, l) => a + (l.F || 0) + (l.M || 0), 0);
  return [
    el("div", { class: "grade-2" },
      cartao("Taxa de falta por médico", "Faltas ÷ (realizadas + faltas). Cancelamentos não contam como falta.",
        barrasH(d.por_medico, { rotulo: (l) => l.nome, valor: (l) => l.taxa_falta, f: fmt.pct,
          dicaExtra: (l) => [`${fmt.num(l.faltas)} faltas de ${fmt.num(l.agendadas)} agendadas`] })),
      cartao("Perfil dos pacientes (primeiras consultas)", d.obs,
        kpis([["Crianças (0-11 anos)", fmt.num(d.criancas), totalDemo ? fmt.pct(d.criancas / totalDemo) + " das consultas" : ""]]),
        tabela([{ k: "faixa", t: "Faixa etária" }, { k: "F", t: "Feminino", n: 1, f: fmt.num, soma: 1 },
          { k: "M", t: "Masculino", n: 1, f: fmt.num, soma: 1 }], demo, { total: true, nome: "demografia" }))),
    cartao("Consultas por médico", null, tabela(cols("Médico"), d.por_medico, { total: true, nome: "consultas_medico" })),
    cartao("Consultas por convênio", null, tabela(cols("Convênio").filter((c) => c.k !== "canceladas"), d.por_convenio, { total: true, nome: "consultas_convenio" })),
  ];
}

async function renderExames() {
  const d = await api("/api/relatorio/exames?" + q());
  const tipos = {};
  d.por_tipo.forEach((r) => { (tipos[r.tipo] ||= { tipo: r.tipo, qtd: 0, bruto: 0, locais: [] }); tipos[r.tipo].qtd += r.qtd;
    tipos[r.tipo].bruto += r.bruto; tipos[r.tipo].locais.push(rot(r.local)); });
  return [
    kpis(d.por_local.map((l) => [rot(l.local), fmt.num(l.qtd) + " exames", fmt.brl0(l.bruto)])),
    el("div", { class: "grade-2" },
      cartao("Exames por tipo", "Quantidade realizada no período.",
        barrasH(Object.values(tipos).sort((a, b) => b.qtd - a.qtd), { rotulo: (l) => l.tipo, valor: (l) => l.qtd,
          dicaExtra: (l) => [fmt.brl0(l.bruto), l.locais.join(", ")] })),
      cartao("Exames por médico solicitante/executante", null,
        tabela([{ k: "nome", t: "Médico" }, { k: "qtd", t: "Exames", n: 1, f: fmt.num, soma: 1 },
          { k: "bruto", t: "Bruto", n: 1, f: fmt.brl, soma: 1 }], d.por_medico, { total: true, nome: "exames_medico" }))),
    cartao("Detalhe por tipo e local", null, tabela([{ k: "tipo", t: "Exame" }, { k: "local", t: "Local", f: rot },
      { k: "qtd", t: "Quantidade", n: 1, f: fmt.num, soma: 1 }, { k: "bruto", t: "Bruto", n: 1, f: fmt.brl, soma: 1 }],
      d.por_tipo, { total: true, nome: "exames_tipo_local" })),
  ];
}

async function renderCirurgias() {
  const d = await api("/api/relatorio/cirurgias?" + q());
  const comValor = new Set(estado.eu.ver).has("cirurgias_valores");
  const v = (col) => comValor ? [col] : [];
  return [
    el("div", { class: "grade-2" },
      cartao("Cirurgias por tipo", null, barrasH(d.por_tipo, { rotulo: (l) => l.tipo, valor: (l) => l.qtd,
        dicaExtra: (l) => comValor ? [fmt.brl0(l.bruto)] : [] })),
      cartao("Por cirurgião", "Quantas vezes como principal e como auxiliar. Repasse pela regra de divisão da equipe.",
        tabela([{ k: "nome", t: "Médico" }, { k: "principal", t: "Principal", n: 1, f: fmt.num, soma: 1 },
          { k: "auxiliar", t: "Auxiliar", n: 1, f: fmt.num, soma: 1 },
          ...v({ k: "bruto_principal", t: "Bruto (principal)", n: 1, f: fmt.brl, soma: 1 }),
          ...v({ k: "repasse", t: "Repasse total", n: 1, f: fmt.brl, soma: 1 })], d.por_cirurgiao, { total: true, nome: "cirurgioes" }))),
    cartao("Cirurgias recentes", "Sem identificação de paciente.",
      tabela([{ k: "data", t: "Data", f: fmt.data }, { k: "tipo", t: "Cirurgia" }, { k: "convenio", t: "Convênio" },
        { k: "equipe", t: "Equipe" }, ...v({ k: "bruto", t: "Bruto", n: 1, f: fmt.brl })], d.recentes, { nome: "cirurgias_recentes" })),
  ];
}

function formRecebimento() {
  const soCirurgia = estado.eu.perfil === "cirurgias";
  const msg = el("span", { class: "msg" });
  const parcelas = el("input", { name: "parcelas", type: "number", min: 2, max: 18, value: 2 });
  const mod = el("select", { name: "modalidade", onchange: () => parcelas.parentElement.classList.toggle("oculto", mod.value !== "parcelado") },
    ["debito", "credito", "parcelado"].map((m) => el("option", { value: m }, rot(m))));
  const meio = el("select", { name: "meio", onchange: () => { mod.disabled = ["Pix", "Dinheiro"].includes(meio.value);
    parcelas.parentElement.classList.toggle("oculto", mod.disabled || mod.value !== "parcelado"); } },
    ["Pix", "Cielo", "Itaú", "Stone", "Dinheiro"].map((m) => el("option", { value: m }, m)));
  mod.disabled = true;
  const f = el("form", { class: "lancamento", onsubmit: async (ev) => {
    ev.preventDefault();
    const dados = Object.fromEntries(new FormData(f));
    dados.meio = meio.value; dados.modalidade = mod.value;
    try {
      const r = await api("/api/recebimentos", { metodo: "POST", corpo: dados });
      msg.className = "msg ok"; msg.textContent = `Lançado. Taxa estimada: ${fmt.brl(r.taxa)}.`;
      f.reset(); f.querySelector("[name=data]").value = hojeISO(); setTimeout(carregarAba, 900);
    } catch (e) { msg.className = "msg erro"; msg.textContent = e.message; }
  } },
    el("label", {}, "Data", el("input", { name: "data", type: "date", value: hojeISO(), required: true })),
    el("label", {}, "Meio", meio), el("label", {}, "Modalidade", mod), el("label", { class: "oculto", id: "rot-parcelas" }, "Parcelas", parcelas),
    el("label", {}, "Valor (R$)", el("input", { name: "valor", type: "number", step: "0.01", min: "0.01", required: true })),
    el("label", {}, "Categoria", el("select", { name: "categoria" },
      (soCirurgia ? ["cirurgia"] : ["cirurgia", "consulta", "exame", "lentes", "outros"]).map((c) => el("option", { value: c }, rot(c))))),
    el("label", {}, "Descrição (sem nome de paciente)", el("input", { name: "descricao", maxlength: 200, size: 30 })),
    el("button", { class: "primario", type: "submit" }, "Lançar"), msg);
  return cartao("Lançar recebimento", "Para entradas que não passam pelo Clinic ou que precisam ser registradas à mão (Pix, cartão). Não digite nome, CPF ou telefone de paciente.", f);
}

async function renderRecebimentos() {
  const d = await api("/api/relatorio/recebimentos?" + q());
  const lancar = new Set(estado.eu.lancar);
  const conciliar = lancar.has("conciliar");
  const proprio = !new Set(estado.eu.ver).has("recebimentos");
  const partes = [];
  if (lancar.has("recebimentos")) partes.push(formRecebimento());
  if (!proprio) {
    partes.push(el("div", { class: "grade-2" },
      cartao("Recebido por meio", "Valor bruto. Taxas estimadas pelas tarifas configuradas.",
        barrasH(d.por_meio, { rotulo: (l) => l.meio, valor: (l) => l.bruto, f: fmt.brl0,
          dicaExtra: (l) => [`Taxa: ${fmt.brl(l.taxa)}`, `Líquido: ${fmt.brl(l.liquido)}`, `A conciliar: ${fmt.brl(l.a_conciliar)}`] })),
      cartao("Resumo por meio", null, tabela([{ k: "meio", t: "Meio" }, { k: "qtd", t: "Qtd.", n: 1, f: fmt.num, soma: 1 },
        { k: "bruto", t: "Bruto", n: 1, f: fmt.brl, soma: 1 }, { k: "taxa", t: "Taxa", n: 1, f: fmt.brl, soma: 1 },
        { k: "liquido", t: "Líquido", n: 1, f: fmt.brl, soma: 1 }, { k: "a_conciliar", t: "A conciliar", n: 1, f: fmt.brl, soma: 1 }],
        d.por_meio, { total: true, nome: "recebimentos_meio" }))));
    partes.push(el("div", { class: "grade-2" },
      cartao("Por modalidade", null, tabela([{ k: "meio", t: "Meio" }, { k: "modalidade", t: "Modalidade", f: rot },
        { k: "qtd", t: "Qtd.", n: 1, f: fmt.num, soma: 1 }, { k: "bruto", t: "Bruto", n: 1, f: fmt.brl, soma: 1 },
        { k: "taxa", t: "Taxa", n: 1, f: fmt.brl, soma: 1 }], d.por_modalidade, { total: true, nome: "recebimentos_modalidade" })),
      cartao("Origem do lançamento", "Clinic × lançado à mão.", tabela([{ k: "origem", t: "Origem", f: rot },
        { k: "categoria", t: "Categoria", f: rot }, { k: "qtd", t: "Qtd.", n: 1, f: fmt.num, soma: 1 },
        { k: "bruto", t: "Bruto", n: 1, f: fmt.brl, soma: 1 }], d.por_origem, { total: true, nome: "recebimentos_origem" }))));
  }
  partes.push(cartao(proprio ? "Meus lançamentos" : "Lançamentos manuais e pendentes de conciliação",
    "Até 100 registros mais recentes.",
    tabela([{ k: "data", t: "Data", f: fmt.data }, { k: "meio", t: "Meio" }, { k: "modalidade", t: "Modalidade", f: rot },
      { k: "valor_bruto", t: "Bruto", n: 1, f: fmt.brl, soma: 1 }, { k: "taxa", t: "Taxa", n: 1, f: fmt.brl, soma: 1 },
      { k: "categoria", t: "Categoria", f: rot }, { k: "descricao", t: "Descrição" }, { k: "origem", t: "Origem", f: rot },
      { k: "lancado_por", t: "Lançado por" },
      { k: "conciliado", t: "Conciliado", semCsv: false, csv: (l) => l.conciliado ? "sim" : "não", render: (l) => l.conciliado
        ? el("span", { class: "status bom", text: "✓ sim" })
        : conciliar ? el("button", { class: "acao", text: "Marcar conferido", onclick: async () => {
            await api(`/api/recebimentos/${l.id}/conciliar`, { metodo: "POST", corpo: {} }); carregarAba(); } })
        : el("span", { class: "status alerta", text: "● pendente" }) }],
      d.lancamentos, { total: true, nome: "lancamentos" })));
  return partes;
}

async function renderLentes() {
  const d = await api("/api/relatorio/lentes?" + q({ laboratorio: estado.lab, tipo: estado.tipoLente }));
  const lancar = new Set(estado.eu.lancar).has("lentes");
  const selLab = el("select", { onchange: () => { estado.lab = selLab.value; carregarAba(); } },
    el("option", { value: "" }, "Todos os laboratórios"), d.laboratorios.map((l) => el("option", { value: l.id, selected: l.id === estado.lab }, l.nome)));
  const selTipo = el("select", { onchange: () => { estado.tipoLente = selTipo.value; carregarAba(); } },
    el("option", { value: "" }, "Todos os tipos"), d.tipos.map((t) => el("option", { value: t, selected: t === estado.tipoLente }, t)));
  const filtros = el("div", { class: "filtros" }, el("label", {}, "Laboratório", selLab), el("label", {}, "Tipo de lente", selTipo));
  const alertas = d.estoque.filter((e) => e.alerta).length;
  const tot = d.resumo.reduce((a, r) => ({ venda: a.venda + r.venda_lentes, margem: a.margem + r.margem_lentes,
    hm: a.hm + r.honorario_medico, hc: a.hc + r.honorario_clinica }), { venda: 0, margem: 0, hm: 0, hc: 0 });
  const partes = [filtros, kpis([
    ["Venda de lentes", fmt.brl0(tot.venda), "margem da clínica: " + fmt.brl0(tot.margem)],
    ["Honorário — médico", fmt.brl0(tot.hm)], ["Honorário — clínica", fmt.brl0(tot.hc)],
    ["Itens com estoque baixo", fmt.num(alertas), "saldo ≤ mínimo"],
    ["Pedidos em aberto", fmt.num(d.pedidos.filter((p) => ["solicitado", "a_caminho"].includes(p.status)).length)],
  ])];
  if (lancar) partes.push(formLentes(d.produtos));
  partes.push(cartao("Estoque", "Saldo atual (independe do período).", tabela([
    { k: "laboratorio", t: "Laboratório" }, { k: "produto", t: "Produto" }, { k: "tipo", t: "Tipo" }, { k: "descarte", t: "Descarte" },
    { k: "saldo", t: "Saldo", n: 1, f: fmt.num, soma: 1 }, { k: "a_caminho", t: "A caminho", n: 1, f: fmt.num, soma: 1 },
    { k: "estoque_minimo", t: "Mínimo", n: 1, f: fmt.num },
    { k: "alerta", t: "Situação", render: (l) => l.alerta ? el("span", { class: "status critico", text: "▼ repor" }) : el("span", { class: "status bom", text: "✓ ok" }),
      csv: (l) => l.alerta ? "repor" : "ok" }], d.estoque, { total: true, nome: "estoque_lc" })));
  partes.push(cartao("Resumo por laboratório e tipo", "Pedidos no período (exceto cancelados).", tabela([
    { k: "laboratorio", t: "Laboratório" }, { k: "tipo", t: "Tipo" }, { k: "pedidos", t: "Pedidos", n: 1, f: fmt.num, soma: 1 },
    { k: "caixas", t: "Caixas", n: 1, f: fmt.num, soma: 1 }, { k: "venda_lentes", t: "Venda", n: 1, f: fmt.brl, soma: 1 },
    { k: "custo_lentes", t: "Custo", n: 1, f: fmt.brl, soma: 1 }, { k: "margem_lentes", t: "Margem", n: 1, f: fmt.brl, soma: 1 },
    { k: "honorario_medico", t: "Honorário médico", n: 1, f: fmt.brl, soma: 1 },
    { k: "honorario_clinica", t: "Honorário clínica", n: 1, f: fmt.brl, soma: 1 }], d.resumo, { total: true, nome: "resumo_lc" })));
  const proximo = { solicitado: "a_caminho", a_caminho: "recebido", recebido: "entregue" };
  partes.push(cartao("Pedidos", "Até 200 mais recentes no período.", tabela([
    { k: "data", t: "Data", f: fmt.data }, { k: "laboratorio", t: "Laboratório" }, { k: "produto", t: "Produto" }, { k: "tipo", t: "Tipo" },
    { k: "quantidade", t: "Qtd.", n: 1, f: fmt.num, soma: 1 }, { k: "valor_lente", t: "Valor lentes", n: 1, f: fmt.brl, soma: 1 },
    { k: "honorario_medico", t: "Honorário", n: 1, f: fmt.brl, soma: 1 }, { k: "medico", t: "Médico" },
    { k: "status", t: "Status", f: rot }, ...(lancar ? [{ k: "_acao", t: "", semCsv: true, render: (l) => proximo[l.status]
      ? el("button", { class: "acao", onclick: async () => { await api(`/api/lentes/${l.id}/status`, { metodo: "POST", corpo: { status: proximo[l.status] } }); carregarAba(); } },
        "→ " + rot(proximo[l.status])) : "" }] : [])], d.pedidos, { nome: "pedidos_lc" })));
  partes.push(cartao("Pacotes por laboratório", null, tabela([{ k: "laboratorio", t: "Laboratório" }, { k: "descricao", t: "Pacote" },
    { k: "qtd_caixas", t: "Caixas", n: 1, f: fmt.num }, { k: "preco", t: "Preço", n: 1, f: fmt.brl }], d.pacotes, { nome: "pacotes_lc" })));
  return partes;
}

function formLentes(produtos) {
  const msg = el("span", { class: "msg" });
  const opProd = () => el("select", { name: "produto_id" }, produtos.map((p) => el("option", { value: p.id }, `${p.laboratorio} · ${p.nome} (${p.tipo})`)));
  const enviar = (url, f) => async (ev) => {
    ev.preventDefault();
    try { await api(url, { metodo: "POST", corpo: Object.fromEntries(new FormData(f)) });
      msg.className = "msg ok"; msg.textContent = "Registrado."; setTimeout(carregarAba, 700);
    } catch (e) { msg.className = "msg erro"; msg.textContent = e.message; }
  };
  const fp = el("form", { class: "lancamento" },
    el("label", {}, "Produto", opProd()), el("label", {}, "Qtd. caixas", el("input", { name: "quantidade", type: "number", min: 1, value: 1, required: true })),
    el("label", {}, "Valor das lentes (vazio = tabela)", el("input", { name: "valor_lente", type: "number", step: "0.01", min: 0 })),
    el("label", {}, "Honorário de adaptação", el("input", { name: "honorario_medico", type: "number", step: "0.01", min: 0, value: 0 })),
    el("label", {}, "Médico", el("select", { name: "medico_id" }, el("option", { value: "" }, "—"),
      FILTROS.medicos.map((m) => el("option", { value: m.id }, m.nome)))),
    el("button", { class: "primario", type: "submit" }, "Novo pedido"));
  fp.addEventListener("submit", enviar("/api/lentes/pedido", fp));
  const fe = el("form", { class: "lancamento" },
    el("label", {}, "Produto", opProd()), el("label", {}, "Quantidade (+ entrada / − saída)", el("input", { name: "quantidade", type: "number", required: true })),
    el("label", {}, "Motivo", el("input", { name: "motivo", maxlength: 100, placeholder: "Ex.: venda pronta-entrega, inventário" })),
    el("button", { class: "primario", type: "submit" }, "Movimentar estoque"), msg);
  fe.addEventListener("submit", enviar("/api/lentes/estoque", fe));
  return cartao("Lançar lentes de contato", "Pedido ao laboratório e movimentação de estoque.", fp, el("hr", {}), fe);
}

async function renderLio() {
  const d = await api("/api/relatorio/lio");
  const lancar = new Set(estado.eu.lancar).has("lio");
  const hoje = hojeISO();
  const cont = (s) => d.itens.filter((i) => i.situacao === s).length;
  const atrasadas = d.itens.filter((i) => i.situacao === "a_caminho" && i.previsao_chegada && i.previsao_chegada < hoje).length;
  const tipos = [...new Set(d.resumo.map((r) => r.tipo))];
  const resumo = tipos.map((t) => { const o = { tipo: t };
    ["em_estoque", "consignada", "a_caminho"].forEach((s) => o[s] = (d.resumo.find((r) => r.tipo === t && r.situacao === s) || {}).qtd || 0); return o; });
  const partes = [kpis([["Em estoque", fmt.num(cont("em_estoque"))], ["Consignadas", fmt.num(cont("consignada"))],
    ["A caminho", fmt.num(cont("a_caminho")), atrasadas ? `${atrasadas} com previsão vencida` : "nenhuma atrasada"],
    ["Utilizadas (30 dias)", fmt.num(d.utilizadas_30d)], ["Última atualização", fmt.data(d.atualizado_em), (d.atualizado_em || "").slice(11, 16)]])];
  if (lancar) partes.push(formLio());
  partes.push(cartao("Disponibilidade por tipo", null, tabela([{ k: "tipo", t: "Tipo" }, { k: "em_estoque", t: "Em estoque", n: 1, f: fmt.num, soma: 1 },
    { k: "consignada", t: "Consignada", n: 1, f: fmt.num, soma: 1 }, { k: "a_caminho", t: "A caminho", n: 1, f: fmt.num, soma: 1 }], resumo, { total: true, nome: "lio_resumo" })));
  partes.push(cartao("Lentes na clínica e a caminho", "Ordenado: a caminho primeiro (por previsão), depois estoque por tipo e dioptria.", tabela([
    { k: "situacao", t: "Situação", render: (l) => l.situacao === "a_caminho" && l.previsao_chegada && l.previsao_chegada < hoje
      ? el("span", { class: "status critico", text: "▲ atrasada" }) : rot(l.situacao), csv: (l) => rot(l.situacao) },
    { k: "previsao_chegada", t: "Previsão", f: fmt.data }, { k: "fabricante", t: "Fabricante" }, { k: "modelo", t: "Modelo" },
    { k: "tipo", t: "Tipo" }, { k: "dioptria", t: "Dioptria", n: 1, f: (v) => (v > 0 ? "+" : "") + v.toLocaleString("pt-BR", { minimumFractionDigits: 1 }) + " D" },
    ...(lancar ? [{ k: "_a", t: "", semCsv: true, render: (l) => el("span", {},
      ...(l.situacao === "a_caminho" ? [["em_estoque", "Chegou"]] : [["utilizada", "Utilizada"], ["devolvida", "Devolvida"]]).map(([s, t]) =>
        el("button", { class: "acao", onclick: async () => { await api(`/api/lio/${l.id}/situacao`, { metodo: "POST", corpo: { situacao: s } }); carregarAba(); } }, t))) }] : []),
  ], d.itens, { nome: "lio_itens" })));
  return partes;
}

function formLio() {
  const msg = el("span", { class: "msg" });
  const f = el("form", { class: "lancamento", onsubmit: async (ev) => {
    ev.preventDefault();
    try { await api("/api/lio", { metodo: "POST", corpo: Object.fromEntries(new FormData(f)) });
      msg.className = "msg ok"; msg.textContent = "Registrado."; setTimeout(carregarAba, 700);
    } catch (e) { msg.className = "msg erro"; msg.textContent = e.message; } } },
    el("label", {}, "Fabricante", el("input", { name: "fabricante", required: true, size: 14 })),
    el("label", {}, "Modelo", el("input", { name: "modelo", required: true, size: 12 })),
    el("label", {}, "Tipo", el("select", { name: "tipo" }, ["Monofocal", "Tórica", "Multifocal", "EDOF"].map((t) => el("option", {}, t)))),
    el("label", {}, "Dioptria", el("input", { name: "dioptria", type: "number", step: "0.5", required: true, size: 6 })),
    el("label", {}, "Qtd.", el("input", { name: "quantidade", type: "number", min: 1, max: 50, value: 1 })),
    el("label", {}, "Situação", el("select", { name: "situacao" }, ["a_caminho", "em_estoque", "consignada"].map((s) => el("option", { value: s }, rot(s))))),
    el("label", {}, "Previsão de chegada", el("input", { name: "previsao_chegada", type: "date" })),
    el("button", { class: "primario", type: "submit" }, "Registrar LIO"), msg);
  return cartao("Registrar lente intraocular", "Pedido feito, lente que chegou ou consignada.", f);
}

async function renderAuditoria() {
  const d = await api("/api/relatorio/auditoria");
  return cartao("Registro de acessos", "Últimos 300 eventos: logins, consultas, exportações e lançamentos. Visível só para a diretoria.",
    tabela([{ k: "ts", t: "Quando", f: (v) => fmt.data(v) + " " + v.slice(11, 16) }, { k: "login", t: "Usuário" },
      { k: "acao", t: "Ação" }, { k: "recurso", t: "Recurso" }, { k: "detalhe", t: "Detalhe" }, { k: "ip", t: "IP" }],
    d.registros, { nome: "auditoria" }));
}

function caixaSenha(login, senha, texto) {
  return el("div", { class: "senha-temp", role: "status" },
    el("div", {}, el("strong", { text: texto })),
    el("div", {}, "Login: ", el("code", { text: login }), "  Senha temporária: ", el("code", { text: senha })),
    el("p", { class: "nota", text: "Anote e entregue pessoalmente; ela não será mostrada de novo. A pessoa terá de criar uma senha nova no primeiro acesso. Não envie por e-mail ou WhatsApp junto com o login." }));
}

async function renderUsuarios() {
  const d = await api("/api/usuarios");
  const aviso = el("div");
  const acao = async (login, a, extra = {}) => {
    try {
      const r = await api("/api/usuarios/acao", { metodo: "POST", corpo: { login, acao: a, ...extra } });
      if (r.senha_temporaria) {
        const novo = await renderUsuarios();
        novo[0].append(caixaSenha(login, r.senha_temporaria, "Senha redefinida."));
        $("#conteudo").replaceChildren(...novo);
      } else carregarAba();
    } catch (e) { aviso.className = "erro"; aviso.textContent = e.message; aviso.scrollIntoView({ block: "center" }); }
  };
  const msg = el("span", { class: "msg" });
  const resultado = el("div");
  const f = el("form", { class: "lancamento", onsubmit: async (ev) => {
    ev.preventDefault();
    try {
      const r = await api("/api/usuarios", { metodo: "POST", corpo: Object.fromEntries(new FormData(f)) });
      f.reset(); msg.textContent = "";
      const novo = await renderUsuarios();
      novo[0].append(caixaSenha(r.login, r.senha_temporaria, "Usuário criado."));
      $("#conteudo").replaceChildren(...novo);
    } catch (e) { msg.className = "msg erro"; msg.textContent = e.message; }
  } },
    el("label", {}, "Login", el("input", { name: "login", required: true, maxlength: 30, pattern: "[a-z0-9._\\-]{3,30}",
      title: "3 a 30 letras minúsculas, números, ponto, hífen ou sublinhado", autocomplete: "off" })),
    el("label", {}, "Nome", el("input", { name: "nome", required: true, maxlength: 80, size: 28 })),
    el("label", {}, "Perfil", el("select", { name: "perfil" }, d.perfis.map((p) => el("option", { value: p.id, selected: p.id === "financeiro" }, p.nome)))),
    el("button", { class: "primario", type: "submit" }, "Criar usuário"), msg);
  const situacao = (u) => !u.ativo ? el("span", { class: "status critico", text: "■ inativo" })
    : u.bloqueado ? el("span", { class: "status critico", text: "▲ bloqueado" })
    : u.trocar_senha ? el("span", { class: "status alerta", text: "● troca de senha pendente" })
    : el("span", { class: "status bom", text: "✓ ativo" });
  const cols = [
    { k: "login", t: "Login" }, { k: "nome", t: "Nome" },
    { k: "perfil", t: "Perfil", csv: (u) => u.perfil, render: (u) => {
      const sel = el("select", { "aria-label": "Perfil de " + u.login, disabled: u.login === estado.eu.login || !u.ativo,
        onchange: async () => { if (await confirmar(`Mudar o perfil de ${u.login}? A sessão atual dessa pessoa será encerrada.`)) acao(u.login, "perfil", { perfil: sel.value }); else sel.value = u.perfil; } },
        d.perfis.map((p) => el("option", { value: p.id, selected: p.id === u.perfil }, p.nome)));
      return sel; } },
    { k: "ativo", t: "Situação", render: situacao, csv: (u) => u.ativo ? "ativo" : "inativo" },
    { k: "ultimo_acesso", t: "Último acesso", f: (v) => v ? fmt.data(v) + " " + v.slice(11, 16) : "nunca" },
    { k: "_a", t: "Ações", semCsv: true, render: (u) => el("span", {},
      el("button", { class: "acao", onclick: async () => (await confirmar(`Gerar nova senha temporária para ${u.login}?`)) && acao(u.login, "redefinir_senha") }, "Redefinir senha"), " ",
      u.bloqueado ? el("button", { class: "acao", onclick: () => acao(u.login, "desbloquear") }, "Desbloquear") : "", " ",
      u.login === estado.eu.login ? "" : u.ativo
        ? el("button", { class: "acao", onclick: async () => (await confirmar(`Desativar ${u.login}? A pessoa perde o acesso na hora.`)) && acao(u.login, "desativar") }, "Desativar")
        : el("button", { class: "acao", onclick: () => acao(u.login, "reativar") }, "Reativar")) },
  ];
  return [
    cartao("Novo usuário", "Uma conta por pessoa, nunca compartilhada. O sistema gera uma senha temporária, e a pessoa troca no primeiro acesso.", f, resultado),
    cartao("Usuários", "Mudanças de perfil, desativações e redefinições ficam no registro de acessos.", aviso,
      tabela(cols, d.usuarios, { nome: "usuarios" })),
  ];
}

// ---------------- troca de senha ----------------
function mostrarTrocaSenha(obrigatoria) {
  $("#app").classList.add("oculto"); $("#login").classList.add("oculto");
  $("#troca-senha").classList.remove("oculto");
  $("#troca-motivo").textContent = obrigatoria
    ? "Este é seu primeiro acesso (ou sua senha foi redefinida). Crie uma senha pessoal para continuar."
    : "Escolha uma senha nova.";
  $("#cancelar-senha").classList.toggle("oculto", obrigatoria);
  $("#senha-erro").textContent = "";
  $("#form-senha [name=atual]").focus();
}
$("#form-senha").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const d = Object.fromEntries(new FormData(ev.target));
  if (d.nova !== d.repetir) { $("#senha-erro").textContent = "As senhas novas não conferem."; return; }
  try {
    await api("/api/minha-senha", { metodo: "POST", corpo: { atual: d.atual, nova: d.nova } });
    ev.target.reset(); $("#troca-senha").classList.add("oculto"); iniciar();
  } catch (e) { $("#senha-erro").textContent = e.message; }
});
$("#cancelar-senha").addEventListener("click", () => { $("#troca-senha").classList.add("oculto"); $("#app").classList.remove("oculto"); });
$("#trocar-senha").addEventListener("click", () => mostrarTrocaSenha(false));

// ---------------- início ----------------
let FILTROS = { medicos: [], convenios: [] };

function mostrarLogin() {
  $("#app").classList.add("oculto"); $("#troca-senha").classList.add("oculto"); $("#login").classList.remove("oculto");
  if (window.OFTALMED_INFO_LOGIN) window.OFTALMED_INFO_LOGIN($("#info-teste"));
}

async function iniciar() {
  try { estado.eu = await api("/api/eu", { semRedirecionar: true }); }
  catch (e) { mostrarLogin(); if (e.semConexao) $("#login-erro").textContent = e.message; return; }
  if (estado.eu.trocar_senha) return mostrarTrocaSenha(true);
  $("#login").classList.add("oculto"); $("#app").classList.remove("oculto");
  $("#usuario-nome").textContent = estado.eu.nome; $("#usuario-perfil").textContent = estado.eu.perfil_nome;
  FILTROS = await api("/api/filtros");
  $("#f-medico").replaceChildren(el("option", { value: "" }, "Todos"), FILTROS.medicos.map((m) => el("option", { value: m.id }, m.nome)));
  $("#f-convenio").replaceChildren(el("option", { value: "" }, "Todos"), FILTROS.convenios.map((c) => el("option", { value: c.id }, c.nome)));
  const s = FILTROS.sincronizacao[0];
  $("#sinc").textContent = s ? `Última sincronização: ${fmt.data(s.ultima_execucao)} ${s.ultima_execucao.slice(11, 16)} (${s.fonte})` : "";
  $("#aviso-exemplo").classList.toggle("oculto", !(s && s.fonte === "exemplo"));
  montarAbas();
  aplicarPeriodo("mes_ant");
}

$("#form-login").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const dados = Object.fromEntries(new FormData(ev.target));
  try { await api("/api/login", { metodo: "POST", corpo: dados, semRedirecionar: true }); ev.target.reset(); $("#login-erro").textContent = ""; iniciar(); }
  catch (e) { $("#login-erro").textContent = e.message; }
});
$("#sair").addEventListener("click", async () => { await api("/api/logout", { metodo: "POST", corpo: {} }).catch(() => {}); location.reload(); });
document.querySelectorAll("#atalhos-periodo button").forEach((b) => b.addEventListener("click", () => aplicarPeriodo(b.dataset.p)));
$("#f-inicio").addEventListener("change", (e) => { estado.inicio = e.target.value; document.querySelectorAll("#atalhos-periodo button").forEach((b) => b.classList.remove("ativo")); carregarAba(); });
$("#f-fim").addEventListener("change", (e) => { estado.fim = e.target.value; document.querySelectorAll("#atalhos-periodo button").forEach((b) => b.classList.remove("ativo")); carregarAba(); });
$("#f-medico").addEventListener("change", (e) => { estado.medico = e.target.value; carregarAba(); });
$("#f-convenio").addEventListener("change", (e) => { estado.convenio = e.target.value; carregarAba(); });
// ---------------- app instalável (PWA) ----------------
const ehIOS = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const instalado = () => window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
let pedidoInstalacao = null;
const botoesInstalar = () => document.querySelectorAll(".botao-instalar");
function mostrarBotoesInstalar(sim) { botoesInstalar().forEach((b) => b.classList.toggle("oculto", !sim)); }

function instrucoesIOS() {
  const passo = (n, ...t) => el("li", {}, el("strong", { text: n + ". " }), ...t);
  const naoSafari = /crios|fxios|edgios/i.test(navigator.userAgent);
  dialogo("Instalar no iPhone", el("div", {},
    naoSafari ? el("p", { class: "nota", text: "Se o menu Compartilhar não mostrar a opção, abra este endereço no Safari." }) : null,
    el("ol", { class: "passos" },
      passo(1, "Toque no botão Compartilhar (quadrado com seta para cima), na barra do navegador."),
      passo(2, "Role a lista e toque em “Adicionar à Tela de Início”."),
      passo(3, "Confirme o nome “Oftalmed” e toque em “Adicionar”.")),
    el("p", { class: "nota", text: "O app abre em tela cheia, como um aplicativo. Os dados continuam no servidor da clínica: nada de financeiro fica guardado no aparelho." })),
    [["Entendi", true, "primario"]]);
}

botoesInstalar().forEach((b) => b.addEventListener("click", async () => {
  if (pedidoInstalacao) {
    pedidoInstalacao.prompt();
    const { outcome } = await pedidoInstalacao.userChoice;
    if (outcome === "accepted") mostrarBotoesInstalar(false);
    pedidoInstalacao = null;
  } else if (ehIOS) instrucoesIOS();
}));
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); pedidoInstalacao = e; mostrarBotoesInstalar(true); });
window.addEventListener("appinstalled", () => mostrarBotoesInstalar(false));
if (ehIOS && !instalado()) mostrarBotoesInstalar(true);
if (instalado()) document.documentElement.classList.add("app-instalado");

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("sw.js").catch(() => {});  // em janelas que não permitem, segue sem
}

(window.OFTALMED_PRONTO || Promise.resolve()).then(iniciar);
