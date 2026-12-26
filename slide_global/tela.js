"use strict";
/* Janela "Verificar estabilidade global". O app chama SlideGlobal.iniciar({ botao, caso, gravar }):
   botao: o elemento do botão; caso(): o caso atual da tela; gravar(caso): recebe o caso com os dados que faltavam e atualiza o formulário. */
const SlideGlobal = (() => {
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const CSS = `.sg{width:min(760px,94vw);max-height:92vh;border:1px solid #b9c2cb;border-radius:8px;padding:0;color:#1c2733;background:#fff;font:14px/1.45 "Segoe UI",Arial,sans-serif}
.sg[open]{overflow:hidden}.sg .aviso{background:#fff7e0;border:1px solid #e2c36b;border-radius:6px;padding:8px 12px}
.sg::backdrop{background:#1c273380}.sg form{display:flex;flex-direction:column;max-height:92vh}.sg .topo,.sg .pe{padding:14px 20px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.sg .topo{justify-content:space-between;border-bottom:1px solid #d5dbe1}.sg .pe{border-top:1px solid #d5dbe1}.sg h2{font-size:17px;margin:0}.sg h3{font-size:14px;margin:16px 0 6px}
.sg .corpo{overflow:auto;padding:4px 20px 16px}.sg .grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px 16px;align-items:start}
.sg label{display:block}.sg .larga{grid-column:1/-1}.sg .grade input,.sg .grade select{display:block;width:100%;box-sizing:border-box;font:inherit;padding:5px 8px;margin-top:3px;border:1px solid #b9c2cb;border-radius:4px;background:#fff;color:inherit}
.sg .d{display:block;color:#5b6875;font-size:12px;margin-top:2px}.sg button{font:inherit;padding:7px 14px;border:1px solid #b9c2cb;border-radius:4px;background:#fff;color:inherit;cursor:pointer}
.sg button.p{background:#155a8a;border-color:#155a8a;color:#fff}.sg button:disabled{opacity:.5;cursor:default}.sg .falta{background:#fff7e0;border:1px solid #e2c36b;border-radius:6px;padding:4px 14px 14px;margin-top:12px}
.sg .erro{color:#b3261e;font-weight:600}.sg .bom{color:#1b7a3d;font-weight:600}.sg img{width:100%;border:1px solid #d5dbe1;border-radius:4px;margin-top:8px}.sg summary{cursor:pointer;margin-top:14px;font-weight:600}.sg .cam{overflow-wrap:anywhere}`;
  let cfg, dlg, campos = [], op = {}, resp = {}, faltas = [];

  async function pedir(acao) {
    const r = await fetch("/api/slide_global", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ caso: cfg.caso(), opcoes: op, respostas: resp, acao }) });
    const d = await r.json();
    if (!r.ok || d.erro) throw new Error(d.erro || r.statusText);
    return d;
  }
  function campo(c) {
    const v = op[c.id] ?? c.padrao, e = c.tipo === "opcao"
      ? `<select data-sg="${c.id}">${c.opcoes.map(([k, r]) => `<option value="${esc(k)}"${k === v ? " selected" : ""}>${esc(r)}</option>`).join("")}</select>`
      : `<input data-sg="${c.id}" ${c.tipo === "txt" ? 'type="text"' : 'type="text" inputmode="decimal"'} value="${esc(c.tipo === "txt" ? v : String(v).replace(".", ","))}">`;
    return `<label class="${c.tipo === "txt" ? "larga" : ""}"${c.se ? ` data-se="${c.se}"` : ""}>${esc(c.rotulo)}${e}<span class="d">${esc(c.dica)}</span></label>`;
  }
  function pendencias(l) {
    faltas = l;
    const q = dlg.querySelector(".falta");
    q.hidden = !l.length;
    q.innerHTML = `<h3>Faltam dados para o Slide</h3><div class="grade">` + l.map((p) => `<label>${esc(p.rotulo)} (${esc(p.un)})<input type="text" inputmode="decimal" data-falta="${esc(p.id)}" value="${p.sugestao == null ? "" : String(p.sugestao).replace(".", ",")}">` +
      `<span class="d">${esc(p.dica || "Esse valor também vai para o formulário do projeto.")}</span></label>`).join("") + "</div>";
  }
  function condicoes() { dlg.querySelectorAll("[data-se]").forEach((l) => { l.hidden = l.dataset.se !== dlg.querySelector('[data-sg="superficie"]').value; }); }
  function lerTela() {
    dlg.querySelectorAll("[data-sg]").forEach((i) => { op[i.dataset.sg] = i.value; });
    const caso = structuredClone(cfg.caso());
    let mudou = false;
    for (const p of faltas) {
      const i = dlg.querySelector(`[data-falta="${CSS_(p.id)}"]`), v = i.value.trim().replace(",", ".");
      if (v === "" || !isFinite(Number(v))) { i.focus(); throw new Error(`Preencha: ${p.rotulo}`); }
      if (p.onde === "slide") { resp[p.id] = Number(v); continue; }
      const k = p.id.split("."), u = k.pop();
      k.reduce((o, x) => o[x], caso)[u] = Number(v); mudou = true;
    }
    caso.slide = { ...op };
    cfg.gravar(caso, mudou);
  }
  const CSS_ = (s) => window.CSS.escape(s);
  async function enviar(acao) {
    const bs = dlg.querySelectorAll(".pe button"), sai = dlg.querySelector(".saida");
    try {
      lerTela();
      bs.forEach((b) => { b.disabled = true; });
      sai.innerHTML = "<p>Montando o modelo</p>";
      const d = await pedir(acao);
      pendencias(d.pendencias || []);
      if (d.pendencias) { sai.innerHTML = '<p class="erro">Ainda faltam os dados acima.</p>'; return; }
      sai.innerHTML = (d.aberto ? '<p class="bom">O modelo está abrindo no Slide. Lá, use Analysis &gt; Compute e depois Analysis &gt; Interpret. O Interpret abre em Ordinary / Fellenius: troque o método na lista do alto da janela.</p>' : d.erro_abrir ? `<p class="erro">${esc(d.erro_abrir)}</p>` : '<p class="bom">Modelo gravado.</p>') +
        d.avisos.map((a) => `<p class="aviso">${esc(a)}</p>`).join("") +
        (d.FS_manual != null ? `<p>Para comparar: o Bishop simplificado do cálculo manual dá FS = <b>${d.FS_manual.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</b>${d.circular ? "" : ", em superfície circular"}.</p>` : "") +
        `<p class="d cam">Arquivo: ${esc(d.arquivo)}</p><img alt="Modelo enviado ao Slide" src="${d.previa}">`;
    } catch (e) { sai.innerHTML = `<p class="erro">${esc(e.message)}</p>`; } finally { bs.forEach((b) => { b.disabled = false; }); sai.scrollIntoView({ block: "nearest" }); }
  }
  async function abrir() {
    op = { ...(cfg.caso().slide || {}) }; resp = {};
    dlg.querySelector(".saida").innerHTML = ""; dlg.querySelector(".campos-sg").innerHTML = ""; dlg.querySelector(".falta").hidden = true;
    if (!dlg.open) dlg.showModal();
    try {
      const d = await pedir("preparar"); campos = d.campos; op = d.opcoes;
      const grupos = [...new Set(campos.map((c) => c.grupo))];
      const quadro = (g) => `<h3>${esc(g)}</h3><div class="grade">${campos.filter((c) => c.grupo === g).map(campo).join("")}</div>`;
      dlg.querySelector(".campos-sg").innerHTML = grupos.filter((g) => g === "Projeto").map(quadro).join("") +
        `<details><summary>Busca, contorno e programa (já preenchidos)</summary>${grupos.filter((g) => g !== "Projeto").map(quadro).join("")}</details>`;
      pendencias(d.pendencias); condicoes();
    } catch (e) { dlg.querySelector(".saida").innerHTML = `<p class="erro">${esc(e.message)}</p>`; }
  }
  function iniciar(c) {
    cfg = c;
    const st = document.createElement("style"); st.textContent = CSS; document.head.append(st);
    dlg = document.createElement("dialog"); dlg.className = "sg"; dlg.setAttribute("aria-labelledby", "sg-t");
    dlg.innerHTML = `<form><div class="topo"><h2 id="sg-t">Verificar estabilidade global no Slide</h2><button type="button" data-x>Fechar</button></div>
      <div class="corpo"><p>O programa monta o modelo do Slide com a seção, os solos, o nível d'água e as cargas deste projeto e o abre pronto para calcular. ${esc(c.muro || "O muro entra com o material Infinite Strength: nenhuma superfície o atravessa.")}</p>
      <div class="falta" hidden></div><div class="campos-sg"></div><div class="saida" aria-live="polite"></div></div>
      <div class="pe"><button type="submit" class="p">Montar e abrir no Slide</button><button type="button" data-g>Só gravar o modelo</button></div></form>`;
    document.body.append(dlg);
    dlg.querySelector("[data-x]").onclick = () => dlg.close();
    dlg.querySelector("[data-g]").onclick = () => enviar("gerar");
    dlg.querySelector("form").onsubmit = (e) => { e.preventDefault(); enviar("abrir"); };
    dlg.addEventListener("change", condicoes);
    c.botao.onclick = abrir;
  }
  return { iniciar };
})();
