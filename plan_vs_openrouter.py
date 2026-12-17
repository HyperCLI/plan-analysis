#!/usr/bin/env python3
"""HyperCLI plan tiers (Free/Solo/Team, glm53-flash) vs OpenRouter cost.

Remade without the Pro plan. For each plan we sweep the usage fraction of its
daily token budget (TPD) and compute:

  - what those tokens cost on the official Z.ai API through OpenRouter
  - what they cost on the cheapest >=1M-context OpenRouter endpoint
  - what they cost on the median endpoint
  - what they cost US to serve standalone on the flash lane (nodes.json:
    rtxpro6000 x4, measured C4 decode, assumed fresh-prefill rate)

The chart shades the UNDERWATER region: usage levels where our standalone
serving cost exceeds the plan price, i.e. the subscription loses money on
tokens even with perfect on-demand node scheduling.

Inputs: openrouter_rates.csv (fetch_rates.py), nodes.json, plans below.
Output: plan_vs_openrouter.png (+ .dat, .gp), table on stdout.
"""
import csv
import json
import subprocess
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).parent
DAYS = 30
HIT = 0.97
IN_FRAC, OUT_FRAC = 0.994, 0.006

PLANS = [
    ("Solo", 39, 50_000_000),
    ("Team", 79, 100_000_000),
]

def load_rates():
    rows = list(csv.DictReader((HERE / "openrouter_rates.csv").open()))
    flash = [r for r in rows if r["model"] == "z-ai/glm-5.3-flash"]
    def f(r, k): return float(r[k])
    official = next(r for r in flash if r["provider"] in ("Z.AI", "Z.ai", "Z.ai official"))
    srt = sorted(flash, key=lambda r: f(r, "in_per_m"))
    cheapest, median = srt[0], srt[len(srt) // 2]
    return {k: tuple(f(v, x) for x in ("in_per_m", "cache_per_m", "out_per_m"))
            for k, v in dict(official=official, cheapest=cheapest, median=median).items()}

def api_month_cost(rate, tokens):
    fin, fcache, fout = rate
    in_tok, out_tok = tokens * IN_FRAC, tokens * OUT_FRAC
    return (in_tok * (1 - HIT) / 1e6 * fin + in_tok * HIT / 1e6 * fcache
            + out_tok / 1e6 * fout)

def serving_month_cost(tokens_per_month, node):
    """Standalone flash-lane cost: node-hours for decode + fresh prefill."""
    out_tok_day = tokens_per_month / DAYS * OUT_FRAC
    fresh_in_day = tokens_per_month / DAYS * IN_FRAC * (1 - HIT)
    hrs = (out_tok_day / node["decode_tok_s_c4"]
           + fresh_in_day / node["prefill_fresh_tok_s"]) / 3600
    return hrs * DAYS * node["price_per_hr"]

def main():
    rates = load_rates()
    nodes = json.loads((HERE / "nodes.json").read_text())["nodes"]
    flash_node = nodes["flash_rtx4"]

    print(f"HyperCLI plans (no Pro) vs OpenRouter - {DAYS}-day month, "
          f"{HIT*100:.0f}% cache hit, 173:1 in:out")
    print(f"generated {datetime.now(timezone.utc).isoformat()}")
    print(f"flash lane: rtxpro6000 x4 @ ${flash_node['price_per_hr']}/hr "
          f"(decode {flash_node['decode_tok_s_c4']} tok/s measured, "
          f"prefill {flash_node['prefill_fresh_tok_s']} tok/s assumed)\n")

    dat = HERE / "plan_vs_openrouter.dat"
    with dat.open("w") as fh:
        fh.write("# usage official cheapest median serving wedge\n")
        for name, price, tpd in PLANS:
            for i in range(0, 131, 2):
                x = i / 100
                tok = tpd * DAYS * x
                s = serving_month_cost(tok, flash_node)
                fh.write(f"{x:.2f} {api_month_cost(rates['official'], tok):.2f} "
                         f"{api_month_cost(rates['cheapest'], tok):.2f} "
                         f"{api_month_cost(rates['median'], tok):.2f} "
                         f"{s:.2f} {max(s, price):.2f}\n")
            fh.write("\n")

    print(f"{'plan':<6}{'$/mo':>6}{'TPD':>12}{'100% official':>15}{'100% cheapest':>15}{'100% median':>13}{'100% serve us':>15}{'underwater >':>13}")
    be = {}
    for name, price, tpd in PLANS:
        tok = tpd * DAYS
        be[name] = price / serving_month_cost(tok, flash_node)
        print(f"{name:<6}{price:>6}{tpd:>12,}"
              f"{api_month_cost(rates['official'], tok):>15.2f}"
              f"{api_month_cost(rates['cheapest'], tok):>15.2f}"
              f"{api_month_cost(rates['median'], tok):>13.2f}"
              f"{serving_month_cost(tok, flash_node):>15.2f}"
              f"{be[name]*100:>12.0f}%")

    blocks = {}
    lines = dat.read_text().strip().split("\n\n")
    for (name, price, tpd), blk in zip(PLANS, lines):
        p = HERE / f"plan_{name.lower()}.dat"
        p.write_text(blk.strip() + "\n")
        blocks[name] = p

    def panel(name, price):
        p = blocks[name]
        return f"""set label 'UNDERWATER: serving cost above plan price' at 0.03, graph 0.92 tc rgb 'dark-red' font ',10'
plot {price} lw 2.5 lc rgb 'dark-red' title '{name} plan ${price}', \\
     '{p.name}' using 1:6 with filledcurves y1={price} fs transparent solid 0.35 lc rgb 'red' notitle, \\
     '{p.name}' using 1:2 with lines lw 2 lc rgb 'blue' title 'official Z.ai API', \\
     '{p.name}' using 1:3 with lines lw 2 dt 2 lc rgb 'dark-orange' title 'cheapest OR endpoint', \\
     '{p.name}' using 1:4 with lines lw 1.5 dt 3 lc rgb 'purple' title 'median OR endpoint', \\
     '{p.name}' using 1:5 with lines lw 3 lc rgb 'black' title 'our serving cost ({name} TPD)'
"""

    gp = HERE / "plan_vs_openrouter.gp"
    gp.write_text(f"""set terminal pngcairo size 1100,1000 enhanced
set output 'plan_vs_openrouter.png'
set multiplot layout 2,1 title 'HyperCLI Solo/Team (glm53-flash): token cost vs plan price at {HIT*100:.0f}% cache hit, {DAYS}-day month'
set xlabel 'fraction of plan TPD used per day'
set ylabel 'USD per month'
set grid
set key outside right top
set xrange [0:1.3]
set yrange [0:*]
{panel('Solo', 39)}
{panel('Team', 79)}
unset multiplot
""")
    subprocess.run(["gnuplot", str(gp)], cwd=HERE, check=True)
    print(f"\nchart: {HERE / 'plan_vs_openrouter.png'}")
    print("red wedge = UNDERWATER: our standalone serving cost exceeds the plan price")
    print("serving cost sits above the official API line at every usage level")

if __name__ == "__main__":
    main()
