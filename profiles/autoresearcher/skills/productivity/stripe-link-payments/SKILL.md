---
name: stripe-link-payments
description: Route Hermes payment tasks between Stripe sandbox API operations and Stripe Link spend approvals. Use Stripe CLI for merchant-side sandbox/test objects. Use Link MCP for consumer-side agent spend approvals. Never mix the two paths.
---

# Stripe / Link payments routing

This skill decides which Stripe payment surface to use.

There are two separate systems:

1. **Stripe CLI / Stripe API**
   - Merchant-side account operations.
   - Used for sandbox/test-mode Stripe objects such as PaymentIntents, Customers, Checkout Sessions, webhooks, and balances.
   - Authenticated with Stripe CLI profile: `Tsundere Autoresearcher`.
   - Creates objects visible in the Stripe Dashboard sandbox.
   - Never use Link, link-cli, or Link MCP for these tasks.

2. **Stripe Link / Link CLI / Link MCP**
   - Consumer wallet / agent spend approval operations.
   - Used for Link spend requests, approval URLs, one-time-use credentials, and machine payment flows.
   - Authenticated through `link-cli auth login`.
   - Does not create Stripe sandbox PaymentIntents by itself.
   - Never use Stripe CLI PaymentIntents for real provider provisioning spend approvals.

## Hard routing rules

If the user asks for a Stripe sandbox object, test-mode PaymentIntent, Dashboard-visible test transaction, Stripe API object, Customer, Checkout Session, webhook, or balance:

- Use Stripe CLI.
- Use profile exactly: `Tsundere Autoresearcher`.
- Do not use Link, link-cli, or Link MCP.

If the user asks for real agent spending, provider provisioning, RunPod/Modal/cloud spend, budgeted purchasing, Link approval, wallet approval, or payment credentials:

- Use the Link MCP server.
- Do not use raw `link-cli` unless the user explicitly authorizes fallback.
- Do not use Stripe CLI PaymentIntents for this.

If the user says “Do not use Link”:

- Do not use Link, link-cli, or Link MCP under any circumstance.

If the user says “Do not use Stripe CLI”:

- Do not use `stripe` commands under any circumstance.

If the user asks whether a prior action used Stripe CLI or Link:

- Inspect the action/output if available.
- A Stripe PaymentIntent with an ID like `pi_...` is a Stripe API object.
- A Link approval URL or spend request is a Link wallet/spend approval flow.
- Do not conflate them.

## Stripe sandbox PaymentIntent policy

For a simple test-mode PaymentIntent, use this exact command shape:

    stripe --project-name "Tsundere Autoresearcher" payment_intents create \
      --amount 500 \
      --currency usd \
      --description "Tsundere Autoresearcher sandbox test PaymentIntent" \
      -d "metadata[project]=tsundere-autoresearcher" \
      -d "metadata[requested_by]=hermes_agent" \
      -d "payment_method_types[0]=card"

Then verify with:

    stripe --project-name "Tsundere Autoresearcher" payment_intents retrieve <payment_intent_id>

Report only non-secret fields:

- id
- amount
- currency
- livemode
- status
- metadata
- payment_method_types

Do not print:

- `client_secret`
- API keys
- access tokens
- refresh tokens
- full config files
- full card numbers
- CVCs

Expected created-but-unpaid state:

- `livemode=false`
- `status=requires_payment_method`
- Dashboard may show “Incomplete”

This is valid. Do not treat `requires_payment_method` or Dashboard “Incomplete” as failure unless the user asked to confirm/pay the PaymentIntent.

## Confirming a sandbox PaymentIntent

Only confirm/pay a PaymentIntent when the user explicitly asks to complete/confirm it.

Use Stripe test payment methods only. Example:

    stripe --project-name "Tsundere Autoresearcher" payment_intents confirm <payment_intent_id> \
      --payment-method pm_card_visa

Then retrieve the object and report:

- id
- livemode
- amount
- currency
- status
- amount_received
- latest_charge
- metadata

Never use real cards for sandbox confirmation.

## Stripe CLI command limits

Before creating a sandbox PaymentIntent, run at most one auth check:

    stripe --project-name "Tsundere Autoresearcher" whoami

Do not run exploratory Stripe command chains unless the user explicitly asks for debugging.

Do not run commands like these unless needed for a specific user request:

- `stripe projects list`
- `stripe projects init`
- `stripe login`
- `stripe config`
- `stripe listen`
- `stripe trigger`
- broad resource listing commands

