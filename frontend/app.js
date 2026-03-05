let sessionId = "";
let currentPbom = null;
let currentRoute = null;

const els = {
  sessionLabel: document.getElementById("sessionLabel"),
  homeView: document.getElementById("homeView"),
  pbomView: document.getElementById("pbomView"),
  routeView: document.getElementById("routeView"),
  pbomLayout: document.getElementById("pbomLayout"),
  routeLayout: document.getElementById("routeLayout"),

  goPbomBtn: document.getElementById("goPbomBtn"),
  goRouteBtn: document.getElementById("goRouteBtn"),
  pbomBackBtn: document.getElementById("pbomBackBtn"),
  routeBackBtn: document.getElementById("routeBackBtn"),

  pbomFileInput: document.getElementById("pbomFileInput"),
  pbomJsonInput: document.getElementById("pbomJsonInput"),
  pbomProductSelect: document.getElementById("pbomProductSelect"),
  pbomGenerateBtn: document.getElementById("pbomGenerateBtn"),
  pbomChatLog: document.getElementById("pbomChatLog"),
  pbomLockedNodes: document.getElementById("pbomLockedNodes"),
  pbomChatInput: document.getElementById("pbomChatInput"),
  pbomSendBtn: document.getElementById("pbomSendBtn"),
  pbomSuggestBtn: document.getElementById("pbomSuggestBtn"),
  pbomSuggestList: document.getElementById("pbomSuggestList"),
  pbomVersionSelect: document.getElementById("pbomVersionSelect"),
  pbomRefreshBtn: document.getElementById("pbomRefreshBtn"),
  pbomExportBtn: document.getElementById("pbomExportBtn"),
  pbomMeta: document.getElementById("pbomMeta"),
  pbomTreeWrap: document.getElementById("pbomTreeWrap"),
  pbomValidationList: document.getElementById("pbomValidationList"),
  pbomDiffList: document.getElementById("pbomDiffList"),

  routeFileInput: document.getElementById("routeFileInput"),
  routeJsonInput: document.getElementById("routeJsonInput"),
  routeProductSelect: document.getElementById("routeProductSelect"),
  routeMissingStrategy: document.getElementById("routeMissingStrategy"),
  routeGenerateBtn: document.getElementById("routeGenerateBtn"),
  routeUsePbomBtn: document.getElementById("routeUsePbomBtn"),
  routeChatLog: document.getElementById("routeChatLog"),
  routeLockedOps: document.getElementById("routeLockedOps"),
  routeChatInput: document.getElementById("routeChatInput"),
  routeSendBtn: document.getElementById("routeSendBtn"),
  routeSuggestBtn: document.getElementById("routeSuggestBtn"),
  routeSuggestList: document.getElementById("routeSuggestList"),
  routeVersionSelect: document.getElementById("routeVersionSelect"),
  routeRefreshBtn: document.getElementById("routeRefreshBtn"),
  routeExportBtn: document.getElementById("routeExportBtn"),
  routeMeta: document.getElementById("routeMeta"),
  routeTableWrap: document.getElementById("routeTableWrap"),
  routeDiffList: document.getElementById("routeDiffList"),
};

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `请求失败: ${res.status}`);
  }
  return data;
}

function showView(name) {
  els.homeView.classList.add("hidden");
  els.pbomView.classList.add("hidden");
  els.routeView.classList.add("hidden");
  if (name === "home") els.homeView.classList.remove("hidden");
  if (name === "pbom") els.pbomView.classList.remove("hidden");
  if (name === "route") els.routeView.classList.remove("hidden");
}

function appendMsg(target, role, text) {
  const el = document.createElement("div");
  el.className = `msg ${role}`;
  el.textContent = `${role === "user" ? "你" : "助手"}: ${text}`;
  target.appendChild(el);
  target.scrollTop = target.scrollHeight;
}

