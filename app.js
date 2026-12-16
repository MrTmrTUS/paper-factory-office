/* Điều khiển giao diện: nhận sự kiện từ máy chủ (SSE), cập nhật văn phòng, nhật ký và điểm duyệt. */
(function () {
  "use strict";
  const TOKEN = document.querySelector('meta[name="pf-token"]').content;
  const $ = (id) => document.getElementById(id);

  const S = {
    config: null, office: null, agents: {}, stage: null, checkpoint: null,
    status: "idle", mode: "demo", lastSeq: 0, done: {}, cps: {}, history: {},
  };

  // ---------- gọi API ----------
  async function api(path, body) {
    const opt = body === undefined
      ? { headers: { "X-PF-Token": TOKEN } }
      : { method: "POST", headers: { "X-PF-Token": TOKEN, "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const r = await fetch(path, opt);
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || `Lỗi ${r.status}`);
    return data;
  }

  // ---------- markdown tối giản, an toàn ----------
  function esc(s) {
    return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function md(text) {
    const lines = esc(text || "").split(/\r?\n/);
    let html = "", inList = false, inCode = false;
    for (let ln of lines) {
      if (/^```/.test(ln)) { html += inCode ? "</pre>" : "<pre>"; inCode = !inCode; continue; }
      if (inCode) { html += ln + "\n"; continue; }
      ln = ln.replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/^#{1,6}\s+(.*)$/, "<strong>$1</strong>");
      const li = /^\s*(?:[-*]|\d+[.)])\s+(.*)$/.exec(ln);
      if (li) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${li[1]}</li>`; continue; }
      if (inList) { html += "</ul>"; inList = false; }
      if (/^\|.*\|$/.test(ln.trim())) { html += `<div class="tbl">${ln}</div>`; continue; }
      html += ln.trim() ? `<p>${ln}</p>` : "";
    }
    if (inList) html += "</ul>";
    if (inCode) html += "</pre>";
    return html;
  }

  // ---------- văn phòng ----------
  function agentInfo(id) { return S.agents[id] || { id, label: id, color: "#8b8d98" }; }

  function buildOffice(agentList) {
    S.agents = {};
    agentList.forEach(a => { S.agents[a.id] = a; });
    S.done = {}; S.history = {};
    S.office = window.Office.render($("office"), $("overlay"), agentList, showAgent);
    agentList.forEach(a => S.office.setStatus(a.id, "idle", ""));
    $("sub").textContent = `Đội ${agentList.length - 1} agent viết bài báo` +
      (agentList.some(a => a.placeholder) ? " · văn phòng mẫu (chưa chọn kho)" : "");
  }

  function buildStepper() {
    const ol = $("stepper");
    ol.innerHTML = "";
    S.config.pipeline.stages.forEach((st) => {
      const li = document.createElement("li");
      li.dataset.stage = st.id;
      li.innerHTML = `<b>${esc(st.id)}</b><span>${esc(st.name)}</span>` +
        st.checkpoints.map(c => `<em data-cp="${esc(c)}" title="${esc(S.config.pipeline.checkpoints[c] || "")}">${esc(c)}</em>`).join("");
      ol.appendChild(li);
    });
  }

  function stageIndex(id) { return S.config.pipeline.stages.findIndex(s => s.id === id); }

  function renderBanner() {
    const stages = S.config.pipeline.stages;
    const i = stageIndex(S.stage);
    const st = stages[i];
    const step = $("banner-step"), text = $("banner-text"), banner = $("banner");
    banner.className = "banner " + S.status;
    if (S.status === "waiting" && S.checkpoint) {
      step.textContent = `Điểm duyệt ${S.checkpoint}`;
      text.textContent = S.config.pipeline.checkpoints[S.checkpoint] || "Chờ anh quyết";
    } else if (S.status === "waiting") {
      step.textContent = st ? `Bước ${i + 1}/${stages.length}` : "Chờ anh";
      text.textContent = "Điều phối viên đang chờ anh trả lời";
    } else if (st) {
      step.textContent = `Bước ${i + 1}/${stages.length}`;
      text.textContent = `${st.id} · ${st.name}`;
    } else if (S.status === "running") {
      step.textContent = "Đang chạy";
      text.textContent = "Điều phối viên đang đọc yêu cầu";
    } else {
      step.textContent = "Sẵn sàng";
      text.textContent = S.mode === "demo" ? "Bấm Bắt đầu để xem chạy thử" : "Chọn lệnh và bấm Bắt đầu";
    }
    document.querySelectorAll("#stepper li").forEach(li => {
      const j = stageIndex(li.dataset.stage);
      li.className = j < i ? "past" : j === i ? "current" : "";
    });
    document.querySelectorAll("#stepper em").forEach(em => {
      em.className = S.cps[em.dataset.cp] === "done" ? "done" : (S.checkpoint === em.dataset.cp && S.status === "waiting" ? "now" : "");
    });
    if (S.office) S.office.setStage(S.stage, i, stages.length, st ? st.name : "");
  }

  function renderStatus() {
    const chip = $("status-chip");
    const label = { idle: "Sẵn sàng", running: "Đang chạy", waiting: "Chờ anh duyệt", error: "Có lỗi" }[S.status] || S.status;
    chip.textContent = (S.mode === "demo" ? "Chạy thử · " : "") + label;
    chip.className = "chip " + S.status;
    $("start-card").hidden = S.status === "waiting";
    $("start-btn").hidden = S.status === "running";
    $("stop-btn").hidden = !(S.status === "running" || S.status === "waiting");
    if (S.status === "waiting") $("stop-btn").hidden = true;
    $("cp-card").hidden = S.status !== "waiting";
    ["cmd", "prompt", "resume"].forEach(id => { $(id).disabled = S.status === "running"; });
    $("mode-demo").classList.toggle("on", S.mode === "demo");
    $("mode-real").classList.toggle("on", S.mode === "real");
    $("start-real").hidden = S.mode === "demo";
    $("start-demo").hidden = S.mode !== "demo";
    $("start-btn").textContent = S.mode === "demo" ? "Bắt đầu chạy thử" : "Bắt đầu";
    if (S.office) {
      S.office.setStatus("coordinator",
        S.status === "running" ? "working" : S.status === "waiting" ? "waiting" : S.status === "error" ? "error" : "idle");
    }
    renderBanner();
  }

  // ---------- nhật ký ----------
  function feed(kind, agentId, html, opts) {
    const ol = $("feed");
    const li = document.createElement("li");
    li.className = "ev " + kind;
    const a = agentId ? agentInfo(agentId) : null;
    const time = opts && opts.at ? `<time>${esc(opts.at)}</time>` : "";
    const who = a ? `<span class="who" style="--c:${esc(a.color || "#888")}">${esc(a.label || a.id)}</span>` : "";
    li.innerHTML = `${time}${who}<div class="body">${html}</div>`;
    ol.appendChild(li);
    while (ol.children.length > 500) ol.removeChild(ol.firstChild);
    const box = ol.parentElement;
    if (box.scrollHeight - box.scrollTop - box.clientHeight < 160) box.scrollTop = box.scrollHeight;
  }

  function remember(agentId, line) {
    (S.history[agentId] = S.history[agentId] || []).push(line);
    if (S.history[agentId].length > 30) S.history[agentId].shift();
  }

  // ---------- xử lý sự kiện ----------
  function handle(ev) {
    if (ev.seq && ev.seq <= S.lastSeq) return;
    if (ev.seq) S.lastSeq = ev.seq;
    if (ev.office_status) S.status = ev.office_status;
    switch (ev.kind) {
      case "reset":
        S.mode = ev.mode; S.stage = null; S.checkpoint = null; S.cps = {};
        $("feed").innerHTML = "";
        $("warn-card").hidden = true;
        buildOffice(ev.agents);
        break;
      case "session":
        if (ev.missing_agents && ev.missing_agents.length && ev.loaded_agents && ev.loaded_agents.length) {
          warn(`Phiên Claude này không nạp được ${ev.missing_agents.length} agent (${esc(ev.missing_agents.join(", "))}). ` +
            "Điều phối viên sẽ dùng chế độ dự phòng của SKILL.md; văn phòng vẫn đoán agent theo tên trong lệnh giao việc.");
        }
        if (ev.session_id && ev.session_id !== "demo") feed("sys", null, `Phiên <code>${esc(ev.session_id.slice(0, 8))}</code>${ev.model ? " · " + esc(ev.model) : ""}${ev.permission_mode ? " · quyền " + esc(ev.permission_mode) : ""}`, ev);
        break;
      case "turn_start":
        S.status = "running"; S.checkpoint = null;
        Object.keys(S.agents).forEach(id => { if (id !== "coordinator" && S.office) S.office.setStatus(id, "idle", ""); });
        feed("user", null, `<span class="you">Anh</span> ${md(ev.prompt)}`, ev);
        break;
      case "stage":
        S.stage = ev.stage;
        { const st = S.config.pipeline.stages[stageIndex(ev.stage)]; feed("stage", null, `Sang <b>${esc(ev.stage)}</b> · ${esc(st ? st.name : "")}`, ev); }
        break;
      case "agent_status":
        if (S.office) S.office.setStatus(ev.agent, ev.status, ev.status === "working" ? ev.task : "");
        if (ev.status === "working") {
          feed("assign", ev.agent, `Nhận việc: ${esc(ev.task || "")}`, ev);
          remember(ev.agent, `${ev.at} nhận việc: ${ev.task || ""}`);
        } else if (ev.status === "error") {
          feed("error", ev.agent, "Báo lỗi khi làm việc", ev);
        }
        break;
      case "activity":
        if (S.office) S.office.say(ev.agent, ev.text);
        remember(ev.agent, `${ev.at} ${ev.text}`);
        if ($("show-tools").checked) feed("tool", ev.agent, esc(ev.text), ev);
        break;
      case "message":
        remember(ev.agent, `${ev.at} ${ev.text.slice(0, 160)}`);
        feed("msg", ev.agent, md(ev.agent === "coordinator" ? ev.text : clip(ev.text, 600)), ev);
        break;
      case "checkpoint_mark":
        S.cps[ev.checkpoint] = "done";
        break;
      case "turn_end":
        S.checkpoint = ev.checkpoint || null;
        if (ev.checkpoint && S.cps[ev.checkpoint] !== "done") S.cps[ev.checkpoint] = "open";
        Object.keys(S.cps).forEach(k => { if (k !== ev.checkpoint && S.cps[k] === "open") S.cps[k] = "done"; });
        $("cp-title").textContent = ev.checkpoint ? `Điểm duyệt ${ev.checkpoint}` : (ev.final ? "Xong" : "Điều phối viên hỏi anh");
        $("cp-desc").textContent = ev.checkpoint ? (S.config.pipeline.checkpoints[ev.checkpoint] || "") : "";
        $("cp-text").innerHTML = md(ev.text || "(không có nội dung)");
        if (ev.denials && ev.denials.length) {
          warn("Claude bị chặn " + ev.denials.length + " thao tác vì chưa được phép: " +
            ev.denials.map(d => `<code>${esc(d.tool)}</code>`).join(", ") +
            ". Thêm công cụ đó vào Cài đặt → Công cụ được phép, rồi trả lời để làm tiếp.");
        }
        if (!ev.ok) feed("error", "coordinator", "Lượt chạy kết thúc với lỗi.", ev);
        if (typeof ev.cost_usd === "number" && ev.cost_usd > 0) feed("sys", null, `Lượt này: khoảng $${ev.cost_usd.toFixed(2)} (ước tính của Claude Code)`, ev);
        if (ev.final) { S.status = "idle"; }
        break;
      case "stopped":
        feed("sys", null, esc(ev.text), ev);
        Object.keys(S.agents).forEach(id => S.office && S.office.setStatus(id, "idle", ""));
        break;
      case "error":
        feed("error", null, esc(ev.text), ev);
        break;
      case "log":
        if (ev.stream === "stderr") feed("error", null, `<code>${esc(clip(ev.text, 400))}</code>`, ev);
        break;
      case "status":
        break;
    }
    renderStatus();
  }

  function clip(s, n) { s = String(s || ""); return s.length > n ? s.slice(0, n) + "…" : s; }
  function warn(html) { const w = $("warn-card"); w.innerHTML = html; w.hidden = false; }

  // ---------- chi tiết một agent ----------
  function showAgent(id) {
    const a = agentInfo(id);
    const pop = $("agent-pop");
    const hist = (S.history[id] || []).slice(-12).map(l => `<li>${esc(l)}</li>`).join("") || "<li>Chưa có hoạt động.</li>";
    pop.innerHTML = `<button class="x" aria-label="Đóng">×</button>
      <h3 style="--c:${esc(a.color || "#888")}"><i class="dot"></i>${esc(a.label || id)}</h3>
      <p class="id"><code>${esc(id)}</code>${a.model ? " · model " + esc(a.model) : ""}${a.file ? " · " + esc(a.file) : ""}</p>
      <p>${esc(a.description || "")}</p>
      <h4>Hoạt động gần đây</h4><ol>${hist}</ol>`;
    pop.hidden = false;
    pop.querySelector(".x").onclick = () => { pop.hidden = true; };
  }

  // ---------- cài đặt ----------
  function fillSettings() {
    const s = S.config.settings;
    $("s-vault").value = s.vault || "";
    $("s-perm").value = s.permission_mode || "acceptEdits";
    $("s-tools").value = (s.allowed_tools || []).join("\n");
    $("s-model").value = s.model || "";
    $("s-claude").value = s.claude_path || "";
    $("s-speed").value = s.demo_speed || 1;
    $("s-info").textContent = (S.config.claude_found ? "Đã tìm thấy lệnh claude." : "Chưa tìm thấy lệnh claude trên máy.") +
      (S.config.vault_ok ? " Kho hợp lệ." : " Kho chưa chọn hoặc không có .claude\\agents.");
    $("s-error").textContent = "";
  }

  async function saveSettings(e) {
    e.preventDefault();
    try {
      const r = await api("/api/settings", {
        vault: $("s-vault").value, permission_mode: $("s-perm").value,
        allowed_tools: $("s-tools").value.split(/\r?\n/), model: $("s-model").value,
        claude_path: $("s-claude").value, demo_speed: $("s-speed").value,
      });
      S.config = r.config;
      if (S.status !== "running" && S.status !== "waiting") buildOffice(S.config.agents);
      fillCommands();
      renderStatus();
      $("settings").close();
    } catch (err) { $("s-error").textContent = err.message; }
  }

  function fillCommands() {
    const sel = $("cmd");
    const cmds = S.config.commands.length ? S.config.commands : [{ command: "/viet-bai-bao", description: "Bắt đầu bài mới hoặc làm tiếp" }];
    sel.innerHTML = cmds.map(c => `<option value="${esc(c.command)}">${esc(c.command)}</option>`).join("") +
      `<option value="">(gõ tự do, không dùng lệnh)</option>`;
    const upd = () => {
      const c = cmds.find(x => x.command === sel.value);
      $("cmd-hint").textContent = c ? [c.description, c.hint].filter(Boolean).join(" · ") : "Gõ nguyên văn điều anh muốn đội làm.";
    };
    sel.onchange = upd; upd();
    $("resume").parentElement.hidden = !S.config.settings.last_session_id;
  }

  // ---------- nút bấm ----------
  async function start() {
    try {
      let prompt = "";
      if (S.mode === "real") {
        prompt = [$("cmd").value, $("prompt").value.trim()].filter(Boolean).join(" ");
        if (!S.config.vault_ok) { $("settings").showModal(); fillSettings(); $("s-error").textContent = "Chọn thư mục kho trước khi chạy thật."; return; }
      }
      await api("/api/start", { mode: S.mode, prompt, resume: $("resume").checked });
    } catch (err) { alert(err.message); }
  }
  async function reply(text) {
    if (!text.trim()) { $("reply").focus(); return; }
    try { await api("/api/reply", { text }); $("reply").value = ""; } catch (err) { alert(err.message); }
  }
  async function setMode(mode) {
    if (S.status === "running" || S.status === "waiting") { alert("Đang có lượt chạy. Bấm Dừng trước khi đổi chế độ."); return; }
    try {
      const r = await api("/api/settings", { mode });
      S.config = r.config; S.mode = mode; S.stage = null;
      buildOffice(S.config.agents); fillCommands(); renderStatus();
      if (mode === "real" && !S.config.vault_ok) { fillSettings(); $("settings").showModal(); }
    } catch (err) { alert(err.message); }
  }

  function connect() {
    const es = new EventSource(`/api/events?token=${encodeURIComponent(TOKEN)}&after=${S.lastSeq}`);
    es.onmessage = (m) => { try { handle(JSON.parse(m.data)); } catch (e) { console.error(e); } };
    es.onerror = () => { es.close(); setTimeout(connect, 1500); };
  }

  async function init() {
    S.config = await api("/api/config");
    S.mode = S.config.mode; S.status = S.config.status;
    buildOffice(S.config.agents);
    buildStepper(); fillCommands(); renderStatus();
    $("start-btn").onclick = start;
    $("stop-btn").onclick = () => api("/api/stop", {}).catch(e => alert(e.message));
    $("approve-btn").onclick = () => reply(($("reply").value.trim() ? $("reply").value.trim() + "\n\n" : "") + "Duyệt. Làm tiếp.");
    $("reply-btn").onclick = () => reply($("reply").value);
    $("reply").addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) reply($("reply").value); });
    $("mode-demo").onclick = () => setMode("demo");
    $("mode-real").onclick = () => setMode("real");
    $("open-settings").onclick = () => { fillSettings(); $("settings").showModal(); };
    $("s-save").onclick = saveSettings;
    document.addEventListener("keydown", e => { if (e.key === "Escape") $("agent-pop").hidden = true; });
    connect();
  }

  init().catch(err => { document.body.insertAdjacentHTML("afterbegin", `<p class="fatal">Không kết nối được máy chủ: ${esc(err.message)}</p>`); });
})();
