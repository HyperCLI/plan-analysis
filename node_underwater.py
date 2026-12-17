#!/usr/bin/env python3
"""Where our GLM-5.3 B200 node is UNDERWATER vs buying the same tokens on an API.

Two charts from live OpenRouter rates (openrouter_rates.csv), the measured
agent workload (nodes.json) and the paid SE B200 DCP2 node price:

  <node>_hitrate.png
      x = the API provider's cache hit rate; provider $/hr falls as their
      cache warms. Shaded where a provider is CHEAPER than our node
      (= underwater). Break-even hit rates are annotated.

  <node>_utilization.png
      x = our node's utilization. Our $/1M blended falls as utilization
      rises; API $/1M is flat. Shaded where our $/1M exceeds the official
      API = underwater. Annotates the utilization needed to match each API.

Usage: python3 node_underwater.py [--model z-ai/glm-5.3] [--node b200_glm53_se]
"""
import argparse
import csv
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
PRETTY = {"b200_glm53_se": "SE B200 DCP2", "b300_kimi_or": "OR B300 x8"}

def load(model):
    rows = [r for r in csv.DictReader((HERE / "openrouter_rates.csv").open()) if r["model"] == model]
    def rate(r): return tuple(float(r[k]) for k in ("in_per_m", "cache_per_m", "out_per_m"))
    return [(r["provider"], r["tag"], rate(r)) for r in rows]

def hourly(rate, wl, hit):
    fin, fc, fo = rate
    return (wl["in_per_hr"] * (1 - hit) / 1e6 * fin + wl["in_per_hr"] * hit / 1e6 * fc
            + wl["out_per_hr"] / 1e6 * fo)