function renderList(target, items, emptyText) {
  target.innerHTML = "";
  if (!items || !items.length) {
    const li = document.createElement("li");
    li.textContent = emptyText;
    target.appendChild(li);
    return;
  }
  items.forEach((text) => {
    const li = document.createElement("li");
    li.textContent = text;
    target.appendChild(li);
  });
}

function updateProductSelect(selectEl, data) {
  selectEl.innerHTML = "";
  if (Array.isArray(data)) {
    data.forEach((item, idx) => {
      const opt = document.createElement("option");
      const name = item?.product?.name || `对象 ${idx}`;
      opt.value = String(idx);
      opt.textContent = `${idx}: ${name}`;
      selectEl.appendChild(opt);
    });
  } else {
    const opt = document.createElement("option");
    opt.value = "0";
    opt.textContent = "单对象";
    selectEl.appendChild(opt);
  }
}

function parseJsonText(text) {
  return JSON.parse(text || "{}");
}

function getCommaValues(text) {
  return (text || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderPBOMTree(nodes) {
  if (!nodes || !nodes.length) {
    return "<div>暂无节点</div>";
  }

  const byParent = new Map();
  const byId = new Map();
  nodes.forEach((n) => {
    byId.set(n.node_id, n);
    const key = n.parent_node_id || "__root__";
    if (!byParent.has(key)) byParent.set(key, []);
    byParent.get(key).push(n);
  });

  const roots = byParent.get("__root__") || [];
  nodes.forEach((n) => {
    if (n.parent_node_id && !byId.has(n.parent_node_id)) roots.push(n);
  });

  function renderNode(node) {
    const children = byParent.get(node.node_id) || [];
    const label = `
      <span class="tree-item">
        <b>${escapeHtml(node.name)}</b>
        <span class="meta">${escapeHtml(node.part_no)} | qty=${escapeHtml(node.qty)} | ${escapeHtml(node.stage)}/${escapeHtml(node.make_buy)} | ${escapeHtml(node.node_id)}</span>
      </span>
    `;
    if (!children.length) {
      return `<li>${label}</li>`;
    }
    const childHtml = children.map(renderNode).join("");
    return `<li><details open><summary>${label}</summary><ul>${childHtml}</ul></details></li>`;
  }

  const html = roots.map(renderNode).join("");
  return `<ul class="tree-root">${html}</ul>`;
}

function renderPBOM(pbom) {
  currentPbom = pbom;
  const assumptions = (pbom.assumptions || []).map((a) => `<li>${a}</li>`).join("");
  els.pbomMeta.innerHTML = `
    <div><b>pbom_id:</b> ${pbom.pbom_id}</div>
    <div><b>product_id:</b> ${pbom.product_id}</div>
    <div><b>version:</b> v${pbom.version}</div>
    <div><b>title:</b> ${pbom.title}</div>
    <div><b>summary:</b> ${pbom.change_log?.summary || ""}</div>
    <div><b>assumptions:</b><ul>${assumptions}</ul></div>
  `;

  els.pbomTreeWrap.innerHTML = renderPBOMTree(pbom.nodes || []);

  const issues = (pbom.validation?.issues || []).map((i) => `[${i.level}] ${i.code} - ${i.message}${i.node_id ? ` (${i.node_id})` : ""}`);
  renderList(els.pbomValidationList, issues, "无校验问题");

  const diffs = (pbom.change_log?.diff || []).map((d) => `[${d.type}] ${d.node_id} - ${d.detail}`);
  renderList(els.pbomDiffList, diffs, "暂无 diff");
}

function renderRoute(route) {
  currentRoute = route;
  const assumptions = (route.assumptions || []).map((a) => `<li>${a}</li>`).join("");
  els.routeMeta.innerHTML = `
    <div><b>route_id:</b> ${route.route_id}</div>
    <div><b>product_id:</b> ${route.product_id}</div>
    <div><b>version:</b> v${route.version}</div>
    <div><b>title:</b> ${route.title}</div>
    <div><b>summary:</b> ${route.change_log?.summary || ""}</div>
    <div><b>assumptions:</b><ul>${assumptions}</ul></div>
  `;

  const rows = (route.operations || [])
    .map((op) => {
      const hourItem = (op.outputs || []).find((x) => x.name === "predicted_hours");
      return `
      <tr>
        <td>${op.sequence}</td>
        <td>${op.op_id}</td>
        <td>${op.name}</td>
        <td>${op.machine?.type || ""}</td>
        <td>${(op.dependencies || []).join(",")}</td>
        <td>${hourItem ? `${hourItem.value}h` : "-"}</td>
      </tr>`;
    })
    .join("");

  els.routeTableWrap.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>sequence</th><th>op_id</th><th>name</th><th>machine</th><th>dependencies</th><th>工时</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;

  const diffs = (route.change_log?.diff || []).map((d) => `[${d.type}] ${d.op_id} - ${d.detail}`);
  renderList(els.routeDiffList, diffs, "暂无 diff");
}

async function refreshPBOMVersions() {
  if (!sessionId) return;
  const data = await api(`/api/pbom/versions?session_id=${encodeURIComponent(sessionId)}`);
  els.pbomVersionSelect.innerHTML = "";
  (data.versions || []).forEach((v) => {
    const o = document.createElement("option");
    o.value = String(v);
    o.textContent = `v${v}`;
    els.pbomVersionSelect.appendChild(o);
  });
  if (currentPbom) els.pbomVersionSelect.value = String(currentPbom.version);
}

async function refreshRouteVersions() {
  if (!sessionId) return;
  const data = await api(`/api/route/versions?session_id=${encodeURIComponent(sessionId)}`);
  els.routeVersionSelect.innerHTML = "";
  (data.versions || []).forEach((v) => {
    const o = document.createElement("option");
    o.value = String(v);
    o.textContent = `v${v}`;
    els.routeVersionSelect.appendChild(o);
  });
  if (currentRoute) els.routeVersionSelect.value = String(currentRoute.version);
}

async function initSession() {
  const data = await api("/api/session", { method: "POST", body: "{}" });
  sessionId = data.session_id;
  els.sessionLabel.textContent = `会话: ${sessionId}`;
  appendMsg(els.pbomChatLog, "assistant", "会话已创建，可先生成 PBOM。");
  appendMsg(els.routeChatLog, "assistant", "会话已创建，可生成 Route 或使用 PBOM latest。\n");
}

els.goPbomBtn.addEventListener("click", () => showView("pbom"));
els.goRouteBtn.addEventListener("click", () => showView("route"));
els.pbomBackBtn.addEventListener("click", () => showView("home"));
els.routeBackBtn.addEventListener("click", () => showView("home"));

els.pbomFileInput.addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const text = await file.text();
  els.pbomJsonInput.value = text;
  try {
    updateProductSelect(els.pbomProductSelect, parseJsonText(text));
  } catch {
    appendMsg(els.pbomChatLog, "assistant", "JSON 文件格式错误。");
  }
});

