# Tsundere-Autoresearcher 

An automatic experiment setup based on Karpathy's "autoresearch", except it's aware of finances
This tool is specifically for AI researchers on the go who want to keep their experiments churning while they're at their day job, reading papers, gaming, etc.

Why "tsundere"? 
This autoresearcher is meant to be as skeptical as possible about your experiments in order to make sure you stay within your budget.
You're free to modify the profile to reduce pushback if you're not concerned about budget issues or just don't like tsunderes.

## Compute


### Homelabs
If you have a homelab, provide the specs of each machine for autoresearcher to use as context.
Additionally, provide your electricity rate if you want to keep track of your electricity spend as well.
If you're running an LLC or a business related to AI research, keeping track of those things would be very helpful for tax purposes.

If not provided, Tsundere-Autoresearcher will assume electricity usage is not a concern and assume a rate of 0 cents/kwh.

### Cloud Providers

## Hackathon MVP demo

Start the local UI/API:

```bash
./scripts/run_demo.sh
```

Open:

```text
http://127.0.0.1:8765
```

Demo flow:

1. Ask the agent to start a nanoGPT autoresearch experiment.
2. Watch the run advance through intake, hypothesis, budget gate, local smoke, cloud quote, and memo.
3. Click **Provision cloud** to show the Stripe Projects provisioning gate.
4. Show the dashboard run history and generated memo under `workspace/runs/`.

Current Stripe Projects state:

- Project is initialized and authenticated.
- No third-party provider is linked yet.
- The MVP therefore uses a bounded mock E2B sandbox for demo continuity.

Recommended real provisioning path after linking a provider:

```bash
stripe projects add e2b/hobby --non-interactive --yes
stripe projects add e2b/sandbox --name research-sandbox --non-interactive --yes
```
