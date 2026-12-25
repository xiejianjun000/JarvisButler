/* JarvisButler UI: one model choice for text and voice. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");

  let state = { providers: [], active_provider: "", active_model: "", voice: {}, sessions: [] };
  let sid = "";
  let cache = {};
  let controller = null;
  let speakOn = true;
  let voice = null;

  async function api(path, opts) {
    const r = await fetch(path, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  }

  function setStatus(text) { $("status").textContent = text; }

  function renderChip() {
    const p = state.providers.find((x) => x.id === state.active_provider);
    const label = state.active_model || (p ? p.label : "选择模型");
    $("modelName").textContent = label.length > 34 ? label.slice(0, 33) + "…" : label;
    $("modelDot").classList.toggle("off", !state.active_provider);
    if (p && state.active_model) {
      setStatus(`当前模型：${p.label} / ${state.active_model} · 文字与语音共用`);
    } else {
      setStatus("未连接模型 · 点击右上角选择模型或进入「模型与设置」");
    }
  }

  function renderSessions() {
    $("sessions").innerHTML = state.sessions.map((s) =>
      `<button class="session ${s.id === sid ? "active" : ""}" data-sid="${esc(s.id)}">${esc(s.title || "新对话")}</button>`
    ).join("");
  }

  function renderMessages(rows) {
    $("empty").hidden = rows.length > 0;
    $("messages").innerHTML = rows.map((m) =>
      `<div class="msg ${esc(m.role)}"><div><div class="bubble">${esc(m.content)}</div>` +
      `<div class="meta">${esc(m.role === "user" ? "你" : (m.model || "JarvisButler"))}</div></div></div>`
    ).join("");
    $("chat").scrollTop = $("chat").scrollHeight;
  }

  async function loadState() {
    state = await api("/api/state");
    if (!sid && state.sessions.length) sid = state.sessions[0].id;
    renderChip(); renderSessions(); renderProviders();
    const v = state.voice || {};
    $("vLang").value = v.language || "zh-CN";
    $("vMode").value = v.mode || "push";
    if (voice) { voice.lang = $("vLang").value; voice.mode = $("vMode").value; }
    if (sid) renderMessages((await api("/api/messages?session=" + encodeURIComponent(sid))).messages || []);
  }

  async function loadModels(pid, force) {
    if (cache[pid] && !force) return cache[pid];
    const d = await api("/api/models?provider=" + encodeURIComponent(pid));
    cache[pid] = d.models || [];
    return cache[pid];
  }

  async function renderPicker(filter) {
    const pop = $("picker");
    const q = (filter || "").trim().toLowerCase();
    const items = state.providers.filter((p) => p.base_url || p.credential_source !== "none" || p.id === "ollama");
    let html = `<input id="pickerSearch" placeholder="搜索模型…" value="${esc(filter || "")}">`;
    let rows = [];
    for (const p of items) {
      let models = [];
      try { models = await loadModels(p.id); } catch (_) {}
      for (const m of models) {
        const id = typeof m === "string" ? m : m.id;
        if (!id) continue;
        if (q && !`${id} ${p.label} ${p.id}`.toLowerCase().includes(q)) continue;
        rows.push({ pid: p.id, label: p.label, model: id,
          active: p.id === state.active_provider && id === state.active_model });
      }
    }
    rows.sort((a, b) => Number(b.active) - Number(a.active));
    for (const r of rows.slice(0, 80)) {
      html += `<button class="row ${r.active ? "cur" : ""}" data-p="${esc(r.pid)}" data-m="${esc(r.model)}">` +
        `<span>${r.active ? "✓ " : ""}${esc(r.model)}</span><small>${esc(r.label)}</small></button>`;
    }
    if (!rows.length) html += `<div class="muted" style="padding:10px">${items.length ? "未找到模型，请检查 API 地址与密钥" : "尚未连接模型"}</div>`;
    html += `<button class="link" data-open-settings>⚙ 管理模型 / 添加连接</button>`;
    pop.innerHTML = html;
    const se = $("pickerSearch");
    if (se) { se.focus(); se.oninput = () => renderPicker(se.value); }
  }

  function renderProviders() {
    $("providerList").innerHTML = (state.providers || []).map((p) =>
      `<div class="provider-row"><strong>${esc(p.label)}</strong>` +
      `<small>${esc(p.base_url || "默认地址")} · 凭据：${esc(p.credential_source)}</small>` +
      `<button class="btn ghost" data-del="${esc(p.id)}">删除</button></div>`
    ).join("");
  }

  async function selectModel(pid, model) {
    try {
      await api("/api/select", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: pid, model, session: sid }) });
      state.active_provider = pid; state.active_model = model;
      renderChip();
      $("picker").hidden = true;
      $("modelChip").setAttribute("aria-expanded", "false");
    } catch (e) { setStatus("选择模型失败：" + e.message); }
  }

  async function send(text, fromVoice) {
    text = String(text || "").trim();
    if (!text || controller) return;
    if (!sid) {
      sid = (await api("/api/sessions", { method: "POST" })).session.id;
      await loadState();
    }
    const row = { role: "user", content: text };
    const messages = [...(await api("/api/messages?session=" + encodeURIComponent(sid))).messages || [], row];
    renderMessages(messages);
    $("input").value = "";
    controller = new AbortController();
    $("sendBtn").hidden = true; $("stopBtn").hidden = false;
    setStatus("正在回复…");
    let answer = "";
    let bubble = null;
    try {
      const r = await fetch("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" }, signal: controller.signal,
        body: JSON.stringify({ session: sid, text })
      });
      const reader = r.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const part of parts) {
          const line = part.split("\n").find((l) => l.startsWith("data:"));
          if (!line) continue;
          const ev = JSON.parse(line.slice(5).trim());
          if (ev.type === "delta") {
            answer += ev.text;
            if (!bubble) {
              const div = document.createElement("div");
              div.className = "msg assistant";
              div.innerHTML = `<div><div class="bubble"></div><div class="meta">${esc(state.active_model || "JarvisButler")}</div></div>`;
              $("messages").appendChild(div);
              bubble = div.querySelector(".bubble");
              $("empty").hidden = true;
            }
            bubble.textContent = answer;
            $("chat").scrollTop = $("chat").scrollHeight;
          } else if (ev.type === "error") {
            setStatus("模型错误：" + ev.message);
          } else if (ev.type === "cancelled") {
            setStatus("已停止");
          }
        }
      }
      if (answer && speakOn && fromVoice) voice.speak(answer);
      if (answer) setStatus("完成");
    } catch (e) {
      if (e.name !== "AbortError") setStatus("请求失败：" + e.message);
    } finally {
      controller = null;
      $("sendBtn").hidden = false; $("stopBtn").hidden = true;
      await loadState();
    }
  }

  async function showDoctor() {
    const panel = $("doctorPanel");
    panel.hidden = false;
    panel.innerHTML = "<h3>系统自检</h3><div class='muted'>检查中…</div>";
    const d = await api("/api/doctor");
    panel.innerHTML = "<h3>系统自检</h3>" + d.checks.map((c) =>
      `<div class="check"><span class="${c.ok ? "ok" : "bad"}">${c.ok ? "✓" : "✕"}</span>` +
      `<div><strong>${esc(c.name)}</strong> <small>${esc(c.detail)}</small>` +
      (c.hint ? `<div><small>${esc(c.hint)}</small></div>` : "") + "</div></div>"
    ).join("");
  }

  $("newChat").onclick = async () => {
    sid = (await api("/api/sessions", { method: "POST" })).session.id;
    renderMessages([]); await loadState(); $("input").focus();
  };
  $("sessions").onclick = async (e) => {
    const b = e.target.closest("[data-sid]");
    if (!b) return;
    sid = b.dataset.sid;
    renderMessages((await api("/api/messages?session=" + encodeURIComponent(sid))).messages || []);
    await loadState();
  };
  $("modelChip").onclick = async (e) => {
    e.stopPropagation();
    const pop = $("picker");
    pop.hidden = !pop.hidden;
    $("modelChip").setAttribute("aria-expanded", String(!pop.hidden));
    if (!pop.hidden) await renderPicker("");
  };
  $("picker").onclick = async (e) => {
    const row = e.target.closest(".row");
    if (row) { await selectModel(row.dataset.p, row.dataset.m); return; }
    if (e.target.closest("[data-open-settings]")) { $("picker").hidden = true; $("settingsModal").hidden = false; }
  };
  document.addEventListener("click", (e) => {
    if (!$("picker").hidden && !e.target.closest(".picker-wrap")) {
      $("picker").hidden = true; $("modelChip").setAttribute("aria-expanded", "false");
    }
  });
  $("toggleVoice").onclick = () => {
    speakOn = !speakOn;
    $("toggleVoice").textContent = "语音：" + (speakOn ? "开" : "关");
    if (!speakOn) voice.stopSpeak();
  };
  $("openDoctor").onclick = showDoctor;
  $("openSettings").onclick = () => { $("settingsModal").hidden = false; };
  $("closeSettings").onclick = () => { $("settingsModal").hidden = true; };
  $("addProvider").onclick = async () => {
    try {
      const item = { id: $("pType").value, base_url: $("pBase").value.trim(), model: $("pModel").value.trim() };
      await api("/api/providers", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(item) });
      const key = $("pKey").value.trim();
      if (key) {
        const r = await api("/api/credentials", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ provider: item.id, api_key: key }) });
        $("pKey").value = "";
        setStatus("密钥已保存到 " + r.stored_in + "（未写入配置文件）");
      }
      cache = {};
      await loadState();
      const models = await loadModels(item.id, true);
      if (models.length) await selectModel(item.id, item.model || models[0].id);
      else setStatus("已保存连接，请确认 API 地址、密钥或手动填写模型名");
    } catch (e) { setStatus("保存失败：" + e.message); }
  };
  $("providerList").onclick = async (e) => {
    const b = e.target.closest("[data-del]");
    if (!b) return;
    await fetch("/api/providers?id=" + encodeURIComponent(b.dataset.del), { method: "DELETE" });
    cache = {}; await loadState();
  };
  $("saveVoice").onclick = async () => {
    const d = await api("/api/voice", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language: $("vLang").value, mode: $("vMode").value }) });
    state.voice = d.voice;
    voice.lang = d.voice.language; voice.mode = d.voice.mode;
    setStatus("语音设置已保存");
  };
  $("sendBtn").onclick = () => send($("input").value, false);
  $("stopBtn").onclick = () => controller && controller.abort();
  $("micBtn").onclick = () => voice.toggle();
  $("input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send($("input").value, false); }
  });
  document.querySelectorAll(".hints span").forEach((s) => s.onclick = () => send(s.textContent, false));

  voice = new window.JarvisVoice({
    lang: "zh-CN", mode: "push",
    onStatus: setStatus,
    onText: (t) => send(t, true)
  });

  loadState().catch((e) => setStatus("加载失败：" + e.message));
})();
