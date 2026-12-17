#!/usr/bin/env python3
"""Standalone serving cost for the Free/Solo/Team plans on the flash lane.

Model: a dedicated 4x RTX PRO 6000 node (nodes.json: flash_rtx4) serves one
subscriber's tokens with perfect on-demand scheduling (node only runs while
there is work). Node-hours = decode time + fresh-prefill time; cached input
tokens are treated as free, as they are on our measured nodes.

Prints, per plan, the serving cost at 25/50/75/100% TPD usage and the
break-even usage where serving cost crosses the plan price. Above the
break-even the plan is UNDERWATER on a standalone basis; pooling subscribers
on one node changes idle waste, not these node-hours.

Assumptions flagged in nodes.json: decode rate is measured (C4 median),
fresh-prefill rate is assumed. Higher concurrency raises aggregate decode
and lowers the standalone cost (B200 went from ~200 tok/s at C8 to 1,051 at
C17), so treat this as a pessimistic floor on decode efficiency.

Usage: python3 serving_cost.py [--prefill-tok-s 3000] [--price-per-hr 7.87]
"""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).parent
DAYS = 30
IN_FRAC, OUT_FRAC = 0.994, 0.006

PLANS = [("Free", 0, 1_000_000), ("Solo", 39, 50_000_000), ("Team", 79, 100_000_000)]

def serve_cost(tokens_mo, hit, decode, prefill, price_hr):
    out_day = tokens_mo / DAYS * OUT_FRAC
    fresh_day = tokens_mo / DAYS * IN_FRAC * (1 - hit)
    hrs = (out_day / decode + fresh_day / prefill) / 3600
    return hrs * DAYS * price_hr, hrs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefill-tok-s", type=float)
    ap.add_argument("--price-per-hr", type=float)
    ap.add_argument("--hit", type=float, default=None)
    a = ap.parse_args()
    nodes = json.loads((HERE / "nodes.json").read_text())
    node, wl = nodes["nodes"]["flash_rtx4"], nodes["workloads"]["agent"]
    decode = node["decode_tok_s_c4"]
    prefill = a.prefill_tok_s or node["prefill_fresh_tok_s"]
    price = a.price_per_hr or node["price_per_hr"]
    hit = a.hit or wl["cache_hit_rate"]

    print(f"flash lane ${price:.2f}/hr, decode {decode:.0f} tok/s (measured C4), "
          f"fresh prefill {prefill:.0f} tok/s (assumed), {hit*100:.0f}% cache hit\n")
    print(f"{'plan':<6}{'$/mo':>6}{'usage':>7}{'tokens/mo':>14}{'node hr/day':>12}{'serve $/mo':>11}{'margin':>9}")
    for name, p, tpd in PLANS:
        for frac in (0.25, 0.5, 0.75, 1.0):
            tok = tpd * DAYS * frac
            cost, hrs = serve_cost(tok, hit, decode, prefill, price)
            print(f"{name:<6}{p:>6}{frac*100:>6.0f}%{tok:>14,.0f}{hrs:>12.2f}{cost:>11.2f}{p - cost:>9.2f}")
    print()
    for name, p, tpd in PLANS:
        full, _ = serve_cost(tpd * DAYS, hit, decode, prefill, price)
        if p == 0:
            print(f"Free: ${full:.2f}/mo to serve at 100% - always underwater by design")
        else:
            print(f"{name}: underwater above {p / full * 100:.0f}% of TPD usage "
                  f"(serving ${full:.2f}/mo at 100% vs ${p} plan price)")

if __name__ == "__main__":
    main()
