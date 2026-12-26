// Aba do otimizador: opcional. Usa só ler(), api() e os formatadores do app.js. Sem este arquivo, ou sem o módulo no
// servidor, a tela fica como sempre foi.
"use strict";
(async function () {
  let O;
  try { O = await api("/api/otimizador/campos"); } catch { return; }
  const REF = {economica: "Econômica", equilibrada: "Equilibrada", conservadora: "Conservadora"};
  const COR = {economica: "#047857", equilibrada: "#1d4ed8", conservadora: "#b45309"};
  const V = Object.fromEntries(O.variaveis.map((v) => [v.campo, v]));
  let res = null, marcada = null, entradaBusca = null;

  // ------------------------------------------------------------ as duas abas
  const muro = document.createElement("div"), aba = document.createElement("div"), nav = document.createElement("div");
  const titulo = document.querySelector("h1");
  let no = titulo.nextSibling;
  while (no) { const p = no.nextSibling; if (no.nodeName !== "SCRIPT") muro.append(no); no = p; }
  nav.id = "abas"; nav.setAttribute("role", "tablist"); aba.hidden = true;
  nav.innerHTML = '<button role="tab" aria-selected="true">Muro</button><button role="tab" aria-selected="false">Otimizador (opcional)</button>';
  titulo.after(nav, muro, aba);
  const ir = (i) => {
    [...nav.children].forEach((b, j) => b.setAttribute("aria-selected", i === j));
    muro.hidden = i === 1; aba.hidden = i === 0;
    if (i) formas();
  };
  [...nav.children].forEach((b, i) => { b.onclick = () => ir(i); });
  const css = document.createElement("style");
  css.textContent = `#abas{display:flex;gap:4px;border-bottom:2px solid #d1d5db;margin:12px 0}#abas button{margin:0;border:0;border-radius:4px 4px 0 0;background:none;padding:8px 16px}
#abas button[aria-selected=true]{background:#1d4ed8;color:#fff}#ot_faixas input{width:80px}#ot_faixas input.lista{width:270px}
.ot-graf{max-width:760px}.ot-graf svg{width:100%;height:auto;border:1px solid #d1d5db;border-radius:4px;background:#fff}.ot-graf circle[data-i]{cursor:pointer}
#ot_opcoes td,#ot_opcoes th{vertical-align:top}#ot_opcoes button{padding:4px 10px;margin:0}#ot_front tr[data-i]{cursor:pointer}#ot_front tr.sel{background:#dbeafe}.ot-fixa{color:#6b7280}`;
  document.head.append(css);
  const rot = (k) => esc(V[k].rotulo.replace(/\s*\([^)]*\)$/, "")) + (V[k].un === "–" ? "" : ` (${esc(V[k].un)})`);
  aba.innerHTML = `<p>O otimizador calcula todas as combinações das medidas que você quiser variar e mostra as que passam em tudo. A mais barata não é tratada como a melhor:
você vê quanto custa cada ganho de folga e escolhe. Nada muda na aba Muro enquanto você não clicar em Usar esta opção.</p>
<h2>O que pode variar</h2><p>Preencha só o que quiser estudar. A medida em branco fica com o valor da aba Muro. A altura da parede não varia, porque é o desnível a conter.</p>
<div class="rolagem"><table id="ot_faixas"><thead><tr><th>Medida</th><th>Valor atual</th><th>Valores a estudar</th></tr></thead><tbody>${O.variaveis.map((v) =>
    `<tr data-k="${v.campo}"><td>${rot(v.campo)}</td><td class="atual"></td><td>${v.tipo === "lista"
      ? `<input class="lista" data-p="lista" aria-label="${esc(v.rotulo)}, valores"> <small>separados por ponto e vírgula</small>`
      : ["min", "max", "passo"].map((p) => `<label>${{min: "mínimo", max: "máximo", passo: "passo"}[p]} <input data-p="${p}" inputmode="decimal" aria-label="${esc(v.rotulo)}, ${p}"></label>`).join(" ")}</td></tr>`).join("")}</tbody></table></div>
<h2>Preços (opcional)</h2><p>Com preços, as opções são comparadas por custo. Sem preços, por um índice: a média das razões entre o consumo de cada material e o menor consumo achado.
A terra sobre o talão só entra no custo se tiver preço.</p>
<div class="grade">${O.materiais.map((m) => `<div class="campo"><label for="ot_pr_${m.k}">${esc(m.rotulo)}</label><input id="ot_pr_${m.k}" inputmode="decimal"> R$/${esc(m.un)}</div>`).join("")}</div>
<h2>Procurar</h2><p id="ot_n"></p><p><button id="ot_ir" class="p">Procurar opções</button><button id="ot_parar" hidden>Cancelar</button></p>
<div id="ot_msg" aria-live="polite"></div><div id="ot_saida"></div>`;

  // ------------------------------------------------------------ pedido
  const linhas = () => [...aba.querySelectorAll("#ot_faixas tbody tr")];
  function formas() {
    for (const tr of linhas()) {
      const v = V[tr.dataset.k];
      tr.hidden = !!v.formas && !v.formas.includes($("forma").value);
      tr.querySelector(".atual").textContent = $(v.campo).value || "vazio";
    }
    contar();
  }
  function pedido() {
    const faixas = {}, precos = {};
    for (const tr of linhas()) if (!tr.hidden) faixas[tr.dataset.k] = Object.fromEntries([...tr.querySelectorAll("input")].map((i) => [i.dataset.p, i.value]));
    for (const m of O.materiais) precos[m.k] = $("ot_pr_" + m.k).value;
    return {faixas, precos};
  }
  function contar() {
    let n = 1;
    for (const f of Object.values(pedido().faixas)) {
      if (f.lista !== undefined) n *= new Set(f.lista.split(";").map((s) => s.trim()).filter(Boolean)).size || 1;
      else { const [a, b, p] = [num(f.min), num(f.max), num(f.passo)]; if (a !== null && b > a && p > 0) n *= Math.floor((b - a) / p + 1e-6) + 1; }
    }
    $("ot_n").textContent = n > 1 ? `${n.toLocaleString("pt-BR")} combinações. O tempo que falta aparece durante a busca. Com terreno inclinado, cada largura de talão nova demora alguns segundos.` : "Informe a faixa de pelo menos uma medida.";
  }
  aba.addEventListener("input", contar);
  const falha = (e) => { $("ot_msg").innerHTML = `<p class="nok">${esc(e.message)}</p>`; };
  const tempo = (s) => s < 90 ? `${Math.ceil(s)} s` : `${Math.ceil(s / 60)} min`;
  $("ot_ir").onclick = async () => {
    try {
      $("ot_saida").innerHTML = ""; $("ot_msg").innerHTML = ""; res = marcada = null;
      const e = ler();
      await api("/api/otimizador/buscar", {entrada: e, ...pedido()});
      entradaBusca = JSON.stringify(e);
      $("ot_ir").disabled = true; $("ot_parar").hidden = false;
      let s = {rodando: true}, falhas = 0;
      do {
        await new Promise((f) => setTimeout(f, 500));
        // durante a conta, um pedido pode se perder: só desiste se vários seguidos falharem
        try { s = await api("/api/otimizador/estado"); falhas = 0; } catch (x) { if (++falhas > 5) throw x; continue; }
        $("ot_msg").innerHTML = `<p><progress max="${s.total}" value="${s.feitas}"></progress> ${s.feitas} de ${s.total}; ${s.passam} passam em tudo${s.faltam_s ? `; faltam cerca de ${tempo(s.faltam_s)}` : ""}.</p>`;
      } while (s.rodando);
      if (s.erro) throw Error(s.erro);
      res = s.resultado; mostrar();
    } catch (e) { falha(e); } finally { $("ot_ir").disabled = false; $("ot_parar").hidden = true; }
  };
  $("ot_parar").onclick = () => api("/api/otimizador/cancelar", {}).catch(falha);

  // ------------------------------------------------------------ resultado
  const pct = (f) => f == null ? "sem solicitação" : br(100 * f, 1) + "%";
  const casas = (k) => k === "n2" ? 0 : k.startsWith("phi") ? 1 : 3;
  const med = (o, k) => o.medidas[k] == null ? "–" : br(o.medidas[k], casas(k));
  const custo = (o) => o.custo == null ? "–" : br(o.custo, res.precos ? 2 : 3);
  const tabMotivos = (tit, d) => Object.keys(d).length ? `<div class="rolagem"><table><tr><th>${tit}</th><th>Combinações</th></tr>${Object.entries(d).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v}</td></tr>`).join("")}</table></div>` : "";
  function mostrar() {
    const motivos = tabMotivos("Verificação que não atende", res.reprovas) + tabMotivos("Sem cálculo possível", res.motivos);
    $("ot_msg").innerHTML = `<p>${res.combinacoes} combinações calculadas: <b>${res.passam} passam em todas as verificações</b>, ${res.reprovadas} não atendem e ${res.sem_calculo} não têm cálculo possível.</p>`;
    if (!res.passam) { $("ot_saida").innerHTML = "<p>Nenhuma combinação passa em tudo. Veja o que reprova e amplie as faixas.</p>" + motivos; return; }
    $("ot_saida").innerHTML = `<h2>Comparar</h2><div id="ot_opcoes" class="rolagem"></div><p id="ot_notas"></p>
