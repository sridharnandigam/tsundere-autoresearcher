<!-- stripe-projects-cli managed:claude-md:start -->
# Tsundere Autoresearcher

Budget-aware autonomous ML research steward for the Hermes+Stripe hackathon demo. The agent has a tsundere personality (sharp, exasperated, secretly caring) and gates GPU spend behind staged validation.

## Architecture

- **Server**: `src/tsundere_autoresearcher/server.py` - stdlib Python HTTP server (no deps), serves web UI and API
- **Web UI**: `web/index.html`, `web/styles.css`, `web/app.js` - static SPA with chat, dashboard, character portraits
- **Agent personality**: `profiles/autoresearcher/SOUL.md` - Hermes profile for the tsundere research steward
- **Plans**: `plans/PLAN.md` (vision), `plans/V1.md` (done), `plans/V2.md` (current work)

## Key directories

- `workspace/loops/` - registered research loop repos (nanogpt-smoke, nanogpt)
- `workspace/runs/` - immutable execution records (run.json, logs/, research_memo.md)
- `profiles/autoresearcher/` - Hermes profile with SOUL.md and skills
- `demo/` - character portrait images for mood switching
- `scripts/` - run_demo.sh, provision_demo_cloud.sh

## Running the demo

```bash
./scripts/run_demo.sh
# Opens at http://127.0.0.1:8765
```

## API endpoints

- `GET /api/status` - budget, cloud status, run history
- `GET /api/runs` - runs list
- `GET /api/stripe` - Stripe Projects provider status
- `POST /api/chat` - tsundere replies, triggers runs on keywords
- `POST /api/runs` - create a run directly
- `POST /api/provision` - check Stripe Projects, launch mock sandbox

## Current state (V1 complete)

V1 is a working demo with hardcoded/deterministic responses. Runs advance through stages (intake, hypothesis, budget_gate, local_smoke, cloud_quote, memo) on a background thread with placeholder metrics. No real LLM calls, no real GPU provisioning, no real Modal/cloud integration.

## V2 direction (current work)

Switching from mock demo to real infrastructure:
- GPU provider: Modal (switched from Runpod/E2B for faster dev)
- Real Python scripts for run management and remote experiments
- `data/` folder as agent-readable state (catalog, runs, providers)
- `modal_apps/autoresearch_worker.py` for remote execution
- Budget-gated Stripe integration for cloud provisioning
- `autoresearch_orchestration` Hermes skill for spawning subagent processes

## Rules

- Never commit `.env` or provider API keys
- Never run paid provider calls unless explicitly enabled
- Keep all generated run state under `workspace/runs/`
- Keep canonical loop repos under `workspace/loops/`
- Prefer local/mock mode by default
- Server uses only Python stdlib (no pip dependencies for the control plane)
- See AGENTS.md for Stripe Projects CLI rules
<!-- stripe-projects-cli managed:claude-md:end -->
