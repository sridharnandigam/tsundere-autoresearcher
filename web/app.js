const chat = document.querySelector("#chat");
const form = document.querySelector("#chatForm");
const input = document.querySelector("#message");
const runsEl = document.querySelector("#runs");
const runCount = document.querySelector("#runCount");
const budgetEl = document.querySelector("#budget");
const cloudEl = document.querySelector("#cloud");
const portrait = document.querySelector("#portrait");

const portraits = {
  annoyed: "/demo/slightly_annoyed.png",
  hmph: "/demo/hmph.png",
  smile: "/demo/smile.png",
};

function bubble(text, who = "agent") {
  const node = document.createElement("article");
  node.className = `bubble ${who === "user" ? "user-bubble" : "agent-bubble"}`;
  node.textContent = text;
  chat.appendChild(node);
  chat.scrollTop = chat.scrollHeight;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

function renderRuns(runs) {
  runCount.textContent = String(runs.length);
  runsEl.innerHTML = "";
  if (!runs.length) {
    const empty = document.createElement("p");
    empty.className = "step";
    empty.textContent = "No runs yet.";
    runsEl.appendChild(empty);
    return;
  }

  for (const run of runs) {
    const card = document.createElement("article");
    card.className = "run";
    const summary = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = run.title;
    const detail = document.createElement("p");
    detail.textContent = `${run.loop} · stage: ${run.current_stage} · cap: $${run.budget_cap_usd.toFixed(2)}`;
    summary.append(title, detail);

    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = run.status;

    const steps = document.createElement("div");
    steps.className = "steps";
    for (const completed of run.completed_stages.slice(-4)) {
      const step = document.createElement("div");
      step.className = "step";
      step.textContent = `✓ ${completed.stage}: ${completed.message}`;
      steps.appendChild(step);
    }

    card.append(summary, badge, steps);
    runsEl.appendChild(card);
  }
}

async function refresh() {
  const status = await api("/api/status");
  const remaining = status.budget.authorized_usd - status.budget.spent_usd;
  budgetEl.textContent = `$${remaining.toFixed(2)}`;
  cloudEl.textContent = status.cloud.status.replaceAll("_", " ");
  renderRuns(status.runs);
}

async function send(message) {
  bubble(message, "user");
  input.value = "";
  const response = await api("/api/chat", {
    method: "POST",
    body: JSON.stringify({ message }),
  });
  portrait.src = portraits[response.mood] || portraits.annoyed;
  bubble(response.text, "agent");
  await refresh();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (message) await send(message);
});

document.querySelector("#startRun").addEventListener("click", async () => {
  await send("Start a nanoGPT autoresearch smoke test with a five dollar cloud cap.");
});

document.querySelector("#provision").addEventListener("click", async () => {
  const cloud = await api("/api/provision", {
    method: "POST",
    body: JSON.stringify({ provider: "mock" }),
  });
  portrait.src = portraits.hmph;
  bubble(cloud.message, "agent");
  await refresh();
});

refresh();
setInterval(refresh, 2000);