els.pbomJsonInput.addEventListener("blur", () => {
  try {
    updateProductSelect(els.pbomProductSelect, parseJsonText(els.pbomJsonInput.value));
  } catch {
    // ignore
  }
});

els.pbomGenerateBtn.addEventListener("click", async () => {
  try {
    const data = parseJsonText(els.pbomJsonInput.value);
    updateProductSelect(els.pbomProductSelect, data);
    const pbom = await api("/api/pbom/generate", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        design_bom_json: data,
        product_index: Number(els.pbomProductSelect.value || "0"),
        constraints: {},
      }),
    });
    appendMsg(els.pbomChatLog, "user", "生成 PBOM");
    appendMsg(els.pbomChatLog, "assistant", `已生成 v${pbom.version}`);
    renderPBOM(pbom);
    await refreshPBOMVersions();
  } catch (err) {
    appendMsg(els.pbomChatLog, "assistant", err.message);
  }
});

els.pbomSendBtn.addEventListener("click", async () => {
  const instruction = els.pbomChatInput.value.trim();
  if (!instruction) return;
  if (!currentPbom) {
    appendMsg(els.pbomChatLog, "assistant", "请先生成 PBOM v1。");
    return;
  }

  try {
    appendMsg(els.pbomChatLog, "user", instruction);
    const pbom = await api("/api/pbom/revise", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        instruction,
        locked_nodes: getCommaValues(els.pbomLockedNodes.value),
      }),
    });
    renderPBOM(pbom);
    await refreshPBOMVersions();
    appendMsg(els.pbomChatLog, "assistant", `已更新至 v${pbom.version}: ${pbom.change_log?.summary || ""}`);
    els.pbomChatInput.value = "";
  } catch (err) {
    appendMsg(els.pbomChatLog, "assistant", err.message);
  }
});

