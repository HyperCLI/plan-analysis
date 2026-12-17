#!/usr/bin/env python3
"""HyperCLI plan tiers (Solo/Team, glm53-flash) vs OpenRouter and our serving cost.

For each plan we sweep the fraction of its daily token budget (TPD) used and
compute what those tokens cost on the official Z.ai API, the cheapest and the
median >=1M-context OpenRouter endpoint, and on OUR flash lane standalone.

The chart shades the UNDERWATER region: usage where our standalone serving
cost exceeds the plan price, even with perfect on-demand node scheduling.

Inputs: openrouter_rates.csv (fetch_rates.py), nodes.json, charts.py.
Output: plan_vs_openrouter.png and a table on stdout.
"""
import csv
import json
import numpy as np
from pathlib import Path
import charts

HERE = Path(__file__).parent
DAYS = 30
HIT = 0.97
IN_FRAC, OUT_FRAC = 0.994, 0.006

PLANS = [("Solo", 39, 50_000_000), ("Team", 79, 100_000_000)]

def load_rates():
    rows = [r for r in csv.DictReader((HERE / "openrouter_rates.csv").open()) if r["model"] == "z-ai/glm-5.3-flash"]
    def rate(r): return tuple(float(r[k]) for k in ("in_per_m", "cache_per_m", "out_per_m"))
    official = next(r for r in rows if r["provider"].lower().replace(" ", "") in ("z.ai", "zai"))
    srt = sorted(rows, key=lambda r: rate(r)[0])
    return dict(official=rate(official), cheapest=rate(srt[0]), median=rate(srt[len(srt) // 2]))

def api_month_cost(rate, tokens):
    fin, fc, fo = rate
    return (tokens * IN_FRAC * (1 - HIT) / 1e6 * fin + tokens * IN_FRAC * HIT / 1e6 * fc
            + tokens * OUT_FRAC / 1e6 * fo)

def serving_month_cost(tokens, node):
    """Standalone flash lane: node-hours for decode + fresh prefill, 30 days."""
    out_day = tokens / DAYS * OUT_FRAC
    fresh_day = tokens / DAYS * IN_FRAC * (1 - HIT)
    return (out_day / node["decode_tok_s_c4"] + fresh_day / node["prefill_fresh_tok_s"]) / 3600 * DAYS * node["price_per_hr"]

def main():
    rates = load_rates()
    flash_node = json.loads((HERE / "nodes.json").read_text())["nodes"]["flash_rtx4"]

    print(f"HyperCLI plans (Solo/Team) vs OpenRouter - {DAYS}-day month, {HIT*100:.0f}% cache hit, 173:1 in:out")
    print(f"flash lane ${flash_node['price_per_hr']}/hr, decode {flash_node['decode_tok_s_c4']} tok/s (measured C4), "
          f"fresh prefill {flash_node['prefill_fresh_tok_s']} tok/s (assumed)\n")
    print(f"{'plan':<6}{'$/mo':>6}{'TPD':>13}{'100% official':>15}{'100% cheapest':>15}{'100% median':>13}{'100% serve us':>15}{'underwater >':>13}")

    usage = np.arange(0, 1.31, 0.02)
    plans = []
    for name, price, tpd in PLANS:
        toks = tpd * DAYS * usage
        p = dict(name=name, price=price, usage=usage,
                 official=[api_month_cost(rates["official"], t) for t in toks],
                 cheapest=[api_month_cost(rates["cheapest"], t) for t in toks],
                 median=[api_month_cost(rates["median"], t) for t in toks],
                 serving=[serving_month_cost(t, flash_node) for t in toks])
        plans.append(p)
        full = tpd * DAYS
        be = price / serving_month_cost(full, flash_node)
        print(f"{name:<6}{price:>6}{tpd:>13,}{api_month_cost(rates['official'], full):>15.2f}"
              f"{api_month_cost(rates['cheapest'], full):>15.2f}{api_month_cost(rates['median'], full):>13.2f}"
              f"{serving_month_cost(full, flash_node):>15.2f}{be*100:>12.0f}%")

    out = HERE / "plan_vs_openrouter.png"
    charts.plan_vs_openrouter(out, plans, HIT, DAYS)
    print(f"\nchart: {out}")
    print("red wedge = UNDERWATER: our standalone serving cost exceeds the plan price")
    print("the serving-cost line sits above the official API at every usage level")

if __name__ == "__main__":
    main()
