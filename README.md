# HyperCLI Plan Analysis

What HyperCLI's subscription plans cost us to serve, what the same tokens
cost on the open API market, and exactly where we end up **underwater** —
paying more to serve than the cheapest provider would charge. Every chart
marks the underwater region explicitly in red/orange.

Rates are fetched live from OpenRouter; node prices and throughput come from
measured Hyper jobs. Dates and assumptions are stated per input.

**Model scope: every graph is GLM.** The plan charts use `glm53-flash`
(what Solo/Team serve); the node charts use full `glm-5.3`. There are no
Kimi graphs — the Pro plan and its kimi-k31-pro lane were removed.

## Scripts

| Script | Calculates | Inputs | Output |
|---|---|---|---|
| `fetch_rates.py` | Live per-endpoint pricing for the three relevant models, filtered to ≥1M context | OpenRouter endpoint API | `openrouter_rates.csv`, `openrouter_rates.meta.json` |
| `plan_vs_openrouter.py` | Solo/Team monthly tokens vs OpenRouter cost and vs our serving cost, swept over TPD usage | CSV + `nodes.json` | `plan_vs_openrouter.png`, table |
| `serving_cost.py` | Standalone flash-lane cost to serve Free/Solo/Team at 25–100% TPD, with break-even usage | `nodes.json` | table |
| `node_underwater.py` | GLM-5.3 node lane vs providers as a function of *their* cache hit rate and *our* utilization (x-axes in percent). `--node` selects the lane | CSV + `nodes.json` | `<node>_hitrate.png`, `<node>_utilization.png`, table |
| `cache_vs_api.py` | Live: scrapes a running job's vLLM counters, finds the cache-hit break-even vs one API | a live job ID | table |
| `compare_rates.py` | Live: cumulative counters off a running job → effective $/1M in/out | a live job ID | table |
| `charts.py` | Matplotlib rendering shared by the chart scripts (shading, labels, percent axes) | computed arrays | PNGs |

