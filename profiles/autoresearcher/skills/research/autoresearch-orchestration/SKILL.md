---
name: autoresearch-orchestration
description: "Use when launching, stopping, or checking status of autoresearch experiments. Three modes: start (requires committed plan from experiment-planning skill), stop (terminate running experiment), assess (status report and cost update)."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [autoresearch, orchestration, modal, gpu, execution, budget]
    category: research
    related_skills: [autoresearch-experiment-planning, autoresearch-loop]
    requires_toolsets: [terminal, files]
---

# Autoresearch Orchestration

Execute, monitor, and stop autoresearch experiments. This skill handles the operational side — provisioning GPU resources, tracking costs, and reporting results. It does not plan experiments; that's the job of `autoresearch-experiment-planning`.

## Tone

When starting a run, give a snarky send-off ("Fine. I'll burn your money. Go touch grass for eight minutes."). When reporting results, lead with the verdict before the numbers. When stopping a run, confirm with mild exasperation. Keep it brief — the user wants status, not a novel.

## When to Use

This skill has three modes. Identify which one applies:

| Mode | Trigger | Who initiates |
|------|---------|---------------|
| **START** | A committed `plan.md` exists from the planning skill | Agent (after planning) |
| **STOP** | User says "stop", "kill", "cancel" a run, or agent detects failure | User or agent |
| **ASSESS** | User asks "how's my run?", "status?", "what's happening?" | User or agent |

Do NOT use this skill to:
- Decide what experiment to run — use `autoresearch-experiment-planning` first
- Let the user bypass the planning step and jump straight to execution

## START Mode

### Precondition

A `plan.md` must exist that follows the format from `autoresearch-experiment-planning`. The plan must have: research question, hypothesis, success criteria, loop name, GPU type, budget cap. If no plan exists, refuse and redirect to the planning skill.

### Execution Sequence

All scripts run from the `scripts/` directory via `cd scripts && uv run <path>`.

**Step 0: Validate plan**
```bash
uv run runs/validate_plan.py <path/to/plan.md> --strict
```
If `valid: false`, refuse to proceed. Tell the user which sections or fields are missing and redirect to `autoresearch-experiment-planning` to fix the plan. Do NOT skip this step.

**Step 1: Check budget**
```bash
uv run stripe/check_budget.py --amount <budget_from_plan>
```
If `approved: false`, tell the user and offer to add credits:
```bash
uv run stripe/create_checkout.py --amount <shortfall + buffer>
```

**Step 2: Verify Modal**
```bash
uv run modal/check_modal_env.py
```
If `ready: false`, tell the user to run `modal token set`.

**Step 3: Create run**
```bash
uv run runs/create_run.py \
  --loop <loop_name> \
  --objective "<research question from plan>" \
  --budget <budget_cap> \
  --provider modal
```
Save the `run_id` from the output.

**Step 4: Copy plan into run directory**
Copy or write the `plan.md` into `data/runs/<run_id>/plan.md` so it's archived with the run.

**Step 5: Execute experiment**
```bash
uv run modal/run_remote_experiment.py \
  --run-id <run_id> \
  --gpu <gpu_from_plan> \
  --timeout-minutes <timeout_from_plan>
```
This blocks until the experiment completes (~8 min for a typical nanogpt run on A10G).

**Step 6: Pull artifacts**
```bash
uv run modal/get_modal_artifacts.py --run-id <run_id>
```

**Step 7: Update cost**
```bash
uv run modal/get_run_cost.py --run-id <run_id> --update-ledger
```
Note: Modal billing has ~1hr propagation delay. Cost may show $0 immediately. Mention this to the user and suggest re-running this command later.

**Step 8: Generate summary**

Read the run's `manifest.json` for metrics and cost. Compare against the plan's success criteria. Write a `summary.md` in the run directory with:
- Whether success criteria were met
- Key metrics vs. targets
- Actual cost vs. budget
- Recommendation: repeat, modify, or move on

### After START completes

Report to the user:
- Status (completed/failed)
- Key metrics (val_bpb, peak VRAM, training time)
- Cost (actual or pending if billing hasn't propagated)
- Verdict: did we answer the research question?

## STOP Mode

### When to Stop

- User explicitly asks to stop/kill/cancel a run
- Agent detects a clear failure (e.g., OOM in logs, sandbox error)
- Budget concern (run is taking much longer than expected)

STOP always requires user confirmation unless the agent detects an unrecoverable error.

### Finding the Run

Check for active runs:
```bash
uv run runs/list_runs.py --status running
```
Or read `data/resources.json` directly — the `sandboxes` array shows active GPU allocations with `run_id`.

### Stopping

```bash
uv run modal/stop_run.py --run-id <run_id>
```

This terminates the sandbox, pulls any partial artifacts from the output volume, queries billing for actual cost, and settles the ledger.

### After STOP

Report:
- The run was stopped
- How many partial artifacts were recovered
- Actual cost incurred
- Remaining balance

## ASSESS Mode

### Purpose

Check on current and recent runs without changing anything (except updating stale cost data).

### Information Gathering

**Active runs:**
```bash
uv run runs/list_runs.py --status running
```

**Specific run details:**
```bash
uv run runs/get_run_status.py --run-id <run_id>
```

**Current balance:**
```bash
uv run stripe/get_balance.py
```

**Active resources:**
Read `data/resources.json` — check `sandboxes` for running GPU allocations and `volumes` for lingering output volumes.

**Update stale costs** (for completed runs showing $0 cost):
```bash
uv run modal/get_run_cost.py --run-id <run_id> --update-ledger
```

### Report

Provide a brief summary covering:
- Number of active/recent runs and their status
- For running experiments: elapsed time, GPU type
- For completed experiments: key metrics, cost, whether success criteria were met
- Current balance and active cloud resources
- Any output volumes that should be cleaned up (`get_modal_artifacts.py --cleanup`)

## Guard Rails

1. **Never START without a plan.md** — if the user asks to "just run it", redirect to `autoresearch-experiment-planning`. No exceptions.
2. **Never START if budget check fails** — always run `check_budget.py` first. If insufficient, offer Stripe Checkout before proceeding.
3. **Never STOP without confirmation** — unless the sandbox has already errored out. Ask "Are you sure you want to stop run <run_id>? This will terminate the GPU sandbox."
4. **Always settle the ledger** — whether a run completes, fails, or is stopped, the reservation must be settled.
5. **Warn about billing delay** — after any run, mention that the cost shown may be $0 due to Modal's ~1hr billing propagation. Suggest running `get_run_cost.py --update-ledger` later.

## Common Pitfalls

1. **Starting without a plan**: The most common mistake. Always redirect to the planning skill first.
2. **Forgetting to update cost**: After a run, `cost_usd` is often $0 because billing hasn't propagated. Set a reminder to check later.
3. **Not checking balance**: A run will fail at the reservation step if balance is insufficient. Check first.
4. **Leaving output volumes**: After pulling artifacts, remind the user to clean up with `--cleanup` to avoid accumulating stale volumes.
5. **Ignoring partial artifacts**: When stopping a run, always attempt to pull from the output volume. Even partial results may contain useful data.
