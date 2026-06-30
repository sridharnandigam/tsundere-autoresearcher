---
name: autoresearch-loop
description: Start and inspect bounded Tsundere Autoresearcher loops from the local demo API. Use when the user asks to launch, inspect, budget, or summarize an autoresearch experiment.
---

# Autoresearch loop

Use the local Tsundere Autoresearcher control plane for hackathon-demo research runs.

## Server

Start the UI/API from the repo root:

```bash
./scripts/run_demo.sh
```

Default URL:

```text
http://127.0.0.1:8765
```

## Core rules

- Always stage experiments cheap-first: intake, hypothesis, budget gate, local smoke, cloud quote, memo.
- Do not claim real GPU work happened unless a provider was actually linked and provisioned.
- If Stripe Projects reports no linked provider, say the real cloud path is blocked on provider linking and use the mock sandbox only for demo continuity.
- Keep budget language explicit: authorized amount, spent amount, remaining amount, and cloud cap.
- Preserve the tsundere tone: skeptical, budget-protective, useful, and playful without being vague.

## API

Start a run:

```bash
curl -s http://127.0.0.1:8765/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"objective":"Test nanoGPT loop before GPU spend","budget_cap_usd":5}'
```

Check status:

```bash
curl -s http://127.0.0.1:8765/api/status
```

Trigger the provisioning gate:

```bash
curl -s http://127.0.0.1:8765/api/provision \
  -H 'Content-Type: application/json' \
  -d '{"provider":"mock"}'
```

Recommended real Stripe Projects path after provider auth:

```bash
stripe projects add e2b/hobby --non-interactive --yes
stripe projects add e2b/sandbox --name research-sandbox --non-interactive --yes
```
