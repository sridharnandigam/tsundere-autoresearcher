# Data Directory

This folder is the agent-readable state for the Tsundere Autoresearcher. Read these files to understand what loops are available, what budget remains, and what runs have been executed.

## Files

### catalog.json

Lists all registered autoresearch loops. Each entry has:
- `name` — loop identifier, matches a directory under `workspace/loops/<name>/`
- `description` — what the loop does
- `entrypoints` — commands for smoke and full runs
- `default_budget_usd` — suggested budget cap
- `gpu_requirements` — minimum and recommended GPU
- `estimated_runtime_minutes` — typical wall-clock time
- `metrics` — what to optimize and in which direction

Before starting a run, read this file to find the loop and confirm its parameters with the user.

### providers.json

Compute providers and their current state. For now, only Modal is listed. Check `status` to see if the provider is configured. If `not_configured`, tell the user to run the check command listed in `check_command`.

### ledger.json

Append-only budget ledger. The current balance is the sum of all transaction amounts. Transaction types:
- `credit` — money added (from Stripe Checkout)
- `reservation` — money reserved for a run (negative amount)
- `settlement` — adjustment after run completes (positive = refund of unused reservation)

**Always check the balance before provisioning GPU resources.** Refuse if balance is insufficient for the requested budget cap.

### runs/

Each subdirectory is a run identified by `<run_id>`. Inside:
- `manifest.json` — full run config, status, results
- `task.md` — the research objective
- `plan.md` — AI-generated experiment plan (if created)
- `provider.json` — Modal sandbox/volume IDs, GPU type, timing, cost
- `summary.md` — AI-generated post-run summary
- `logs/` — experiment stdout/stderr
- `artifacts/` — experiment outputs (checkpoints, metrics, etc.)
- `reports/` — generated analysis reports
- `patches/` — code patches applied during the run

## Scripts

Call these from the repo root. They accept CLI args, return JSON to stdout, and exit nonzero on failure.

### Run management
```bash
python scripts/runs/create_run.py --loop <name> --objective "<text>" --budget <usd> [--provider modal|local|mock]
python scripts/runs/get_run_status.py --run-id <run_id>
python scripts/runs/list_runs.py [--status running|completed|failed|all]
```

### Modal
```bash
python scripts/modal/check_modal_env.py
python scripts/modal/run_remote_experiment.py --run-id <run_id> --gpu <type> --timeout-minutes <min>
python scripts/modal/get_modal_artifacts.py --run-id <run_id>
```

### Modal (cost & lifecycle)
```bash
python scripts/modal/get_run_cost.py --run-id <run_id> [--update-ledger]
python scripts/modal/stop_run.py --run-id <run_id>
```

`stop_run.py` terminates a running sandbox, pulls partial artifacts from the output volume, queries billing for actual cost, and settles the ledger. Updates manifest status to `stopped`.

### Stripe / Budget
```bash
python scripts/stripe/get_balance.py
python scripts/stripe/check_budget.py --amount <usd>
python scripts/stripe/create_checkout.py --amount <usd> [--description "..."]
```
