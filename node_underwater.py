#!/usr/bin/env python3
"""Where our GLM-5.3 B200 node is UNDERWATER vs buying the same tokens on an API.

Two charts from live OpenRouter rates (openrouter_rates.csv), the measured
agent workload (nodes.json) and the paid SE B200 DCP2 node price:

  <node>_hitrate.png
      x = the API provider's cache hit rate; provider $/hr falls as their
      cache warms. Shaded where a provider is CHEAPER than our node.

  <node>_utilization.png
      x = our node's utilization. Our $/1M blended falls as utilization
      rises; API $/1M is flat. Shaded where our $/1M exceeds the official API.

Usage: python3 node_underwater.py [--model z-ai/glm-5.3] [--node b200_glm53_se]
"""
import argparse
import csv
import json
import numpy as np
from pathlib import Path
import charts

HERE = Path(__file__).parent
PRETTY = {"b200_glm53_se": "SE B200 DCP2", "oh_b200_dcp8": "OH B200 DCP8"}

def load(model):
    rows = [r for r in csv.DictReader((HERE / "openrouter_rates.csv").open()) if r["model"] == model]
    def rate(r): return tuple(float(r[k]) for k in ("in_per_m", "cache_per_m", "out_per_m"))
    return [(r["provider"], r["tag"], rate(r)) for r in rows]

def hourly(rate, wl, hit):
    fin, fc, fo = rate
    return (wl["in_per_hr"] * (1 - hit) / 1e6 * fin + wl["in_per_hr"] * hit / 1e6 * fc
            + wl["out_per_hr"] / 1e6 * fo)

def pick(providers, wl, hit):
    """(name, tag, rate) for the model owner, cheapest and median by hourly cost."""
    costed = sorted(((hourly(r, wl, hit), n, t, r) for n, t, r in providers), key=lambda x: x[0])
    owner = next((x for x in costed if x[1].lower().replace(" ", "").startswith(("z.ai", "zai", "moonshot"))), None)
    out = dict(cheapest=costed[0], median=costed[len(costed) // 2])
    if owner: out["official"] = owner
    return {k: (n, t, r) for k, (_, n, t, r) in out.items()}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="z-ai/glm-5.3")
    ap.add_argument("--node", default="b200_glm53_se")
    a = ap.parse_args()

    nodes = json.loads((HERE / "nodes.json").read_text())
    wl, node = nodes["workloads"]["agent"], nodes["nodes"][a.node]
    price, short = node["price_per_hr"], PRETTY.get(a.node, a.node)
    hit0 = wl["cache_hit_rate"]
    sel = pick(load(a.model), wl, hit0)

    def tag(k): n, t, r = sel[k]; return f"{k}: {n} ({r[0]:.3g}/{r[1]:.3g}/{r[2]:.3g})"

    # ── chart 1: hit-rate sweep ──
    hit = np.linspace(0, 1, 101)
    def curve(k): return np.array([hourly(sel[k][2], wl, h) for h in hit])
    curves = {
        "official": (tag("official"), charts.BLUE, "-", curve("official")),
        "cheapest": (tag("cheapest"), charts.ORANGE, "--", curve("cheapest")),
        "median": (tag("median"), charts.PURPLE, ":", curve("median")),
    }
    ymax = max(120, int(hourly(sel["official"][2], wl, 0.0) * 0.6))
    charts.node_hitrate(HERE / f"{a.node}_hitrate.png",
                        f"GLM-5.3 on {short} ($/hr) vs OpenRouter providers as their cache warms",
                        hit, price, curves, ymax, hit0, None)
    be = {k: next((h for h in hit if hourly(sel[k][2], wl, h) < price), None) for k in sel}

    # ── chart 2: utilization sweep ──
    tok_hr = wl["in_per_hr"] + wl["out_per_hr"]
    ours_full = price / tok_hr * 1e6
    api = {k: hourly(sel[k][2], wl, hit0) / tok_hr * 1e6 for k in sel}
    util = np.linspace(0.05, 1, 96)
    util_be = {k: ours_full / v for k, v in api.items()}
    charts.node_utilization(HERE / f"{a.node}_utilization.png",
                            f"GLM-5.3 on {short}: $/1M tokens vs node utilization - how busy must it be",
                            price, util, ours_full / util, api, {k: sel[k][0] for k in sel}, util_be)

    # ── report ──
    def ube(k):
        v = util_be[k]
        return f"{v*100:.0f}% utilization" if v <= 1 else f"impossible ({v*100:.0f}% needed)"
    print(f"node {short} ${price:.2f}/hr; workload 145M in/hr @ {hit0*100:.0f}% hit, 748K out/hr\n")
    print(f"{'provider':<40}{'$/hr @97%':>11}{'$/1M':>8}  {'cheaper than node when hit >':<28}{'util. to match $/1M':<22}")
    for k, (n, t, r) in sel.items():
        b = f"{be[k]*100:.0f}%" if be[k] is not None else "never"
        print(f"{tag(k)[:39]:<40}{hourly(r, wl, hit0):>11.2f}{api[k]:>8.3f}  {b:<28}{ube(k):<22}")
    print(f"\nour node at 100% utilization: ${ours_full:.3f}/1M blended")
    print(f"charts: {a.node}_hitrate.png  {a.node}_utilization.png")

if __name__ == "__main__":
    main()
