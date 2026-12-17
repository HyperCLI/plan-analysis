#!/usr/bin/env python3
"""HyperCLI plan tiers vs OpenRouter cost at 25/50/75/100% TPD usage.

Plan catalog: hypercli-mono/pulumi/pulumi-agents-k8s/plans.yaml (contract 2026-08).
Workload shape: measured agent traffic — 173:1 in:out, 97% cache hit.
OpenRouter rates: live endpoint registry, Dec 17 2026, >=1M context only.

Usage: python3 plan_vs_openrouter.py [--days 30] [--hit 0.97]
Writes PNG charts + .dat to this directory and a full report to stdout.
"""
import json
import subprocess
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).parent

DAYS = 30
HIT = 0.97
# measured on live GLM-5.3 nodes: 99.4% of tokens are input, 173:1 in:out
IN_FRAC = 0.994
OUT_FRAC = 0.006

PLANS = [
    # id, name, $/mo, TPD, model served
    ("free",  "Free", 0,   1_000_000,      "glm53-flash"),
    ("solo",  "Solo", 39,  50_000_000,     "glm53-flash"),
    ("team",  "Team", 79,  100_000_000,    "glm53-flash"),
    ("pro",   "Pro",  149, 250_000_000,    "kimi-k31-pro"),
]

# OpenRouter $/M (in, cache-read, out) — >=1M context endpoints, Dec 17 2026
RATES = {
    "glm53-flash": {
        "Z.ai official":   (0.15,    0.03,    0.50),
        "cheapest (Fireworks flex)": (0.0375, 0.0075, 0.125),
        "median provider": (0.075,   0.015,   0.25),
    },
    "kimi-k31-pro": {
        "Moonshot official": (2.00,  0.20,    10.00),
        "cheapest (Relace)": (0.1966, 0.19,    8.00),
        "median provider":   (1.45,   0.145,   7.25),
    },
}

def month_cost(model, rate, tokens, hit):
    """Cost of `tokens` total tokens on one OpenRouter provider."""
    in_tok, out_tok = tokens * IN_FRAC, tokens * OUT_FRAC
    fin, fcache, fout = rate
    return (in_tok * (1 - hit) / 1e6 * fin
            + in_tok * hit / 1e6 * fcache
            + out_tok / 1e6 * fout)

def main():
    print(f"HyperCLI plans vs OpenRouter — {DAYS}-day month, {HIT*100:.0f}% cache hit, 173:1 in:out")
    print(f"generated {datetime.now(timezone.utc).isoformat()}\n")

    grouped = HERE / "plan_vs_openrouter.dat"
    lines = ["# label official cheapest median plan_price"]
    rows_out = []
    for pid, name, price, tpd, model in PLANS:
        for frac in (0.25, 0.50, 0.75, 1.00):
            tokens = tpd * DAYS * frac
            r = RATES[model]
            off = month_cost(model, r[[k for k in r if "official" in k][0]], tokens, HIT)
            cheap = month_cost(model, r[[k for k in r if "cheapest" in k][0]], tokens, HIT)
            med = month_cost(model, r[[k for k in r if "median" in k][0]], tokens, HIT)
            label = f"{name} {int(frac*100)}%"
            lines.append(f'"{label}" {off:.2f} {cheap:.2f} {med:.2f} {price}')
            rows_out.append((name, price, frac, tokens, off, cheap, med, model))
    grouped.write_text("\n".join(lines) + "\n")

    # ── report ──
    hdr = f"{'plan':<6} {'$/mo':>6} {'usage':>6} {'tokens/mo':>12} {'official':>10} {'cheapest':>10} {'median':>10}"
    print(hdr); print("-" * len(hdr))
    for name, price, frac, tokens, off, cheap, med, model in rows_out:
        u = f"{frac*100:.0f}%"
        print(f"{name:<6} {price:>6} {u:>6} {tokens:>12,.0f} {off:>10,.2f} {cheap:>10,.2f} {med:>10,.2f}")
    print("\n(official = model provider's own API through OpenRouter;")
    print(" cheapest/median = the cheapest and median >=1M-context OpenRouter endpoints)")

    # ── chart 1: grouped bars per plan × usage ──
    gp = HERE / "plan_vs_openrouter.gp"
    gp.write_text(f"""
set terminal pngcairo size 1200,700 enhanced
set output 'plan_vs_openrouter.png'
set title 'HyperCLI monthly plans vs OpenRouter cost at {HIT*100:.0f}% cache hit\\n(173:1 in:out workload shape, {DAYS}-day month)'
set ylabel 'USD per month'
set style data histograms
set style fill solid border -1
set boxwidth 0.9
set key outside right top
set grid y
set xtics rotate by -45
plot 'plan_vs_openrouter.dat' using 2:xtic(1) title 'official API', \\
     '' using 3 title 'cheapest OR endpoint', \\
     '' using 4 title 'median OR endpoint', \\
     '' using 5 title 'HyperCLI plan price' lc rgb 'red'
""")
    subprocess.run(["gnuplot", str(gp)], cwd=HERE, check=True)

    # ── chart 2: usage-fraction sweep with plan price lines ──
    sw = HERE / "plan_sweep.dat"
    with sw.open("w") as f:
        f.write("# frac official cheap median\n")
        r = RATES["kimi-k31-pro"]
        for i in range(0, 101, 5):
            frac = i / 100
            tokens = 250_000_000 * DAYS * frac  # Pro's TPD as the sweep base
            f.write(f"{frac:.2f} {month_cost('k', r['Moonshot official'], tokens, HIT):.2f} "
                    f"{month_cost('k', r['cheapest (Relace)'], tokens, HIT):.2f} "
                    f"{month_cost('k', r['median provider'], tokens, HIT):.2f}\n")
    gp2 = HERE / "plan_sweep.gp"
    gp2.write_text("""
set terminal pngcairo size 1000,650 enhanced
set output 'plan_sweep.png'
set title 'Kimi K3.1 Pro via OpenRouter vs plan prices (Pro = 250M TPD base)'
set xlabel 'fraction of daily token budget used (Pro TPD)'
set ylabel 'USD per month'
set grid
set key left top
plot 'plan_sweep.dat' using 1:2 with lines lw 2 title 'Moonshot official', \\
     'plan_sweep.dat' using 1:3 with lines lw 1 dt 2 title 'cheapest endpoint (Relace)', \\
     'plan_sweep.dat' using 1:4 with lines lw 1 dt 3 title 'median endpoint', \\
     39 lw 2 lc rgb 'gray30' title 'Solo $39', \\
     79 lw 2 lc rgb 'gray50' title 'Team $79', \\
     149 lw 2 lc rgb 'red' title 'Pro $149'
""")
    subprocess.run(["gnuplot", str(gp2)], cwd=HERE, check=True)
    print(f"\ncharts: {HERE/'plan_vs_openrouter.png'}")
    print(f"        {HERE/'plan_sweep.png'}")

if __name__ == "__main__":
    main()
