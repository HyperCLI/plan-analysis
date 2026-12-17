# HyperCLI Plan Analysis

HyperCLI plan tiers versus à-la-carte API pricing: what the tokens in each
plan would cost on OpenRouter, what our own GPU nodes cost to run, and where
the break-evens sit. Everything here is measured or source-cited; assumptions
are stated per chart.

Generated December 16–17, 2026 from live Hyper jobs, the OpenRouter endpoint
registry, and `hypercli-mono/pulumi/pulumi-agents-k8s/plans.yaml`.

## Contents

| File | What it does |
|---|---|
| `plan_vs_openrouter.py` | HyperCLI plan tiers vs OpenRouter cost at 25/50/75/100% of each plan's daily token budget |
| `pricing.py` | Multi-provider $/hr calculator for a measured workload, node cost included, with charts |
| `providers.json` | All provider rates, workload profiles, and node costs (the single input file) |
| `cache_vs_api.py` | Live-tool: scrapes a running job's vLLM counters and finds the cache-hit break-even vs an API |
| `compare_rates.py` | Live-tool: cumulative token counters off a running job → effective $/1M rates |
| `*.png` / `*.dat` / `*.gp` | Generated charts and their gnuplot sources |

Regenerate everything with:

```bash
python3 pricing.py                  # both model families
python3 plan_vs_openrouter.py       # plan tiers vs OpenRouter
python3 cache_vs_api.py <job-id> <price-per-hr>   # against a live job
```

## The plans (contract 2026-08)

From `plans.yaml`; TPD is the pooled UTC-day token budget.

| Plan | $/mo | TPD | TPM | RPM | Agents | Primary model |
|---|---:|---:|---:|---:|---:|---|
| Free | 0 | 1M | 10K | 25 | 0 | glm53-flash |
| Solo | 39 | 50M | 750K | 50 | 1 | glm53-flash |
| Team | 79 | 100M | 2M | 100 | 3 | glm53-flash |
| Pro | 149 | 250M | 5M | 300 | 3 | kimi-k31-pro |

## Workload model

All API-cost projections use the shape measured on our production B200 nodes
(GLM-5.3, agent traffic, December 2026):

- **173:1 input:output ratio** — long agent contexts re-sent per turn
- **97% prefix-cache hit rate** — assumed for the API side as well (their
  best case; multi-tenant cache pressure makes real hit rates lower)
- Total tokens = plan TPD × usage fraction × 30-day month

## Finding 1: what plan tokens cost on OpenRouter

Cost of each plan's monthly token budget at OpenRouter rates
(`plan_vs_openrouter.png`):

| Plan | Usage | Tokens/mo | Official API | Cheapest endpoint | Median endpoint | Plan price |
|---|---:|---:|---:|---:|---:|---:|
| Solo | 25% | 375M | $13.65 | $3.41 | $6.82 | **$39** |
| Solo | 100% | 1.5B | $54.60 | $13.65 | $27.30 | **$39** |
| Team | 50% | 1.5B | $54.60 | $13.65 | $27.30 | **$79** |
| Team | 100% | 3.0B | $109.20 | $27.30 | $54.60 | **$79** |
| Pro | 25% | 1.875B | $585.89 | $444.48 | $424.77 | **$149** |
| Pro | 100% | 7.5B | $2,343.57 | $1,777.93 | $1,699.09 | **$149** |

Read:

- **Solo/Team (glm53-flash)**: the plan is cheaper than the official Z.ai API
  at 100% usage ($39 vs $54.60; $79 vs $109.20) but pricier than the cheapest
  subsidized endpoints ($13.65/$27.30 at 100%). Flash model API rates are so
  low that these tiers compete on convenience and agents, not raw tokens.
- **Pro (kimi-k31-pro)**: at full TPD the plan delivers $1,700–2,340 of
  OpenRouter-equivalent tokens for $149 — a 11–16× token subsidy. The Pro
  tier's binding constraints are TPM/RPM and the 3-agent cap, not the TPD;
  a subscriber who actually consumed 250M tokens/day of Kimi would cost us
  far more on any API than the subscription brings in.

## Finding 2: our node economics (GLM-5.3, 8× B200)

Measured on Hyper spot jobs, December 16 2026 (`pricing.py`,
`glm53_agent_*.png`). Workload: 145M in/hr, 97% cached, 748K out/hr.

| Lane | $/hr | Notes |
|---|---:|---|
| SE B200 DCP2 (paid rate, eu-north-1b) | $37.12 | 7.05M KV tokens, 1,051 tok/s peak |
| OH B200 DCP8 (paid rate) | $83.44 | 26.06M KV tokens, ~1,000 tok/s |
| SE RTX PRO 6000 DCP4 24GiB | $19.26 | 3.27M KV tokens, 241 tok/s |
| Z.ai direct API @97% hit | $45.00 | for the same hourly volume |
| Cheapest GLM-5.3 OpenRouter endpoints | $17–22 | Cloudflare/BaseTen/Fireworks |

- The SE DCP2 node beats Z.ai direct by ~1.2× even granting the API a warm
  cache. Break-even cache-hit rate for the node: ~95–102% — i.e. the node
  wins outright unless the API's cache is near-perfect.
- DCP2 beat DCP8 on throughput at 44% of the price; DCP8's 26M-token KV pool
  peaked at 11.9% occupancy.
- Against the $17–22/hr reseller band we are 1.7–2.2× pricier; the product
  argument there is the uncensored checkpoint, cache sovereignty, and
  sustained 145M tok/hr with zero preemption.

## Finding 3: Kimi K3.1 Pro node lane (8× B300)

`kimi_k31_pro_agent_*.png`; node = Oregon B300 ×8 list spot $67.68/hr.
Same workload shape: 145M in/hr, 97% cached, 748K out/hr.

- Moonshot official API for the same volume: ~$95/hr — the B300 node is
  ~1.4× cheaper than the model provider's own API.
- Cheapest OpenRouter endpoint (Relace): ~$50/hr — cheaper than the node,
  but 770K context and reseller terms.
- Break-even hit rate vs Moonshot official: 88%. At our observed 97% hit
  rates the node wins; below 88% the API wins.

## Data sources and caveats

- **OpenRouter rates**: live endpoint registry,
  `openrouter.ai/api/v1/models/{model}/endpoints`, read Dec 16–17 2026.
  Only ≥1M-context endpoints are compared (the workload needs 1M windows;
  Wafer's Kimi listing at 770K is included with that caveat noted).
- **Plan catalog**: `hypercli-mono` `plans.yaml`, contract version 2026-08.
  A 30-day month is assumed; plan duration is 32 days, which would shift
  token volumes ~6.7% upward.
- **Workload shape**: measured from vLLM `/metrics` cumulative counters on
  live Hyper jobs (prefix-cache queries/hits, prompt/generation totals).
  The 97% API hit rate is an assumption — the most favorable one for the
  API side.
- **Node prices**: Hyper spot rates at launch time; spot moves. AWS raw
  spot for `p6-b200.48xlarge` ran ~$34.56/hr in eu-north-1 at the same
  moment, so the $37.12 SE rate was ~7% over raw AWS spot.
- Reseller endpoints in the $11–22 band are spot/subsidized and carry no
  cache-residency SLA; treat their rates as floors, not comparable offers.

## License

Internal analysis. No license granted; © HyperCLI 2026.
