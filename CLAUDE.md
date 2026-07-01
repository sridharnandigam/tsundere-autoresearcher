<!-- stripe-projects-cli managed:claude-md:start -->
# Tsundere Autoresearcher

Budget-aware autonomous ML research steward for the Hermes+Stripe hackathon demo. The agent has a tsundere personality (sharp, exasperated, secretly caring) and gates GPU spend behind staged validation.

## Architecture

- **Server**: `src/tsundere_autoresearcher/server.py` - stdlib Python HTTP server (no deps), serves web UI and API
- **Web UI**: `web/index.html`, `web/styles.css`, `web/app.js` - static SPA with chat, dashboard, character portraits
- **Scripts**: `scripts/` - Python CLI scripts for run management, Modal integration, and Stripe. Has its own `pyproject.toml` and venv (`scripts/.venv/`). Run with `cd scripts && uv run <script>`
- **Modal apps**: `modal_apps/autoresearch_worker.py` - Modal image definition for remote GPU sandboxes
- **Agent personality**: `profiles/autoresearcher/SOUL.md` - Hermes profile for the tsundere research steward
- **Plans**: `plans/PLAN.md` (vision), `plans/V1.md` (done), `plans/V2.md` (current work)

## Key directories

- `workspace/loops/` - registered research loop repos (nanogpt-smoke, nanogpt)
- `workspace/runs/` - V1 immutable execution records (run.json, logs/, research_memo.md)
- `data/` - V2 agent-readable state (catalog.json, providers.json, ledger.json, resources.json, runs/)
- `data/runs/` - V2 run state (manifest.json, provider.json, logs/, artifacts/)
- `profiles/autoresearcher/` - Hermes profile with SOUL.md and skills
- `demo/` - character portrait images for mood switching

## Running the V1 demo

```bash
./scripts/run_demo.sh
# Opens at http://127.0.0.1:8765
```

## Running a real experiment (V2)

All scripts are run from the `scripts/` directory via `uv run`.

### Prerequisites

```bash
cd scripts && uv sync          # install modal, stripe, dotenv deps
modal token set                # authenticate with Modal
# Add STRIPE_SECRET_KEY=sk_test_... to .env (auto-loaded by all scripts via dotenv)
```

### Script reference

```bash
# Run management
uv run runs/create_run.py --loop nanogpt --objective "..." --budget 5.0 [--provider modal|local|mock]
uv run runs/get_run_status.py --run-id <run_id>
uv run runs/list_runs.py [--status running|completed|failed|created|all]
uv run runs/validate_plan.py <path/to/plan.md> [--strict]

# Modal
uv run modal/check_modal_env.py
uv run modal/get_modal_workspace.py
uv run modal/run_remote_experiment.py --run-id <run_id> --gpu A10G --timeout-minutes 10
uv run modal/get_modal_artifacts.py --run-id <run_id> [--cleanup]
uv run modal/get_run_cost.py --run-id <run_id> [--update-ledger]
uv run modal/stop_run.py --run-id <run_id>

# Stripe / Budget
uv run stripe/get_account.py
uv run stripe/get_balance.py
uv run stripe/check_budget.py --amount <usd>
uv run stripe/create_checkout.py --amount <usd> [--description "..."]
```

### End-to-end experiment flow

1. Add credits via Stripe Checkout:
   ```bash
   uv run stripe/create_checkout.py --amount 10.00
   # Opens a checkout URL — pay with test card 4242 4242 4242 4242
   # Script polls until paid, then auto-credits the ledger
   ```

2. Check balance and create a run (refuses if balance < budget):
   ```bash
   uv run runs/create_run.py --loop nanogpt --objective "Test nanoGPT training" --budget 5.0 --provider modal
   ```

3. Run the experiment on Modal (provisions A10G sandbox, uploads loop code + data cache, trains for 5 min):
   ```bash
   uv run modal/run_remote_experiment.py --run-id <run_id> --gpu A10G --timeout-minutes 10
   ```

4. Check results:
   ```bash
   uv run runs/get_run_status.py --run-id <run_id>
   # Artifacts land in data/runs/<run_id>/artifacts/
   ```

5. Update cost (billing propagates ~1hr after run):
   ```bash
   uv run modal/get_run_cost.py --run-id <run_id> --update-ledger
   ```

6. Re-pull artifacts or clean up the output volume:
   ```bash
   uv run modal/get_modal_artifacts.py --run-id <run_id> --cleanup
   ```

### What happens during a Modal run

1. Budget reservation (ledger debit)
2. Code volume created, loop repo uploaded
3. Output volume created (persists after sandbox dies)
4. Shared data cache volume mounted (tokenizer + data shards, uploaded once and reused)
5. All volumes and sandbox registered in `data/resources.json`
6. Modal Sandbox created with GPU, uv syncs loop deps inside sandbox
7. Experiment runs (5-min training budget for nanogpt)
8. Results copied to output volume inside sandbox
9. Sandbox exits, GPU resource unregistered
10. Artifacts pulled from output volume to local `data/runs/<run_id>/artifacts/`
11. Metrics parsed from logs (val_bpb, peak_vram_mb, etc.)
12. Modal billing API queried for actual cost (may be $0 if not yet propagated)
13. Ledger settled (reservation refunded minus actual cost)
14. Code volume cleaned up and unregistered; output volume kept for re-pulls

### GPU selection

- **T4** (16GB): too small for the current nanogpt model (OOM)
- **A10G** (24GB): works, ~11.7GB peak VRAM, recommended for smoke tests. ~$0.55-0.60/run
- **A100/H100**: for full runs if needed

### Typical run results (nanogpt on A10G, 5 min)

- val_bpb: ~1.204
- peak VRAM: ~11.7GB
- training: 300s, ~450 steps, ~59M tokens
- wall time: ~8 min (2 min setup + 5 min training + 1 min overhead)
- cost: ~$0.55-0.60

## Data layer (V2)

- `data/catalog.json` - registered loops with entrypoints, GPU reqs, metrics
- `data/providers.json` - compute providers and their status
- `data/ledger.json` - append-only budget ledger (credit/reservation/settlement/cost_adjustment transactions)
- `data/resources.json` - currently allocated cloud resources (volumes, sandboxes) and their providers
- `data/AGENT.md` - instructions for Hermes on how to navigate the data folder

### data/resources.json

Tracks live cloud resources. Updated automatically by scripts:
- `run_remote_experiment.py` registers volumes and sandboxes on creation, unregisters on cleanup
- `get_modal_artifacts.py --cleanup` unregisters the output volume when deleted
- The `autoresearch-shared-data` volume is persistent (tokenizer + data cache)

```json
{
  "volumes": [
    {"name": "autoresearch-shared-data", "provider": "modal", "type": "persistent", ...},
    {"name": "autoresearch-output-<run_id>", "provider": "modal", "type": "run-output", "run_id": "...", ...}
  ],
  "sandboxes": [
    {"name": "sb-xxx", "provider": "modal", "gpu": "A10G", "run_id": "...", "status": "running", ...}
  ]
}
```

## Rules

- Never commit `.env`, `.modal.toml`, or provider API keys
- Never run paid provider calls unless explicitly enabled
- Keep V1 run state under `workspace/runs/`, V2 under `data/runs/`
- Keep canonical loop repos under `workspace/loops/`
- Prefer local/mock mode by default
- Server (`src/`) uses only Python stdlib — no pip dependencies
- Scripts (`scripts/`) have their own uv environment — don't pollute the root or loop venvs
- See AGENTS.md for Stripe Projects CLI rules
<!-- stripe-projects-cli managed:claude-md:end -->
