/* Vẽ văn phòng isometric bằng SVG. Không dùng thư viện ngoài. */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const TW = 28, TH = 14, ZU = 30; // nửa bề ngang ô, nửa bề cao ô, px cho 1 đơn vị chiều cao
  const PREFERRED = [
    "pf-librarian", "pf-ideation", "pf-literature", "pf-citation-checker", "pf-methodologist",
    "pf-analyst", "pf-journal-scout", "pf-writer", "pf-reviewer", "pf-submission",
  ];
  const COLS = [2.6, 6.5, 10.5, 14.4];

  function iso(x, y, z) { return [(x - y) * TW, (x + y) * TH - (z || 0) * ZU]; }
  function pts(list) { return list.map(p => p.map(n => n.toFixed(1)).join(",")).join(" "); }
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function shade(hex, f) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
    if (!m) return hex;
    const n = parseInt(m[1], 16);
    let r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    const t = f < 0 ? 0 : 255, p = Math.abs(f);
    r = Math.round((t - r) * p + r); g = Math.round((t - g) * p + g); b = Math.round((t - b) * p + b);
    return "#" + ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1);
  }

  // Khối hộp: mặt trên, mặt trái (phía y+d), mặt phải (phía x+w)
  function box(g, x, y, z, w, d, h, color, cls) {
    const grp = el("g", cls ? { class: cls } : {}, g);
    el("polygon", { points: pts([iso(x, y + d, z + h), iso(x + w, y + d, z + h), iso(x + w, y + d, z), iso(x, y + d, z)]), fill: shade(color, -0.12) }, grp);
    el("polygon", { points: pts([iso(x + w, y, z + h), iso(x + w, y + d, z + h), iso(x + w, y + d, z), iso(x + w, y, z)]), fill: shade(color, -0.25) }, grp);
    el("polygon", { points: pts([iso(x, y, z + h), iso(x + w, y, z + h), iso(x + w, y + d, z + h), iso(x, y + d, z + h)]), fill: color }, grp);
    return grp;
  }
  function floorEllipse(g, cx, cy, r, attrs) {
    const [px, py] = iso(cx, cy, 0);
    return el("ellipse", Object.assign({ cx: px, cy: py, rx: r * TW * 1.42, ry: r * TH * 1.42 }, attrs), g);
  }

  function slots(n) {
    const out = [];
    const rows = [2.4, 6.3, 10.2];
    rows.forEach((y, ri) => COLS.forEach((x, ci) => {
      if (ri === 1 && (ci === 1 || ci === 2)) return; // giữa phòng là bàn tròn điều phối
      out.push([x, y]);
    }));
    let y = 14.1;
    while (out.length < n) { COLS.forEach(x => out.push([x, y])); y += 3.9; }
    return out;
  }

  function orderAgents(agents) {
    return agents.slice().sort((a, b) => {
      const ia = PREFERRED.indexOf(a.id), ib = PREFERRED.indexOf(b.id);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.id.localeCompare(b.id);
    });
  }

  function drawPerson(g, x, y, color, facingBack) {
    const p = el("g", { class: "person" }, g);
    const [cx, cy] = iso(x, y, 0);
    // ghế
    box(p, x - 0.28, y - 0.05, 0, 0.56, 0.5, 0.42, "#4b5563");
    box(p, x - 0.28, y + 0.38, 0.42, 0.56, 0.1, 0.55, "#374151");
    // thân và đầu
    const body = el("g", { class: "body" }, p);
    const [bx, by] = iso(x, y + 0.15, 0.95);
    el("rect", { x: bx - 9, y: by - 12, width: 18, height: 22, rx: 8, fill: color }, body);
    const [hx, hy] = iso(x, y + 0.15, 1.45);
    el("circle", { cx: hx, cy: hy, r: 7.5, fill: "#f2c9a0" }, body);
    el("path", { d: `M${hx - 7.5},${hy - 1} a7.5,7.5 0 0 1 15,0 q-7.5,${facingBack ? 6 : -3} -15,0z`, fill: "#2b2b33" }, body);
    void cx; void cy;
    return p;
  }

  function drawDesk(g, x, y, agent) {
    const grp = el("g", { class: "desk", "data-agent": agent.id }, g);
    const rug = floorEllipse(grp, x, y + 0.35, 1.25, { class: "rug", fill: agent.color });
    void rug;
    // bàn: hai chân và mặt bàn
    box(grp, x - 0.85, y - 0.45, 0, 0.08, 0.9, 0.62, "#cfd6df");
    box(grp, x + 0.77, y - 0.45, 0, 0.08, 0.9, 0.62, "#cfd6df");
    box(grp, x - 0.9, y - 0.5, 0.62, 1.8, 1.0, 0.07, "#f4f6f9");
    // màn hình quay về phía người ngồi
    box(grp, x - 0.05, y - 0.3, 0.69, 0.1, 0.1, 0.2, "#2f3542");
    const scr = box(grp, x - 0.5, y - 0.35, 0.85, 1.0, 0.08, 0.5, "#1f2633", "screen");
    scr.setAttribute("data-color", agent.color);
    box(grp, x - 0.35, y + 0.05, 0.69, 0.7, 0.22, 0.02, "#d9dee6"); // bàn phím
    const person = drawPerson(grp, x, y + 0.85, agent.color, true);
    // dấu tích khi xong
    const [kx, ky] = iso(x + 0.7, y - 0.4, 1.9);
    const done = el("g", { class: "done-badge", transform: `translate(${kx},${ky})` }, grp);
    el("circle", { r: 8, fill: "#30a46c" }, done);
    el("path", { d: "M-4,0 l3,3 l5,-6", stroke: "#fff", "stroke-width": 2, fill: "none", "stroke-linecap": "round" }, done);
    return { grp, person };
  }

  function drawRoundTable(g, x, y, agent) {
    const grp = el("g", { class: "desk coord", "data-agent": agent.id }, g);
    floorEllipse(grp, x, y, 2.1, { class: "rug", fill: "#c7cedb" });
    // bàn tròn: bóng + mặt
    const [tx, ty] = iso(x, y, 0.62);
    const [bx, by] = iso(x, y, 0);
    el("rect", { x: tx - 5, y: ty, width: 10, height: by - ty, fill: "#9aa3b2" }, grp);
    el("ellipse", { cx: tx, cy: ty + 5, rx: 1.15 * TW * 1.42, ry: 1.15 * TH * 1.42, fill: "#b9c0cc" }, grp);
    el("ellipse", { cx: tx, cy: ty, rx: 1.15 * TW * 1.42, ry: 1.15 * TH * 1.42, fill: "#ffffff", stroke: "#d5dae3" }, grp);
    // tài liệu trên bàn
    el("polygon", { points: pts([iso(x - 0.5, y - 0.2, 0.66), iso(x - 0.05, y - 0.2, 0.66), iso(x - 0.05, y + 0.35, 0.66), iso(x - 0.5, y + 0.35, 0.66)]), fill: "#e9edf3", stroke: "#c3cad6" }, grp);
    box(grp, x + 0.1, y - 0.3, 0.66, 0.55, 0.4, 0.04, "#1f2633", "screen").setAttribute("data-color", "#e6b422");
    drawPerson(grp, x, y + 1.2, agent.color || "#1f2a44", true);
    const [kx, ky] = iso(x + 0.9, y - 0.6, 1.9);
    const done = el("g", { class: "done-badge", transform: `translate(${kx},${ky})` }, grp);
    el("circle", { r: 8, fill: "#30a46c" }, done);
    el("path", { d: "M-4,0 l3,3 l5,-6", stroke: "#fff", "stroke-width": 2, fill: "none", "stroke-linecap": "round" }, done);
    return { grp };
  }

  function drawRoom(g, W, D, H) {
    // sàn gỗ
    el("polygon", { points: pts([iso(0, 0), iso(W, 0), iso(W, D), iso(0, D)]), fill: "#e8c99b" }, g);
    for (let i = 1; i < W; i++) el("line", (([a, b], [c, d]) => ({ x1: a, y1: b, x2: c, y2: d, class: "plank" }))(iso(i, 0), iso(i, D)), g);
    // viền sàn
    el("polygon", { points: pts([iso(0, D), iso(W, D), iso(W, D, -0.25), iso(0, D, -0.25)]), fill: "#c9a676" }, g);
    el("polygon", { points: pts([iso(W, 0), iso(W, D), iso(W, D, -0.25), iso(W, 0, -0.25)]), fill: "#b8925f" }, g);
    // tường sau
    el("polygon", { points: pts([iso(0, 0, 0), iso(W, 0, 0), iso(W, 0, H), iso(0, 0, H)]), fill: "#f3f4f7" }, g);
    el("polygon", { points: pts([iso(0, 0, 0), iso(0, D, 0), iso(0, D, H), iso(0, 0, H)]), fill: "#e4e7ee" }, g);
    el("polygon", { points: pts([iso(0, 0, H), iso(W, 0, H), iso(W, 0, H + 0.15), iso(0, 0, H + 0.15)]), fill: "#d6dae3" }, g);
    el("polygon", { points: pts([iso(0, 0, H), iso(0, D, H), iso(0, D, H + 0.15), iso(0, 0, H + 0.15)]), fill: "#cdd2dc" }, g);
    // cửa sổ trên tường phải
    [[9.2, 11.6], [12.8, 15.4]].forEach(([a, b]) => {
      if (b > W - 0.3) return;
      el("polygon", { points: pts([iso(a, 0, 1.1), iso(b, 0, 1.1), iso(b, 0, 2.9), iso(a, 0, 2.9)]), fill: "#bfe3f5", stroke: "#9fb4c8", "stroke-width": 2 }, g);
      const m = (a + b) / 2;
      el("line", (([p, q], [r, s]) => ({ x1: p, y1: q, x2: r, y2: s, stroke: "#9fb4c8", "stroke-width": 2 }))(iso(m, 0, 1.1), iso(m, 0, 2.9)), g);
    });
    // giá sách trên tường trái (gần thủ thư)
    const shelfColors = ["#c0392b", "#2c7be5", "#f1c40f", "#27ae60", "#8e44ad", "#e67e22", "#16a085"];
    for (let s = 0; s < 2; s++) {
      const y0 = 1.0 + s * 1.7;
      el("polygon", { points: pts([iso(0, y0, 0), iso(0, y0 + 1.5, 0), iso(0, y0 + 1.5, 3.0), iso(0, y0, 3.0)]), fill: "#8a6a47" }, g);
      for (let r = 0; r < 4; r++) {
        for (let b = 0; b < 7; b++) {
          const yy = y0 + 0.1 + b * 0.19, zz = 0.2 + r * 0.7;
          el("polygon", { points: pts([iso(0.02, yy, zz), iso(0.02, yy + 0.15, zz), iso(0.02, yy + 0.15, zz + 0.5), iso(0.02, yy, zz + 0.5)]), fill: shelfColors[(b + r * 3 + s) % shelfColors.length] }, g);
        }
      }
    }
    // bảng trắng ghi bước hiện tại
    const wb = el("g", { id: "whiteboard" }, g);
    el("polygon", { points: pts([iso(3.2, 0, 1.3), iso(7.4, 0, 1.3), iso(7.4, 0, 3.1), iso(3.2, 0, 3.1)]), fill: "#ffffff", stroke: "#aab2bf", "stroke-width": 2 }, wb);
    const [lx, ly] = iso(5.3, 0, 2.35);
    const t = el("text", { x: lx, y: ly, class: "wb-text", "text-anchor": "middle", transform: `skewY(26.565) ` }, wb);
    t.setAttribute("transform", `translate(${lx},${ly}) skewY(26.565) translate(${-lx},${-ly})`);
    t.textContent = "P–";
    t.id = "wb-stage";
    const [sx, sy] = iso(5.3, 0, 1.75);
    const t2 = el("text", { x: sx, y: sy, class: "wb-sub", "text-anchor": "middle" }, wb);
    t2.setAttribute("transform", `translate(${sx},${sy}) skewY(26.565) translate(${-sx},${-sy})`);
    t2.id = "wb-sub";
    t2.textContent = "paper-factory";
    // màn hình tiến độ
    el("polygon", { points: pts([iso(0, 5.0, 1.4), iso(0, 7.0, 1.4), iso(0, 7.0, 2.6), iso(0, 5.0, 2.6)]), fill: "#1f2633" }, g);
    el("polygon", { id: "progress-bar", points: pts([iso(0.01, 5.15, 1.85), iso(0.01, 5.15, 1.85), iso(0.01, 5.15, 2.15), iso(0.01, 5.15, 2.15)]), fill: "#30a46c" }, g);
  }

  function plant(g, x, y) {
    box(g, x - 0.25, y - 0.25, 0, 0.5, 0.5, 0.45, "#9c6b3f");
    const [px, py] = iso(x, y, 0.95);
    el("circle", { cx: px, cy: py, r: 14, fill: "#3f8f4f" }, g);
    el("circle", { cx: px - 8, cy: py + 4, r: 10, fill: "#4fa25f" }, g);
    el("circle", { cx: px + 8, cy: py + 3, r: 10, fill: "#37804a" }, g);
  }

  function sofa(g, x, y) {
    box(g, x, y, 0, 2.2, 0.9, 0.35, "#8f9cb3");
    box(g, x, y + 0.7, 0.35, 2.2, 0.25, 0.45, "#7d8aa1");
    box(g, x + 0.7, y - 1.3, 0, 0.9, 0.6, 0.38, "#dfe3ea");
  }

  /**
   * Vẽ lại cả văn phòng. Trả về đối tượng điều khiển:
   *   setStatus(id, status), setStage(stageId, idx, total), anchors (id -> {left%, top%})
   */
  function render(svg, overlay, agentsIn, onPick) {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    overlay.innerHTML = "";
    const coord = agentsIn.find(a => a.id === "coordinator");
    const agents = orderAgents(agentsIn.filter(a => a.id !== "coordinator"));
    const spots = slots(agents.length);
    const maxY = Math.max(...spots.map(s => s[1]));
    const W = 17, D = Math.max(12.6, maxY + 2.4), H = 3.6;

    const minX = iso(0, D)[0] - 20, maxX = iso(W, 0)[0] + 20;
    const minY = iso(0, 0, H + 0.2)[1] - 70, maxYpx = iso(W, D, -0.3)[1] + 20;
    const vb = [minX, minY, maxX - minX, maxYpx - minY];
    svg.setAttribute("viewBox", vb.join(" "));
    overlay.parentElement.style.aspectRatio = `${vb[2]} / ${vb[3]}`;

    const g = el("g", {}, svg);
    drawRoom(g, W, D, H);

    // vật thể vẽ theo thứ tự chiều sâu (x+y nhỏ vẽ trước)
    const items = [];
    agents.forEach((a, i) => items.push({ depth: spots[i][0] + spots[i][1], draw: () => drawDesk(g, spots[i][0], spots[i][1], a), id: a.id, pos: spots[i] }));
    const cpos = [8.5, 6.3];
    if (coord) items.push({ depth: cpos[0] + cpos[1], draw: () => drawRoundTable(g, cpos[0], cpos[1], coord), id: coord.id, pos: cpos, coord: true });
    items.push({ depth: 1.2 + 11.6, draw: () => plant(g, 0.7, D - 0.8) });
    items.push({ depth: 16.3 + 0.7, draw: () => plant(g, W - 0.7, 0.7) });
    items.push({ depth: 8.6 + 0.8, draw: () => plant(g, 8.2, 0.7) });
    items.sort((a, b) => a.depth - b.depth);

    const nodes = {};
    const anchors = {};
    items.forEach(it => {
      const r = it.draw();
      if (!it.id) return;
      nodes[it.id] = r.grp;
      const [ax, ay] = iso(it.pos[0], it.pos[1] + (it.coord ? 1.2 : 0.85), 1.75);
      anchors[it.id] = { left: ((ax - vb[0]) / vb[2]) * 100, top: ((ay - vb[1]) / vb[3]) * 100 };
      r.grp.addEventListener("click", () => onPick && onPick(it.id));
    });

    // nhãn HTML phủ trên SVG
    const labels = {};
    [coord].concat(agents).filter(Boolean).forEach(a => {
      const an = anchors[a.id];
      const wrap = document.createElement("div");
      wrap.className = "tag-wrap";
      wrap.style.left = an.left + "%";
      wrap.style.top = an.top + "%";
      wrap.dataset.agent = a.id;
      const bubble = document.createElement("div");
      bubble.className = "bubble";
      const tag = document.createElement("button");
      tag.className = "tag idle" + (a.id === "coordinator" ? " coord" : "");
      tag.style.setProperty("--c", a.color || "#1f2a44");
      tag.title = a.description || a.label;
      const dot = document.createElement("i");
      dot.className = "dot";
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = a.label || a.id;
      const tick = document.createElement("span");
      tick.className = "tick";
      tick.textContent = "✓";
      tag.append(dot, name, tick);
      tag.addEventListener("click", () => onPick && onPick(a.id));
      const task = document.createElement("div");
      task.className = "task";
      wrap.append(bubble, tag, task);
      overlay.appendChild(wrap);
      labels[a.id] = { wrap, tag, bubble, task };
    });

    const bubbleTimers = {};
    return {
      setStatus(id, status, taskText) {
        const n = nodes[id], l = labels[id];
        if (n) n.setAttribute("class", `desk${id === "coordinator" ? " coord" : ""} s-${status}`);
        if (l) {
          l.tag.className = `tag ${status}${id === "coordinator" ? " coord" : ""}`;
          if (taskText !== undefined) l.task.textContent = taskText || "";
          if (status !== "working") l.bubble.classList.remove("show");
        }
        if (n) n.querySelectorAll(".screen polygon:first-child").forEach(p => {
          p.setAttribute("fill", status === "working" ? (p.parentNode.getAttribute("data-color") || "#3e7bfa") : "#1f2633");
        });
      },
      say(id, text) {
        const l = labels[id];
        if (!l) return;
        l.bubble.textContent = text;
        l.bubble.classList.add("show");
        clearTimeout(bubbleTimers[id]);
        bubbleTimers[id] = setTimeout(() => l.bubble.classList.remove("show"), 6000);
      },
      setStage(stageId, idx, total, sub) {
        const t = svg.querySelector("#wb-stage");
        if (t) t.textContent = stageId || "P–";
        const s = svg.querySelector("#wb-sub");
        if (s) s.textContent = (sub && sub.length > 18 ? sub.slice(0, 17) + "…" : sub) || "paper-factory";
        const bar = svg.querySelector("#progress-bar");
        if (bar) {
          const frac = total ? Math.max(0, Math.min(1, (idx + 1) / total)) : 0;
          const y1 = 5.15 + 1.7 * frac;
          bar.setAttribute("points", pts([iso(0.01, 5.15, 1.85), iso(0.01, y1, 1.85), iso(0.01, y1, 2.15), iso(0.01, 5.15, 2.15)]));
        }
      },
      has(id) { return !!labels[id]; },
    };
  }

  window.Office = { render };
})();
