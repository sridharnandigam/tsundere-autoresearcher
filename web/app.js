const chatMessages = document.getElementById("chatMessages");
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const thinking = document.getElementById("thinking");
const character = document.getElementById("character");
const balanceAmount = document.getElementById("balanceAmount");
const dashBalance = document.getElementById("dashBalance");
const currentRuns = document.getElementById("currentRuns");
const runHistory = document.getElementById("runHistory");
const resources = document.getElementById("resources");

const PORTRAITS = {
  smile: "/assets/images/sunday/01_resting_smile.png",
  thinking: "/assets/images/sunday/02_thinking.png",
  hmph: "/assets/images/sunday/03_haughty_hmph.png",
  annoyed: "/assets/images/sunday/04_slightly_annoyed.png",
};

// ── Tab switching + hash routing ──
function switchTab(tabName) {
  document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
  document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
  const btn = document.querySelector(`.tab[data-tab="${tabName}"]`);
  const panel = document.getElementById(tabName + "Panel");
  if (btn) btn.classList.add("active");
  if (panel) panel.classList.add("active");
  if (tabName === "dashboard") refreshDashboard();
}

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.dataset.tab;
    location.hash = tab;
    switchTab(tab);
  });
});

window.addEventListener("hashchange", () => {
  const tab = location.hash.replace("#", "") || "chat";
  switchTab(tab);
});

// Route on initial load
const initialTab = location.hash.replace("#", "") || "chat";
if (initialTab !== "chat") switchTab(initialTab);

// ── Character mood ──
function setMood(mood) {
  const src = PORTRAITS[mood] || PORTRAITS.smile;
  if (character.src !== location.origin + src) {
    character.src = src;
  }
}

// ── Chat ──
function addMessage(text, who) {
  const msg = document.createElement("div");
  msg.className = `msg ${who}-msg`;

  const name = document.createElement("span");
  name.className = "msg-name";
  name.textContent = who === "agent" ? "Sunday" : "You";

  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = text;

  msg.appendChild(name);
  msg.appendChild(body);
  chatMessages.appendChild(msg);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

let sending = false;

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (sending) return;

  const message = messageInput.value.trim();
  if (!message) return;

  addMessage(message, "user");
  messageInput.value = "";
  sending = true;
  messageInput.disabled = true;

  // Show thinking
  thinking.classList.add("visible");
  setMood("thinking");

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    const data = await res.json();
    thinking.classList.remove("visible");

    if (data.error) {
      addMessage("Error: " + data.error, "agent");
      setMood("annoyed");
    } else {
      addMessage(data.response, "agent");
      setMood(data.mood || "smile");
    }
  } catch (err) {
    thinking.classList.remove("visible");
    addMessage("Connection error: " + err.message, "agent");
    setMood("annoyed");
  }

  sending = false;
  messageInput.disabled = false;
  messageInput.focus();
});

// ── Dashboard ──
async function refreshDashboard() {
  try {
    const res = await fetch("/api/dashboard");
    const data = await res.json();

    // Balance
    dashBalance.textContent = "$" + data.balance_usd.toFixed(2);
    balanceAmount.textContent = "$" + data.balance_usd.toFixed(2);

    // Split runs
    const active = data.runs.filter((r) => r.status === "running" || r.status === "created");
    const history = data.runs.filter((r) => r.status !== "running" && r.status !== "created");

    // Current runs
    if (active.length === 0) {
      currentRuns.innerHTML = '<p class="empty">No active runs.</p>';
    } else {
      currentRuns.innerHTML = active.map(runCard).join("");
    }

    // Run history
    if (history.length === 0) {
      runHistory.innerHTML = '<p class="empty">No completed runs yet.</p>';
    } else {
      runHistory.innerHTML = history.map(runCard).join("");
    }

    // Resources
    const vols = data.resources.volumes || [];
    const sbs = data.resources.sandboxes || [];
    if (vols.length === 0 && sbs.length === 0) {
      resources.innerHTML = '<p class="empty">No active resources.</p>';
    } else {
      let html = "";
      sbs.forEach((sb) => {
        html += `<div class="resource-item"><strong>${sb.gpu || "sandbox"}</strong> — ${sb.run_id || "unknown"} (${sb.status || "?"})</div>`;
      });
      vols.forEach((v) => {
        html += `<div class="resource-item"><strong>${v.type || "volume"}</strong> — ${v.name}</div>`;
      });
      resources.innerHTML = html;
    }
  } catch (err) {
    runHistory.innerHTML = `<p class="empty">Failed to load: ${err.message}</p>`;
  }
}

function runCard(run) {
  const metrics = run.metrics || {};
  let metricsHtml = "";
  if (metrics.val_bpb != null) metricsHtml += `<span class="metric">val_bpb: <strong>${metrics.val_bpb.toFixed(3)}</strong></span>`;
  if (metrics.peak_vram_mb != null) metricsHtml += `<span class="metric">VRAM: <strong>${metrics.peak_vram_mb.toFixed(0)} MB</strong></span>`;
  if (run.cost_usd) metricsHtml += `<span class="metric">cost: <strong>$${run.cost_usd.toFixed(2)}</strong></span>`;

  const planBadge = run.has_plan ? ' <span class="metric" style="color:var(--accent)">has plan</span>' : "";

  return `
    <div class="run-card">
      <div class="run-card-header">
        <span class="run-id">${run.run_id}</span>
        <span class="run-status ${run.status}">${run.status}</span>
      </div>
      <div class="run-objective">${escapeHtml(run.objective || "—")}</div>
      <div class="run-metrics">${metricsHtml}${planBadge}</div>
    </div>
  `;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

// Initial dashboard load
refreshDashboard();
