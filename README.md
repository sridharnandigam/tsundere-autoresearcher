# Tsundere-Autoresearcher

**What is this?**
An automatic experiment setup based on Karpathy's "autoresearch", except it's aware of finances. This tool is specifically for AI researchers on the go who want to keep their experiments churning while they're at their day job, reading papers, gaming, etc.

**Who is it for?**
Ambitious small research companies looking to run autoresearch loops on real compute with a real budget.

**Why a "tsundere"?**
This autoresearcher is meant to be as skeptical as possible about your experiments in order to make sure you stay within your budget. However, not so critical that it becomes insufferable. A tsundere personality is actually a perfect balance of both.

## Architecture:
- Nous - Hermes Agent
- NVIDIA - Open source Nemotron LLM as backend for Hermes Agent
- Stripe - Account provisioning and budget checking
- Modal - Compute provider for autoresearch loops

![Architecture Diagram](architecture.jpg)


## Setup

```bash
# Install script dependencies
cd scripts && uv sync

# Authenticate with Modal (for GPU runs)
modal token set

# Start the V1 demo UI (optional)
./scripts/run_demo.sh
# Opens at http://127.0.0.1:8765
```

## Running an experiment

All commands run from the `scripts/` directory.

### 1. Check Modal is ready

```bash
uv run modal/check_modal_env.py
uv run modal/get_modal_workspace.py
```

### 2. Add budget to the ledger

Until Stripe Checkout is wired up, seed the ledger manually:

```bash
echo '{"transactions":[{"id":"txn_001","type":"credit","amount_usd":10.0,"source":"manual","timestamp":"2026-06-30T00:00:00Z"}]}' > ../data/ledger.json
```

### 3. Create a run

```bash
uv run runs/create_run.py \
  --loop nanogpt \
  --objective "Test whether nanoGPT reaches val_bpb < 1.2 on A10G" \
  --budget 5.0 \
  --provider modal
```

This checks the ledger balance and refuses if you don't have enough credits.

### 4. Run the experiment

```bash
uv run modal/run_remote_experiment.py \
  --run-id <run_id from step 3> \
  --gpu A10G \
  --timeout-minutes 10
```

This provisions a Modal Sandbox with an A10G GPU, uploads the nanogpt loop code, installs dependencies, and trains for 5 minutes. Typical wall time is ~8 minutes (2 min setup + 5 min training + 1 min overhead).

### 5. Check results

```bash
uv run runs/get_run_status.py --run-id <run_id>
uv run runs/list_runs.py
```

Results land in `data/runs/<run_id>/`:
- `manifest.json` — run config, status, parsed metrics
- `provider.json` — Modal sandbox ID, GPU type, timing
- `logs/experiment.log` — full training output
- `artifacts/` — result CSVs, model checkpoints, etc.

## GPU options

| GPU | VRAM | nanogpt status | Notes |
|-----|------|----------------|-------|
| T4 | 16GB | OOM | Too small for current model config |
| A10G | 24GB | Works | ~11.7GB peak, recommended for smoke tests |
| A100 | 80GB | Works | For full/long runs |

## Compute

### Homelabs

If you have a homelab, provide the specs of each machine for autoresearcher to use as context.
Additionally, provide your electricity rate if you want to keep track of your electricity spend as well.
If you're running an LLC or a business related to AI research, keeping track of those things would be very helpful for tax purposes.

If not provided, Tsundere-Autoresearcher will assume electricity usage is not a concern and assume a rate of 0 cents/kwh.

### Cloud Providers

Currently using [Modal](https://modal.com) for GPU compute. Modal bills your account directly — the internal ledger gates whether runs are allowed, not the actual payment to Modal.

## Project structure

```
├── data/                  # Agent-readable state (V2)
│   ├── catalog.json       # Registered research loops
│   ├── providers.json     # Compute provider status
│   ├── ledger.json        # Budget ledger
│   └── runs/              # Run state and artifacts
├── scripts/               # CLI scripts (own uv env)
│   ├── runs/              # create, list, status
│   ├── modal/             # check env, run experiment, pull artifacts, workspace info
│   ├── stripe/            # (coming) checkout, payment recording, balance
│   └── lib/               # Shared utilities
├── modal_apps/            # Modal image/app definitions
├── workspace/
│   ├── loops/             # Research loop repos (nanogpt, etc.)
│   └── runs/              # V1 demo run artifacts
├── src/                   # V1 demo server (stdlib Python)
├── web/                   # V1 demo UI
├── profiles/              # Hermes agent profile
└── plans/                 # PLAN.md, V1.md, V2.md
```