def pick(providers, wl, hit):
    """Return (name, tag, rate) for the model owner, cheapest and median by hourly cost."""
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

    def tag(k): n, t, r = sel[k]; return f"{n} ({r[0]:.3g}/{r[1]:.3g}/{r[2]:.3g})"

    # ── chart 1: hit-rate sweep ──
    dat = HERE / f"{a.node}_hitrate.dat"
    with dat.open("w") as f:
        f.write("# hit official cheapest median node cheap_clipped med_clipped\n")
        for i in range(0, 101):
            h = i / 100
            o, c, m = (hourly(sel[k][2], wl, h) for k in ("official", "cheapest", "median"))
            f.write(f"{h:.2f} {o:.2f} {c:.2f} {m:.2f} {price:.2f} "
                    f"{min(c, price):.2f} {min(m, price):.2f}\n")
    # break-even: lowest hit rate at which a provider is cheaper than the node
    be = {}
    for k in sel:
        below = [i / 100 for i in range(101) if hourly(sel[k][2], wl, i / 100) < price]
        be[k] = min(below) if below else None

    ymax = max(120, int(hourly(sel["official"][2], wl, 0.0) * 0.6))
    gp = HERE / f"{a.node}_hitrate.gp"
    gp.write_text(f"""set terminal pngcairo size 1200,750 enhanced
set output '{a.node}_hitrate.png'
set title 'GLM-5.3 on {short} ($/hr) vs OpenRouter providers as their cache warms'
set xlabel 'API provider cache hit rate'
set ylabel 'USD per hour for our measured workload (145M in/hr, 748K out/hr)'
set grid
set key outside right top
set xrange [0:1]
set yrange [0:{ymax}]
set arrow from {hit0}, graph 0 to {hit0}, graph 1 nohead lw 2 lc rgb 'orange'
set label 'our measured hit rate {hit0*100:.0f}%' at {hit0 - 0.03}, graph 0.93 right tc rgb 'dark-orange'
set label 'UNDERWATER: provider cheaper than our node' at 0.02, graph 0.80 tc rgb 'dark-red'
plot {price} lw 3 lc rgb 'black' title 'our node ${price:.2f}/hr', \\
     '{dat.name}' using 1:6 with filledcurves y1={price} fs transparent solid 0.45 lc rgb 'red' notitle, \\
     '{dat.name}' using 1:7 with filledcurves y1={price} fs transparent solid 0.45 lc rgb 'orange' notitle, \\
     '{dat.name}' using 1:2 with lines lw 2 lc rgb 'blue' title 'official: {tag('official')}', \\
     '' using 1:3 with lines lw 2 dt 2 lc rgb 'dark-orange' title 'cheapest: {tag('cheapest')}', \\
     '' using 1:4 with lines lw 1.5 dt 3 lc rgb 'purple' title 'median: {tag('median')}'
""")
    subprocess.run(["gnuplot", str(gp)], cwd=HERE, check=True)

    # ── chart 2: utilization sweep ──
    tok_hr = wl["in_per_hr"] + wl["out_per_hr"]
    ours_full = price / tok_hr * 1e6
    api = {k: hourly(sel[k][2], wl, hit0) / tok_hr * 1e6 for k in sel}
    dat2 = HERE / f"{a.node}_utilization.dat"
    with dat2.open("w") as f:
        f.write("# util ours official cheapest median ours_vs_official\n")
        for i in range(5, 101):
            u = i / 100
            ours = ours_full / u
            f.write(f"{u:.2f} {ours:.3f} {api['official']:.3f} {api['cheapest']:.3f} {api['median']:.3f} "
                    f"{max(ours, api['official']):.3f}\n")
    util_be = {k: ours_full / api[k] for k in api}      # utilization to match API $/1M
    def ube(k):
        v = util_be[k]
        return f"{v*100:.0f}% utilization" if v <= 1 else f"impossible ({v*100:.0f}% needed)"

    gp2 = HERE / f"{a.node}_utilization.gp"
    gp2.write_text(f"""set terminal pngcairo size 1200,750 enhanced
set output '{a.node}_utilization.png'
set title 'GLM-5.3 on {short}: $/1M tokens vs node utilization - how busy must it be'
set xlabel 'node utilization (fraction of measured 145.75M tok/hr capacity)'
set ylabel 'USD per 1M blended tokens'
set grid
set key outside right top
set xrange [0:1]
set yrange [0:1.2]
set arrow from {min(util_be['official'], 1.0)}, graph 0 to {min(util_be['official'], 1.0)}, graph 1 nohead lw 2 lc rgb 'blue'
set label 'UNDERWATER vs official API: {ube('official')} to match' at 0.03, 1.1 tc rgb 'dark-red'
set label 'vs cheapest {sel['cheapest'][0]}: {ube('cheapest')}' at 0.03, 1.02 tc rgb 'dark-orange'
plot '{dat2.name}' using 1:6 with filledcurves y1={api['official']:.4f} fs transparent solid 0.3 lc rgb 'red' notitle, \\
     '{dat2.name}' using 1:2 with lines lw 3 lc rgb 'black' title 'our node at ${price:.2f}/hr', \\
     {api['official']:.4f} lw 2 lc rgb 'blue' title 'official {sel['official'][0]}: ${api['official']:.3f}/1M', \\
     {api['cheapest']:.4f} lw 2 dt 2 lc rgb 'dark-orange' title 'cheapest {sel['cheapest'][0]}: ${api['cheapest']:.3f}/1M', \\
     {api['median']:.4f} lw 1.5 dt 3 lc rgb 'purple' title 'median {sel['median'][0]}: ${api['median']:.3f}/1M'
""")
    subprocess.run(["gnuplot", str(gp2)], cwd=HERE, check=True)

    # ── report ──
    print(f"node {short} ${price:.2f}/hr; workload 145M in/hr @ {hit0*100:.0f}% hit, 748K out/hr\n")
    print(f"{'provider':<24}{'$/hr @97%':>11}{'$/1M':>8}  {'cheaper than node when hit >':<28}{'util. to match $/1M':<22}")
    for k, (n, t, r) in sel.items():
        h = hourly(r, wl, hit0)
        b = f"{be[k]*100:.0f}%" if be[k] is not None else "never"
        print(f"{(k + ': ' + n)[:23]:<24}{h:>11.2f}{api[k]:>8.3f}  {b:<28}{ube(k):<22}")
    print(f"\nour node at 100% utilization: ${ours_full:.3f}/1M blended")
    print(f"charts: {a.node}_hitrate.png  {a.node}_utilization.png")

if __name__ == "__main__":
    main()