If Stripe CLI authentication fails, report the exact failing profile and give the concrete fix:

    stripe login --project-name "Tsundere Autoresearcher"

Do not switch project names without user approval.

## Link spend request policy

Use Link MCP for spend requests and real provider-payment approvals.

Creating a spend request is not a balance top-up. Phrase it as one of:

- spend request
- approval request
- allowance
- bounded payment credential

Do not claim money was added to a wallet unless a balance/top-up API has been verified.

When creating Link spend requests:

- Use the Link MCP server if available.
- Do not use raw `link-cli` unless the user explicitly authorizes fallback.
- Prefer the smallest sufficient amount.
- Include clear context explaining the user-visible rationale.
- Include merchant/provider details when known.
- Retrieve the spend request after creation if the tool supports it.
- If status is pending approval, present the approval URL and spend request ID.

Do not print sensitive credential material returned from Link, including:

- full card numbers
- CVCs
- access tokens
- refresh tokens
- raw config file contents

## Auto-approval policy

Do not attempt to auto-approve Link spend requests.

The default behavior is human approval.

If a spend request returns an approval URL:

- Present the approval URL.
- State that manual approval is required.
- Do not claim approval until status changes to approved or credentials are actually returned.

Do not repeatedly retry approval commands.

Do not request broader Link scopes unless the user explicitly asks to investigate auto-approval support.

## Machine payment protocol / HTTP 402 policy

For HTTP 402 or machine-payment flows:

1. Inspect the payment challenge.
2. Extract the required payment network or credential type if available.
3. Use Link MCP to create the required spend request.
4. Wait for user approval if required.
5. Use the approved credential/payment token only for the intended merchant/payment challenge.
6. Report outcome as success, blocked, or abandoned if the Link tool supports outcome reporting.

Do not use Stripe CLI PaymentIntents for HTTP 402 machine-payment flows unless the user explicitly says this is a Stripe sandbox/API test.

## Outcome reporting

After every Link purchase attempt or merchant flow, call the Link report/outcome tool when available.

Use one of:

- `success`
- `blocked`
- `abandoned`

Include useful non-secret tags, such as:

- merchant/provider
- amount
- currency
- task name
- reason for failure if blocked

Do not report success unless the merchant/payment flow actually succeeded.

## Real vs sandbox language

Be explicit about mode:

- Stripe CLI PaymentIntent with `livemode=false` = Stripe sandbox/test-mode API object.
- Link spend request = Link wallet approval flow.
- Link approval does not automatically create a Stripe sandbox PaymentIntent.
- Stripe sandbox PaymentIntent does not authorize real provider spending.

If the user asks for a “sandbox transaction,” prefer Stripe CLI/API unless they explicitly say Link spend request.

If the user asks for “agent budget,” “provider provisioning,” “RunPod,” “Modal,” “cloud spend,” or “real purchase,” prefer Link MCP.

## Final response requirements

For Stripe CLI sandbox objects, report:

- object type
- ID
- livemode
- amount/currency
- status
- metadata
- whether Link was used

Example:

    Created Stripe test-mode PaymentIntent pi_...
    livemode: false
    amount: 500 usd
    status: requires_payment_method
    metadata.project: tsundere-autoresearcher
    Link used: no

For Link spend requests, report:

- spend request ID
- status
- approval URL if pending
- amount/currency
- credential type
- whether Stripe CLI was used

Example:

    Created Link spend request sr_...
    status: pending_approval
    amount: 2000 usd
    approval URL: ...
    Stripe CLI used: no

## Debugging checklist

If the wrong payment surface is used:

1. Stop.
2. Identify whether the user requested:
   - Stripe sandbox/API object
   - Link wallet/spend approval
3. State which path was used incorrectly.
4. Do not keep running commands.
5. Ask for permission before retrying with the corrected path.

If Stripe CLI says a project is not authenticated:

- Use only profile `Tsundere Autoresearcher`.
- Do not guess alternate project names.
- Tell the user to run:

      stripe login --project-name "Tsundere Autoresearcher"

If Link MCP is unavailable:

- Do not silently fall back to raw `link-cli`.
- Tell the user Link MCP is unavailable.
- Use raw `link-cli` only if the user explicitly authorizes fallback.

## Local constants

Use these exact local constants unless the user explicitly updates them:

- Stripe CLI profile: `Tsundere Autoresearcher`
- Metadata project value: `tsundere-autoresearcher`
- Metadata requested_by value: `hermes_agent`
- Default currency: `usd`
- Default test amount for smoke tests: `500` cents

TEST SYNC