/* NOVA dashboard: local telemetry, history, alerts, and diagnostics. */

(() => {
  const API = `${window.location.origin}/api`;
  const WS_URL = `${window.location.origin.replace(/^http/, "ws")}/api/ws/metrics`;
  const $ = (id) => document.getElementById(id);
  const canvases = {
    cpu: $("cpuCanvas"),
    memory: $("memCanvas"),
    disk: $("diskCanvas"),
    processes: $("procCanvas"),
    trend: $("trendCanvas"),
  };
  const sparkData = { cpu: [], memory: [], disk: [], processes: [] };
  let chartSamples = [];
  let historyRows = [];
  let latestMetrics = {};
  let latestFindings = [];
  let configuredAI = false;
  let localAIFallback = false;
  let aiProviderName = "AI";
  let socket;
  let reconnectTimer;
  let reconnectAttempts = 0;
  let toastTimer;
  let latestProcesses = [];

  async function request(path, options = {}) {
    const response = await fetch(`${API}${path}`, options);
    if (!response.ok) {
      let detail = `Request failed (${response.status})`;
      try {
        const body = await response.json();
        detail = body.detail || detail;
      } catch {
        // Keep the useful HTTP status when the server does not return JSON.
      }
      throw new Error(detail);
    }
    return response;
  }

  function showToast(message, isError = false) {
    const toast = $("toast");
    toast.textContent = message;
    toast.classList.toggle("error", isError);
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 3600);
  }

  function setConnection(state, label) {
    const status = $("connStatus");
    status.classList.toggle("connected", state === "connected");
    status.classList.toggle("disconnected", state === "disconnected");
    status.querySelector("span").textContent = label;
  }

  function connect() {
    clearTimeout(reconnectTimer);
    socket = new WebSocket(WS_URL);
    socket.onopen = () => {
      reconnectAttempts = 0;
      setConnection("connected", "LIVE");
    };
    socket.onmessage = ({ data }) => {
      try {
        const sample = JSON.parse(data);
        if (sample.error) {
          setConnection("disconnected", "ERROR");
          showToast(sample.error, true);
          return;
        }
        handleMetrics(sample);
      } catch (error) {
        console.error("Could not read NOVA telemetry", error);
        showToast("Received an unreadable telemetry update.", true);
      }
    };
    socket.onerror = () => setConnection("disconnected", "RETRYING");
    socket.onclose = () => {
      setConnection("disconnected", "RECONNECTING");
      const delay = Math.min(1000 * (2 ** reconnectAttempts), 30000);
      reconnectAttempts = Math.min(reconnectAttempts + 1, 5);
      reconnectTimer = setTimeout(connect, delay);
    };
  }

  function handleMetrics(sample) {
    latestMetrics = sample;
    setMetric("cpu", sample.cpu_percent, "%", sample.cpu_count ? `${sample.cpu_count} logical cores` : "Processor utilization");
    setMetric("memory", sample.memory_percent, "%", `${formatBytes(sample.memory_total - sample.memory_available)} of ${formatBytes(sample.memory_total)} used`, "memMeta");
    setMetric("disk", sample.disk_percent, "%", `${formatBytes(sample.disk_used)} of ${formatBytes(sample.disk_total)} used`, "diskMeta");
    setMetric("processes", sample.process_count, "", `${sample.platform || "System"} · running processes`);
    $("orbCpu").textContent = formatPercent(sample.cpu_percent);
    $("orbMemory").textContent = formatPercent(sample.memory_percent);
    $("orbDisk").textContent = formatPercent(sample.disk_percent);
    $("devicePlatform").textContent = formatPlatform(sample.platform);
    $("networkRate").textContent = `↓ ${formatRate(sample.network_recv_rate)} · ↑ ${formatRate(sample.network_sent_rate)}`;
    $("uptimeValue").textContent = formatDuration(sample.uptime_seconds);
    updateHealth(sample);

    pushSpark("cpu", sample.cpu_percent);
    pushSpark("memory", sample.memory_percent);
    pushSpark("disk", sample.disk_percent);
    pushSpark("processes", sample.process_count);
    drawSpark("cpu", "#42e6ff");
    drawSpark("memory", "#398dff");
    drawSpark("disk", "#a6c8ff");
    drawSpark("processes", "#7ab4ff");

    const point = {
      timestamp: new Date().toISOString(),
      cpu_percent: sample.cpu_percent,
      memory_percent: sample.memory_percent,
      disk_percent: sample.disk_percent,
      process_count: sample.process_count,
    };
    if (!chartSamples.length || Date.now() - new Date(chartSamples.at(-1).timestamp).getTime() > 900) {
      chartSamples.push(point);
      if (chartSamples.length > 120) chartSamples.shift();
      drawTrend();
    }
    renderProcesses(sample.top_processes || []);
    $("chartEmpty").classList.toggle("hidden", chartSamples.length > 1);
    $("historySummary").textContent = `${chartSamples.length} recent live samples · ${new Date().toLocaleTimeString()}`;
    $("procMeta").textContent = `${formatPlatform(sample.platform)} · ${sample.process_count ?? "—"} running`;
  }

  function setMetric(key, value, unit, caption, captionId) {
    const element = key === "cpu" ? $("cpuVal")
      : key === "memory" ? $("memVal")
        : key === "disk" ? $("diskVal") : $("procVal");
    element.textContent = value == null ? "—" : (key === "processes" ? Math.round(value) : Number(value).toFixed(1));
    if (key !== "processes") element.nextElementSibling.textContent = unit;
    const progress = $(key === "cpu" ? "cpuProgress" : key === "memory" ? "memoryProgress" : key === "disk" ? "diskProgress" : "");
    if (progress) {
      progress.style.width = `${Math.max(0, Math.min(100, Number(value) || 0))}%`;
    }
    const pct = key === "cpu" ? $("cpuPct")
      : key === "memory" ? $("memPct")
        : key === "disk" ? $("diskPct") : null;
    if (pct) pct.textContent = value == null ? "—" : `${Math.round(value)}%`;
    const meta = $(captionId || (key === "cpu" ? "cpuCores" : ""));
    if (meta && caption) meta.textContent = caption;
  }

  function updateHealth(sample) {
    const readings = [
      ["cpu", sample.cpu_percent, 75, 90],
      ["memory", sample.memory_percent, 80, 95],
      ["disk", sample.disk_percent, 85, 95],
    ];
    let severity = "nominal";
    for (const [, value, warning, critical] of readings) {
      if (value >= critical) severity = "critical";
      else if (value >= warning && severity !== "critical") severity = "warning";
    }
    const badge = $("healthBadge");
    badge.className = `health-badge ${severity}`;
    badge.querySelector("i").ariaHidden = "true";
    badge.lastChild.textContent = severity === "nominal" ? "WITHIN RANGE" : severity.toUpperCase();
    $("systemStatusTitle").textContent = severity === "nominal" ? "Within thresholds" : severity === "warning" ? "Elevated resource use" : "High resource use";
    $("systemStatusText").textContent = severity === "nominal"
      ? "Current CPU, memory, and storage use are below NOVA’s warning thresholds."
      : severity === "warning"
        ? "At least one resource is above its warning threshold. Review current use and the process list."
        : "A monitored resource is near capacity. Review the current measurements and active alerts.";
    for (const [key, value, warning, critical] of readings) {
      const label = key === "cpu" ? "healthCpu" : key === "memory" ? "healthMemory" : "healthDisk";
      const row = $(label);
      const high = value >= warning;
      row.textContent = value == null ? "—" : high ? `${Number(value).toFixed(0)}% · HIGH` : `${Number(value).toFixed(0)}% · OK`;
      row.previousElementSibling.querySelector("i").classList.toggle("attention", high);
      row.style.color = value >= critical ? "var(--red)" : high ? "var(--amber)" : "";
    }
  }

  function pushSpark(key, value) {
    const values = sparkData[key];
    values.push(Number(value) || 0);
    if (values.length > 36) values.shift();
  }

  function drawSpark(key, color) {
    const canvas = canvases[key];
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const { width, height } = prepareCanvas(canvas, ctx);
    const values = sparkData[key];
    ctx.clearRect(0, 0, width, height);
    if (values.length < 2) return;
    const max = Math.max(100, ...values);
    const points = values.map((value, i) => ({
      x: (i / (values.length - 1)) * width,
      y: height - 4 - (Math.min(value, max) / max) * (height - 10),
    }));
    ctx.beginPath();
    points.forEach((point, index) => index ? ctx.lineTo(point.x, point.y) : ctx.moveTo(point.x, point.y));
    ctx.lineTo(width, height);
    ctx.lineTo(0, height);
    ctx.closePath();
    const fill = ctx.createLinearGradient(0, 0, 0, height);
    fill.addColorStop(0, `${color}2b`);
    fill.addColorStop(1, `${color}00`);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.beginPath();
    points.forEach((point, index) => index ? ctx.lineTo(point.x, point.y) : ctx.moveTo(point.x, point.y));
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }

  function drawTrend() {
    const canvas = canvases.trend;
    const ctx = canvas.getContext("2d");
    const { width, height } = prepareCanvas(canvas, ctx);
    ctx.clearRect(0, 0, width, height);
    if (chartSamples.length < 2) return;
    const padding = { top: 10, right: 7, bottom: 20, left: 28 };
    const plotWidth = width - padding.left - padding.right;
    const plotHeight = height - padding.top - padding.bottom;
    ctx.font = "9px 'DM Mono', Consolas, monospace";
    ctx.textAlign = "right";
    for (let tick = 0; tick <= 100; tick += 25) {
      const y = padding.top + plotHeight - (tick / 100) * plotHeight;
      ctx.beginPath();
      ctx.moveTo(padding.left, y);
      ctx.lineTo(width - padding.right, y);
      ctx.strokeStyle = "rgba(132,155,170,.13)";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = "#647581";
      ctx.fillText(`${tick}`, padding.left - 7, y + 3);
    }
    const series = [
      ["cpu_percent", "#42e6ff"],
      ["memory_percent", "#398dff"],
      ["disk_percent", "#a6c8ff"],
    ];
    for (const [field, color] of series) {
      const points = chartSamples.map((sample, index) => ({
        x: padding.left + (index / (chartSamples.length - 1)) * plotWidth,
        y: padding.top + plotHeight - (Math.max(0, Math.min(100, Number(sample[field]) || 0)) / 100) * plotHeight,
      }));
      ctx.beginPath();
      points.forEach((point, index) => index ? ctx.lineTo(point.x, point.y) : ctx.moveTo(point.x, point.y));
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.8;
      ctx.lineJoin = "round";
      ctx.stroke();
    }
    const first = new Date(chartSamples[0].timestamp);
    const last = new Date(chartSamples.at(-1).timestamp);
    ctx.textAlign = "left";
    ctx.fillStyle = "#657681";
    ctx.fillText(first.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), padding.left, height - 2);
    ctx.textAlign = "right";
    ctx.fillText(last.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), width - padding.right, height - 2);
  }

  function prepareCanvas(canvas, ctx) {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, rect.width);
    const height = Math.max(1, rect.height);
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { width, height };
  }

  async function fetchHistory() {
    try {
      const response = await request("/metrics/history?limit=120");
      const data = await response.json();
      historyRows = data.reverse();
      renderHistory();
      if (historyRows.length) {
        chartSamples = historyRows.slice(-120);
        drawTrend();
        $("chartEmpty").classList.toggle("hidden", chartSamples.length > 1);
        $("historySummary").textContent = `${historyRows.length} saved samples · oldest ${formatTimestamp(historyRows[0].timestamp)}`;
      }
    } catch (error) {
      console.error("History could not be loaded", error);
      showToast(`History unavailable: ${error.message}`, true);
    }
  }

  function renderHistory() {
    const body = $("historyBody");
    body.replaceChildren();
    const rows = historyRows.slice(-30).reverse();
    if (!rows.length) {
      body.append(makeEmptyRow("History will appear after the first sample.", 5));
      return;
    }
    for (const row of rows) {
      const tr = document.createElement("tr");
      [formatTimestamp(row.timestamp), formatPercent(row.cpu_percent), formatPercent(row.memory_percent), formatPercent(row.disk_percent), row.process_count ?? "—"]
        .forEach((value) => {
          const td = document.createElement("td");
          td.textContent = value;
          tr.appendChild(td);
        });
      body.appendChild(tr);
    }
  }

  async function fetchDiagnostics() {
    try {
      const response = await request("/diagnostics");
      latestFindings = await response.json();
      renderFindings(latestFindings);
    } catch (error) {
      console.error("Diagnostics could not be loaded", error);
      $("findings").replaceChildren(makeEmptyFinding(`Diagnostics unavailable: ${error.message}`));
    }
  }

  function renderFindings(findings) {
    const container = $("findings");
    container.replaceChildren();
    if (!findings?.length) {
      container.append(makeEmptyFinding("No diagnostic data yet."));
      return;
    }
    for (const finding of findings) {
      const card = document.createElement("article");
      card.className = `finding ${finding.severity || "info"}`;
      const severity = document.createElement("span");
      severity.className = "sev";
      severity.textContent = finding.severity || "info";
      const content = document.createElement("div");
      content.className = "finding-content";
      const title = document.createElement("strong");
      title.textContent = finding.title || "System finding";
      content.append(title, document.createTextNode(` — ${finding.explanation || ""}`));
      const detail = document.createElement("div");
      detail.className = "finding-detail";
      const evidence = document.createElement("span");
      evidence.textContent = `Evidence: ${finding.evidence || "No measurement provided"}`;
      const suggestion = document.createElement("span");
      suggestion.textContent = `Next step: ${finding.suggestion || "Review the related metric."}`;
      detail.append(evidence, document.createTextNode(" · "), suggestion);
      card.append(severity, content, detail);
      container.appendChild(card);
    }
  }

  function makeEmptyFinding(message) {
    const element = document.createElement("div");
    element.className = "finding empty";
    element.textContent = message;
    return element;
  }

  async function fetchAlerts() {
    try {
      const response = await request("/alerts?limit=50");
      renderAlerts(await response.json());
    } catch (error) {
      console.error("Alerts could not be loaded", error);
      $("alertsList").replaceChildren(makeEmptyRow(error.message, 1));
      showToast(`Alerts unavailable: ${error.message}`, true);
    }
  }

  function renderAlerts(alerts) {
    const container = $("alertsList");
    container.replaceChildren();
    const unacknowledged = alerts.filter((alert) => !alert.acknowledged).length;
    $("alertCount").textContent = unacknowledged;
    if (!alerts.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "No alerts yet. NOVA is watching.";
      container.appendChild(empty);
      return;
    }
    for (const alert of alerts) {
      const card = document.createElement("article");
      card.className = `alert-item ${alert.severity || "warning"}`;
      const dot = document.createElement("i");
      dot.className = "alert-dot";
      const copy = document.createElement("div");
      copy.className = "alert-copy";
      const title = document.createElement("strong");
      title.textContent = alert.rule_name || "System alert";
      const message = document.createElement("span");
      message.textContent = alert.message || "";
      const timestamp = document.createElement("small");
      timestamp.textContent = `${formatTimestamp(alert.timestamp)}${alert.acknowledged ? " · ACKNOWLEDGED" : ""}`;
      copy.append(title, message, timestamp);
      card.append(dot, copy);
      if (!alert.acknowledged) {
        const acknowledge = document.createElement("button");
        acknowledge.className = "ack-button";
        acknowledge.textContent = "Acknowledge";
        acknowledge.addEventListener("click", () => acknowledgeAlert(alert.id));
        card.appendChild(acknowledge);
      }
      container.appendChild(card);
    }
  }

  async function acknowledgeAlert(id) {
    try {
      await request(`/alerts/${id}/acknowledge`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ acknowledged_by: "user" }),
      });
      showToast("Alert acknowledged.");
      await fetchAlerts();
    } catch (error) {
      showToast(`Could not acknowledge alert: ${error.message}`, true);
    }
  }

  async function fetchRules() {
    try {
      const response = await request("/alerts/rules");
      renderRules(await response.json());
    } catch (error) {
      console.error("Alert rules could not be loaded", error);
      $("rulesList").textContent = "Alert rules unavailable.";
    }
  }

  function renderRules(rules) {
    const container = $("rulesList");
    container.replaceChildren();
    $("ruleCount").textContent = `${rules.length} ACTIVE`;
    for (const rule of rules) {
      const row = document.createElement("div");
      row.className = "rule-row";
      const name = document.createElement("span");
      name.textContent = rule.name;
      const threshold = document.createElement("span");
      const metric = rule.metric.replace("_percent", "").replace(/^./, (c) => c.toUpperCase());
      threshold.textContent = `${metric} > ${rule.threshold}% / ${rule.sustained_seconds}s`;
      row.append(name, threshold);
      container.appendChild(row);
    }
  }

  async function addRule(event) {
    event.preventDefault();
    const name = $("ruleName").value.trim();
    const metric = $("ruleMetric").value;
    const payload = {
      name,
      metric,
      operator: "gt",
      threshold: Number($("ruleThreshold").value),
      severity: metric === "memory_percent" ? "critical" : "warning",
      sustained_seconds: Number($("ruleSustained").value),
      enabled: true,
    };
    try {
      await request("/alerts/rules", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      $("ruleForm").reset();
      $("ruleThreshold").value = "85";
      $("ruleSustained").value = "30";
      await fetchRules();
      showToast("Alert rule saved. NOVA will watch this threshold.");
    } catch (error) {
      showToast(`Could not save rule: ${error.message}`, true);
    }
  }

  function renderProcesses(processes) {
    latestProcesses = processes;
    const filter = $("processSearch").value.trim().toLowerCase();
    const visible = processes.filter((process) => (process.name || "process").toLowerCase().includes(filter));
    const body = $("procTableBody");
    body.replaceChildren();
    if (!visible.length) {
      body.append(makeEmptyRow(processes.length ? "No process names match this filter." : "No process data available.", 5));
      return;
    }
    for (const process of visible) {
      const tr = document.createElement("tr");
      const nameCell = document.createElement("td");
      const name = document.createElement("div");
      name.className = "process-name";
      const glyph = document.createElement("span");
      glyph.className = "process-glyph";
      glyph.textContent = (process.name || "P").slice(0, 1).toUpperCase();
      const label = document.createElement("strong");
      label.textContent = process.name || "Process";
      name.append(glyph, label);
      nameCell.appendChild(name);
      const pid = document.createElement("td");
      pid.className = "numeric";
      pid.textContent = process.pid ?? "—";
      tr.append(nameCell, pid);
      appendUsageCell(tr, process.cpu_percent);
      appendUsageCell(tr, process.memory_percent);
      const resident = document.createElement("td");
      resident.className = "numeric";
      resident.textContent = formatBytes(process.memory_bytes);
      tr.appendChild(resident);
      body.appendChild(tr);
    }
  }

  function appendUsageCell(row, value) {
    const cell = document.createElement("td");
    const bar = document.createElement("span");
    bar.className = "usage-bar";
    const fill = document.createElement("i");
    fill.style.width = `${Math.max(0, Math.min(100, Number(value) || 0))}%`;
    bar.appendChild(fill);
    const reading = document.createElement("span");
    reading.className = "numeric";
    reading.textContent = formatPercent(value);
    cell.append(bar, reading);
    row.appendChild(cell);
  }

  function makeEmptyRow(message, columns) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = columns;
    cell.className = "empty-state";
    cell.textContent = message;
    row.appendChild(cell);
    return row;
  }

