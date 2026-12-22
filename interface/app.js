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
function atualizar3d() {
  clearTimeout(espera);
  espera = setTimeout(async () => {
    try {
      const m = await api("/api/vista", ler());
      v3d.definir(m.solidos, m.linhas); $("erro3d").textContent = "";
    } catch (e) { $("erro3d").textContent = "A vista espera um dado válido. " + e.message; }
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
  g.Terrain.push('<div class="campo figura"><label for="terreno_pts">Pontos do terreno</label><input id="terreno_pts" style="width:100%;max-width:420px"><small>Distância da face de trás do muro e cota acima do topo, em metros. Separe os pontos com ponto e vírgula. Dois pontos com a mesma distância fazem um degrau. Exemplo: 2 0; 5 1,5; 8 1,5</small></div>');
  $("quadros").innerHTML = Object.entries(g).map(([q, c]) => `<h2>${esc(q)}</h2><div class="grade">${c.join("")}</div>`).join("");
  figuras($("forma"), iconeMuro);
  figuras($("terreno_tipo"), Terrenos.icone);
  v3d = new Vista3D($("v3d")); v3d.ocultos.add("armadura");
  $("grupos").innerHTML = Object.entries(GRUPOS).map(([k, t]) => `<label><input type="checkbox" ${k === "armadura" ? "" : "checked"} value="${k}"> ${t}</label>`).join("");
  $("grupos").onchange = (e) => { v3d.ocultos[e.target.checked ? "delete" : "add"](e.target.value); v3d.pedir(); };
  document.body.addEventListener("input", (e) => { if (!e.target.closest("#grupos")) atualizar3d(); });
  $("quadros").addEventListener("change", (e) => { if (e.target.tagName === "SELECT") { condicionais(); atualizar3d(); } });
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

async function calcular() {
  try {
    const r = await api("/api/calcular", ler());
    $("saida").innerHTML = '<div class="rolagem"><table><tr><th>Verificação</th><th>Calculado</th><th>Limite</th><th>Situação</th></tr>' + r.quadro.map((q) =>
      `<tr><td>${esc(q.nome)}</td><td>${br(q.valor)}</td><td>${q.tipo === "min" ? "≥" : "≤"} ${br(q.limite)}</td><td class="${q.ok ? "ok" : "nok"}">${q.ok ? "atende" : "não atende"}</td></tr>`).join("") + "</table></div>"
      + (r.est.ok_base == null ? "<p>Capacidade de carga da fundação não verificada: R não foi informada.</p>" : "");
  } catch (e) { erro(e); }
}
async function memoria(geo5) {
  try {
    await api("/api/memoria", {entrada: ler(), geo5});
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
$("abrir").onclick = () => $("arq").click();
$("arq").onchange = async (ev) => { try { preencher(JSON.parse(await ev.target.files[0].text())); } catch (e) { erro(e); } ev.target.value = ""; };
$("salvar").onclick = () => {
  try {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(ler(), null, 1)], {type: "application/json"}));
    a.download = ($("nome").value || "muro") + ".json"; a.click();
  } catch (e) { erro(e); }
};
api("/api/campos").then((d) => { def = d; montar(); preencher(d.exemplo); }).catch(erro);
