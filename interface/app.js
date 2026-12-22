"use strict";
const $ = (i) => document.getElementById(i);
let def;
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
function montar() {
  const g = {};
  for (const [k, q, rot, un, exp, ob] of def.campos) (g[q] ??= []).push(
    `<div class="campo"><label for="${k}">${esc(rot)}</label><input id="${k}" inputmode="decimal"> ${esc(un)}<small>${esc(exp)}${ob ? "" : " (opcional)"}</small></div>`);
  for (const [k, [q, rot, ops]] of Object.entries(def.opcoes)) (g[q] ??= []).push(
    `<div class="campo"><label for="${k}">${esc(rot)}</label><select id="${k}">${Object.entries(ops).map(([v, t]) => `<option value="${v}">${esc(t)}</option>`).join("")}</select></div>`);
  $("quadros").innerHTML = Object.entries(g).map(([q, c]) => `<h2>${esc(q)}</h2><div class="grade">${c.join("")}</div>`).join("");
  $("camadas").tHead.innerHTML = "<tr>" + def.camada.map(([, r, u]) => `<th>${esc(r)}${u ? ` (${esc(u)})` : ""}</th>`).join("") + "<th></th></tr>";
}
function linha(c = {}) {
  const tr = $("camadas").tBodies[0].insertRow();
  tr.innerHTML = def.camada.map(([k, r]) => `<td><input data-k="${k}" aria-label="${esc(r)}" value="${esc(k === "nome" ? c[k] ?? "" : txt(c[k]))}"></td>`).join("") + "<td><button>Tirar</button></td>";
  tr.querySelector("button").onclick = () => tr.remove();
}
function preencher(e) {
  $("nome").value = e.nome ?? "";
  for (const [k] of def.campos) $(k).value = txt(e[k]);
  for (const k in def.opcoes) if (e[k]) $(k).value = e[k];
  $("camadas").tBodies[0].innerHTML = "";
  (e.camadas ?? []).forEach(linha);
}
function ler() {
  const e = {nome: $("nome").value};
  const le = (el, rot) => { const v = num(el.value); if (Number.isNaN(v)) throw Error(`${rot}: valor inválido`); return v; };
  for (const [k, , rot] of def.campos) e[k] = le($(k), rot);
  for (const k in def.opcoes) e[k] = $(k).value;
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