<h2>Consumo e folga</h2><p>Cada ponto cinza é uma combinação que passa em tudo. A linha é a fronteira: nela, só se ganha folga gastando mais. Clique num ponto da linha para pôr a opção na comparação.</p>
<div class="ot-graf" id="ot_graf"></div>
<h2>Opções da fronteira</h2><div id="ot_front" class="rolagem"></div>
<p><button id="ot_rel">Gerar relatório da comparação</button> <span id="ot_relmsg" aria-live="polite"></span></p>
<details><summary>Combinações que não passaram</summary>${motivos || "<p>Todas passaram.</p>"}</details>`;
    $("ot_rel").onclick = async () => {
      $("ot_rel").disabled = true; $("ot_relmsg").textContent = "Gerando";
      try {
        const b = "/resultados/" + encodeURIComponent((await api("/api/otimizador/relatorio", {escolhida: marcada})).pasta) + "/comparacao.";
        $("ot_relmsg").innerHTML = `Relatório pronto: <a target="_blank" href="${b}html">abrir</a>, <a href="${b}docx">Word</a>, <a target="_blank" href="${b}pdf">PDF</a>`;
      } catch (e) { $("ot_relmsg").innerHTML = `<span class="nok">${esc(e.message)}</span>`; } finally { $("ot_rel").disabled = false; }
    };
    pintar();
  }
  function colunas() {
    const por = new Map();
    for (const [k, i] of Object.entries(res.referencias)) por.set(i, [...(por.get(i) ?? []), REF[k]]);
    if (marcada !== null) por.set(marcada, [...(por.get(marcada) ?? []), "Marcada"]);
    return [...(res.atual ? [["Atual", res.atual, null]] : []), ...[...por].sort((a, b) => a[0] - b[0]).map(([i, n]) => [n.join(" e "), res.fronteira[i], i])];
  }
  function pintar() {
    const cs = colunas(), F = Object.keys(res.faixas), cel = (f) => cs.map(([, o]) => `<td>${f(o)}</td>`).join("");
    const ks = [...new Set(cs.flatMap(([, o]) => o.quadro.map((q) => q.chave)))];
    const q = (o, k) => o.quadro.find((x) => x.chave === k);
    const sec = (t) => `<tr><th colspan="${cs.length + 1}">${t}</th></tr>`;
    $("ot_opcoes").innerHTML = `<table><tr><th></th>${cs.map(([n]) => `<th>${esc(n)}</th>`).join("")}</tr>`
      + `<tr><td>${res.precos ? "Custo (R$/m)" : "Índice de consumo"}</td>${cel((o) => `<b>${custo(o)}</b>`)}</tr>`
      + `<tr><td>Folga que governa</td>${cel((o) => `<b class="${o.ok ? "ok" : "nok"}">${pct(o.folga)}</b>${o.ok ? "" : " (não atende)"}<br><small>${esc(o.governa)}</small>`)}</tr>`
      + sec("Medidas") + F.map((k) => `<tr><td>${rot(k)}</td>${cel((o) => med(o, k) + (o.na_ponta?.[k] ? `<br><small>${o.na_ponta[k]} da faixa</small>` : ""))}</tr>`).join("")
      + (cs.some(([, o]) => o.medidas.D != null) ? `<tr><td>Altura de solo na frente D (m)</td>${cel((o) => o.medidas.D == null ? esc($("D").value) : br(o.medidas.D, 3))}</tr>` : "")
      + `<tr><td>Largura da base B (m)</td>${cel((o) => br(o.B))}</tr>`
      + sec("Consumo por metro de muro") + O.materiais.map((m) => `<tr><td>${esc(m.rotulo)} (${esc(m.un)})</td>${cel((o) => br(o.consumo[m.k], m.un === "kg" ? 1 : 3))}</tr>`).join("")
      + sec("Folga de cada verificação") + ks.map((k) => { const fixa = !res.mudam.includes(k); return `<tr${fixa ? ' class="ot-fixa"' : ""}><td>${esc(k)}${fixa ? " (não muda com estas faixas)" : ""}</td>${cel((o) => { const x = q(o, k); return x ? `<span class="${x.ok ? "" : "nok"}">${pct(x.folga)}</span>` : "–"; })}</tr>`; }).join("")
      + `<tr><td></td>${cs.map(([, , i]) => `<td>${i === null ? "" : `<button data-usar="${i}">Usar esta opção</button>`}</td>`).join("")}</tr></table>`;
    $("ot_opcoes").querySelectorAll("[data-usar]").forEach((b) => { b.onclick = () => usar(res.fronteira[b.dataset.usar]); });
    $("ot_notas").innerHTML = "Folga é quanto a verificação passa do mínimo exigido: 0% está no limite. A folga que governa é a menor entre as verificações que mudam com as faixas. "
      + "Econômica: o menor consumo. Conservadora: a maior folga que governa. " + ("equilibrada" in res.referencias
        ? "Equilibrada: na fronteira, a mais perto do ponto ideal, que teria o menor consumo e a maior folga ao mesmo tempo. "
        : "Não há equilibrada, porque a fronteira tem menos de três opções. ")
      + "As duas últimas dependem das faixas: medida na ponta da faixa indica que vale testar uma faixa maior. Barras sem emendas, ganchos e distribuição."
      + (res.erro_atual ? ` A solução atual não entrou na comparação: ${esc(res.erro_atual)}` : "");
    grafico();
    const refs = Object.fromEntries(Object.entries(res.referencias).map(([k, i]) => [i, k]));
    $("ot_front").innerHTML = `<table><tr><th>${res.precos ? "Custo (R$/m)" : "Índice"}</th><th>Folga</th>${F.map((k) => `<th>${esc(V[k].simbolo)}${V[k].un === "–" ? "" : ` (${esc(V[k].un)})`}</th>`).join("")}<th>Governa</th><th></th></tr>`
      + res.fronteira.map((o, i) => `<tr data-i="${i}" class="${i === marcada ? "sel" : ""}"><td>${custo(o)}</td><td>${pct(o.folga)}</td>${F.map((k) => `<td>${med(o, k)}</td>`).join("")}<td>${esc(o.governa)}</td><td>${i in refs ? REF[refs[i]] : `<button data-m="${i}">Comparar</button>`}</td></tr>`).join("") + "</table>";
    $("ot_front").querySelectorAll("tr[data-i]").forEach((t) => { t.onclick = () => marcar(+t.dataset.i); });
  }
  function marcar(i) { marcada = marcada === i ? null : i; pintar(); }
  function grafico() {
    const W = 760, H = 380, E = 62, D = 18, T = 16, B = 48;
    const todos = [...res.pontos, ...(res.atual?.custo != null ? [[res.atual.custo, res.atual.folga]] : [])];
    const lim = (i) => { const v = todos.map((p) => p[i]), a = Math.min(...v), b = Math.max(...v), m = (b - a || Math.abs(a) || 1) * .06; return [a - m, b + m]; };
    const [x0, x1] = lim(0), [y0, y1] = lim(1);
    const X = (v) => E + (v - x0) / (x1 - x0) * (W - E - D), Y = (v) => H - B - (v - y0) / (y1 - y0) * (H - T - B);
    const marcas = (a, b) => { const p = 10 ** Math.floor(Math.log10((b - a) / 5)), s = [1, 2, 5, 10].map((k) => k * p).find((k) => (b - a) / k <= 7); const r = []; for (let v = Math.ceil(a / s) * s; v <= b; v += s) r.push(v); return [r, Math.max(0, -Math.floor(Math.log10(s) + 1e-9))]; };
    const [mx, cx] = marcas(x0, x1), [my, cy] = marcas(100 * y0, 100 * y1);
    const t = (x, y, s, a = "middle", e = "") => `<text x="${x}" y="${y}" text-anchor="${a}" font-size="12" fill="#374151" ${e}>${s}</text>`;
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Gráfico de consumo e folga das opções">`;
    s += mx.map((v) => `<line x1="${X(v)}" x2="${X(v)}" y1="${T}" y2="${H - B}" stroke="#e5e7eb"/>` + t(X(v), H - B + 16, br(v, cx))).join("");
    s += my.map((v) => `<line x1="${E}" x2="${W - D}" y1="${Y(v / 100)}" y2="${Y(v / 100)}" stroke="#e5e7eb"/>` + t(E - 6, Y(v / 100) + 4, br(v, cy), "end")).join("");
    s += t((E + W - D) / 2, H - 10, res.precos ? "Custo (R$/m)" : "Índice de consumo") + t(0, 0, "Folga que governa (%)", "middle", `transform="translate(16 ${(H - B + T) / 2}) rotate(-90)"`);
    s += res.pontos.map(([a, b]) => `<circle cx="${X(a).toFixed(1)}" cy="${Y(b).toFixed(1)}" r="2.5" fill="#c0c4cb"/>`).join("");
    s += `<polyline points="${res.fronteira.map((o) => X(o.custo).toFixed(1) + "," + Y(o.folga).toFixed(1)).join(" ")}" fill="none" stroke="#1f2937"/>`;
    const refs = Object.entries(res.referencias);
    s += res.fronteira.map((o, i) => { const r = refs.find(([, j]) => j === i)?.[0]; return `<circle data-i="${i}" cx="${X(o.custo).toFixed(1)}" cy="${Y(o.folga).toFixed(1)}" r="${r ? 7 : 5}" fill="${r ? COR[r] : i === marcada ? "#dbeafe" : "#fff"}" stroke="${i === marcada ? "#1d4ed8" : "#1f2937"}" stroke-width="${i === marcada ? 3 : 1.3}"><title>${res.precos ? "Custo" : "Índice"} ${custo(o)}, folga ${pct(o.folga)}</title></circle>`; }).join("");
    if (res.atual?.custo != null) { const x = X(res.atual.custo), y = Y(res.atual.folga); s += `<path d="M${x - 6} ${y - 6}l12 12m0 -12l-12 12" stroke="#b91c1c" stroke-width="2.4"/>`; }
    s += "</svg>";
    $("ot_graf").innerHTML = s + `<p>${[...refs.map(([k]) => `<span style="color:${COR[k]}">● ${REF[k]}</span>`), ...(res.atual?.custo != null ? ['<span style="color:#b91c1c">✕ Atual</span>'] : [])].join(" &nbsp; ")}</p>`;
    $("ot_graf").querySelectorAll("circle[data-i]").forEach((c) => { c.onclick = () => marcar(+c.dataset.i); });
  }
  function usar(o) {
    // a busca vale para a entrada com que foi feita: se algo mudou depois, a opção pode não passar
    let mudou = true;
    try { mudou = JSON.stringify(ler()) !== entradaBusca; } catch { /* campo inválido conta como mudança */ }
    if (mudou && !confirm("A entrada da aba Muro mudou depois da busca. A opção pode não passar mais nas verificações. Usar mesmo assim?")) return;
    for (const [k, v] of Object.entries(o.medidas)) $(k).value = txt(v);
    entradaBusca = JSON.stringify(ler());
    ir(0); atualizar3d(); calcular();
    $("saida").scrollIntoView({block: "center"});
  }
  formas();
})();
