"use strict";
const $ = (i) => document.getElementById(i);
let def, v3d, espera;
const GRUPOS = {solo: "Solo", blocos: "Blocos", sapata: "Concreto", armadura: "Armadura", sobrecarga: "Sobrecarga"};
const esc = (s) => String(s).replace(/[&<>"]/g, (m) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[m]));
const br = (v, n = 2) => Number(v).toLocaleString("pt-BR", {minimumFractionDigits: n, maximumFractionDigits: n});
const num = (s) => s.trim() === "" ? null : Number(s.trim().replace(",", "."));
const txt = (v) => v == null ? "" : String(v).replace(".", ",");

async function api(u, d) {
  const r = await fetch(u, d ? {method: "POST", body: JSON.stringify(d)} : {});
  const j = await r.json();
  if (!r.ok) throw Error(j.erro);
  return j;
}
// figura de cada forma de muro, no estilo do quadro Geometry
function iconeMuro(f) {
  const dois = f.startsWith("dois"), dente = f.endsWith("dente");
  const st = 'stroke="#333" stroke-width="1"';
  return `<svg viewBox="0 0 54 46" width="54" height="46"><path d="M20 4h6v${dois ? "14h5v14" : "28"}h-${dois ? 11 : 6}z" fill="#d9897f" ${st}/>`
    + `<path d="M6 32h42v7h${dente ? "-9v5h-7v-5h-26" : "-42"}z" fill="#bfc3c9" ${st}/></svg>`;
}
function figuras(sel, icone) {
  const div = document.createElement("div");
  div.className = "figuras";
  const marca = () => [...div.children].forEach((b) => { b.classList.toggle("ativa", b.value === sel.value); b.setAttribute("aria-pressed", b.value === sel.value); });
  for (const o of sel.options) {
    const b = document.createElement("button");
    b.type = "button"; b.value = o.value; b.title = o.text; b.setAttribute("aria-label", o.text); b.innerHTML = icone(o.value);
    b.onclick = () => { sel.value = o.value; sel.dispatchEvent(new Event("change", {bubbles: true})); };
    div.append(b);
  }
  sel.addEventListener("change", marca); sel.before(div); marca();
}
function condicionais() {
  for (const [k, [op, vals]] of Object.entries(def.quando)) $(k).closest(".campo").hidden = !vals.includes($(op).value);
}
// desenho esquemático: cada cota é uma caixa ligada ao campo do formulário
const ROT = {bp: "v1", bt: "v2", hs: "xx", n_fiadas: "fiadas", n2: "fiadas t2", ter_s: "1 :"};
function croqui(m, faltam) {
  const [x1, x2, topo, fundo] = m.limites, W = 960, Hh = 560, F = 34;
  const mE = 30, mD = 90, mT = 86, mB = 14;
  const e = Math.min((W - mE - mD) / (x2 - x1), (Hh - mT - mB) / (fundo - topo));
  const x0 = mE + (W - mE - mD - e * (x2 - x1)) / 2;
  const X = (x) => x0 + (x - x1) * e, Z = (z) => mT + (z - topo) * e;
  const pol = (p, cor, l) => `<polygon points="${p.map(([x, z]) => X(x).toFixed(1) + "," + Z(z).toFixed(1)).join(" ")}" fill="${cor}" stroke="#444" stroke-width="${l}"/>`;
  let s = `<svg viewBox="0 0 ${W} ${Hh}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Seção do muro com as cotas">`;
  s += m.solo.map(([c, p]) => pol(p, c, .3)).join("") + m.muro.map(([c, p]) => pol(p, c, .9)).join("");
  s += `<polyline points="${m.terreno.map(([x, z]) => X(x).toFixed(1) + "," + Z(z).toFixed(1)).join(" ")}" fill="none" stroke="#7a5b16" stroke-width="1.6"/>`;
  if (m.zw !== null) s += `<line x1="${X(m.xm)}" x2="${X(x2)}" y1="${Z(m.zw)}" y2="${Z(m.zw)}" stroke="#1f77ff" stroke-width="1.3" stroke-dasharray="7 4"/>`;
  if (m.zwf != null) s += `<line x1="${X(x1)}" x2="${X(0)}" y1="${Z(m.zwf)}" y2="${Z(m.zwf)}" stroke="#1f77ff" stroke-width="1.3" stroke-dasharray="7 4"/><line x1="${X(0)}" x2="${X(m.xm)}" y1="${Z(m.zwf)}" y2="${Z(m.zw)}" stroke="#1f77ff" stroke-width="1.3" stroke-dasharray="7 4"/>`;
  const cx = [];
  for (const [campo, tipo, a, b, base, fila] of m.cotas) {
    const un = def.campos.find((c) => c[0] === campo)?.[3], rot = ROT[campo] ?? campo.replace("ter_", "");
    const cota = {campo, rot: campo === "ter_s" ? rot : rot + " =", un: un === "–" ? "" : un};
    if (tipo === "h") {
      const y = fila > 0 ? Z(base) + 22 + (fila - 1) * F : Z(base) - 24;
      s += Cotas.linha(X(a), y, X(b), y, [[X(a), Z(base), X(a), y], [X(b), Z(base), X(b), y]]);
      cx.push({...cota, x: X((a + b) / 2), y: y + (fila > 0 ? 13 : -13), larg: X(b) - X(a)});
    } else if (tipo === "v") {
      const x = fila > 0 ? X(base) - 18 - (fila - 1) * 78 : X(base) + 14;
      const d = base === x2 && campo === "zw" ? X(x2) + 12 : x;
      s += Cotas.linha(d, Z(a), d, Z(b), base === 0 ? [[d, Z(a), X(base), Z(a)], [d, Z(b), X(base), Z(b)]] : []);
      const dir = d !== x || fila < 0;
      cx.push({...cota, x: d + (dir ? 6 : -6), y: (Z(a) + Z(b)) / 2, alinha: dir ? "esq" : "dir"});
    } else cx.push({...cota, x: (X(a[0]) + X(b[0])) / 2, y: (Z(a[1]) + Z(b[1])) / 2 + 16});
  }
  // caixas vizinhas mais largas que a cota: alterna a altura para não encostar
  const linhas = {};
  for (const c of cx) if (c.larg !== undefined) (linhas[Math.round(c.y)] ??= []).push(c);
  for (const l of Object.values(linhas)) l.sort((a, b) => a.x - b.x).forEach((c, i) => {
    const ant = l[i - 1];
    if (ant && !ant.desceu && c.x - ant.x < 84) { c.y += c.y > Z(0) ? 20 : -20; c.desceu = true; }
  });
  cx.push({campo: "q", rot: "q =", un: "kPa", x: X(x2) - 40, y: 14});
  for (let x = X(m.xm) + 12; m.q && x < X(x2); x += 34) {
    const xr = x1 + (x - x0) / e, T = m.terreno, i = Math.max(1, T.findIndex((p) => p[0] >= xr)), [p, r] = [T[i - 1], T[i]];
    const y = Z(r[0] === p[0] ? r[1] : p[1] + (r[1] - p[1]) * (xr - p[0]) / (r[0] - p[0]));
    s += `<path d="M${x} ${y - 16}V${y - 1}M${x - 3} ${y - 6}L${x} ${y - 1}L${x + 3} ${y - 6}" stroke="#333399" fill="none"/>`;
  }
  Cotas.desenhar($("croqui"), s + "</svg>", cx);
  document.querySelectorAll("#croqui .cota[data-cota]").forEach((k) => k.classList.toggle("vazia", faltam.includes(k.dataset.cota) && k.dataset.cota !== "q" && k.dataset.cota !== "h"));
}
function atualizar3d() {
  clearTimeout(espera);
  espera = setTimeout(async () => {
    try {
      const m = await api("/api/vista", ler());
      v3d.definir(m.solidos, m.linhas); croqui(m.esquema, m.faltam); $("erroCroqui").textContent = "";
    } catch (e) { $("erroCroqui").textContent = "O desenho espera uma medida válida. " + e.message; }
  }, 350);
}
function montar() {
  const g = {};

  for (const [k, [q, rot, ops]] of Object.entries(def.opcoes)) {
    const fig = k === "forma" || k === "terreno_tipo";
    (g[q] ??= []).push(
      `<div class="campo${fig ? " figura" : ""}"><label for="${k}">${esc(rot)}</label><select id="${k}">${Object.entries(ops).map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("")}</select></div>`);
  }
  for (const [k, q, rot, un, exp, ob] of def.campos) (g[q] ??= []).push(
    `<div class="campo"><label for="${k}">${esc(rot)}</label><input id="${k}" inputmode="decimal"> ${esc(un)}<small>${esc(exp)}${ob || k in def.quando ? "" : " (opcional)"}</small></div>`);
  g[def.quadro_terreno ?? "Terrain"].push('<div class="campo figura"><label for="terreno_pts">Pontos do terreno</label><input id="terreno_pts" style="width:100%;max-width:420px"><small>Distância da face de trás do muro e cota acima do topo, em metros. Separe os pontos com ponto e vírgula. Dois pontos com a mesma distância fazem um degrau. Exemplo: 2 0; 5 1,5; 8 1,5</small></div>');
  $("quadros").innerHTML = Object.entries(g).map(([q, c]) => `<h2>${esc(q)}</h2><div class="grade">${c.join("")}</div>`).join("");
  figuras($("forma"), iconeMuro);
  figuras($("terreno_tipo"), Terrenos.icone);
  $("escolhas").append($("forma").closest(".campo"), $("terreno_tipo").closest(".campo"));
  v3d = new Vista3D($("v3d")); v3d.ocultos.add("armadura");
  $("grupos").innerHTML = Object.entries(GRUPOS).map(([k, t]) => `<label><input type="checkbox" ${k === "armadura" ? "" : "checked"} value="${k}"> ${t}</label>`).join("");
  $("grupos").onchange = (e) => { v3d.ocultos[e.target.checked ? "delete" : "add"](e.target.value); v3d.pedir(); };
  document.body.addEventListener("input", (e) => { if (!e.target.closest("#grupos")) atualizar3d(); });
  for (const q of ["quadros", "escolhas"]) $(q).addEventListener("change", (e) => { if (e.target.tagName === "SELECT") { condicionais(); atualizar3d(); } });
  $("camadas").tHead.innerHTML = "<tr>" + def.camada.map(([, r, u]) => `<th>${esc(r)}${u ? ` (${esc(u)})` : ""}</th>`).join("") + "<th></th></tr>";
}
function linha(c = {}) {
  const tr = $("camadas").tBodies[0].insertRow();
  tr.innerHTML = def.camada.map(([k, r]) => `<td><input data-k="${k}" aria-label="${esc(r)}" value="${esc(k === "nome" ? c[k] ?? "" : txt(c[k]))}"></td>`).join("") + "<td><button>Tirar</button></td>";
  tr.querySelector("button").onclick = () => { tr.remove(); atualizar3d(); };
}
function preencher(e) {
  $("nome").value = e.nome ?? "";
  for (const [k] of def.campos) $(k).value = txt(e[k]);
  for (const k in def.opcoes) $(k).value = e[k] ?? $(k).options[0].value;
  $("terreno_pts").value = e.terreno_pts ?? "";
  for (const k of ["forma", "terreno_tipo"]) $(k).dispatchEvent(new Event("change", {bubbles: true}));
  $("camadas").tBodies[0].innerHTML = "";
  (e.camadas ?? []).forEach((c) => linha(c));
  atualizar3d();
}
function ler() {
  const e = {nome: $("nome").value};
  const le = (el, rot) => { const v = num(el.value); if (Number.isNaN(v)) throw Error(`${rot}: valor inválido`); return v; };
  for (const [k, , rot] of def.campos) e[k] = le($(k), rot);
  for (const k in def.opcoes) e[k] = $(k).value;
  e.terreno_pts = $("terreno_pts").value;
  e.camadas = [...$("camadas").tBodies[0].rows].map((tr) => Object.fromEntries([...tr.querySelectorAll("input")].map((i) =>
    [i.dataset.k, i.dataset.k === "nome" ? i.value : le(i, i.ariaLabel)])));
  return e;
}
const erro = (e) => { $("saida").innerHTML = `<p class="nok">${esc(e.message)}</p>`; };
const travar = (b) => ["calc", "mem", "geo"].forEach((i) => { $(i).disabled = b; });

const conexao = () => def.conexao ? Object.fromEntries(["senha", ...Object.keys(def.conexao)].map((k) => [k, $("cx_" + k).value.trim()])) : undefined;
function fases(r) {
  $("saida").innerHTML = '<p class="ok">A entrada está completa.</p><div class="rolagem"><table><tr><th>Fase</th><th>O que acontece</th></tr>'
    + r.fases.map((f) => `<tr><td>${esc(f[0])}</td><td>${esc(f[1])}</td></tr>`).join("") + "</table></div>"
    + (r.referencia.length ? "<p>Cálculo analítico, só como referência: " + r.referencia.map(([n, v]) => `${esc(n)} ${br(v)}`).join("; ") + ".</p>" : "")
    + (r.aviso ? `<p class="nok">O cálculo analítico de referência não fecha: ${esc(r.aviso)}</p>` : "");
}
async function calcular() {
  try {
    const r = await api("/api/calcular", ler());
    if (r.fases) return fases(r);
    $("saida").innerHTML = '<div class="rolagem"><table><tr><th>Verificação</th><th>Calculado</th><th>Limite</th><th>Situação</th></tr>' + r.quadro.map((q) =>
      `<tr><td>${esc(q.nome)}</td><td>${br(q.valor)}</td><td>${q.tipo === "min" ? "≥" : "≤"} ${br(q.limite)}</td><td class="${q.ok ? "ok" : "nok"}">${q.ok ? "atende" : "não atende"}</td></tr>`).join("") + "</table></div>"
      + (r.est.ok_base == null ? "<p>Capacidade de carga da fundação não verificada: R não foi informada.</p>" : "");
  } catch (e) { erro(e); }
}
async function memoria(programa) {
  try {
    await api("/api/memoria", {entrada: ler(), programa, conexao: programa ? conexao() : undefined});
    travar(true);
    let s;
    do {
      await new Promise((f) => setTimeout(f, 1000));
      s = await api("/api/estado");
      $("saida").innerHTML = `<pre>${esc(s.log.join("\n"))}</pre>`;
    } while (s.rodando);
    if (s.erro) throw Error(s.erro);
    const b = "/resultados/" + encodeURIComponent(s.pasta) + "/memoria.";
    $("saida").innerHTML += `<p>Memória pronta: <a target="_blank" href="${b}html">abrir</a>, <a href="${b}docx">Word</a>, <a target="_blank" href="${b}pdf">PDF</a></p>`;
  } catch (e) { erro(e); } finally { travar(false); }
}
$("mais").onclick = () => linha();
$("calc").onclick = calcular;
$("mem").onclick = () => memoria(false);
$("geo").onclick = () => memoria(true);
if ($("abrir_plaxis")) $("abrir_plaxis").onclick = async () => {
  try { await api("/api/abrir_plaxis", conexao()); $("saida").innerHTML = "<p>Abrindo o PLAXIS. Espere a janela dele aparecer antes de calcular.</p>"; } catch (e) { erro(e); }
};
$("abrir").onclick = () => $("arq").click();
$("arq").onchange = async (ev) => { try { preencher(JSON.parse(await ev.target.files[0].text())); } catch (e) { erro(e); } ev.target.value = ""; };
$("salvar").onclick = () => {
  try {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(ler(), null, 1)], {type: "application/json"}));
    a.download = ($("nome").value || "muro") + ".json"; a.click();
  } catch (e) { erro(e); }
};
if ($("slide_global")) {
  let opcoes;                       // o que foi escolhido na janela do Slide vale enquanto a página estiver aberta
  SlideGlobal.iniciar({botao: $("slide_global"), caso: () => { try { return {...ler(), slide: opcoes}; } catch (e) { erro(e); throw e; } },
    gravar: (c, mudou) => { opcoes = c.slide; if (mudou) preencher(c); }});
}
api("/api/campos").then((d) => { def = d; montar(); for (const [k, v] of Object.entries(d.conexao ?? {})) $("cx_" + k).value = v; preencher(d.exemplo); }).catch(erro);
