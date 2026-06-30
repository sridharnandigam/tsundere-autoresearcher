#!/usr/bin/env bash
set -euo pipefail

cat <<'MSG'
Tsundere Autoresearcher cloud provisioning plan

Recommended Stripe Projects path:
  1. stripe projects add e2b/hobby --non-interactive --yes
  2. stripe projects add e2b/sandbox --name research-sandbox --non-interactive --yes

Fallback provider:
  1. stripe projects add runloop/basic --non-interactive --yes
  2. stripe projects add runloop/sandbox --name research-sandbox --non-interactive --yes

Current project status:
MSG

stripe projects status
