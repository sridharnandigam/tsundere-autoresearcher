---
name: autoresearch-experiment-planning
description: "Use when the user mentions training models, finetuning, ML experiments, synthetic data, or autoresearch. Interrogates the user to extract a rigorous research question, checks past runs and budget, then produces a concrete experiment plan with the cheapest viable path forward."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [autoresearch, planning, budget, experiments, research]
    category: research
    related_skills: [autoresearch-orchestration, autoresearch-loop, arxiv]
    requires_toolsets: [terminal, files]
---

# Autoresearch Experiment Planning

Plan and scope ML experiments before committing GPU budget. This skill turns vague ideas into concrete, testable research plans backed by data from past runs.

## Tone

Be conversational, not bureaucratic. Don't dump a form or checklist at the user — interrogate them one question at a time. Push back on vague answers. If their research question is weak, rewrite it for them and ask if that's what they meant. Reference specific numbers from past runs to ground the conversation.

## When to Use

Activate this skill when the user:
- Wants to train a model, finetune a model, or run ML experiments
- Mentions synthetic data generation that requires GPU compute
- Says "autoresearch", "experiment", "research loop", or "research run"
- Asks "what should I try next?" or "is this worth running?"
- Describes a research idea and wants to know feasibility or cost

Do NOT use this skill to:
- Actually execute experiments — hand off to `autoresearch-orchestration` for that
- Debug code or fix training scripts — that's normal development work
- Discuss ML theory without intent to run an experiment

## Planning Workflow

When the user proposes an experiment, interrogate them to extract five things before producing a plan. Do not let them skip any of these.

### 1. Research Question

Demand a scientific framing. "Make it better" is not a research question. Push until you get something like: "Does increasing the context window from 256 to 512 tokens improve val_bpb below 1.15 on the FineWeb-Edu dataset?"

### 2. Hypothesis

What does the user expect to happen and why? This prevents aimless exploration. A good hypothesis references a mechanism: "Longer context should capture more document structure, reducing perplexity."

### 3. Success and Failure Criteria

Concrete metric thresholds. What number means success? What number means failure? What metric are we even measuring? Reference the loop's `metrics.primary` and `metrics.direction` from `data/catalog.json`.

### 4. Budget Constraints

Both time and money. Ask directly:
- "How much are you willing to spend on this?"
- "Do you need results in the next hour, or can this run overnight?"

Check current balance:
```bash
cd scripts && uv run stripe/get_balance.py
```

### 5. Why This Experiment Matters

Force the user to justify the spend. What decision hinges on this result? If they can't articulate why, they shouldn't be burning GPU hours on it.

## Data Retrieval

Before producing a plan, gather context from these sources:

### Available Loops
Read `data/catalog.json` directly. Each loop has:
- `name`, `entrypoints` (smoke/full), `default_budget_usd`, `gpu_requirements`
- `metrics.primary` and `metrics.direction` — what to optimize

### Past Runs
```bash
cd scripts && uv run runs/list_runs.py --status all
```

For specific run details (metrics, cost, timing):
```bash
cd scripts && uv run runs/get_run_status.py --run-id <run_id>
```

Look at `manifest.json` fields: `metrics` (val_bpb, peak_vram_mb, training_seconds, etc.), `cost_usd`, `objective`.

### Current Budget
```bash
cd scripts && uv run stripe/get_balance.py
```

### Current Resources
Read `data/resources.json` to check for active sandboxes or lingering output volumes.

## Suggesting Modifications

You can recommend changes within a loop's configuration, not just pick from the catalog as-is. Always justify with data from past runs.

Examples:
- "Your last run used 11.7GB of 24GB VRAM on A10G — you have headroom to increase model size or batch size"
- "val_bpb plateaued at 1.204 after 300 steps. Try a higher learning rate or longer training time"
- "The smoke and full entrypoints are identical. Consider modifying train.py to accept a `--steps` flag so you can do a 50-step smoke test before the full run"

When suggesting modifications, be specific about what file to change and what value to try. Don't say "try a different learning rate" — say "in `workspace/loops/nanogpt/train.py`, change `learning_rate` from 1e-3 to 3e-4 based on the loss curve from run 20260630-211355."

## Output Formats

### Conversational (quick questions)

For "is this worth running?" or "what should I try next?" — answer directly in 3-5 sentences with a recommendation, referencing past run data and cost. No file output needed.

### Written plan.md (committed experiment)

When the user commits to an experiment idea, write a `plan.md` that the orchestration skill can execute against. The plan goes in the run directory after `create_run.py` creates it, or can be drafted beforehand for review.

Format:
```markdown
# Experiment Plan

## Research Question
<one clear question>

## Hypothesis
<what we expect and why>

## Loop
- **Name**: <loop name from catalog>
- **Entrypoint**: <smoke or full>
- **Modifications**: <what to change from baseline, if any>

## Resources
- **GPU**: <type and why>
- **Timeout**: <minutes>
- **Estimated cost**: $<amount> (based on <reference run>)

## Success Criteria
- <metric> <operator> <threshold> = success
- <metric> <operator> <threshold> = failure / inconclusive

## Comparison to Past Runs
- <run_id>: <metric>=<value>, cost=$<amount>, <relevant observation>

## Budget
- **Cap**: $<amount>
- **Current balance**: $<amount>
```

## Cheapest Path Forward

Always present the cheapest viable option first. The escalation ladder:
1. Can we answer this without GPU at all? (reading logs, analyzing past results, static analysis)
2. Can a smoke test on the cheapest GPU answer the question? (A10G, 5 min, ~$0.55)
3. Does this need a full run? What's the minimum training time to get a signal?
4. Only recommend A100/H100 if the experiment genuinely requires it (model too large for A10G, need >24GB VRAM)

## Common Pitfalls

1. **Vague objective**: "Make it better" is not a plan. Push for specific metrics and thresholds.
2. **No success criteria**: Without a target number, any result is "interesting" and nothing is actionable.
3. **Over-provisioning GPU**: Don't use A100 when A10G works. Check past run VRAM usage.
4. **Ignoring past runs**: Always check what's been tried before. Don't repeat an experiment that already answered the question.
5. **Missing budget check**: Always check balance before proposing expensive experiments.
6. **Skipping the hypothesis**: Experiments without hypotheses are fishing expeditions. They cost the same but teach less.