els.pbomRefreshBtn.addEventListener("click", async () => {
  const v = Number(els.pbomVersionSelect.value || "0");
  if (!v) return;
  try {
    const pbom = await api(`/api/pbom/version?session_id=${encodeURIComponent(sessionId)}&version=${v}`);
    renderPBOM(pbom);
  } catch (err) {
    appendMsg(els.pbomChatLog, "assistant", err.message);
  }
});

els.pbomExportBtn.addEventListener("click", () => {
  if (!currentPbom) return;
  const v = els.pbomVersionSelect.value || String(currentPbom.version);
  window.open(`/api/pbom/export?session_id=${encodeURIComponent(sessionId)}&version=${v}`, "_blank");
});

els.pbomSuggestBtn.addEventListener("click", async () => {
  try {
    const data = await api("/api/copilot/suggest", {
      method: "POST",
      body: JSON.stringify({ mode: "pbom", text: els.pbomChatInput.value || "" }),
    });
    renderList(els.pbomSuggestList, data.suggestions || [], "暂无建议");
  } catch (err) {
    appendMsg(els.pbomChatLog, "assistant", err.message);
  }
});

els.routeFileInput.addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const text = await file.text();
  els.routeJsonInput.value = text;
  try {
    updateProductSelect(els.routeProductSelect, parseJsonText(text));
  } catch {
    appendMsg(els.routeChatLog, "assistant", "JSON 文件格式错误。");
  }
});

els.routeJsonInput.addEventListener("blur", () => {
  try {
    updateProductSelect(els.routeProductSelect, parseJsonText(els.routeJsonInput.value));
  } catch {
    // ignore
  }
});

async function doGenerateRouteFromInput(usePbomLatest = false) {
  const payload = {
    session_id: sessionId,
    missing_strategy: els.routeMissingStrategy.value,
    product_index: Number(els.routeProductSelect.value || "0"),
  };

  if (usePbomLatest) {
    const latestPbom = await api(`/api/pbom/latest?session_id=${encodeURIComponent(sessionId)}`);
    els.routeJsonInput.value = JSON.stringify(latestPbom, null, 2);
    payload.pbom_json = latestPbom;
  } else if (els.routeJsonInput.value.trim()) {
    const data = parseJsonText(els.routeJsonInput.value);
    if (data && typeof data === "object" && data.nodes && data.validation) {
      payload.pbom_json = data;
    } else {
      payload.spec_json = data;
    }
  }

  const route = await api("/api/route/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });

  appendMsg(els.routeChatLog, "user", usePbomLatest ? "使用 PBOM latest 生成 Route" : "生成 Route");
  appendMsg(els.routeChatLog, "assistant", `已生成 v${route.version}`);
  renderRoute(route);
  await refreshRouteVersions();
}

els.routeGenerateBtn.addEventListener("click", async () => {
  try {
    if (els.routeJsonInput.value.trim()) {
      updateProductSelect(els.routeProductSelect, parseJsonText(els.routeJsonInput.value));
    }
    await doGenerateRouteFromInput(false);
  } catch (err) {
    appendMsg(els.routeChatLog, "assistant", err.message);
  }
});

els.routeUsePbomBtn.addEventListener("click", async () => {
  try {
    await doGenerateRouteFromInput(true);
  } catch (err) {
    appendMsg(els.routeChatLog, "assistant", err.message);
  }
});

els.routeSendBtn.addEventListener("click", async () => {
  const instruction = els.routeChatInput.value.trim();
  if (!instruction) return;
  if (!currentRoute) {
    appendMsg(els.routeChatLog, "assistant", "请先生成 Route v1。");
    return;
  }

  try {
    appendMsg(els.routeChatLog, "user", instruction);
    const route = await api("/api/route/revise", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        instruction,
        locked_ops: getCommaValues(els.routeLockedOps.value),
      }),
    });
    renderRoute(route);
    await refreshRouteVersions();
    appendMsg(els.routeChatLog, "assistant", `已更新至 v${route.version}: ${route.change_log?.summary || ""}`);
    els.routeChatInput.value = "";
  } catch (err) {
    appendMsg(els.routeChatLog, "assistant", err.message);
  }
});