let aiModels = []; // full list from backend config

  async function loadSettings() {
    try {
      const response = await request("/config");
      const config = await response.json();
      aiModels = config.ai_models || [];
      $("sampleInterval").value = config.sample_interval_seconds ?? 5;
      $("retentionDays").value = config.retention_days ?? 30;
      $("alertDedupWindow").value = config.alert_dedup_window_seconds ?? 300;
      $("redactProcessNames").checked = config.redact_process_names === true;
      $("aiEnabled").checked = config.ai_enabled === true;
      $("aiProvider").value = config.ai_provider || "local";
      $("aiModelCustom").value = ""; // clear custom on load
      populateModelDropdown($("aiProvider").value, config.ai_model || "");
      $("settingsMessage").textContent = "";
      const aiRuntimeReady = config.ai_enabled === true && config.ai_runtime_active === true;
      localAIFallback = aiRuntimeReady
        && config.ai_provider !== "local"
        && config.ai_configured !== true
        && config.provider_configured?.local === true;
      configuredAI = aiRuntimeReady && (config.ai_configured === true || localAIFallback);
      aiProviderName = localAIFallback || config.ai_provider === "local"
        ? "LOCAL" : config.ai_provider === "nvidia" ? "NVIDIA" : (config.ai_provider || "AI").toUpperCase();
      $("aiStatus").textContent = configuredAI
        ? localAIFallback ? "Offline summary ready · selected provider is not configured" : config.ai_provider === "local" ? "Offline summary ready · stays on this device" : `Remote explanation ready · ${aiProviderName}`
        : config.ai_enabled && config.ai_configured && !config.ai_runtime_active
          ? "Restart NOVA to activate the selected explanation provider"
          : config.ai_enabled && !config.ai_configured
            ? "AI provider credentials are missing · add a key in Settings"
            : "Rule-based insights are available offline";
      $("explainAI").textContent = aiProviderName === "LOCAL" ? "✦ Summarize locally" : "✦ Explain with AI";
      $("explainAI").disabled = !configuredAI;
    } catch (error) {
      $("aiStatus").textContent = `Settings unavailable: ${error.message}`;
      showToast(`Settings unavailable: ${error.message}`, true);
    }
  }

  function populateModelDropdown(provider, selectedModel) {
    const select = $("aiModel");
    select.innerHTML = "";
    // Add "Custom model" option
    const customOpt = document.createElement("option");
    customOpt.value = "__custom__";
    customOpt.textContent = "Custom model (type below)";
    select.appendChild(customOpt);
    // Filter models by provider
    const filtered = aiModels.filter(m => m.provider === provider);
    filtered.forEach(m => {
      const opt = document.createElement("option");
      opt.value = m.model;
      opt.textContent = `${m.model} (${m.slug})`;
      if (m.model === selectedModel) opt.selected = true;
      select.appendChild(opt);
    });
    // If selected model not in list, add it as a custom entry
    if (selectedModel && !filtered.some(m => m.model === selectedModel)) {
      const opt = document.createElement("option");
      opt.value = selectedModel;
      opt.textContent = `${selectedModel} (custom)`;
      opt.selected = true;
      select.appendChild(opt);
    }
  }

  async function saveSettings() {
    const payload = {
      sample_interval_seconds: Number($("sampleInterval").value),
      retention_days: Number($("retentionDays").value),
      alert_dedup_window_seconds: Number($("alertDedupWindow").value),
      redact_process_names: $("redactProcessNames").checked,
      ai_enabled: $("aiEnabled").checked,
      ai_provider: $("aiProvider").value,
      ai_model: $("aiModelCustom").value.trim() || $("aiModel").value,
    };
    const key = $("aiApiKey").value.trim();
    if (key) payload.ai_api_key = key;
    try {
      const response = await request("/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      $("aiApiKey").value = "";
      await loadSettings();
      $("settingsMessage").textContent = result.message || "Preferences saved.";
      showToast(result.restart_required ? "Monitoring preferences are active. Restart NOVA to apply AI changes." : "Preferences saved and active.");
    } catch (error) {
      $("settingsMessage").textContent = error.message;
      showToast(`Preferences were not saved: ${error.message}`, true);
    }
  }

  async function explainWithAI() {
    if (!configuredAI || !Object.keys(latestMetrics).length) return;
    const output = $("aiOutput");
    output.textContent = `Asking ${aiProviderName} to explain the current measurements…`;
    output.classList.add("visible");
    $("explainAI").disabled = true;
    try {
      if (localAIFallback) {
        const diagnosticsResponse = await request("/diagnostics");
        latestFindings = await diagnosticsResponse.json();
        renderFindings(latestFindings);
      }
      const response = await request("/ai/explain", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          metrics: localAIFallback ? { ...latestMetrics, _model: "local/local" } : latestMetrics,
          findings: latestFindings,
        }),
      });
      const result = await response.json();
      output.textContent = result.explanation || "The provider returned no explanation.";
    } catch (error) {
      output.textContent = `AI explanation failed: ${error.message}`;
    } finally {
      $("explainAI").disabled = false;
    }
  }

  function openSettings() {
    $("settingsModal").classList.add("open");
    $("settingsModal").setAttribute("aria-hidden", "false");
    $("closeSettings").focus();
    loadSettings();
  }

  function closeSettings() {
    $("settingsModal").classList.remove("open");
    $("settingsModal").setAttribute("aria-hidden", "true");
    (window.matchMedia("(max-width: 930px)").matches ? $("mobileSettingsBtn") : $("settingsBtn")).focus();
  }

  const commands = [
    { id: "overview", label: "Go to overview", detail: "Return to the system overview", category: "Navigate", icon: "◫", action: () => navigate("#overview") },
    { id: "activity", label: "Open performance", detail: "Review recent system activity", category: "Navigate", icon: "⌁", action: () => navigate("#activity") },
    { id: "alerts", label: "Open alerts", detail: "Review alert rules and events", category: "Navigate", icon: "⌑", action: () => navigate("#alerts") },
    { id: "processes", label: "Open processes", detail: "Inspect top resource consumers", category: "Navigate", icon: "▤", action: () => navigate("#processes") },
    { id: "settings", label: "Open settings", detail: "Configure monitoring and privacy", category: "Actions", icon: "⚙", action: openSettings },
    { id: "refresh", label: "Refresh system readout", detail: "Update diagnostics, alerts, and rules", category: "Actions", icon: "↻", action: () => Promise.all([fetchDiagnostics(), fetchAlerts(), fetchRules()]) },
    { id: "history", label: "Refresh history", detail: "Load the latest locally stored samples", category: "Actions", icon: "◷", action: fetchHistory },
    { id: "export-csv", label: "Export telemetry as CSV", detail: "Download sampled system metrics", category: "Actions", icon: "↓", action: () => exportFile("csv") },
    { id: "export-json", label: "Export telemetry as JSON", detail: "Download sampled system metrics", category: "Actions", icon: "↓", action: () => exportFile("json") },
  ];
  let selectedCommandIndex = 0;
  let filteredCommands = commands;
  let commandReturnFocus;

  function renderCommands() {
    const query = $("commandInput").value.trim().toLowerCase();
    filteredCommands = commands.filter((command) =>
      `${command.label} ${command.detail} ${command.category}`.toLowerCase().includes(query));
    selectedCommandIndex = filteredCommands.length ? Math.min(selectedCommandIndex, filteredCommands.length - 1) : -1;
    const list = $("commandItems");
    list.replaceChildren();
    if (!filteredCommands.length) {
      const empty = document.createElement("p");
      empty.className = "command-empty";
      empty.textContent = "No matching commands";
      list.appendChild(empty);
      $("commandInput").removeAttribute("aria-activedescendant");
      return;
    }

    let activeCategory = "";
    filteredCommands.forEach((command, index) => {
      if (command.category !== activeCategory) {
        activeCategory = command.category;
        const heading = document.createElement("h3");
        heading.className = "command-category";
        heading.textContent = activeCategory;
        list.appendChild(heading);
      }
      const option = document.createElement("button");
      option.id = `command-option-${command.id}`;
      option.className = "command-item";
      option.type = "button";
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", String(index === selectedCommandIndex));
      option.classList.toggle("selected", index === selectedCommandIndex);
      const icon = document.createElement("span");
      icon.className = "command-item-icon";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = command.icon;
      const copy = document.createElement("span");
      copy.className = "command-item-copy";
      const label = document.createElement("strong");
      label.textContent = command.label;
      const detail = document.createElement("small");
      detail.textContent = command.detail;
      copy.append(label, detail);
      option.append(icon, copy);
      option.addEventListener("mouseenter", () => selectCommand(index));
      option.addEventListener("click", () => runCommand(index));
      list.appendChild(option);
    });
    $("commandInput").setAttribute("aria-activedescendant", `command-option-${filteredCommands[selectedCommandIndex].id}`);
  }

  function selectCommand(index) {
    if (!filteredCommands.length) return;
    selectedCommandIndex = (index + filteredCommands.length) % filteredCommands.length;
    renderCommands();
  }

  function runCommand(index = selectedCommandIndex) {
    const command = filteredCommands[index];
    if (!command) return;
    closeCommandPalette();
    command.action();
  }

  function openCommandPalette() {
    if (!$("commandOverlay").hidden) return;
    commandReturnFocus = document.activeElement;
    $("commandOverlay").hidden = false;
    $("commandInput").value = "";
    selectedCommandIndex = 0;
    renderCommands();
    $("commandInput").focus();
  }

  function closeCommandPalette() {
    if ($("commandOverlay").hidden) return;
    $("commandOverlay").hidden = true;
    const focusTarget = commandReturnFocus?.isConnected && commandReturnFocus !== document.body
      ? commandReturnFocus : $("openCommandPalette");
    focusTarget.focus();
  }

  function navigate(hash) {
    document.querySelector(`.nav-link[href="${hash}"]`)?.click();
  }

  function formatBytes(value) {
    if (!Number.isFinite(Number(value)) || Number(value) < 0) return "—";
    const bytes = Number(value);
    if (bytes < 1024) return `${bytes.toFixed(0)} B`;
    const units = ["KB", "MB", "GB", "TB"];
    let size = bytes / 1024;
    let index = 0;
    while (size >= 1024 && index < units.length - 1) {
      size /= 1024;
      index++;
    }
    return `${size.toFixed(size >= 100 ? 0 : 1)} ${units[index]}`;
  }

  function formatRate(value) {
    return `${formatBytes(Number(value) || 0)}/s`;
  }

  function formatDuration(value) {
    if (!Number.isFinite(Number(value))) return "—";
    let remaining = Math.max(0, Math.floor(Number(value)));
    const days = Math.floor(remaining / 86400);
    remaining %= 86400;
    const hours = Math.floor(remaining / 3600);
    remaining %= 3600;
    const minutes = Math.floor(remaining / 60);
    if (days) return `${days}d ${hours}h`;
    if (hours) return `${hours}h ${minutes}m`;
    return `${minutes}m`;
  }

  function formatPlatform(value) {
    const platform = String(value || "System");
    const windowsVersion = platform.match(/^Windows-(\d+)/i);
    if (windowsVersion) return `Windows ${windowsVersion[1]}`;
    return platform.replace(/[-_]+/g, " ").replace(/\s+/g, " ").trim();
  }

  function formatPercent(value) {
    return value == null ? "—" : `${Number(value).toFixed(1)}%`;
  }

  function formatTimestamp(value) {
    if (!value) return "—";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString([], { month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function exportFile(format) {
    window.location.assign(`${API}/metrics/export?format=${format}`);
  }

  $("settingsBtn").addEventListener("click", openSettings);
  $("mobileSettingsBtn").addEventListener("click", openSettings);
  $("openCommandPalette").addEventListener("click", openCommandPalette);
  $("commandScrim").addEventListener("click", closeCommandPalette);
  $("commandInput").addEventListener("input", () => {
    selectedCommandIndex = 0;
    renderCommands();
  });
  $("commandInput").addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      selectCommand(selectedCommandIndex + (event.key === "ArrowDown" ? 1 : -1));
    } else if (event.key === "Enter") {
      event.preventDefault();
      runCommand();
    }
  });
  $("closeSettings").addEventListener("click", closeSettings);
  $("modalBackdrop").addEventListener("click", closeSettings);
  $("saveSettings").addEventListener("click", saveSettings);
  $("aiProvider").addEventListener("change", () => {
    populateModelDropdown($("aiProvider").value, "");
  });
  $("explainAI").addEventListener("click", explainWithAI);
  $("ruleForm").addEventListener("submit", addRule);
  $("processSearch").addEventListener("input", () => renderProcesses(latestProcesses));
  $("exportCsv").addEventListener("click", () => exportFile("csv"));
  $("exportJson").addEventListener("click", () => exportFile("json"));
  $("refreshHistory").addEventListener("click", fetchHistory);
  document.querySelectorAll(".nav-link").forEach((link) => {
    link.addEventListener("click", () => {
      document.querySelectorAll(".nav-link").forEach((item) => item.classList.remove("active"));
      link.classList.add("active");
    });
  });
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      openCommandPalette();
      return;
    }
    if (!$("commandOverlay").hidden && event.key === "Tab") {
      const focusable = [$("commandInput"), ...$("commandItems").querySelectorAll("button")];
      const first = focusable[0];
      const last = focusable.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
      return;
    }
    if (event.key === "Escape") {
      if (!$("commandOverlay").hidden) closeCommandPalette();
      else if ($("settingsModal").classList.contains("open")) closeSettings();
    }
  });
  window.addEventListener("resize", () => {
    for (const key of ["cpu", "memory", "disk", "processes"]) {
      const color = { cpu: "#42e6ff", memory: "#398dff", disk: "#a6c8ff", processes: "#7ab4ff" }[key];
      drawSpark(key, color);
    }
    drawTrend();
  });

  connect();
  fetchHistory();
  fetchDiagnostics();
  fetchAlerts();
  fetchRules();
  loadSettings();
  setInterval(fetchDiagnostics, 12000);
  setInterval(fetchAlerts, 12000);
  setInterval(fetchHistory, 30000);
})();