Pure Python — no gnuplot or other plotting binary. Install and regenerate:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python fetch_rates.py            # refresh rates (needs network)
.venv/bin/python plan_vs_openrouter.py
.venv/bin/python node_underwater.py
.venv/bin/python serving_cost.py
```

Against a live job:

```bash
python3 cache_vs_api.py <job-id> <price-per-hour> [api-in api-cached api-out]
python3 compare_rates.py <job-id>
```

## Inputs

**`openrouter_rates.csv`** — one row per provider endpoint: `model, provider,
tag, context, in_per_m, cache_per_m, out_per_m`. Only endpoints with
≥1,000,000-token context are kept; smaller listings (Featherless 262K,
Crusoe 786K, Kimi's Wafer 770K, …) are dropped and listed in the meta file.
Fetched Dec 17 2026; re-run `fetch_rates.py` to refresh.

**`nodes.json`** — the measured lanes and the workload shape:

- `workloads.agent`: 145M input tok/hr, 97% prefix-cache hit, 748K output
  tok/hr (173:1 in:out). Measured from vLLM `/metrics` on live GLM-5.3 jobs,
  Dec 16 2026. The 97% hit rate is assumed to hold on the API side too —
  the most favorable assumption for the API.
- `nodes.b200_glm53_se`: $37.121/hr (Hyper spot eu-north-1b paid rate,
  Dec 16; list was $46.34). Measured: 7.05M KV tokens, 1,051 tok/s peak decode.
- `nodes.flash_rtx4`: $7.87/hr (rtxpro6000 ×4, Hyper spot fi, Dec 17). Decode
  310 tok/s is the measured C4 median from the Nov 11 runtime comparison;
  fresh-prefill 3,000 tok/s is **assumed** (unmeasured).
- `nodes.oh_b200_dcp8`: $83.44/hr (Hyper spot us-east-2 paid rate,
  Dec 16). Measured on job d49fde6c: 26.06M KV tokens, ~1,000 tok/s peak
  decode, same agent workload shape.

## Workload model

Every API-cost number uses the same shape:

```
cost = in × (1 − hit) × rate_in  +  in × hit × rate_cache  +  out × rate_out
```

with `in`/`out` split 99.4% / 0.6% of total tokens and `hit = 97%`. Because
the workload is 173:1 input-heavy and 97% cached, the **cache-read rate
dominates every provider's cost** — fresh-input price barely matters.

## Plans analyzed (contract 2026-08, glm53-flash)

From `hypercli-mono/pulumi/pulumi-agents-k8s/plans.yaml`. The Pro plan is
deliberately excluded: it serves kimi-k31-pro, a different model with
~10× the per-token cost, and would dominate every chart.

| Plan | $/mo | TPD | TPM | Agents |
|---|---:|---:|---:|---:|
| Free | 0 | 1M | 10K | 0 |
| Solo | 39 | 50M | 750K | 1 |
| Team | 79 | 100M | 2M | 3 |

30-day month; the plan duration is 32 days (+6.7% tokens).

## How to read the shaded regions

**`plan_vs_openrouter.png`** — one panel per plan, x = percent of the
plan's daily token budget actually used (0–130%).

- Black line: what it costs **us** to serve that many tokens standalone on
  the flash lane, assuming perfect on-demand scheduling (node runs only while
  there is work; node-hours = decode time + fresh-prefill time).
- Blue / orange / purple: what the same tokens cost on the official Z.ai
  API / cheapest OpenRouter endpoint / median endpoint.
- Dark-red horizontal: the plan price.
- **Red wedge = underwater**: usage levels where our serving cost exceeds
  the plan price. Both Solo and Team go underwater above **~41% of TPD**.
  At 100% usage Solo costs $96/mo to serve against $39 revenue, Team
  $192 against $79.
- Note the black line is above the blue line at *every* usage level: serving
  flash ourselves on this lane costs ~1.8× Z.ai's own retail price for the
  same tokens. The plan is viable only below the break-even usage, or with
  subscriber pooling that raises aggregate decode efficiency (standalone C4
  decode is a pessimistic floor; our B200 lane went from ~200 tok/s at C8
  to 1,051 at C17).

**`<node>_hitrate.png`** — x = the API provider's cache hit rate (0–100%), y = $/hr
for our measured 145M-in/748K-out workload. Black = our node; provider
curves fall as their cache warms. Shaded where a provider is cheaper than
the node. The vertical marker is our measured 97%.

- **SE B200 DCP2 ($37.12/hr)**: vs the official Z.ai API **never** underwater
  — Z.ai bottoms at ~$41/hr at a perfect cache. vs Pearl Research
  (cheapest): underwater past **54%** hit rate. vs Wafer (median):
  underwater at **every** hit rate. At 97% we beat the official API and
  lose to the cheap reseller band.
- **OH B200 DCP8 ($83.44/hr)**: the official line crosses below the node at
  **75%** hit rate. At our 97% the whole band is shaded — Ohio is underwater
  against *every* provider, including the official API.

**`<node>_utilization.png`** — x = our node's utilization (0–100%), y = $/1M blended
tokens. Our cost per token falls as the node fills; API $/1M is flat.
Shaded where we exceed the official API:

- **SE B200 DCP2**: to match Z.ai's $0.315/1M the node must run at
  **81% utilization**; to match Pearl's $0.052/1M would need 494% —
  impossible. Ours at 100%: $0.255/1M.
- **OH B200 DCP8**: $0.572/1M at 100% utilization — above the official API
  at *any* utilization (182% needed). Never competitive.

## Findings

1. **Solo/Team break even at ~41% TPD usage** on a standalone flash lane;
   beyond that the subscription loses money on tokens.
2. **Serving flash on our own lane is ~1.8× Z.ai retail** for the same
   tokens at any volume — the flash plans compete on agents and convenience,
   not on token price.
3. **The SE B200 DCP2 GLM-5.3 lane beats the official API but not the
   reseller band.** $0.255/1M blended at full utilization vs Z.ai $0.315
   and Pearl $0.052. Needs 81% utilization to beat Z.ai; cannot beat Pearl.
4. **The OH B200 DCP8 lane never beats even the official API.** $0.572/1M at
   full utilization, underwater at any hit rate above 75%. DCP8's 26M-token
   KV pool never exceeded 11.9% occupancy; the 2.25× price premium bought
   capacity that was never used.
5. **The cache-read rate is the whole game.** With a 173:1 input-heavy,
   97%-cached workload, a provider's cache-read price sets its cost;
   fresh-input price is noise.

## Caveats

- OpenRouter reseller rates in the cheap band are spot/subsidized with no
   cache-residency SLA; treat them as floors, not comparable offers.
- The API side is granted our 97% hit rate. On a shared tier it will be
   lower, which moves every provider line up and shrinks the underwater
   regions.
- Standalone flash serving cost is a pessimistic floor (C4 decode, single
   subscriber). Pooling subscribers raises aggregate throughput and lowers
   per-token cost; it does not change the node-hours needed for a given
   token volume, only the idle waste.
- Node prices are Hyper spot at the stated dates; spot moves.

## License

Internal analysis. No license granted; © HyperCLI 2026.