els.routeRefreshBtn.addEventListener("click", async () => {
  const v = Number(els.routeVersionSelect.value || "0");
  if (!v) return;
  try {
    const route = await api(`/api/route/version?session_id=${encodeURIComponent(sessionId)}&version=${v}`);
    renderRoute(route);
  } catch (err) {
    appendMsg(els.routeChatLog, "assistant", err.message);
  }
});

els.routeExportBtn.addEventListener("click", () => {
  if (!currentRoute) return;
  const v = els.routeVersionSelect.value || String(currentRoute.version);
  window.open(`/api/route/export?session_id=${encodeURIComponent(sessionId)}&version=${v}`, "_blank");
});

els.routeSuggestBtn.addEventListener("click", async () => {
  try {
    const data = await api("/api/copilot/suggest", {
      method: "POST",
      body: JSON.stringify({ mode: "route", text: els.routeChatInput.value || "" }),
    });
    renderList(els.routeSuggestList, data.suggestions || [], "暂无建议");
  } catch (err) {
    appendMsg(els.routeChatLog, "assistant", err.message);
  }
});

function initResizableLayout(layoutEl) {
  if (!layoutEl) return;
  const left = layoutEl.querySelector(".panel.left");
  const center = layoutEl.querySelector(".panel.center");
  const right = layoutEl.querySelector(".panel.right");
  const splitters = layoutEl.querySelectorAll(".splitter");
  if (!left || !center || !right || splitters.length < 2) return;

  function applyWidths(l, c, r) {
    layoutEl.style.gridTemplateColumns = `${l}px 8px ${c}px 8px ${r}px`;
  }

  function startDrag(splitterIndex, event) {
    if (window.matchMedia("(max-width: 1180px)").matches) return;
    event.preventDefault();
    const rectL = left.getBoundingClientRect();
    const rectC = center.getBoundingClientRect();
    const rectR = right.getBoundingClientRect();
    const startX = event.clientX;
    const start = { l: rectL.width, c: rectC.width, r: rectR.width };
    const minW = 220;

    function onMove(e) {
      const dx = e.clientX - startX;
      let l = start.l;
      let c = start.c;
      let r = start.r;
      if (splitterIndex === 0) {
        l = Math.max(minW, start.l + dx);
        c = Math.max(minW, start.c - (l - start.l));
      } else {
        c = Math.max(minW, start.c + dx);
        r = Math.max(minW, start.r - (c - start.c));
      }
      applyWidths(l, c, r);
    }

    function onUp() {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    }

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  }

  splitters.forEach((sp, idx) => {
    sp.addEventListener("pointerdown", (e) => startDrag(idx, e));
  });
}

initResizableLayout(els.pbomLayout);
initResizableLayout(els.routeLayout);

showView("home");
initSession();
