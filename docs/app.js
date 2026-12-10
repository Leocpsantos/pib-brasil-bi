(async function () {
  const d = await (await fetch("data.json")).json();
  const [y0, y1] = d.anos;
  const COLORS = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)"];
  const brl = n => "R$ " + Math.round(n).toLocaleString("pt-BR");
  const NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  };
  const svg = (w, h) => el("svg", { viewBox: `0 0 ${w} ${h}`, role: "img" });
  const mount = (id, node) => { const box = document.getElementById(id); box.replaceChildren(node); };
  const niceMax = v => { const p = Math.pow(10, Math.floor(Math.log10(v))); return [1, 1.2, 1.6, 2, 2.4, 3, 4, 5, 6, 8, 10].map(k => k * p).find(x => x >= v); };

  function lineChart(id, series, fmt) {
    const W = 560, H = 280, m = { l: 62, r: 14, t: 10, b: 26 };
    const s = svg(W, H);
    const all = series.flatMap(x => x.pts);
    const max = niceMax(Math.max(...all.map(p => p[1])));
    const min = 0;
    const X = a => m.l + (a - y0) / (y1 - y0) * (W - m.l - m.r);
    const Y = v => H - m.b - (v - min) / (max - min) * (H - m.t - m.b);
    for (let i = 0; i <= 4; i++) {
      const v = min + (max - min) * i / 4;
      s.append(el("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), class: "gridline" }));
      s.append(el("text", { x: m.l - 6, y: Y(v) + 4, "text-anchor": "end" }, fmt(v)));
    }
    for (let a = y0; a <= y1; a += 3) s.append(el("text", { x: X(a), y: H - 8, "text-anchor": "middle" }, a));
    for (const x of series) {
      const path = x.pts.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("");
      const line = el("path", { d: path, fill: "none", stroke: x.color, "stroke-width": 2, "stroke-linejoin": "round" });
      line.append(el("title", {}, x.name));
      s.append(line);
    }
    mount(id, s);
  }

  function hbars(id, rows, fmt, opt = {}) {
    const rh = 17, m = { l: 118, r: 70, t: 4, b: 4 }, W = 560, H = rows.length * rh + m.t + m.b;
    const s = svg(W, H);
    const max = Math.max(...rows.map(r => Math.abs(r.v)));
    rows.forEach((r, i) => {
      const y = m.t + i * rh, w = Math.abs(r.v) / max * (W - m.l - m.r);
      s.append(el("text", { x: m.l - 6, y: y + 12, "text-anchor": "end" }, r.label));
      const bar = el("rect", { x: m.l, y: y + 2, width: w, height: rh - 5, rx: 2, fill: r.color || "var(--s1)" });
      bar.append(el("title", {}, r.label + ": " + fmt(r.v)));
      s.append(bar);
      s.append(el("text", { x: m.l + w + 5, y: y + 12 }, fmt(r.v)));
    });
    mount(id, s);
  }

  const regionNames = Object.keys(d.regioes).sort();
  const regionColor = Object.fromEntries(regionNames.map((r, i) => [r, COLORS[i % 5]]));

  // KPIs
  const brPts = d.brasil.pib_per_capita, last = brPts[brPts.length - 1][1], first = brPts[0][1];
  const ineq = d.desigualdade, top = d.crescimento[0];
  const kpi = (label, value, note) => `<div class="kpi"><div class="label">${label}</div><div class="value">${value}</div><div class="note">${note}</div></div>`;
  document.getElementById("kpis").innerHTML =
    kpi(`PIB per capita do Brasil, ${y1}`, brl(last), `${((last / first - 1) * 100).toFixed(0)}% acima de ${y0}, em R$ de 2023`) +
    kpi(`PIB real, ${y1}`, "R$ " + d.brasil.pib_real_tri.toLocaleString("pt-BR") + " tri", `${(d.brasil.populacao / 1e6).toFixed(0)} milhões de habitantes`) +
    kpi("Rico ÷ pobre (estados)", ineq[ineq.length - 1][1].toFixed(1).replace(".", ",") + "×", `eram ${ineq[0][1].toFixed(1).replace(".", ",")}× em ${y0}`) +
    kpi("Maior crescimento", top.uf, `${top.cagr_pct.toFixed(1).replace(".", ",")}% ao ano`);

  // regions line chart
  lineChart("c-regioes", regionNames.map(r => ({ name: r, color: regionColor[r], pts: d.regioes[r] })), v => (v / 1000) + " mil");
  document.getElementById("l-regioes").innerHTML = regionNames.map(r => `<span><i style="background:${regionColor[r]}"></i>${r}</span>`).join("");
  lineChart("c-desig", [{ name: "Razão", color: "var(--s2)", pts: d.desigualdade }], v => v.toFixed(0) + "×");

  // rankings
  const ranking = Object.entries(d.estados).map(([uf, e]) => ({ label: uf, v: e.serie[e.serie.length - 1][1], color: regionColor[e.regiao] })).sort((a, b) => b.v - a.v);
  hbars("c-rank", ranking, brl);
  hbars("c-cagr", d.crescimento.map(g => ({ label: g.uf, v: g.cagr_pct, color: regionColor[g.regiao] })), v => v.toFixed(1).replace(".", ",") + "%");

  // share: paired bars per region
  const part = d.participacao.filter(p => p.ano === y1).sort((a, b) => b.pct_pib - a.pct_pib);
  const rows = [];
  part.forEach(p => { rows.push({ label: p.regiao + " · PIB", v: p.pct_pib, color: "var(--s1)" }); rows.push({ label: p.regiao + " · pop.", v: p.pct_populacao, color: "var(--s4)" }); });
  hbars("c-share", rows, v => v.toFixed(1).replace(".", ",") + "%");

  // state vs Brazil
  const sel = document.getElementById("uf");
  sel.innerHTML = Object.keys(d.estados).sort((a, b) => a.localeCompare(b, "pt-BR")).map(u => `<option>${u}</option>`).join("");
  sel.value = "Piauí";
  const draw = () => {
    document.getElementById("uf-name").textContent = sel.value;
    lineChart("c-uf", [{ name: "Brasil", color: "var(--s1)", pts: brPts }, { name: sel.value, color: "var(--s2)", pts: d.estados[sel.value].serie }], v => (v / 1000) + " mil");
  };
  sel.addEventListener("change", draw);
  draw();
})();
